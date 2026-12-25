"""Unit tests for toolkit/cli/cycle_prep.py."""
import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

CLI_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cli")
if CLI_DIR not in sys.path:
    sys.path.insert(0, CLI_DIR)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import cycle_prep  # noqa: E402

NOW = datetime.datetime(2099, 12, 24, 15, 0, tzinfo=datetime.timezone.utc)
RECENT = "2099-12-24T12:00:00Z"
OLD = "2099-12-20T12:00:00Z"
# junk titles come only from settings.json "junk_titles" (default empty); this one is made up
JUNK = "Data Entry Clerk [Contract]"
SETTINGS = {"junk_titles": [r"\[Contract\]"]}


def configured(settings=SETTINGS):
    return mock.patch.object(cycle_prep.boards_common, "_settings", return_value=dict(settings))


def _row(company, title, url, jd="Build backend systems.", posted=RECENT, **extra):
    r = {
        "source": "freehire",
        "company": company,
        "title": title,
        "apply_url": url,
        "locations": ["Remote"],
        "ats": "greenhouse",
        "posted": posted,
        "jd": jd,
    }
    r.update(extra)
    return r


class TestCyclePrep(unittest.TestCase):
    def test_merge_prefers_row_with_jd_and_strips_tracking(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "w1")
            os.makedirs(work)
            watch = [
                _row("Acme", "Software Engineer", "https://boards.greenhouse.io/acme/jobs/1234567?utm_source=watch", jd=""),
                _row("Beta", "Senior Software Engineer", "https://boards.greenhouse.io/beta/jobs/2345678"),
            ]
            vc = [
                _row("Acme", "Software Engineer", "https://boards.greenhouse.io/acme/jobs/1234567?gh_src=abc", jd="Real JD here."),
                _row("Gamma", JUNK, "https://boards.greenhouse.io/gamma/jobs/3456789"),
                _row("Delta", "ML Engineer", "https://boards.greenhouse.io/delta/jobs/4567890"),
                _row("OldCo", "Backend Engineer", "https://boards.greenhouse.io/oldco/jobs/5678901", posted=OLD),
            ]
            # Earlier cycle in seen-root: Delta in new.json, Echo in pf.json, Foxtrot in all.json.
            prev = os.path.join(tmp, "w0")
            os.makedirs(prev)
            json.dump([_row("Delta", "ML Engineer", "https://boards.greenhouse.io/delta/jobs/4567890?utm_medium=x")],
                      open(os.path.join(prev, "new.json"), "w", encoding="utf-8"))
            json.dump([_row("Echo", "Data Engineer", "https://boards.greenhouse.io/echo/jobs/6789012")],
                      open(os.path.join(prev, "pf.json"), "w", encoding="utf-8"))
            json.dump([_row("Foxtrot", "Platform Engineer", "https://boards.greenhouse.io/foxtrot/jobs/7890123")],
                      open(os.path.join(prev, "all.json"), "w", encoding="utf-8"))

            vc.extend([
                _row("Echo", "Data Engineer", "https://boards.greenhouse.io/echo/jobs/6789012"),
                _row("Foxtrot", "Platform Engineer", "https://boards.greenhouse.io/foxtrot/jobs/7890123"),
            ])

            json.dump(watch, open(os.path.join(work, "watch.json"), "w", encoding="utf-8"))
            json.dump(vc, open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))

            buf = io.StringIO()
            with redirect_stdout(buf), configured(dict(SETTINGS, drop_senior_titles=True)):
                counts = cycle_prep.prep(work, seen_root=tmp, now=NOW)
            out = buf.getvalue()

            self.assertEqual(counts["watch"], 2)
            self.assertEqual(counts["vc"], 6)
            self.assertEqual(counts["all"], 7)
            self.assertEqual(counts["merge_dups"], 1)
            self.assertEqual(counts["pf"], 5)          # Beta (title) and OldCo (age) dropped
            self.assertEqual(counts["seen_files"], 3)  # new.json, pf.json, all.json in w0
            self.assertEqual(counts["seen_dropped"], 3)  # Delta, Echo, Foxtrot dropped
            self.assertEqual(counts["junk_dropped"], 1)  # Gamma dropped
            self.assertEqual(counts["new"], 1)

            new_rows = json.load(open(os.path.join(work, "new.json"), encoding="utf-8"))
            self.assertEqual(len(new_rows), 1)
            self.assertEqual(new_rows[0]["company"], "Acme")
            self.assertEqual(new_rows[0]["jd"], "Real JD here.")
            self.assertIn("drop junk: Gamma | %s" % JUNK, out)

    def test_senior_and_years_filters_are_off_by_default(self):
        rows = [_row("Beta", "Senior Software Engineer", "https://boards.greenhouse.io/beta/jobs/2345678"),
                _row("Kappa", "Software Engineer", "https://boards.greenhouse.io/kappa/jobs/2345679", min_years=6),
                _row("Lambda", "Software Engineer", "https://boards.greenhouse.io/lambda/jobs/2345680", min_years=2),
                _row("Mu", "Software Engineer", "https://boards.greenhouse.io/mu/jobs/2345681")]

        def run(settings):
            with tempfile.TemporaryDirectory() as tmp:
                work = os.path.join(tmp, "w1")
                os.makedirs(work)
                json.dump(rows, open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))
                with redirect_stdout(io.StringIO()), configured(settings):
                    counts = cycle_prep.prep(work, seen_root=tmp, now=NOW)
                kept = [r["company"] for r in json.load(open(os.path.join(work, "pf.json"), encoding="utf-8"))]
            return counts["pf_dropped"], sorted(kept)

        self.assertEqual(run({}), ({}, ["Beta", "Kappa", "Lambda", "Mu"]))
        self.assertEqual(run({"drop_senior_titles": True}), ({"title": 1}, ["Kappa", "Lambda", "Mu"]))
        # a stated minimum over the limit drops; no stated minimum is kept
        self.assertEqual(run({"max_years_asked": 3}), ({"years": 1}, ["Beta", "Lambda", "Mu"]))
        self.assertEqual(run({"max_years_asked": 0}), ({"years": 2}, ["Beta", "Mu"]))
        # an explicit argument beats the setting
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "w1")
            os.makedirs(work)
            json.dump(rows, open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))
            with redirect_stdout(io.StringIO()), configured({"max_years_asked": 3}):
                counts = cycle_prep.prep(work, seen_root=tmp, now=NOW, max_years=10)
        self.assertEqual(counts["pf_dropped"], {})

    def test_missing_watch_or_vc_and_self_excluded_from_seen(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "w1")
            os.makedirs(work)
            row = _row("Solo", "Backend Engineer", "https://boards.greenhouse.io/solo/jobs/9999999")
            json.dump([row], open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))
            # Pre-existing new.json inside WORK itself must not exclude WORK's own rows
            json.dump([row], open(os.path.join(work, "new.json"), "w", encoding="utf-8"))

            buf = io.StringIO()
            with redirect_stdout(buf):
                counts = cycle_prep.prep(work, seen_root=tmp, now=NOW)

            self.assertEqual(counts["watch"], 0)
            self.assertEqual(counts["vc"], 1)
            self.assertEqual(counts["seen_files"], 0)
            self.assertEqual(counts["new"], 1)

    def test_exclude_and_additive_junk_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "w1")
            excl1 = os.path.join(tmp, "w_excl1")
            excl2 = os.path.join(tmp, "w_excl2")
            for d in (work, excl1, excl2):
                os.makedirs(d)

            rows = [
                _row("KeepCo", "Software Engineer", "https://boards.greenhouse.io/keep/jobs/1111111"),
                _row("KeepCo2", "Backend Engineer", "https://boards.greenhouse.io/keep2/jobs/2222222"),
                _row("DefJunk", JUNK, "https://boards.greenhouse.io/junk1/jobs/3333333"),
                _row("ExtraJunk", "Spammy Role [TEMP]", "https://boards.greenhouse.io/junk2/jobs/4444444"),
            ]
            # main() reads the real clock: date these rows 3 hours ago, not RECENT (a fixed date
            # would make this test fail once it ages out)
            fresh = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for r in rows:
                r["posted"] = fresh
            json.dump(rows, open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))
            # Put KeepCo in excl1/new.json and KeepCo2 in excl2/pf.json; both excluded via --exclude
            json.dump([rows[0]], open(os.path.join(excl1, "new.json"), "w", encoding="utf-8"))
            json.dump([rows[1]], open(os.path.join(excl2, "pf.json"), "w", encoding="utf-8"))

            buf = io.StringIO()
            with redirect_stdout(buf), configured():
                cycle_prep.main([
                    work,
                    "--seen-root", tmp,
                    "--exclude", excl1,
                    "--exclude", excl2,
                    "--junk-title", r"\[TEMP\]",
                ])
            out = buf.getvalue()

            new_rows = json.load(open(os.path.join(work, "new.json"), encoding="utf-8"))
            self.assertEqual({r["company"] for r in new_rows}, {"KeepCo", "KeepCo2"})
            self.assertIn("drop junk: DefJunk | %s" % JUNK, out)
            self.assertIn("drop junk: ExtraJunk | Spammy Role [TEMP]", out)

    def test_no_junk_titles_by_default(self):
        self.assertEqual(cycle_prep.DEFAULT_JUNK_TITLES, [])
        with tempfile.TemporaryDirectory() as tmp:
            work = os.path.join(tmp, "w1")
            os.makedirs(work)
            json.dump([_row("Gamma", JUNK, "https://boards.greenhouse.io/gamma/jobs/3456789")],
                      open(os.path.join(work, "vc.json"), "w", encoding="utf-8"))
            with redirect_stdout(io.StringIO()), configured({}):
                counts = cycle_prep.prep(work, seen_root=tmp, now=NOW)
            self.assertEqual(counts["junk_dropped"], 0)
            self.assertEqual(counts["new"], 1)


if __name__ == "__main__":
    unittest.main()
