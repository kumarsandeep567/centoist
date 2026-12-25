"""Optional settings.json keys: every filter is off by default and takes effect only when set. Covers tracks and their
resume files, track_title_rules, max_years_asked, seniority, drop_senior_titles, the clearance drop (only when the
profile's citizen restriction applies), each resume_rules key, the timezone precedence and Taleo's career section.
Standard library only; no network, no browser."""
import ast
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from profile_fixture import (NONCITIZEN_SAMPLE, SAMPLE, SETTINGS, profile, profile_answers, profile_file,
                             settings_with)

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(TK, "cli"), TK):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import board_prefilter  # noqa: E402
import boards_common  # noqa: E402
import resume_pdf  # noqa: E402
import tg_nudge  # noqa: E402


def no_settings():
    return profile_file("settings.json", "{}")


@contextlib.contextmanager
def resumes_dir():
    """profile.RESUMES pointed at an empty temp folder for the duration."""
    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(profile, "RESUMES", Path(d)):
            yield Path(d)


# ---- tracks and resume files --------------------------------------------------------------------------------------
class Tracks(unittest.TestCase):
    def test_setting_gives_the_tracks_in_order(self):
        with settings_with(tracks=["ml", "backend", "ml"]):
            self.assertEqual(profile.tracks(), ["ml", "backend"])          # duplicates dropped, order kept

    def test_without_the_setting_the_resume_folders_are_the_tracks(self):
        with no_settings(), resumes_dir() as res:
            self.assertEqual(profile.tracks(), [])
            for name in ("ml", "backend", "Archive"):   # the archive in any case
                (res / name).mkdir()
            (res / "notes.md").write_text("x", encoding="utf-8")       # a file is not a track
            self.assertEqual(profile.tracks(), ["backend", "ml"])
        with no_settings(), mock.patch.object(profile, "RESUMES", Path(tempfile.gettempdir()) / "no-such-folder-x9"):
            self.assertEqual(profile.tracks(), [])

    def test_bad_track_settings_are_refused(self):
        for bad in (["../up"], ["a/b"], ["archive"], [""], ["."], "backend"):
            with settings_with(tracks=bad), self.assertRaises(ValueError, msg=repr(bad)):
                profile.tracks()

    def test_labels_and_file_names(self):
        with no_settings():
            self.assertEqual(profile.track_label("backend"), "BACKEND")
            self.assertEqual(profile.resume_filename("ml", "pdf"), "Resume-ML.pdf")
        self.assertEqual(profile.track_label("backend"), "Backend")      # the fixture's track_labels
        self.assertEqual(profile.resume_filename("backend", ".md"), "Resume-Backend.md")
        with settings_with(resume_basename="CV {TRACK}"):
            self.assertEqual(profile.resume_filename("ml", "pdf"), "CV ML.pdf")
        with settings_with(resume_basename="sub/{TRACK}"), self.assertRaises(ValueError):
            profile.resume_filename("ml", "pdf")

    def test_resume_pdf_rejects_an_unknown_track(self):
        for bad in ("data", "", None, "archive"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                profile.resume_pdf(bad)
        with self.assertRaises(ValueError):
            profile.resume_path("../x")

    def test_resume_pdf_prefers_the_configured_name_then_the_newest_pdf(self):
        with resumes_dir() as res:
            folder = res / "ml"
            folder.mkdir()
            self.assertEqual(Path(profile.resume_pdf("ml")), folder / "Resume-ML.pdf")   # nothing there yet
            old, new = folder / "a.pdf", folder / "b.PDF"
            old.write_bytes(b"x")
            new.write_bytes(b"x")
            os.utime(old, (time.time() - 100, time.time() - 100))
            self.assertEqual(Path(profile.resume_pdf("ml")), new)
            (folder / "Resume-ML.pdf").write_bytes(b"x")
            os.utime(folder / "Resume-ML.pdf", (time.time() - 500, time.time() - 500))
            self.assertEqual(Path(profile.resume_pdf("ml")), folder / "Resume-ML.pdf")
            self.assertTrue(os.path.isabs(profile.resume_pdf("ml")))


class TrackTitleRules(unittest.TestCase):
    def test_off_by_default(self):
        self.assertIsNone(profile.title_track("Machine Learning Engineer"))
        self.assertIsNone(profile.job_track({"title": "Machine Learning Engineer"}))

    def test_first_matching_rule_wins_case_insensitively(self):
        rules = {r"machine learning|\bml\b": "ml", r"engineer": "backend"}
        with settings_with(track_title_rules=rules):
            self.assertEqual(profile.title_track("Senior MACHINE LEARNING Engineer"), "ml")
            self.assertEqual(profile.title_track("ML Platform Engineer"), "ml")
            self.assertEqual(profile.title_track("Software Engineer"), "backend")
            self.assertIsNone(profile.title_track("Data Analyst"))
            self.assertIsNone(profile.title_track(None))
            # the job's own resume field beats the title
            self.assertEqual(profile.job_track({"title": "ML Engineer", "resume": "backend"}), "backend")
            self.assertEqual(profile.job_track({"title": "ML Engineer", "resume": ""}), "ml")

    def test_a_rule_naming_an_unknown_track_is_an_error(self):
        with settings_with(track_title_rules={"engineer": "data"}), self.assertRaises(ValueError):
            profile.title_track("Software Engineer")


# ---- discovery filters --------------------------------------------------------------------------------------------
class FreehireFilters(unittest.TestCase):
    def test_nothing_is_sent_by_default(self):
        with profile_answers(SAMPLE):
            self.assertEqual(boards_common.freehire_filters(), {})

    def test_seniority_and_years_are_sent_only_when_set(self):
        with profile_answers(SAMPLE), settings_with(seniority="entry,mid"):
            self.assertEqual(boards_common.freehire_filters(),
                             {"seniority": "entry,mid", "seniority_include_unspecified": "true"})
        with profile_answers(SAMPLE), settings_with(max_years_asked=3):
            self.assertEqual(boards_common.freehire_filters(),
                             {"experience_years_max": 3, "experience_include_unspecified": "true"})
        with profile_answers(SAMPLE), settings_with(max_years_asked=0):   # zero is a limit, not "unset"
            self.assertEqual(boards_common.freehire_filters()["experience_years_max"], 0)

    def test_clearance_is_excluded_only_under_a_citizen_restriction(self):
        with profile_answers(SAMPLE):
            self.assertFalse(profile.citizen_restriction_applies())
            self.assertNotIn("requires_clearance", boards_common.freehire_filters())
        with profile_answers(NONCITIZEN_SAMPLE):
            self.assertTrue(profile.citizen_restriction_applies())
            self.assertEqual(boards_common.freehire_filters(), {"requires_clearance": "false"})
        sponsored = json.loads(json.dumps(SAMPLE))
        sponsored["rules"][1]["text"] = "Yes"
        with profile_answers(sponsored):                                 # needing sponsorship restricts too
            self.assertTrue(profile.citizen_restriction_applies())
            self.assertIn("requires_clearance", boards_common.freehire_filters())


class BoardPrefilter(unittest.TestCase):
    NOW = boards_common.datetime.datetime(2099, 1, 2, tzinfo=boards_common.datetime.timezone.utc)

    def row(self, title="Software Engineer", min_years=None):
        return {"title": title, "min_years": min_years, "posted": "2099-01-01T12:00:00Z"}

    def test_senior_titles_kept_unless_the_setting_is_on(self):
        self.assertIsNone(board_prefilter.reason(self.row("Senior Software Engineer"), self.NOW, 48))
        with settings_with(drop_senior_titles=True):
            self.assertEqual(board_prefilter.reason(self.row("Senior Software Engineer"), self.NOW, 48), "title")
            self.assertIsNone(board_prefilter.reason(self.row(), self.NOW, 48))
        # an explicit argument beats the setting
        self.assertEqual(board_prefilter.reason(self.row("Staff Engineer"), self.NOW, 48, drop_senior=True), "title")

    def test_years_limit_only_when_given(self):
        self.assertIsNone(board_prefilter.reason(self.row(min_years=9), self.NOW, 48))
        self.assertEqual(board_prefilter.reason(self.row(min_years=9), self.NOW, 48, max_years=3), "years")
        self.assertIsNone(board_prefilter.reason(self.row(min_years=3), self.NOW, 48, max_years=3))
        self.assertIsNone(board_prefilter.reason(self.row(), self.NOW, 48, max_years=0))   # no stated minimum
        self.assertFalse(boards_common.over_year_limit("5", None))
        self.assertTrue(boards_common.over_year_limit("5", 4))
        self.assertFalse(boards_common.over_year_limit("five", 4))

    def test_cli_default_reads_max_years_asked(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
            posted = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 3600))
            rows = [dict(self.row(min_years=6), posted=posted, company="A", apply_url="https://x/1"),
                    dict(self.row("Senior Software Engineer"), posted=posted, company="B", apply_url="https://x/2")]
            json.dump(rows, open(src, "w", encoding="utf-8"))

            def run():
                subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TK, "cli", "board_prefilter.py"),
                                src, out], check=True, capture_output=True, env=dict(os.environ))
                return sorted(r["company"] for r in json.load(open(out, encoding="utf-8")))
            self.assertEqual(run(), ["A", "B"])
            with settings_with(max_years_asked=3, drop_senior_titles=True):
                self.assertEqual(run(), [])


