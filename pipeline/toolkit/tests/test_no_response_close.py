"""No-response close: a submitted application with no reply 30 days after `applied` gets outcome
no_response (rejection inferred, event dated applied + 30) and moves to jobs/closed/applied/; any later real result reopens or
re-closes it by its own status."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import datetime
import io
import os
import runpy
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import jobfiles  # noqa: E402

TODAY = datetime.date(2099, 12, 13)
# close_stale's CLI reads the real date: an application 60 days before it is past the 30-day window
APPLIED_LONG_AGO = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()


def body(status="submitted", applied="2099-11-01", outcome=None, extra=""):
    fm = "company: Zz Selftest\ntitle: SWE\nstatus: %s\n" % status
    if applied:
        fm += "applied: %s\n" % applied
    if outcome:
        fm += "outcome: %s\noutcome_at: %s\n" % outcome
    return "---\n%s%s---\n\n## Notes\n\n## Job description\nx\n" % (fm, extra)


class Temp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.jobs = os.path.join(self.d, "jobs")
        self.closed = os.path.join(self.jobs, "closed")
        os.makedirs(self.closed)
        self.p = mock.patch.multiple(jobfiles, JOBS=self.jobs, CLOSED=self.closed)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def put(self, name, text, closed=False):
        d = os.path.join(self.closed, closed) if isinstance(closed, str) else (self.closed if closed else self.jobs)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, name)
        open(path, "w", encoding="utf-8").write(text)
        return path


class Due(unittest.TestCase):
    def fm(self, **k):
        return jobfiles.frontmatter(body(**k))

    def test_due_day(self):
        self.assertEqual(jobfiles.no_response_due(self.fm(applied="2099-11-01"), TODAY), datetime.date(2099, 12, 1))
        self.assertEqual(jobfiles.no_response_due(self.fm(applied="2099-11-12"), TODAY), datetime.date(2099, 12, 12))
        self.assertIsNone(jobfiles.no_response_due(self.fm(applied="2099-11-13"), TODAY))     # due today: not yet
        self.assertIsNone(jobfiles.no_response_due(self.fm(applied="2099-11-20"), TODAY))

    def test_not_due(self):
        self.assertIsNone(jobfiles.no_response_due(self.fm(outcome=("rejected", "2099-11-05")), TODAY))
        self.assertIsNone(jobfiles.no_response_due(self.fm(outcome=("no_response", "2099-12-01")), TODAY))
        for st in ("interviewing", "ready_for_review", "ready_to_fill", "found", "rejected", "skipped", "deferred"):
            self.assertIsNone(jobfiles.no_response_due(self.fm(status=st), TODAY), st)
        self.assertIsNone(jobfiles.no_response_due(self.fm(applied=None), TODAY))
        self.assertIsNone(jobfiles.no_response_due(self.fm(applied="soon"), TODAY))

    def test_is_closed(self):
        self.assertTrue(jobfiles.is_closed(self.fm(outcome=("no_response", "2099-12-01"))))
        self.assertFalse(jobfiles.is_closed(self.fm()))                                         # silent, not yet marked
        self.assertFalse(jobfiles.is_closed(self.fm(status="interviewing", outcome=("no_response", "2099-12-01"))))
        self.assertFalse(jobfiles.is_closed(self.fm(outcome=("viewed", "2099-12-01"))))


class Mark(Temp):
    def test_mark_and_place(self):
        p = self.put("a.md", body())
        self.assertTrue(jobfiles.mark_no_response(p, TODAY))
        fm = jobfiles.read(p)
        self.assertEqual((fm["outcome"], fm["outcome_at"]), ("no_response", "2099-12-01"))
        self.assertIn("2099-12-01 no_response", fm["events"])
        self.assertEqual(fm["status"], "submitted")
        self.assertFalse(jobfiles.mark_no_response(p, TODAY))                                  # once
        q = jobfiles.place(p)
        self.assertEqual(os.path.dirname(q), os.path.join(self.closed, "applied"))

    def test_mark_skips(self):
        for name, text in (("b.md", body(applied="2099-11-20")), ("c.md", body(status="interviewing")),
                           ("d.md", body(outcome=("rejected", "2099-11-03")))):
            p = self.put(name, text)
            self.assertFalse(jobfiles.mark_no_response(p, TODAY), name)
            self.assertEqual(jobfiles.place(p), p, name)

    def test_real_result_replaces_no_response(self):
        p = self.put("e.md", body())
        jobfiles.mark_no_response(p, TODAY)
        jobfiles.add_event(p, "2099-11-20", "rejected")       # an email from before day 30, recorded late
        fm = jobfiles.read(p)
        self.assertEqual((fm["outcome"], fm["outcome_at"]), ("rejected", "2099-11-20"))
        p2 = self.put("f.md", body())
        jobfiles.mark_no_response(p2, TODAY)
        jobfiles.add_event(p2, "2099-12-10", "interview")
        self.assertEqual(jobfiles.read(p2)["outcome"], "interview")

    def test_no_response_never_replaces_a_result(self):
        p = self.put("g.md", body(outcome=("assessment", "2099-11-05")))
        jobfiles.add_event(p, "2099-12-01", "no_response")
        self.assertEqual(jobfiles.read(p)["outcome"], "assessment")

    def test_viewed_keeps_no_response(self):
        p = self.put("h.md", body())
        jobfiles.mark_no_response(p, TODAY)
        jobfiles.add_event(p, "2099-12-12", "viewed")
        self.assertEqual(jobfiles.read(p)["outcome"], "no_response")


class CloseStaleCli(Temp):
    def test_dry_run_and_write(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import close_stale
        a = self.put("a.md", body(applied=APPLIED_LONG_AGO))
        self.put("b.md", body(applied=datetime.date.today().isoformat()))
        self.assertEqual([os.path.basename(x) for x in close_stale.silent()], ["a.md"])
        with mock.patch("builtins.print"):
            close_stale.main([])
        self.assertTrue(os.path.exists(a))                                                      # dry run: untouched
        self.assertNotIn("outcome", jobfiles.read(a))
        with mock.patch("builtins.print"):
            close_stale.main(["--write"])
        self.assertFalse(os.path.exists(a))
        moved = os.path.join(self.closed, "applied", "a.md")
        self.assertEqual(jobfiles.read(moved)["outcome"], "no_response")
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "b.md")))


LATER = datetime.date(2100, 1, 1)   # a `today` that is not the real date: pins that the argument is used


class EdgePins(Temp):
    """Edge cases: every result replaces no_response; old precedence; dates; CLI output."""

    def marked(self, name):
        p = self.put(name, body())
        jobfiles.mark_no_response(p, TODAY)
        return p

    def test_every_result_replaces(self):
        for i, res in enumerate(("rejected", "assessment", "interview", "offer", "role_closed")):
            p = self.marked("r%d.md" % i)
            jobfiles.add_event(p, "2099-12-12", res)
            self.assertEqual(jobfiles.read(p)["outcome"], res, res)

    def test_other_events_set_no_outcome(self):
        p = self.put("v.md", body())
        jobfiles.add_event(p, "2099-11-05", "viewed")
        jobfiles.add_event(p, "2099-11-06", "forwarded")
        self.assertNotIn("outcome", jobfiles.read(p))

    def test_latest_date_still_wins_between_results(self):
        p = self.put("a.md", body(outcome=("assessment", "2099-11-20")))
        jobfiles.add_event(p, "2099-11-10", "rejected")
        self.assertEqual(jobfiles.read(p)["outcome"], "assessment")
        jobfiles.add_event(p, "2099-11-20", "rejected")                       # same day: the newer record wins
        self.assertEqual(jobfiles.read(p)["outcome"], "rejected")

    def test_timestamp_applied(self):
        fm = jobfiles.frontmatter(body(applied="2099-11-01T09:00:00"))
        self.assertEqual(jobfiles.no_response_due(fm, TODAY), datetime.date(2099, 12, 1))

    def test_today_argument_used(self):
        fm = jobfiles.frontmatter(body(applied="2099-11-20"))
        self.assertEqual(jobfiles.no_response_due(fm, LATER), datetime.date(2099, 12, 20))
        p = self.put("t.md", body(applied="2099-11-20"))
        self.assertTrue(jobfiles.mark_no_response(p, LATER))
        sys.path.insert(0, os.path.join(TK, "cli"))
        import close_stale
        q = self.put("u.md", body(applied="2099-11-20"))
        self.assertEqual([os.path.basename(x) for x in close_stale.silent(LATER)], ["u.md"])
        self.assertEqual(close_stale.silent(datetime.date(2099, 12, 1)), [])
        self.assertTrue(os.path.exists(q))

    def cli(self, argv):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import close_stale
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(str(x) for x in a))):
            close_stale.main(argv)
        return "\n".join(out)

    def test_dry_run_output(self):
        self.put("a.md", body(applied=APPLIED_LONG_AGO))
        out = self.cli([])
        self.assertIn("1 submitted file(s) with no reply 30+ days", out)
        self.assertIn("a.md | submitted", out)
        self.assertIn("1 file(s) would move", out)

    def test_closed_submitted_without_outcome_is_marked(self):
        c = self.put("c.md", body(applied=APPLIED_LONG_AGO), closed="applied")
        out = self.cli([])
        self.assertIn("1 submitted file(s)", out)
        self.assertIn("0 file(s) would move", out)                           # already in closed/applied/
        self.assertNotIn("other file(s)", out)                               # marked no_response, it stays there
        self.cli(["--write"])
        self.assertEqual(jobfiles.read(c)["outcome"], "no_response")
        self.assertTrue(os.path.exists(c))

    def test_undated_listed(self):
        self.put("x.md", body(applied=None))
        self.put("y.md", body(applied="2099-11-3"))
        self.put("z.md", body(applied=None, outcome=("rejected", "2099-11-05")))
        out = self.cli([])
        self.assertIn("NO APPLIED DATE", out)
        self.assertIn("x.md", out)
        self.assertIn("y.md", out)
        self.assertNotIn("z.md", out)

    def test_undated_edges(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import close_stale
        self.put("f.md", body(status="found", applied=None))
        self.put("r.md", body(status="ready_to_fill", applied=None))
        self.put("t.md", body(applied="2099-11-01T09:00:00"))
        self.assertEqual(close_stale.undated(), [])
        z = self.put("z.md", body(applied=None), closed=True)
        self.assertEqual(close_stale.undated(), [z])


class RejectReport(unittest.TestCase):
    def test_no_reply_group(self):
        import sqlite3
        d = tempfile.mkdtemp()
        try:
            db = sqlite3.connect(os.path.join(d, "jobs.db"))
            db.execute("create table jobs (file, company, title, ats, track, score, location, applicants, "
                       "applied, outcome, outcome_at, keyword_check, jd)")
            rows = [("a.md", "A", "SWE", "greenhouse", "backend", 7, "Springfield, IL", 10, "2099-11-01", "no_response", "2099-12-01", "", ""),
                    ("b.md", "B", "SWE", "greenhouse", "backend", 7, "Springfield, IL", 10, "2099-11-01", "rejected", "2099-11-20", "", "")]
            db.executemany("insert into jobs values (%s)" % ",".join("?" * 13), rows)
            db.commit(); db.close()
            sys.path.insert(0, os.path.join(TK, "cli"))
            import reject_report
            out = []
            with mock.patch.object(reject_report, "PIPE", d), mock.patch.object(sys, "argv", ["reject_report.py"]), \
                 mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(str(x) for x in a))):
                reject_report.main()
            head = [l for l in out if l.startswith("applied since")][0]
            self.assertIn("slow 1", head)
            self.assertIn("no reply 30d 1", head)
            self.assertIn("fast 0", head)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Reopen(Temp):
    """set_status.py on a no_response file in jobs/closed/applied/ (a temp jobs folder): interviewing reopens it,
    rejected keeps it closed. It also finds the file from a stale jobs/closed/ path."""

    def run_cli(self, path, status, event):
        cli = os.path.join(TK, "cli", "set_status.py")
        argv = [cli, path, status, "selftest", "--event", event, "--date", "2099-12-12"]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            runpy.run_path(cli, run_name="__main__")

    def test_reopen(self):
        name = "2099-01-01-zz-selftest.md"
        cdir = os.path.join(jobfiles.CLOSED, "applied")
        os.makedirs(cdir, exist_ok=True)
        closed = os.path.join(cdir, name)
        active = os.path.join(jobfiles.JOBS, name)
        open(closed, "w", encoding="utf-8").write(body(outcome=("no_response", "2099-12-01")))
        self.run_cli(closed, "interviewing", "assessment")
        self.assertTrue(os.path.exists(active))
        self.assertFalse(os.path.exists(closed))
        self.assertEqual(jobfiles.read(active)["outcome"], "assessment")
        os.remove(active)
        open(closed, "w", encoding="utf-8").write(body(outcome=("no_response", "2099-12-01")))
        self.run_cli(os.path.join(jobfiles.CLOSED, name), "rejected", "rejected")      # stale path: find() resolves it
        self.assertTrue(os.path.exists(closed))
        self.assertEqual(jobfiles.read(closed)["outcome"], "rejected")


if __name__ == "__main__":
    unittest.main()
