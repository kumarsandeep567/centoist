"""Job folder layout (a flat folder made files hard to find): jobs/ (active), jobs/parked/ (found under 6, not closed), jobs/closed/applied/ and
jobs/closed/never-applied/YYYY-MM/. jobfiles.folder() is the one placement rule; place() / find() / paths() follow it;
relayout.py moves the files, relink.py keeps path mentions pointing at them. Temp trees only, never the real jobs/."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.dirname(TK)
sys.path.insert(0, TK)
sys.path.insert(0, os.path.join(TK, "cli"))
import jobfiles  # noqa: E402
import relayout  # noqa: E402
import relink  # noqa: E402

# Centoist #13: run from a git hook, this process carries GIT_DIR, GIT_INDEX_FILE and the like. git started here (the
# helpers below, relayout / relink in process or in a child) must act on the temp repo only.
_ENV = mock.patch.dict(os.environ)


def setUpModule():
    _ENV.start()
    for k in [k for k in os.environ if k.upper().startswith("GIT_")]:
        del os.environ[k]


def tearDownModule():
    _ENV.stop()


TODAY = datetime.date(2099, 12, 13)
NAME = "2099-11-02-acme-software-engineer.md"


def fm(status="found", score="7", found="2099-12-01", applied=None, outcome=None):
    d = {"company": "Acme", "title": "SWE", "status": status, "score": score, "found": found}
    if applied:
        d["applied"] = applied
    if outcome:
        d["outcome"] = outcome
    return {k: v for k, v in d.items() if v is not None}


def text(**k):
    lines = ["%s: %s" % (a, b) for a, b in fm(**k).items()]
    return "---\n%s\n---\n\n## Notes\n\n## Job description\nx\n" % "\n".join(lines)


def write(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    return path


class Folder(unittest.TestCase):
    def f(self, name=NAME, **k):
        return jobfiles.folder(fm(**k), name, today=TODAY)

    def test_active_statuses(self):
        for st in ("ready_to_fill", "ready_for_review", "interviewing", "deferred"):
            self.assertEqual(self.f(status=st, score="4", found="2099-01-01"), "", st)
        self.assertEqual(self.f(status="submitted", applied="2099-12-01"), "")
        self.assertEqual(self.f(status="submitted", applied="2099-10-01"), "")     # silent, not marked yet

    def test_found(self):
        self.assertEqual(self.f(score="6"), "")
        self.assertEqual(self.f(score="9"), "")
        self.assertEqual(self.f(score=""), "")                                     # not scored yet
        self.assertEqual(self.f(score=None), "")
        self.assertEqual(self.f(score="5"), "parked")
        self.assertEqual(self.f(score="0"), "parked")
        self.assertEqual(self.f(score="5.5"), "parked")

    def test_found_5_at_29_vs_31_days(self):
        d29 = (TODAY - datetime.timedelta(days=29)).isoformat()
        d30 = (TODAY - datetime.timedelta(days=30)).isoformat()
        d31 = (TODAY - datetime.timedelta(days=31)).isoformat()
        self.assertEqual(self.f(score="5", found=d29), "parked")
        self.assertEqual(self.f(score="5", found=d30), "parked")                    # "over 30 days"
        self.assertEqual(self.f(score="5", found=d31), "closed/never-applied/2099-11")
        self.assertEqual(self.f(score="7", found=d31), "")                         # 6+ never goes stale
        # blank score past 30 days: the existing is_closed rule closes it
        self.assertEqual(self.f(score="", found=d31), "closed/never-applied/2099-11")

    def test_month_is_the_name_prefix(self):
        self.assertEqual(self.f(name="2099-10-22-x.md", status="skipped", found="2099-12-01"),
                         "closed/never-applied/2099-10")
        self.assertEqual(self.f(name="x.md", status="skipped", found="2099-09-05T10:00"), "closed/never-applied/2099-09")
        self.assertEqual(self.f(name="x.md", status="skipped", found=None), "closed/never-applied/undated")

    def test_closed_applied(self):
        self.assertEqual(self.f(status="rejected", applied="2099-11-01", outcome="rejected"), "closed/applied")
        self.assertEqual(self.f(status="rejected"), "closed/applied")             # rejected without applied
        self.assertEqual(self.f(status="rejected", outcome="role_closed"), "closed/applied")
        self.assertEqual(self.f(status="submitted", applied="2099-10-01", outcome="no_response"), "closed/applied")
        self.assertEqual(self.f(status="submitted", outcome="no_response"), "closed/applied")
        self.assertEqual(self.f(status="skipped", applied="2099-11-01"), "closed/applied")   # skipped after applying

    def test_never_applied(self):
        self.assertEqual(self.f(status="skipped"), "closed/never-applied/2099-11")
        self.assertEqual(self.f(status="skipped", score="9"), "closed/never-applied/2099-11")

    def test_interviewing_after_no_response(self):
        self.assertEqual(self.f(status="interviewing", applied="2099-10-01", outcome="no_response"), "")
        self.assertEqual(self.f(status="interviewing", applied="2099-10-01", outcome="assessment"), "")

    def test_folder_path(self):
        with mock.patch.multiple(jobfiles, JOBS="/r/jobs", CLOSED="/r/jobs/closed"):
            self.assertEqual(jobfiles.folder_path(""), "/r/jobs")
            self.assertEqual(jobfiles.folder_path("parked"), os.path.join("/r/jobs", "parked"))
            self.assertEqual(jobfiles.folder_path("closed/applied"), os.path.join("/r/jobs/closed", "applied"))
            self.assertEqual(jobfiles.folder_path("closed/never-applied/2099-11"),
                             os.path.join("/r/jobs/closed", "never-applied", "2099-11"))


class Tree(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.pipe = os.path.join(self.d, "pipeline")
        self.jobs = os.path.join(self.pipe, "jobs")
        self.closed = os.path.join(self.jobs, "closed")
        os.makedirs(self.closed)
        self.p = mock.patch.multiple(jobfiles, JOBS=self.jobs, CLOSED=self.closed, PIPELINE=self.pipe)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def at(self, rel, name=NAME, **k):
        return write(os.path.join(self.jobs, *rel.split("/"), name) if rel else os.path.join(self.jobs, name), text(**k))


class Place(Tree):
    def set_status(self, p, status, **fields):
        t = re.sub(r"^status: .*$", "status: " + status, open(p, encoding="utf-8").read(), count=1, flags=re.M)
        jobfiles.write(p, t)
        if fields:
            jobfiles.set_fields(p, fields)

    def test_round_trip_through_every_folder(self):
        old = (TODAY - datetime.timedelta(days=40)).isoformat()
        p = self.at("", score="5", found=old)
        p = jobfiles.place(p, today=datetime.date(2099, 11, 15))           # within 30 days: parked
        self.assertEqual(os.path.dirname(p), os.path.join(self.jobs, "parked"))
        p = jobfiles.place(p, today=TODAY)                                  # past 30: never-applied, name's month
        self.assertEqual(os.path.dirname(p), os.path.join(self.closed, "never-applied", "2099-11"))
        jobfiles.set_fields(p, {"score": "8"})                              # rescored: back to jobs/
        p = jobfiles.place(p, today=TODAY)
        self.assertEqual(os.path.dirname(p), self.jobs)
        self.set_status(p, "submitted", applied="2099-11-03")
        self.assertEqual(jobfiles.place(p, today=TODAY), p)                 # submitted stays
        jobfiles.add_event(p, "2099-12-03", "no_response")
        p = jobfiles.place(p, today=TODAY)
        self.assertEqual(os.path.dirname(p), os.path.join(self.closed, "applied"))
        self.set_status(p, "interviewing")
        jobfiles.add_event(p, "2099-12-10", "interview")
        p = jobfiles.place(p, today=TODAY)                                  # a real result reopens it
        self.assertEqual(os.path.dirname(p), self.jobs)
        self.set_status(p, "rejected")
        p = jobfiles.place(p, today=TODAY)
        self.assertEqual(os.path.dirname(p), os.path.join(self.closed, "applied"))
        self.assertEqual(len(jobfiles.paths()), 1)

    def test_flat_closed_file_moves(self):
        p = self.at("closed", status="skipped")
        q = jobfiles.place(p, today=TODAY)
        self.assertEqual(q, os.path.join(self.closed, "never-applied", "2099-11", NAME))
        self.assertFalse(os.path.exists(p))


class FindPaths(Tree):
    def test_find_every_folder(self):
        cases = {"": "2099-11-01-a.md", "parked": "2099-11-01-b.md", "closed/applied": "2099-11-01-c.md",
                 "closed/never-applied/2099-11": "2099-11-01-d.md", "closed": "2099-11-01-e.md"}
        for rel, name in cases.items():
            p = self.at(rel, name=name)
            self.assertEqual(jobfiles.find(name), p, rel)
            self.assertEqual(jobfiles.find("jobs/" + name), p, rel)                       # a stale jobs/ path
            self.assertEqual(jobfiles.find("jobs/closed/" + name), p, rel)                # a stale closed/ path
            self.assertEqual(jobfiles.find(os.path.join("C:/elsewhere/jobs/closed", name)), p, rel)
        self.assertEqual(jobfiles.find("2099-11-01-missing.md"), "2099-11-01-missing.md")
        self.assertEqual(jobfiles.find("jobs/FILE.md"), "jobs/FILE.md")

    def test_find_month_not_matching_prefix(self):
        p = self.at("closed/never-applied/undated", name="no-date-prefix.md")
        self.assertEqual(jobfiles.find("no-date-prefix.md"), p)
        p2 = self.at("closed/never-applied/2099-10", name="2099-11-09-moved.md")    # hand-placed in another month
        self.assertEqual(jobfiles.find("2099-11-09-moved.md"), p2)

    def test_paths_sets(self):
        a = self.at("", name="2099-11-01-a.md")
        b = self.at("parked", name="2099-11-01-b.md")
        c = self.at("closed/applied", name="2099-11-01-c.md")
        d = self.at("closed/never-applied/2099-11", name="2099-11-01-d.md")
        e = self.at("closed", name="2099-11-01-e.md")
        self.assertEqual(jobfiles.paths(closed=False), [a, b])                 # active includes parked
        self.assertEqual(jobfiles.paths(active=False), [c, d, e])
        self.assertEqual(jobfiles.paths(), [a, b, c, d, e])
        self.assertEqual(jobfiles.paths(closed=False, parked=False), [a])
        self.assertEqual(jobfiles.paths(active=False, closed=False, parked=True), [b])
        self.assertEqual(sorted(jobfiles.index()), sorted(os.path.basename(x) for x in (a, b, c, d, e)))
        self.assertEqual(jobfiles.paths(root=self.jobs), [a, b, c, d, e])


class BuildDb(Tree):
    def test_folder_column(self):
        self.at("", name="2099-11-01-a.md", status="ready_to_fill")
        self.at("parked", name="2099-11-01-b.md", score="4")
        self.at("closed/applied", name="2099-11-01-c.md", status="rejected")
        self.at("closed/never-applied/2099-11", name="2099-11-01-d.md", status="skipped")
        sys.path.insert(0, os.path.join(PIPE, "scripts"))
        import build_db
        db = os.path.join(self.d, "jobs.db")
        with mock.patch.object(build_db, "DB", db), mock.patch.object(build_db, "PIPELINE", self.pipe), \
                mock.patch("builtins.print"):
            build_db.main()
        con = sqlite3.connect(db)
        got = dict(con.execute("select file, folder from jobs").fetchall())
        n_closed = con.execute("select count(*) from jobs where folder like 'jobs/closed%'").fetchone()[0]
        con.close()
        self.assertEqual(got, {"2099-11-01-a.md": "jobs", "2099-11-01-b.md": "jobs/parked",
                               "2099-11-01-c.md": "jobs/closed/applied",
                               "2099-11-01-d.md": "jobs/closed/never-applied/2099-11"})
        self.assertEqual(n_closed, 2)


class Relayout(Tree):
    def fill(self):
        old = (datetime.date.today() - datetime.timedelta(days=60)).isoformat()
        new = datetime.date.today().isoformat()
        self.at("", name="2099-11-01-rtf.md", status="ready_to_fill")
        self.at("", name="2099-11-01-low.md", score="4", found=new)                 # -> parked
        self.at("", name="2099-10-03-stale.md", score="4", found=old)               # -> never-applied/2099-10
        self.at("closed", name="2099-11-05-skip.md", status="skipped")              # -> never-applied/2099-11
        self.at("closed", name="2099-11-06-rej.md", status="rejected", applied="2099-11-06")   # -> applied
        self.at("closed", name="2099-11-07-nr.md", status="submitted", applied="2099-10-01", outcome="no_response")
        self.at("closed", name="2099-11-08-back.md", status="interviewing", applied="2099-10-01")  # -> jobs/

    def run_main(self, argv):
        out = []
        relayout.main(argv, out=out.append)
        return "\n".join(out)

    def test_dry_run_counts_and_idempotence(self):
        self.fill()
        before = sorted(jobfiles.paths())
        out = self.run_main([])
        self.assertIn("7 job file(s); 6 not in their folder", out)
        self.assertIn("    2 -> jobs/closed/applied/", out)
        self.assertIn("    2 -> jobs/closed/never-applied/", out)
        self.assertIn("    1 -> jobs/parked/", out)
        self.assertIn("    1 -> jobs/", out)
        self.assertIn("2099-10 1, 2099-11 1", out)
        self.assertEqual(sorted(jobfiles.paths()), before)                          # dry run moves nothing
        out = self.run_main(["--write"])
        self.assertIn("moved 6 file(s)", out)
        self.assertTrue(os.path.exists(os.path.join(self.closed, "never-applied", "2099-10", "2099-10-03-stale.md")))
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "parked", "2099-11-01-low.md")))
        self.assertTrue(os.path.exists(os.path.join(self.closed, "applied", "2099-11-07-nr.md")))
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "2099-11-08-back.md")))
        self.assertEqual(len(jobfiles.paths()), 7)
        self.assertIn("0 not in their folder", self.run_main([]))
        self.assertIn("moved 0 file(s)", self.run_main(["--write"]))               # second run: nothing

    def test_contents_untouched_and_git_mv(self):
        if not shutil.which("git"):
            self.skipTest("git not installed")
        self.fill()
        git = lambda *a: subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=self.d,
                                        capture_output=True, text=True)
        if git("init", "-q").returncode:
            self.skipTest("git init failed")
        git("add", "-A")                                                             # staged = tracked for git mv
        self.at("", name="2099-11-09-untracked.md", score="3", found=datetime.date.today().isoformat())
        raw = {os.path.basename(p): open(p, "rb").read() for p in jobfiles.paths()}
        self.run_main(["--write"])
        for p in jobfiles.paths():
            self.assertEqual(open(p, "rb").read(), raw[os.path.basename(p)])
        ls = git("ls-files").stdout.splitlines()
        self.assertIn("pipeline/jobs/closed/applied/2099-11-06-rej.md", ls)       # git mv moved the index entry
        self.assertNotIn("pipeline/jobs/closed/2099-11-06-rej.md", ls)
        self.assertNotIn("pipeline/jobs/parked/2099-11-09-untracked.md", ls)      # untracked: a plain move
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "parked", "2099-11-09-untracked.md")))


class Relink(Tree):
    def setUp(self):
        super().setUp()
        self.rej = self.at("closed/applied", name="2099-11-06-rej.md", status="rejected")
        self.low = self.at("parked", name="2099-11-01-low.md", score="4")

    def idx(self):
        return jobfiles.index(root=self.jobs)

    def test_rewrite(self):
        src = ("See jobs/closed/2099-11-06-rej.md and `pipeline/jobs/2099-11-01-low.md`, "
               "jobs/2099-11-01-gone.md, jobs/FILE.md, example.jobs/2099-11-01-low.md, "
               "(../pipeline/jobs/closed/never-applied/2099-11/2099-11-01-low.md).\r\nplain jobs/ text\n")
        new, n, miss = relink.rewrite(src, self.idx(), self.jobs)
        self.assertEqual(n, 3)
        self.assertEqual(miss, {"2099-11-01-gone.md"})
        self.assertEqual(new, src.replace("jobs/closed/2099-11-06-rej.md", "jobs/closed/applied/2099-11-06-rej.md")
                         .replace("`pipeline/jobs/2099-11-01-low.md`", "`pipeline/jobs/parked/2099-11-01-low.md`")
                         .replace("jobs/closed/never-applied/2099-11/2099-11-01-low.md", "jobs/parked/2099-11-01-low.md"))
        again, n2, _ = relink.rewrite(new, self.idx(), self.jobs)
        self.assertEqual((again, n2), (new, 0))

    def test_run_on_tree(self):
        essay = write(os.path.join(self.d, "essays", "2099-11-07-acme.md"), "")
        with open(essay, "w", encoding="utf-8", newline="") as f:
            f.write("Role: jobs/2099-11-06-rej.md\r\nOther: jobs/2099-11-01-nope.md\r\nkeep this line\r\n")
        mention_in_job = os.path.join(self.jobs, "parked", "2099-11-01-low.md")
        with open(mention_in_job, "a", encoding="utf-8", newline="") as f:
            f.write("\nDup of jobs/closed/2099-11-06-rej.md\n")
        readme = write(os.path.join(self.pipe, "README.md"), "jobs/2099-11-06-rej.md\n")
        claude = write(os.path.join(self.pipe, "CLAUDE.md"), "jobs/2099-11-06-rej.md\n")
        notes = write(os.path.join(self.pipe, "TODO.md"), "x jobs/2099-11-06-rej.md y\n")
        other = write(os.path.join(self.d, "elsewhere", "n.md"), "jobs/2099-11-06-rej.md\n")
        raw_before = open(essay, "rb").read()
        out = []
        files, total, miss = relink.run(write=False, repo=self.d, pipe=self.pipe, out=out.append)
        self.assertEqual((files, total), (3, 3))
        self.assertIn("2099-11-01-nope.md", miss)
        self.assertEqual(open(essay, "rb").read(), raw_before)                       # dry run: untouched
        relink.run(write=True, quiet=True, repo=self.d, pipe=self.pipe, out=out.append)
        self.assertEqual(open(essay, "rb").read(),
                         raw_before.replace(b"jobs/2099-11-06-rej.md", b"jobs/closed/applied/2099-11-06-rej.md"))
        self.assertIn(b"\r\n", open(essay, "rb").read())                             # CRLF kept
        self.assertIn("Dup of jobs/closed/applied/2099-11-06-rej.md\n", open(mention_in_job, encoding="utf-8", newline="").read())
        self.assertNotIn(b"\r", open(mention_in_job, "rb").read())                   # LF kept
        self.assertEqual(open(notes, encoding="utf-8").read(), "x jobs/closed/applied/2099-11-06-rej.md y\n")
        for keep in (readme, claude, other):                                          # out of scope
            self.assertEqual(open(keep, encoding="utf-8").read(), "jobs/2099-11-06-rej.md\n", keep)
        self.assertEqual(relink.run(write=True, quiet=True, repo=self.d, pipe=self.pipe, out=out.append)[:2], (0, 0))

    def test_build_index_runs_relink_fail_soft(self):
        root = os.path.join(self.d, "root")
        write(os.path.join(root, "jobs", "parked", "2099-11-01-low.md"), text(score="4"))
        write(os.path.join(root, "jobs", "2099-11-02-a.md"), text(status="ready_to_fill").replace(
            "status:", "resume: backend\nats: lever\nurl: https://x\nstatus:", 1) + "\nsee jobs/2099-11-01-low.md\n")
        bi = os.path.join(PIPE, "scripts", "build_index.py")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", bi, root], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("see jobs/parked/2099-11-01-low.md", open(os.path.join(root, "jobs", "2099-11-02-a.md"), encoding="utf-8").read())
        readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
        self.assertIn("(jobs/2099-11-02-a.md)", readme)
        self.assertIn("**Parked** (`jobs/parked/`): found 1", readme)
        self.assertNotIn("2099-11-01-low.md", readme)                                 # parked: counts only
        # a relink failure never breaks the index
        src = open(bi, encoding="utf-8").read()
        self.assertIn("except Exception as e:", src.split("import relink")[1])


class Writers(unittest.TestCase):
    """write_board_jobs.py places every new file: 4 -> parked/, 1 -> closed/never-applied/<month>/, 7 -> jobs/."""

    def test_board_writer_places(self):
        import json
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "toolkit", "cli"))
            os.makedirs(os.path.join(tmp, "jobs"))
            for rel in ("cli/write_board_jobs.py", "cli/boards_common.py", "jobfiles.py", "scored_io.py"):
                shutil.copy(os.path.join(TK, rel), os.path.join(tmp, "toolkit", rel))
            rows = [dict(source="freehire", company="Acme %s" % c, title="Software Engineer", locations=["Remote (US)"],
                         apply_url="https://jobs.lever.co/acme%s/%s" % (c, str(ord(c)) * 4 + "-0000-0000-0000-" + str(ord(c)) * 6),
                         posted="2099-12-10T12:00:00Z", ats="lever", ats_published=None, salary=None, jd="JD text")
                    for c in "ABC"]
            with open(os.path.join(tmp, "rows.json"), "w", encoding="utf-8") as f:
                json.dump(rows, f)
            with open(os.path.join(tmp, "scored.py"), "w", encoding="utf-8") as f:
                f.write("B = %r\n" % [dict(i=i, score=s, resume="backend", why="w", gaps="g") for i, s in enumerate((7, 4, 1))])
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(tmp, "toolkit", "cli", "write_board_jobs.py"),
                                os.path.join(tmp, "rows.json"), os.path.join(tmp, "scored.py"), "--run", "test"],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            got = {}
            for base, _, names in os.walk(os.path.join(tmp, "jobs")):
                for n in names:
                    got[n.split("-acme-")[1][:1]] = os.path.relpath(base, tmp).replace("\\", "/")
            month = datetime.date.today().strftime("%Y-%m")
            self.assertEqual(got, {"a": "jobs", "b": "jobs/parked", "c": "jobs/closed/never-applied/" + month}, r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class CloseStaleParks(Tree):
    def test_close_stale_moves_parked_both_ways(self):
        import close_stale
        today = datetime.date.today().isoformat()
        low = self.at("", name="2099-12-01-low.md", score="4", found=today)
        up = self.at("parked", name="2099-12-01-up.md", score="7", found=today)
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(str(x) for x in a))):
            close_stale.main([])
            self.assertIn("2 other file(s) would move", "\n".join(out))
            self.assertTrue(os.path.exists(low))
            close_stale.main(["--write"])
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "parked", "2099-12-01-low.md")))
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "2099-12-01-up.md")))
        self.assertFalse(os.path.exists(up))

    def test_find_with_root(self):
        other = os.path.join(self.d, "other-jobs")
        p = write(os.path.join(other, "closed", "never-applied", "2099-11", "2099-11-01-x.md"), text())
        self.assertEqual(jobfiles.find("2099-11-01-x.md", root=other), p)
        self.assertEqual(jobfiles.find("2099-11-01-x.md"), "2099-11-01-x.md")      # not in the patched jobs/


# ---- regression tests: name clashes, stale paths and edge-case pins ----

class PlaceClash(Tree):
    def test_place_never_overwrites(self):
        src = self.at("", name="2099-11-05-skip.md", status="skipped")
        dst = write(os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-skip.md"), "other copy\n")
        err = []
        with mock.patch("sys.stderr") as se:
            se.write.side_effect = err.append
            self.assertEqual(jobfiles.place(src, today=TODAY), src)
        self.assertTrue(os.path.exists(src))
        self.assertEqual(open(dst, encoding="utf-8").read(), "other copy\n")
        self.assertIn("NOT MOVED", "".join(err))
        self.assertIn("2099-11-05-skip.md", "".join(err))

    def test_set_status_survives_a_clash(self):
        # the real CLI: a clash leaves the file in place and set_status still exits 0
        name = "2099-01-02-zz-selftest-%s.md" % uuid.uuid4().hex[:8]
        try:
            act = os.path.join(self.jobs, name)
            month = os.path.join(self.closed, "never-applied", "2099-01")
            other = os.path.join(month, name)
            write(act, text(status="ready_to_fill"))
            write(other, "other copy\n")
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TK, "cli", "set_status.py"), act, "skipped",
                                "selftest"], capture_output=True, text=True, encoding="utf-8",
                               env={**os.environ, "CENTOIST_JOBS": self.jobs})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("NOT MOVED", r.stderr)
            self.assertTrue(os.path.exists(act))
            self.assertEqual(open(other, encoding="utf-8").read(), "other copy\n")
        finally:
            for f in (act, other):
                if os.path.exists(f):
                    os.remove(f)
            for d in (month, os.path.dirname(month)):
                if os.path.isdir(d) and not os.listdir(d):
                    os.rmdir(d)


class ScoreParsing(unittest.TestCase):
    OLD = (TODAY - datetime.timedelta(days=40)).isoformat()
    YOUNG = (TODAY - datetime.timedelta(days=5)).isoformat()

    def test_score_of(self):
        self.assertEqual(jobfiles.score_of({"score": "6.5"}), 6.5)
        self.assertEqual(jobfiles.score_of({"score": " 7 "}), 7.0)
        for v in ("", None, "n/a", "7/10"):
            self.assertIsNone(jobfiles.score_of({"score": v}), v)
        self.assertIsNone(jobfiles.score_of({}))

    def test_six_point_five_is_six_plus_everywhere(self):
        f = fm(score="6.5", found=self.OLD)
        self.assertFalse(jobfiles.is_closed(f, today=TODAY))
        self.assertEqual(jobfiles.folder(f, NAME, today=TODAY), "")
        self.assertFalse(jobfiles.is_closed(fm(score="6", found=self.OLD), today=TODAY))     # exactly 6 never goes stale
        self.assertEqual(jobfiles.folder(fm(score="6", found=self.OLD), NAME, today=TODAY), "")

    def test_non_finite_scores(self):
        for v in ("nan", "NaN", "inf", "-inf", "Infinity"):
            self.assertIsNone(jobfiles.score_of({"score": v}), v)
            self.assertEqual(jobfiles.folder(fm(score=v, found=self.YOUNG), NAME, today=TODAY), "", v)   # not parked
        self.assertEqual(jobfiles.folder(fm(score="5.9", found=self.YOUNG), NAME, today=TODAY), "parked")
        self.assertEqual(jobfiles.folder(fm(score="5.9", found=self.OLD), NAME, today=TODAY), "closed/never-applied/2099-11")

    def test_blank_or_unparsable_score(self):
        # untriaged: stays in jobs/ while young, closes to never-applied after 30 days (stale by then); never parked
        for s in ("", "n/a"):
            self.assertEqual(jobfiles.folder(fm(score=s, found=self.YOUNG), NAME, today=TODAY), "", s)
            self.assertFalse(jobfiles.is_closed(fm(score=s, found=self.YOUNG), today=TODAY), s)
            self.assertTrue(jobfiles.is_closed(fm(score=s, found=self.OLD), today=TODAY), s)
            self.assertEqual(jobfiles.folder(fm(score=s, found=self.OLD), NAME, today=TODAY), "closed/never-applied/2099-11", s)

    def test_date_prefix_needs_the_day(self):
        self.assertEqual(jobfiles.month_of("2099-11-acme.md", {"found": "2099-09-05"}), "2099-09")
        self.assertEqual(jobfiles.month_of("2099-11-0x-acme.md", {}), "undated")
        self.assertEqual(jobfiles.month_of("2099-11-03-acme.md", {"found": "2099-09-05"}), "2099-11")


class CloseStaleClash(Tree):
    def test_clash_not_counted_as_moved(self):
        import close_stale
        today = datetime.date.today().isoformat()
        skip = self.at("", name="2099-11-05-skip.md", status="skipped")
        # the copies already at the destinations belong there, so only the two newcomers clash
        write(os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-skip.md"),
              text(status="skipped").replace("SWE", "Other"))
        ok = self.at("", name="2099-11-06-skip.md", status="skipped")
        low = self.at("", name="2099-12-01-low.md", score="4", found=today)
        write(os.path.join(self.jobs, "parked", "2099-12-01-low.md"), text(score="4", found=today).replace("SWE", "Other"))
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(str(x) for x in a))), \
                mock.patch("sys.stderr"):
            close_stale.main(["--write"])
        out = "\n".join(out)
        self.assertIn("moved 1 file(s) to jobs/closed/", out)
        self.assertIn("moved 0 other file(s) to their folder", out)
        self.assertIn("NOT MOVED (a file with that name is already at the destination): jobs/2099-11-05-skip.md", out)
        self.assertIn("NOT MOVED (a file with that name is already at the destination): jobs/2099-12-01-low.md", out)
        self.assertIn("2 file(s) not moved (name clash)", out)
        self.assertTrue(os.path.exists(skip) and os.path.exists(low))
        self.assertFalse(os.path.exists(ok))


class RelinkBak(Tree):
    def test_md_followed_by_dot_word_untouched(self):
        self.at("closed/applied", name="2099-11-06-rej.md", status="rejected")
        idx = jobfiles.index(root=self.jobs)
        keep = "jobs/2099-11-06-rej.md.bak jobs/2099-11-06-rej.md.old jobs/2099-11-06-rej.md_x"
        self.assertEqual(relink.rewrite(keep, idx, self.jobs)[:2], (keep, 0))
        end = "see jobs/2099-11-06-rej.md. Next, jobs/2099-11-06-rej.md: and jobs/2099-11-06-rej.md...\n"
        new, n, _ = relink.rewrite(end, idx, self.jobs)
        self.assertEqual(n, 3)
        self.assertEqual(new, end.replace("jobs/2099-11-06-rej.md", "jobs/closed/applied/2099-11-06-rej.md"))


class RelayoutSameRun(Tree):
    def test_two_sources_one_destination(self):
        a = self.at("", name="2099-11-05-dup.md", status="skipped")
        b = write(os.path.join(self.closed, "2099-11-05-dup.md"), text(status="skipped").replace("SWE", "Other"))
        raw = {a: open(a, "rb").read(), b: open(b, "rb").read()}
        out = []
        relayout.main(["--write"], out=out.append)
        out = "\n".join(out)
        self.assertIn("moved 1 file(s), 1 left (name clash)", out)
        self.assertIn("NOT MOVED", out)
        dst = os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-dup.md")
        left = [p for p in (a, b) if os.path.exists(p)]
        self.assertEqual(len(left), 1)
        moved = ({a, b} - set(left)).pop()
        self.assertEqual(open(dst, "rb").read(), raw[moved])                # nothing overwritten
        self.assertEqual(open(left[0], "rb").read(), raw[left[0]])


def _wj_fixtures(work, rows):
    """cards.json / jds.json / scored.py for write_jobs.py: rows = [(id, company, title, score)]."""
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "cards.json"), "w", encoding="utf-8") as f:
        json.dump({i: {"lines": ["Springfield, IL"]} for i, *_ in rows}, f)
    with open(os.path.join(work, "jds.json"), "w", encoding="utf-8") as f:
        json.dump({i: {"jd": "About the job\nBuild things.", "head": "", "ap": []} for i, *_ in rows}, f)
    scored = os.path.join(work, "scored.py")
    with open(scored, "w", encoding="utf-8") as f:
        f.write("J = %r\n" % [dict(id=i, company=c, title=t, ats="other", score=s, resume="backend", why="w", gaps="g")
                               for i, c, t, s in rows])
    return scored


class WriteJobs(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.day = datetime.date.today().isoformat()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_wj(self, script, work, scored, *extra):
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", script, work, scored, "--run", "test", *extra],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def tree(self, top):
        got = {}
        for base, _, names in os.walk(top):
            for n in names:
                got[n] = os.path.relpath(base, top).replace("\\", "/")
        return got

    def test_custom_out_never_placed_into_real_jobs(self):
        co = "Zzlayout %s" % uuid.uuid4().hex[:8]
        work = os.path.join(self.d, "work")
        scored = _wj_fixtures(work, [("4100000001", co, "Software Engineer", 4)])
        out = os.path.join(self.d, "jobs")
        os.makedirs(out)
        self.run_wj(os.path.join(TK, "cli", "write_jobs.py"), work, scored, "--out", out)
        name = "%s-%s-software-engineer.md" % (self.day, co.lower().replace(" ", "-"))
        self.assertEqual(self.tree(out), {name: "."})                            # stays where --out says
        self.assertEqual(jobfiles.find(name), name)                               # nothing in the real jobs/ tree

    def test_default_out_places(self):
        tk = os.path.join(self.d, "toolkit")
        os.makedirs(os.path.join(tk, "cli"))
        os.makedirs(os.path.join(self.d, "jobs"))
        shutil.copy(os.path.join(TK, "jobfiles.py"), tk)
        shutil.copy(os.path.join(TK, "scored_io.py"), tk)
        for f in ("write_jobs.py", "applicants.py", "boards_common.py"):
            shutil.copy(os.path.join(TK, "cli", f), os.path.join(tk, "cli"))
        work = os.path.join(self.d, "work")
        scored = _wj_fixtures(work, [("4100000001", "Acme A", "Software Engineer", 7),
                                     ("4100000002", "Acme B", "Software Engineer", 4),
                                     ("4100000003", "Acme C", "Software Engineer", 1)])
        self.run_wj(os.path.join(tk, "cli", "write_jobs.py"), work, scored)
        month = self.day[:7]
        self.assertEqual(self.tree(os.path.join(self.d, "jobs")),
                         {"%s-acme-a-software-engineer.md" % self.day: ".",
                          "%s-acme-b-software-engineer.md" % self.day: "parked",
                          "%s-acme-c-software-engineer.md" % self.day: "closed/never-applied/" + month})

    def test_same_name_in_parked_gets_suffix(self):
        out = os.path.join(self.d, "jobs")
        name = "%s-acme-a-software-engineer.md" % self.day
        old = write(os.path.join(out, "parked", name), text().replace("Acme", "Zeta").replace("SWE", "Other"))
        before = open(old, encoding="utf-8").read()
        work = os.path.join(self.d, "work")
        scored = _wj_fixtures(work, [("4100000009", "Acme A", "Software Engineer", 7)])
        self.run_wj(os.path.join(TK, "cli", "write_jobs.py"), work, scored, "--out", out)
        self.assertEqual(open(old, encoding="utf-8").read(), before)
        self.assertTrue(os.path.exists(os.path.join(out, name[:-3] + "-4100000009.md")))
        self.assertFalse(os.path.exists(os.path.join(out, name)))


class PinsJobfiles(Tree):
    def test_paths_and_find_other_root(self):
        other = os.path.join(self.d, "other")
        ps = [write(os.path.join(other, *r.split("/"), "2099-11-0%d-x.md" % i), text())
              for i, r in enumerate(("", "parked", "closed", "closed/applied", "closed/never-applied/2099-11"), 1)]
        self.assertEqual(jobfiles.paths(root=other), ps)
        self.assertEqual(jobfiles.paths(root=other, active=False), ps[2:])
        for p in ps:
            self.assertEqual(jobfiles.find(os.path.basename(p), root=other), p)

    def test_month_edges(self):
        f = lambda name, **k: jobfiles.folder({"status": "skipped", **k}, name, today=TODAY)
        self.assertEqual(f("x.md", found="n/a"), "closed/never-applied/undated")
        self.assertEqual(f("2099-11-acme.md", found="2099-09-05"), "closed/never-applied/2099-09")


class PinsCloseStale(Tree):
    def test_flat_and_misfiled_closed_move(self):
        import close_stale
        flat = self.at("closed", name="2099-11-05-skip.md", status="skipped")
        back = self.at("closed/applied", name="2099-11-06-back.md", status="ready_to_fill")
        out = []
        with mock.patch("builtins.print", lambda *a, **k: out.append(" ".join(str(x) for x in a))):
            close_stale.main(["--write"])
        self.assertFalse(os.path.exists(flat) or os.path.exists(back))
        self.assertTrue(os.path.exists(os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-skip.md")))
        self.assertTrue(os.path.exists(os.path.join(self.jobs, "2099-11-06-back.md")))
        self.assertIn("moved 2 other file(s)", "\n".join(out))


class PinsRelink(Tree):
    def setUp(self):
        super().setUp()
        self.at("closed/applied", name="2099-11-06-rej.md", status="rejected")
        self.at("parked", name="2099-11-01-low.md", score="4")

    def test_regex_edges(self):
        idx = jobfiles.index(root=self.jobs)
        keep = ("projobs/2099-11-01-low.md my-jobs/2099-11-01-low.md jobs/2099-11-01-low.mdx jobs/2099-11-01-low.md-old "
                "jobs/2099-11-01-low.md.1 jobs/2099-11-01-low.md.BAK")
        self.assertEqual(relink.rewrite(keep, idx, self.jobs)[:2], (keep, 0))
        src = ("jobs/closed/applied/2099-11-01-low.md jobs/closed/never-applied/undated/2099-11-01-low.md "
               "jobs/parked/2099-11-06-rej.md")
        new, n, _ = relink.rewrite(src, idx, self.jobs)
        self.assertEqual((new, n), ("jobs/parked/2099-11-01-low.md jobs/parked/2099-11-01-low.md "
                                    "jobs/closed/applied/2099-11-06-rej.md", 3))

    def test_scope_walk(self):
        m = "jobs/2099-11-06-rej.md\n"
        ins = [write(os.path.join(self.d, *r.split("/")), m) for r in
               ("experience/a.md", "interview-prep/b.md", "pipeline/interview-prep/c.md")]
        two = write(os.path.join(self.d, "essays", "two.md"), m + m)
        agents = write(os.path.join(self.pipe, "AGENTS.md"), m)
        files, total, _ = relink.run(write=True, quiet=True, repo=self.d, pipe=self.pipe, out=lambda *a: None)
        self.assertEqual((files, total), (4, 5))
        for p in ins + [two]:
            self.assertNotIn("jobs/2099-11-06-rej.md", open(p, encoding="utf-8").read(), p)
        self.assertEqual(open(agents, encoding="utf-8").read(), m)

    def test_scope_git(self):
        if not shutil.which("git"):
            self.skipTest("no git")
        git = lambda *a: subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=self.d,
                                        capture_output=True, text=True)
        if git("init", "-q").returncode:
            self.skipTest("git init failed")
        m = "jobs/2099-11-06-rej.md\n"
        write(os.path.join(self.d, ".gitignore"), "essays/private.md\n")
        tracked = write(os.path.join(self.d, "essays", "t.md"), m)
        prompts = write(os.path.join(self.pipe, "prompts", "p.md"), m)
        else_ = write(os.path.join(self.d, "elsewhere", "e.md"), m)
        git("add", "-A")
        untracked = write(os.path.join(self.d, "essays", "u.md"), m)
        ignored = write(os.path.join(self.d, "essays", "private.md"), m)
        relink.run(write=True, quiet=True, repo=self.d, pipe=self.pipe, out=lambda *a: None)
        for p in (tracked, untracked):
            self.assertEqual(open(p, encoding="utf-8").read(), "jobs/closed/applied/2099-11-06-rej.md\n", p)
        for p in (ignored, prompts, else_):
            self.assertEqual(open(p, encoding="utf-8").read(), m, p)


class PinsRelayout(Tree):
    def run_main(self, argv):
        out = []
        relayout.main(argv, out=out.append)
        return "\n".join(out)

    def test_bad_date_reported(self):
        self.at("", name="2099-11-01-bad.md", score="4", found="soon")
        self.at("closed", name="2099-11-05-skip.md", status="skipped")
        out = self.run_main(["--write"])
        self.assertIn("ERROR (left where it is): jobs/2099-11-01-bad.md", out)
        self.assertIn("moved 1 file(s)", out)

    def test_clash_skipped(self):
        src = self.at("", name="2099-11-05-skip.md", status="skipped")
        dst = write(os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-skip.md"), "other\n")
        with mock.patch.object(jobfiles, "paths", lambda *a, **k: [src]):
            out = self.run_main(["--write"])
        self.assertIn("NOT MOVED", out)
        self.assertIn("moved 0 file(s), 1 left (name clash)", out)
        self.assertTrue(os.path.exists(src))
        self.assertEqual(open(dst, encoding="utf-8").read(), "other\n")

    def test_git_count_and_fallback(self):
        src = self.at("closed", name="2099-11-05-skip.md", status="skipped")
        key = os.path.normcase(os.path.abspath(src))
        with mock.patch.object(relayout, "tracked", lambda j: {key}), \
                mock.patch.object(relayout.subprocess, "run",
                                  lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "boom")):
            out = self.run_main(["--write"])
        self.assertIn("moved 1 file(s)", out)
        self.assertTrue(os.path.exists(os.path.join(self.closed, "never-applied", "2099-11", "2099-11-05-skip.md")))


class PinsBuildIndex(Tree):
    def test_counts_and_confined_relink(self):
        root = os.path.join(self.d, "root")
        write(os.path.join(root, "jobs", "closed", "applied", "2099-11-01-r.md"), text(status="rejected"))
        write(os.path.join(root, "jobs", "closed", "never-applied", "2099-11", "2099-11-01-s.md"), text(status="skipped"))
        write(os.path.join(root, "jobs", "closed", "2099-11-01-f.md"), text(status="skipped"))
        beside = write(os.path.join(self.d, "essays", "x.md"), "jobs/2099-11-01-r.md\n")
        bi = os.path.join(PIPE, "scripts", "build_index.py")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", bi, root], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
        self.assertIn("**Closed, applied** (`jobs/closed/applied/`): rejected 1", readme)
        self.assertIn("**Closed, never applied** (`jobs/closed/never-applied/`): skipped 1", readme)
        self.assertIn("**Closed, old flat folder**", readme)
        self.assertEqual(open(beside, encoding="utf-8").read(), "jobs/2099-11-01-r.md\n")   # outside root: untouched

    def copy_tree(self):
        repo = os.path.join(self.d, "repo")
        pipe = os.path.join(repo, "pipeline")
        for sub in ("toolkit", "scripts"):
            shutil.copytree(os.path.join(PIPE, sub), os.path.join(pipe, sub), ignore=shutil.ignore_patterns("__pycache__", "tests"))
        write(os.path.join(pipe, "jobs", "closed", "applied", "2099-11-01-r.md"), text(status="rejected"))
        return repo, pipe

    def test_real_root_relinks_repo_essays(self):
        repo, pipe = self.copy_tree()
        essay = write(os.path.join(repo, "profile", "essays", "x.md"), "jobs/2099-11-01-r.md\n")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(pipe, "scripts", "build_index.py")],
                           env=dict(os.environ, CENTOIST_PROFILE=os.path.join(repo, "profile")), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(open(essay, encoding="utf-8").read(), "jobs/closed/applied/2099-11-01-r.md\n")

    def test_relink_failure_reported(self):
        repo, pipe = self.copy_tree()
        write(os.path.join(pipe, "toolkit", "cli", "relink.py"), "def run(**k):\n    raise RuntimeError('broken')\n")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(pipe, "scripts", "build_index.py")],
                           env=dict(os.environ, CENTOIST_PROFILE=os.path.join(repo, "profile")), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("relink failed (index still rebuilt): RuntimeError: broken", r.stderr)
        self.assertTrue(os.path.exists(os.path.join(pipe, "README.md")))


class PinsBoardWriter(unittest.TestCase):
    def test_collision_in_parked(self):
        tmp = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(tmp, "toolkit", "cli"))
            for rel in ("cli/write_board_jobs.py", "cli/boards_common.py", "jobfiles.py", "scored_io.py"):
                shutil.copy(os.path.join(TK, rel), os.path.join(tmp, "toolkit", rel))
            name = "%s-acme-a-software-engineer.md" % datetime.date.today().isoformat()
            old = write(os.path.join(tmp, "jobs", "parked", name), text().replace("Acme", "Zeta").replace("SWE", "Other"))
            before = open(old, encoding="utf-8").read()
            rows = [dict(source="freehire", company="Acme A", title="Software Engineer", locations=["Remote (US)"],
                         apply_url="https://jobs.lever.co/acmea/65656565-0000-0000-0000-656565656565",
                         posted="2099-12-10T12:00:00Z", ats="lever", ats_published=None, salary=None, jd="JD text")]
            with open(os.path.join(tmp, "rows.json"), "w", encoding="utf-8") as f:
                json.dump(rows, f)
            with open(os.path.join(tmp, "scored.py"), "w", encoding="utf-8") as f:
                f.write("B = %r\n" % [dict(i=0, score=7, resume="backend", why="w", gaps="g")])
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(tmp, "toolkit", "cli", "write_board_jobs.py"),
                                os.path.join(tmp, "rows.json"), os.path.join(tmp, "scored.py"), "--run", "test"],
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(old, encoding="utf-8").read(), before)
            self.assertFalse(os.path.exists(os.path.join(tmp, "jobs", name)), r.stdout)
            self.assertTrue(os.path.exists(os.path.join(tmp, "jobs", name[:-3] + "-remote-us.md")), r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