class LinkedInPrefilter(unittest.TestCase):
    CARDS = {"4000000101": {"lines": ["Senior Software Engineer", "Example Corp", "1 hour ago"]},
             "4000000102": {"lines": ["Software Engineer (TS/SCI clearance)", "Example Corp", "2 hours ago"]},
             "4000000103": {"lines": ["Software Engineer", "Example Corp", "3 hours ago"]}}

    def run_li(self):
        with tempfile.TemporaryDirectory() as d:
            cards, out = os.path.join(d, "cards.json"), os.path.join(d, "keep.json")
            json.dump(self.CARDS, open(cards, "w", encoding="utf-8"))
            p = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TK, "cli", "li_prefilter.py"),
                                cards, out], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ))
            self.assertEqual(p.returncode, 0, p.stderr)
            return sorted(json.load(open(out, encoding="utf-8")))

    def test_everything_kept_by_default(self):
        with profile_answers(SAMPLE):
            self.assertEqual(self.run_li(), ["4000000101", "4000000102", "4000000103"])

    def test_senior_titles_dropped_when_set(self):
        with profile_answers(SAMPLE), settings_with(drop_senior_titles=True):
            self.assertEqual(self.run_li(), ["4000000102", "4000000103"])

    def test_clearance_dropped_only_under_a_citizen_restriction(self):
        with profile_answers(NONCITIZEN_SAMPLE):
            self.assertEqual(self.run_li(), ["4000000101", "4000000103"])


