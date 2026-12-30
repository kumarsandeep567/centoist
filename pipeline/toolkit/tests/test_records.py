"""Job-file records and state: frontmatter round trips, events, outcomes, the Telegram helper and the
listener state. Standard library only; no network, no browser, no real job files (temp dirs only). Telegram tests use
a fake token and a stubbed urlopen.

    ../.venv/Scripts/python.exe -I -X utf8 -m unittest discover -s toolkit/tests -v
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import ast
import datetime
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TOOLKIT, "cli")
SCRIPTS = os.path.join(os.path.dirname(TOOLKIT), "scripts")
for _p in (CLI, TOOLKIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import jobfiles  # noqa: E402
import resume_archive  # noqa: E402
import tg  # noqa: E402

FAKE = "123456:FAKE"


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def _job(d, head, name="job.md"):
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("---\n" + head + "---\n\n## Notes\n\n## Job description\nx\n")
    return p


class TelegramTests(unittest.TestCase):
    def _no_env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("TELEGRAM_")}
        return mock.patch.dict(os.environ, env, clear=True)

    def test_malformed_token_refused_and_never_in_errors(self):
        with tempfile.TemporaryDirectory() as d, self._no_env():
            with open(os.path.join(d, ".env"), "w", encoding="utf-8") as f:
                f.write(f"TELEGRAM_BOT_TOKEN={FAKE}tok  # my bot\nTELEGRAM_ALLOW_FROM=1\n")
            with mock.patch.object(tg, "PIPE", d):
                with self.assertRaises(SystemExit) as cm:
                    tg.config()
            self.assertFalse("FAKE" in str(cm.exception.code), "config() error echoed the token")

        def invalid(*a, **k):
            raise http.client.InvalidURL(f"URL can't contain control characters. '/bot{FAKE}tok  '")
        with mock.patch.object(tg.urllib.request, "urlopen", invalid):
            with self.assertRaises(tg.TgError) as cm:
                tg._call({"TELEGRAM_BOT_TOKEN": FAKE, "allow": ["1"]}, "getMe")
        self.assertFalse("FAKE" in str(cm.exception), "_call error echoed the token")

    def test_config_only_from_env_or_pipeline_dotenv(self):
        """Another tool's Telegram config (a plugin folder under the home dir) is never read."""
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as pipe, self._no_env():
            plugin = os.path.join(home, ".claude", "channels", "telegram")
            os.makedirs(plugin)
            with open(os.path.join(plugin, ".env"), "w", encoding="utf-8") as f:
                f.write("TELEGRAM_BOT_TOKEN=123:plugintoken\n")
            with open(os.path.join(plugin, "access.json"), "w", encoding="utf-8") as f:
                f.write('{"allowFrom": ["42"]}')
            with mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}), mock.patch.object(tg, "PIPE", pipe):
                with self.assertRaises(SystemExit) as cm:
                    tg.config()
                self.assertIn("not set", str(cm.exception.code))
                with open(os.path.join(pipe, ".env"), "w", encoding="utf-8") as f:
                    f.write("TELEGRAM_BOT_TOKEN=123:pipelinetoken\nTELEGRAM_ALLOW_FROM=7\n")
                cfg = tg.config()
                self.assertEqual((cfg["TELEGRAM_BOT_TOKEN"], cfg["allow"]), ("123:pipelinetoken", ["7"]))
                with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "123:envtoken", "TELEGRAM_ALLOW_FROM": "8,9"}):
                    cfg = tg.config()
                self.assertEqual((cfg["TELEGRAM_BOT_TOKEN"], cfg["allow"]), ("123:envtoken", ["8", "9"]))
        src = open(tg.__file__, encoding="utf-8").read()
        self.assertNotIn("channels", src)
        self.assertNotIn("expanduser", src)

    def test_dropped_connection_is_a_tgerror(self):
        for exc in (http.client.RemoteDisconnected("Remote end closed connection without response"),
                    ConnectionResetError(10054, "reset"), http.client.IncompleteRead(b"")):
            def boom(*a, _e=exc, **k):
                raise _e
            with self.subTest(type(exc).__name__), mock.patch.object(tg.urllib.request, "urlopen", boom):
                with self.assertRaises(tg.TgError):
                    tg._call({"TELEGRAM_BOT_TOKEN": FAKE, "allow": ["1"]}, "getUpdates", {"timeout": 50})


class JobFileTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_outcome_is_the_latest_dated_result(self):
        p = _job(self.d, 'company: X\nstatus: rejected\nevents: "2099-10-23 submitted; 2099-11-02 rejected"\n'
                         'outcome: rejected\noutcome_at: 2099-11-02\n')
        jobfiles.add_event(p, "2099-10-28", "assessment")
        fm = jobfiles.read(p)
        self.assertEqual((fm["outcome"], fm["outcome_at"]), ("rejected", "2099-11-02"))
        self.assertIn("2099-10-28 assessment", fm["events"])
        jobfiles.add_event(p, "2099-11-05", "interview")
        fm = jobfiles.read(p)
        self.assertEqual((fm["outcome"], fm["outcome_at"]), ("interview", "2099-11-05"))

    def test_set_fields_round_trips(self):
        p = _job(self.d, "company: X\nstatus: found\n")
        vals = {"hold": "answer question #3 on page 2", "title": "AI Developer -Level 1- #00-00001",
                "note": 'say "hi": now', "city": "Montréal: on-site"}
        jobfiles.set_fields(p, dict(vals))
        fm = jobfiles.read(p)
        for k, v in vals.items():
            self.assertEqual(fm[k], v, k)
        self.assertIn("Montréal", _read(p))   # no \u escapes on disk
        # applicants.fields returns an already-quoted string: quoted once, read back bare
        raw = '"40 people clicked apply (read 2099-01-03T18:00:00Z, 50 minutes ago)"'
        jobfiles.set_fields(p, {"applicants": 40, "applicants_raw": raw})
        self.assertIn("\napplicants_raw: " + raw + "\n", _read(p))
        self.assertEqual(jobfiles.read(p)["applicants_raw"], raw[1:-1])
        # unquoted values and trailing comments read as before
        fm = jobfiles.frontmatter('---\nscore: 7 # was 6\ntitle: "C# Developer" # note\nurl: https://x.io/a#b\n---\n')
        self.assertEqual((fm["score"], fm["title"], fm["url"]), ("7", "C# Developer", "https://x.io/a#b"))

    def test_set_fields_after_a_bare_key(self):
        p = _job(self.d, "company: X\nposted:\nstatus: found\n")
        jobfiles.set_fields(p, {"applicants": 101}, after="posted")
        self.assertIn("\nposted:\napplicants: 101\nstatus: found\n", _read(p))
        # a bare existing key is replaced, not duplicated
        jobfiles.set_fields(p, {"posted": "2099-11-24T14:00:00Z"})
        t = _read(p)
        self.assertEqual(len(re.findall(r"(?m)^posted:", t)), 1)
        self.assertEqual(jobfiles.read(p)["posted"], "2099-11-24T14:00:00Z")
        # no `after:` line at all: appended to the frontmatter, never dropped
        jobfiles.set_fields(p, {"keep": "user"}, after="no_such_key")
        self.assertEqual(jobfiles.read(p).get("keep"), "user")


class WriterTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_board_batch_never_overwrites(self):
        # a copy of the writer in a temp tree, so PIPE/jobs is the temp dir
        tk = os.path.join(self.d, "toolkit")
        os.makedirs(os.path.join(tk, "cli"))
        os.makedirs(os.path.join(self.d, "jobs", "closed"))
        shutil.copy(os.path.join(TOOLKIT, "jobfiles.py"), tk)
        shutil.copy(os.path.join(TOOLKIT, "scored_io.py"), tk)
        for f in ("write_board_jobs.py", "boards_common.py"):
            shutil.copy(os.path.join(CLI, f), os.path.join(tk, "cli"))
        long_a = "Software Engineer, Machine Learning Infrastructure and Platform Tools Alpha"
        long_b = "Software Engineer, Machine Learning Infrastructure and Platform Tools Beta"
        # each row its own posting url: write_board_jobs skips a row whose url is already in the batch
        row = lambda title, loc: {"company": "Acme", "title": title, "apply_url": "https://jobs.lever.co/acme/x-" + re.sub(r"\W+", "-", title + loc),
                                  "ats": "lever", "locations": [loc], "source": "watch",
                                  "posted": "2099-11-24T10:00:00Z", "jd": "<p>JD</p>"}
        rows = [row("Software Engineer III", "Chicago, IL"), row("Software Engineer III", "Riverton, CA"),
                row(long_a, "Springfield, IL"), row(long_b, "New York, NY")]
        vc = os.path.join(self.d, "vc.json")
        with open(vc, "w", encoding="utf-8") as f:
            json.dump(rows, f)
        scored = os.path.join(self.d, "scored.py")
        with open(scored, "w", encoding="utf-8") as f:
            f.write("B = [%s]\n" % ", ".join("dict(i=%d, score=7, resume='backend', why='w%d', gaps='g')" % (i, i)
                                             for i in range(4)))
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(tk, "cli", "write_board_jobs.py"), vc,
                            scored, "--run", "test"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        files = sorted(f for f in os.listdir(os.path.join(self.d, "jobs")) if f.endswith(".md"))
        self.assertEqual(len(files), 3, (files, r.stdout))
        self.assertIn("DUP Acme | Software Engineer III", r.stdout)
        bodies = "".join(_read(os.path.join(self.d, "jobs", f)) for f in files)
        for w in ("w0", "w2", "w3"):
            self.assertIn("\n" + w + "\n", bodies)

    def test_build_index_keeps_hash_and_survives_bad_file(self):
        root = os.path.join(self.d, "root")
        os.makedirs(os.path.join(root, "jobs", "closed"))
        _job(os.path.join(root, "jobs"), 'company: Acme\ntitle: "Software Engineer 1 - C#/.NET"\n'
             "url: https://apply.workable.com/acme/j/ABC123/#apply\nscore: 7\nresume: backend\nats: other\n"
             "status: ready_to_fill\n", "a.md")
        with open(os.path.join(root, "jobs", "b.md"), "w", encoding="utf-8") as f:
            f.write("no front matter here\n")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(SCRIPTS, "build_index.py"), root],
                           capture_output=True, text=True, encoding="utf-8")
        readme = os.path.join(root, "README.md")
        self.assertTrue(os.path.exists(readme), r.stderr)
        t = _read(readme)
        self.assertIn("| Company | Title | Score | Status | Resume | ATS | Applied | Link |", t)
        self.assertIn("[Software Engineer 1 - C#/.NET](jobs/a.md)", t)
        self.assertIn("(https://apply.workable.com/acme/j/ABC123/#apply)", t)

    def test_posting_key_ignores_greenhouse_host_and_workday_locale(self):
        src = _read(os.path.join(CLI, "write_jobs.py"))
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "posting_key")
        ns = {"re": re}
        exec(compile(ast.Module([fn], []), "posting_key", "exec"), ns)
        pk = ns["posting_key"]
        gh = {pk("https://boards.greenhouse.io/acme/jobs/4012345678"),
              pk("https://job-boards.greenhouse.io/acme/jobs/4012345678?gh_src=abc"),
              pk("https://www.acme.com/careers/open-roles?gh_jid=4012345678")}
        self.assertEqual(len(gh), 1, gh)
        self.assertNotEqual(pk("https://boards.greenhouse.io/acme/jobs/4012345678"),
                            pk("https://boards.greenhouse.io/acme/jobs/4012399999"))
        self.assertEqual(pk("https://acme.wd1.myworkdayjobs.com/en-US/External/job/Springfield-IL/SWE_R1234"),
                         pk("https://acme.wd1.myworkdayjobs.com/External/job/Springfield-IL/SWE_R1234"))


class ResumeArchiveTests(unittest.TestCase):
    def test_submit_records_this_postings_upload(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "uploads.jsonl")
            now = datetime.datetime.now().astimezone()
            ours = "https://job-boards.greenhouse.io/embed/job_app?for=acme&token=1111111"
            recs = [{"sha": "aaaaaaaaaaaa", "file": "resumes/archive/aaaaaaaaaaaa-A.pdf", "url": ours,
                     "time": (now - datetime.timedelta(hours=1)).isoformat(timespec="seconds")},
                    {"sha": "bbbbbbbbbbbb", "file": "resumes/archive/bbbbbbbbbbbb-B.pdf",
                     "url": "https://job-boards.greenhouse.io/embed/job_app?for=other&token=2222222",
                     "time": (now - datetime.timedelta(minutes=10)).isoformat(timespec="seconds")}]
            with open(log, "w", encoding="utf-8") as f:
                f.write("".join(json.dumps(r) + "\n" for r in recs))
            p = _job(d, f"company: Acme\nurl: {ours}\napply_url: {ours}\nresume: backend\nstatus: submitted\n")
            with mock.patch.object(resume_archive, "LOG", log):
                rec, ev = resume_archive.record_submit(p)
            self.assertEqual(rec["sha"], "aaaaaaaaaaaa", ev)
            self.assertIn("resume_sha: aaaaaaaaaaaa", _read(p))


if __name__ == "__main__":
    unittest.main()