# ---- resume_rules -------------------------------------------------------------------------------------------------
ROLE_NOW = "## **Software Engineer** \\- Northwind\t*Aug 2023 \\- Present*\n"
ROLE_OLD = "## **Software Engineer** \\- Contoso\t*Mar 2021 \\- Jul 2023*\n"


def rules(**r):
    return mock.patch.object(resume_pdf, "_settings", lambda: {"resume_rules": r})


class ResumeRules(unittest.TestCase):
    LONG = "Built " + "a reporting service " * 8
    MD = (ROLE_NOW + "* %s\n* Built **one** and **two** and **three** things\n" % LONG
          + ROLE_OLD + "* %s\n* Cut costs; sped builds; fixed tests\n* Shipped the API: auth, billing, search\n" % LONG
          + "* Ran the sync at 12:30 with a 3:1 ratio\n")

    def test_every_style_rule_is_off_by_default(self):
        with mock.patch.object(resume_pdf, "_settings", lambda: {}):
            self.assertEqual(resume_pdf.style_lint(self.MD), [])
        self.assertEqual(resume_pdf.style_lint(self.MD), [])            # the fixture's settings.json sets none

    def test_bullet_length_limits_by_role(self):
        n = len(self.LONG.strip())
        with rules(max_bullet_chars=n - 1):
            out = resume_pdf.style_lint(self.MD)
            self.assertEqual(len(out), 1, out)                              # only the older role's long bullet
            self.assertIn("(max %d)" % (n - 1), out[0])
        with rules(max_bullet_chars_current=n - 1):
            self.assertEqual(len(resume_pdf.style_lint(self.MD)), 1)       # only the current role's
        with rules(max_bullet_chars=n, max_bullet_chars_current=n):
            self.assertEqual(resume_pdf.style_lint(self.MD), [])

    def test_bold_limit(self):
        with rules(max_bold_per_bullet=1):
            out = resume_pdf.style_lint(self.MD)
            self.assertEqual(len(out), 1, out)
            self.assertIn("3 bold phrases (max 1)", out[0])
        with rules(max_bold_per_bullet=3):
            self.assertEqual(resume_pdf.style_lint(self.MD), [])

    def test_semicolon_limit(self):
        with rules(max_semicolons=1):
            out = resume_pdf.style_lint(self.MD)
            self.assertEqual(len(out), 1, out)
            self.assertIn("semicolon chain", out[0])
        with rules(max_semicolons=2):
            self.assertEqual(resume_pdf.style_lint(self.MD), [])

    def test_no_colons(self):
        with rules(no_colons=True):
            out = resume_pdf.style_lint(self.MD)
            self.assertEqual(len(out), 1, out)                              # times and ratios are not colons
            self.assertIn("colon in a bullet", out[0])
            self.assertIn("Shipped the API", out[0])

    def test_same_opener_limit(self):
        with rules(max_same_opener=1):
            out = resume_pdf.style_lint(self.MD)
            self.assertEqual(len(out), 1, out)
            self.assertIn("'Built' opens 3 bullets (max 1", out[0])

    def test_bullet_floors_off_by_default_and_on_when_set(self):
        md = "# **PROFESSIONAL EXPERIENCE**\n\n" + ROLE_NOW + "* one\n" + ROLE_OLD + "* two\n"
        self.assertEqual(resume_pdf.bullet_floor_misses(md), [])
        with rules(bullet_floors=[["Present", "Northwind", 2], ["2021", "Contoso", 1], ["2019", "Initech", 1]]):
            out = resume_pdf.bullet_floor_misses(md)
        self.assertEqual(len(out), 2, out)
        self.assertTrue(out[0].startswith("Northwind has 1 bullet (minimum 2)"), out)
        self.assertTrue(out[1].startswith("Initech not found"), out)
        with rules(bullet_floors=[["x", "malformed"], "nope"]):
            self.assertEqual(resume_pdf.bullet_floor_misses(md), [])

    def test_header_rules_off_by_default(self):
        md = ("# **Sam Example**\n\nsam@example.com • samexample.dev\n\n# **PROFESSIONAL EXPERIENCE**\n\n"
              "## **Software Engineer** \\- Northwind, Springfield, IL\t*Aug 2023 \\- Present*\n")
        self.assertEqual(resume_pdf.header_lint(md), [])
        with rules(no_locations=True):
            self.assertEqual(len(resume_pdf.header_lint(md)), 1)
        with rules(clickable_contact_links=True):
            self.assertEqual(len(resume_pdf.header_lint(md)), 2)            # the email and the site

    def run_main(self, text, settings):
        tmp = tempfile.mkdtemp()
        md = os.path.join(tmp, "Resume-Backend.md")
        open(md, "w", encoding="utf-8").write("# **Sam Example**\n")
        with mock.patch.object(sys, "argv", ["resume_pdf.py", md, "--out", os.path.join(tmp, "o.pdf")]), \
                mock.patch.object(resume_pdf, "_settings", lambda: settings), \
                mock.patch.object(resume_pdf, "render", lambda doc, out: None), \
                mock.patch.object(resume_pdf.rev, "resume_text", lambda p, layout=False: text), \
                mock.patch.object(resume_pdf, "tailoring_report", lambda p: []), \
                contextlib.redirect_stdout(io.StringIO()) as buf:
            try:
                resume_pdf.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, buf.getvalue()

    def test_one_page_check_is_always_on(self):
        code, out = self.run_main("Sam Example\nshort\n\f", {})          # pdftotext ends each page with a form feed
        self.assertEqual(code, 0, out)
        code, out = self.run_main("Sam Example\n\fsecond page line\n\f", {})
        self.assertEqual(code, 3, out)
        self.assertIn("OVER ONE PAGE", out)


# ---- timezone ------------------------------------------------------------------------------------------------------
class TimezonePrecedence(unittest.TestCase):
    def test_system_local_zone_by_default(self):
        self.assertEqual(tg_nudge.alert_hours()[0], "")

    def test_alert_hours_timezone_is_used_alone(self):
        with settings_with(alert_hours={"timezone": "America/Chicago", "start": 7, "end": 21}):
            self.assertEqual(tg_nudge.alert_hours(), ("America/Chicago", 7, 21))

    def test_top_level_timezone_beats_alert_hours(self):
        with settings_with(timezone="UTC-06:00", alert_hours={"timezone": "America/Chicago"}):
            self.assertEqual(tg_nudge.alert_hours()[0], "UTC-06:00")
        with settings_with(timezone="UTC+01:00"):
            self.assertEqual(tg_nudge.alert_hours(), ("UTC+01:00", 8, 22))

    def test_an_explicit_config_ignores_the_profile(self):
        with settings_with(timezone="UTC+01:00"):
            self.assertEqual(tg_nudge.alert_hours({"timezone": "UTC-05:00"})[0], "UTC-05:00")
            self.assertEqual(tg_nudge.alert_hours({})[0], "")


# ---- Taleo career section -------------------------------------------------------------------------------------------
class TaleoSection(unittest.TestCase):
    def test_t_open_requires_a_section(self):
        tree = ast.parse(open(os.path.join(TK, "taleo.py"), encoding="utf-8").read())
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "t_open")
        self.assertEqual([a.arg for a in fn.args.args], ["careers_url", "section"])
        self.assertEqual(fn.args.defaults, [])
        runner = open(os.path.join(TK, "run", "taleo.py"), encoding="utf-8").read()
        self.assertIn('t_open(url, env("SECTION", required=True))', runner)

    def test_t_open_follows_only_the_named_section(self):
        ns = {"__name__": "taleo_test", "TOOLKIT": TK}
        exec(open(os.path.join(TK, "taleo.py"), encoding="utf-8").read(), ns)
        went = []
        links = ["https://example.taleo.net/careersection/int/jobapply.ftl?job=1",
                 "https://example.taleo.net/careersection/ext/jobapply.ftl?job=1"]

        def js(expr, *a, **k):
            if expr == "document.body.innerText":
                return "Job posting"
            if "querySelectorAll('a')" in expr:
                return list(links)
            return None
        for n in ("open_tab", "wait_for_load", "wait", "click_expr"):
            ns[n] = lambda *a, **k: None
        ns.update(js=js, goto_url=went.append, page_info=lambda: {"url": "https://example.com/careers"},
                  _check_site=lambda u: None)
        with contextlib.suppress(Exception):
            ns["t_open"]("https://example.com/careers", "ext")
        self.assertEqual(went, [links[1]])
        went.clear()
        r = ns["t_open"]("https://example.com/careers", "other")
        self.assertEqual(went, [])
        self.assertEqual(r.get("error"), "no Apply link")


class FixtureSettings(unittest.TestCase):
    def test_fixture_leaves_every_filter_unset(self):
        for key in ("track_title_rules", "max_years_asked", "seniority", "drop_senior_titles", "timezone",
                    "resume_rules"):
            self.assertNotIn(key, SETTINGS)
            self.assertIn(profile.setting(key), (None, False))


if __name__ == "__main__":
    unittest.main()
