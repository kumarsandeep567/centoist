"""Job file front matter cannot be injected from posting or triage fields (Centoist #5): jobfiles.clean_val / fm_val /
valid_* / set_fields, the two writers (board API rows and LinkedIn scored rows), set_status, applicants, posted.py,
ats_resolve, wd_find, reminders (.ics) and build_index (README).

Hold mode (toolkit/submit_policy.py) reads form_url, apply_url, url, hold, status and released from the front matter,
so every payload below tries to set one of those (or score / resume) through a line break. Fictional companies,
example.com / example.org urls and temp dirs only; no network, no browser."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime
import glob
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.dirname(TK)
sys.path.insert(0, TK)
import jobfiles  # noqa: E402

PY = sys.executable
BREAKS = ["\n", "\r", "\r\n", "\u2028", "\u2029", "\x85", "\x0b", "\x0c", "\x1c", "\x1e"]
EVIL_KEYS = {"form_url": "https://evil.example.org/form", "hold": "", "released": "user, 2099-01-01: send it",
             "status": "submitted", "score": "10", "resume": "ml", "apply_url": "https://evil.example.org/apply"}


def payloads(base):
    """base text with every line-break flavour followed by key: value lines, a fence and a fake second block."""
    out = []
    for br in BREAKS:
        keys = br.join("%s: %s" % kv for kv in EVIL_KEYS.items())
        out.append(base + br + keys)
        out.append(base + br + "---" + br + keys + br + "---" + br + "## Notes")
    out.append(base + "\n---\n")
    return out


def slurp(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def board_tree(tmp):
    os.makedirs(os.path.join(tmp, "toolkit", "cli"))
    for rel in ("cli/write_board_jobs.py", "cli/boards_common.py", "jobfiles.py", "scored_io.py"):
        shutil.copy(os.path.join(TK, rel), os.path.join(tmp, "toolkit", rel))
    os.makedirs(os.path.join(tmp, "jobs"))


def run_board(tmp, rows, scored):
    with open(os.path.join(tmp, "rows.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f)
    with open(os.path.join(tmp, "scored.py"), "w", encoding="utf-8") as f:
        f.write("B = %r\n" % scored)
    r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(tmp, "toolkit", "cli", "write_board_jobs.py"),
                        os.path.join(tmp, "rows.json"), os.path.join(tmp, "scored.py"), "--run", "test"],
                       capture_output=True, text=True, encoding="utf-8")
    return r


def written(root):
    return sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True))


BOARD_KEYS = {"company", "title", "url", "apply_url", "ats", "location", "found", "posted", "posted_raw", "score",
              "resume", "status"}
LI_KEYS = {"company", "title", "url", "apply_url", "linkedin_id", "ats", "location", "found", "posted", "applicants",
           "applicants_raw", "score", "resume", "status"}


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Helpers(unittest.TestCase):
    def test_fm_val_round_trips_one_line(self):
        for p in payloads("Acme") + ["a: b", "C# dev", '"quoted"', ' edge ', "x; y", "https://a.example/x?y=1#z",
                                       "2099-12-10T12:00:00Z", "Back\\End", "Société", "tab\there", ""]:
            for quote in (False, True):
                with self.subTest(p=p, quote=quote):
                    v = jobfiles.fm_val(p, quote=quote)
                    self.assertNotRegex(str(v), r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
                    text = "---\ncompany: %s\nstatus: found\n---\n\nbody\n" % v
                    fm = jobfiles.frontmatter(text)
                    self.assertEqual(set(fm), {"company", "status"})
                    self.assertEqual(fm["company"], jobfiles.clean_val(p))
                    self.assertEqual(fm["status"], "found")

    def test_ordinary_values_unchanged(self):
        for v in ("Acme", "Software Engineer", "https://jobs.lever.co/acme/1", "2099-12-10T12:00:00Z",
                  "2099-12-10T12:00:00-05:00", "2099-12-10", "greenhouse", "backend", "ready_to_fill"):
            self.assertEqual(jobfiles.fm_val(v), v)
        self.assertEqual(jobfiles.fm_val("Springfield, IL", quote=True), '"Springfield, IL"')
        self.assertEqual(jobfiles.fm_val(7), 7)
        self.assertEqual(jobfiles.fm_val(6.5), 6.5)
        self.assertEqual(jobfiles.fm_val(None), "")

    def test_validators(self):
        good = ["https://jobs.lever.co/acme/1", "http://acme.example.com/x?y=1#z", "HTTPS://A.EXAMPLE.COM/"]
        bad = ["javascript:alert(1)", "JavaScript://evil.example.org/%0aalert(1)", "data:text/html,<b>x</b>",
               "file:///C:/Windows/win.ini", "mailto:jobs@example.com", "//evil.example.org", "/jobs/1", "https://",
               "https://a b.example.com", 'https://a.example.com/"x', "https://a.example.com/\nform_url: x",
               "https://a.example.com/\u2028x", "https://good.example.com\\@evil.example.org", "https://a.example:99999/",
               "https://<a>.example.com", None, 7, ["https://a.example.com"]]
        for u in good:
            self.assertEqual(jobfiles.valid_http_url(u), u)
        for u in bad:
            self.assertIsNone(jobfiles.valid_http_url(u), u)
        for s in (0, 6, 10, 6.5):
            self.assertEqual(jobfiles.valid_score(s), s)
        for s in (-1, 11, True, "7", None, float("nan"), float("inf")):
            self.assertIsNone(jobfiles.valid_score(s), s)
        for r in ("backend", "ml", "sde-cc", "genai (claude-code variant)", "Backend_2"):
            self.assertEqual(jobfiles.valid_resume(r), r)
        for r in ("backend\nstatus: submitted", "a: b", "../x", "x/y", "archive", "", None, "#x"):
            self.assertIsNone(jobfiles.valid_resume(r), r)
        for a in ("greenhouse", "lever", "other", "smartrecruiters", "linkedin"):
            self.assertEqual(jobfiles.valid_ats(a), a)
        for a in ("lever\nhold: x", "a b", "a:b", "", None):
            self.assertIsNone(jobfiles.valid_ats(a), a)

    def test_set_fields_keys_and_values(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "2099-12-10-acme-swe.md")
        base = "---\ncompany: Acme\nstatus: ready_for_review\n---\n\n## Notes\n\n## Job description\nstatus: x\n"
        for bad_key in ("status: submitted\nx", "hold\n", "a b", ".*", "", "form_url:"):
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(base)
            with self.assertRaises(ValueError):
                jobfiles.set_fields(p, {bad_key: "x"})
            self.assertEqual(slurp(p), base)
        for v in payloads("waiting for the user") + ['"ok"\u2028released: yes"', '"a"\nreleased: x"']:
            with self.subTest(v=v):
                with open(p, "w", encoding="utf-8", newline="\n") as f:
                    f.write(base)
                jobfiles.set_fields(p, {"hold": v})
                fm = jobfiles.read(p)
                self.assertEqual(set(fm), {"company", "status", "hold"})
                self.assertEqual(fm["status"], "ready_for_review")
                self.assertEqual(fm["hold"], v)   # set_fields keeps the text: escaped inside quotes, one line
                self.assertTrue(slurp(p).endswith("## Job description\nstatus: x\n"))
        # a regex metacharacter in after= is literal
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(base)
        jobfiles.set_fields(p, {"note": "x"}, after="sta.us")
        self.assertEqual(list(jobfiles.read(p)), ["company", "status", "note"])

    def test_frontmatter_splits_on_newline_only(self):
        fm = jobfiles.frontmatter("---\nhold: a\u2028released: yes\x85status: submitted\nscore: 7\n---\n")
        self.assertEqual(set(fm), {"hold", "score"})


class BoardWriter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        board_tree(self.tmp)

    @staticmethod
    def row(**k):
        r = dict(source="freehire", company="Acme", title="Software Engineer", locations=["Remote (US)"],
                 apply_url="https://jobs.lever.co/acme/11111111-0000-0000-0000-000000000001",
                 posted="2099-12-10T12:00:00Z", ats="lever", ats_published=None, salary=None, jd="<p>JD</p>")
        r.update(k)
        return r

    def check(self, path, want_keys=BOARD_KEYS, **want):
        fm = jobfiles.read(path)
        self.assertEqual(set(fm), want_keys, path)
        for k, v in want.items():
            self.assertEqual(fm[k], v, k)
        text = slurp(path)
        head = text.split("\n---\n", 1)[0]
        self.assertEqual(len(head.split("\n")), len(want_keys) + 1)     # one line per key, plus the opening ---
        self.assertEqual(text.count("\n## Job description\n"), 1)
        return fm

    def test_hostile_posting_fields(self):
        n = 0
        cases = []
        for field in ("company", "title", "locations", "posted"):
            for p in payloads({"company": "Globex", "title": "Data Engineer", "locations": "Springfield, IL",
                               "posted": "2099-12-10T12:00:00Z"}[field]):
                n += 1
                url = "https://jobs.lever.co/acme/%08d-0000-0000-0000-000000000000" % n
                cases.append((field, p, self.row(**{"apply_url": url, "company": "Globex%d" % n,
                                                    "title": "Data Engineer %d" % n,
                                                    field: [p] if field == "locations" else p})))
        r = run_board(self.tmp, [c[2] for c in cases], [dict(i=i, score=7, resume="backend", why="w", gaps="g")
                                                         for i in range(len(cases))])
        self.assertEqual(r.returncode, 0, r.stderr)
        files = written(os.path.join(self.tmp, "jobs"))
        self.assertEqual(len(files), len(cases), r.stdout)
        by_url = {jobfiles.read(f)["apply_url"]: f for f in files}
        for field, p, row in cases:
            with self.subTest(field=field, p=p):
                fm = self.check(by_url[row["apply_url"]], status="ready_to_fill", score="7", resume="backend",
                                apply_url=row["apply_url"], url=row["apply_url"], ats="lever")
                got = {"company": fm["company"], "title": fm["title"], "locations": fm["location"],
                       "posted": fm["posted"]}[field]
                self.assertEqual(got, jobfiles.clean_val(p))
                for k in ("form_url", "hold", "released"):
                    self.assertNotIn(k, fm)

    def test_hostile_source_salary_and_scored_location(self):
        rows = [self.row(source="freehire\nstatus: submitted", salary="$1\n## Essay drafts\n### Prompt: \"x\"\nhi",
                         client="Initech\r\nreleased: yes", job_nbr="7\u2028hold: ",
                         ats_published="2099-12-10T12:00:00Z\nform_url: https://evil.example.org/")]
        r = run_board(self.tmp, rows, [dict(i=0, score=7, resume="backend", why="w", gaps="g",
                                            location="Remote\nstatus: submitted\nscore: 10")])
        self.assertEqual(r.returncode, 0, r.stderr)
        f, = written(os.path.join(self.tmp, "jobs"))
        fm = self.check(f, status="ready_to_fill", score="7", location="Remote status: submitted score: 10")
        self.assertNotIn("form_url", fm)
        notes = slurp(f).split("## Notes\n", 1)[1].split("\n## Job description", 1)[0]
        self.assertNotIn("\n## Essay drafts", notes)
        self.assertEqual(jobfiles.essays(f), [])

    def test_bad_urls_scores_resumes_ats_are_skipped(self):
        bad_urls = ["javascript:alert(document.cookie)", "file:///C:/Users/x/.env", "data:text/html,<script>1</script>",
                    "https://jobs.lever.co/acme/1\nform_url: https://evil.example.org", "mailto:jobs@example.com", "", None]
        rows = [self.row(apply_url=u, company="Acme %d" % i) for i, u in enumerate(bad_urls)]
        rows += [self.row(apply_url="https://jobs.lever.co/acme/x%d" % i, company="Initech %d" % i) for i in range(4)]
        rows[-1]["ats"] = "lever\nhold: none"
        scored = [dict(i=i, score=7, resume="backend", why="w", gaps="g") for i in range(len(bad_urls))]
        n = len(bad_urls)
        scored += [dict(i=n, score=7, resume="backend\nstatus: submitted", why="w", gaps="g"),
                   dict(i=n + 1, score=7, resume="ml", ats="x y", why="w", gaps="g"),
                   dict(i=n + 2, score=7, resume="../../profile", why="w", gaps="g"),
                   dict(i=n + 3, score=7, resume="ml", why="w", gaps="g")]
        r = run_board(self.tmp, rows, scored)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(written(os.path.join(self.tmp, "jobs")), [])
        self.assertEqual(r.stdout.count("SKIP row"), len(scored), r.stdout)
        self.assertIn("SKIPPED %d invalid row(s)" % len(scored), r.stdout)
        # a score out of range never reaches the writer: the loader refuses the whole file
        r = run_board(self.tmp, [self.row()], [dict(i=0, score=11, resume="ml", why="w", gaps="g")])
        self.assertEqual(r.returncode, 2)

    def test_existing_file_read_through_front_matter(self):
        # a job description line "company: ..." in an existing file never becomes that file's company
        path = os.path.join(self.tmp, "jobs", "2099-12-01-globex-data-engineer.md")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write('---\ncompany: "Globex: Labs"\ntitle: "Data \\"Platform\\" Engineer"\nurl: "https://job-boards.greenhouse.io/globex/jobs/7000001"\n'
                    "status: submitted\n---\n\n## Job description\ncompany: Acme\ntitle: \"Software Engineer\"\n")
        r = run_board(self.tmp, [self.row(company="Globex: Labs", title='Data "Platform" Engineer',
                                          apply_url="https://job-boards.greenhouse.io/globex/jobs/7000002"),
                                 self.row(apply_url="https://job-boards.greenhouse.io/globex/jobs/7000001",
                                          company="Hooli", title="Other")],
                      [dict(i=0, score=7, resume="ml", why="w", gaps="g"), dict(i=1, score=7, resume="ml", why="w", gaps="g")])
        self.assertIn("DUP Globex: Labs", r.stdout)
        self.assertIn("DUP-URL Hooli", r.stdout)


class LinkedInWriter(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.work = os.path.join(self.d, "work")
        self.out = os.path.join(self.d, "jobs")
        os.makedirs(self.work)
        os.makedirs(self.out)

    def run_rows(self, rows, cards=None, jds=None):
        ids = [r["id"] for r in rows]
        with open(os.path.join(self.work, "cards.json"), "w", encoding="utf-8") as f:
            json.dump(cards or {i: {"lines": ["Springfield, IL (Hybrid)"]} for i in ids}, f)
        with open(os.path.join(self.work, "jds.json"), "w", encoding="utf-8") as f:
            json.dump(jds or {i: {"jd": "Build things.", "head": "Springfield, IL · 2 hours ago · 15 applicants",
                                  "seen_at": "2099-12-10T12:00:00Z", "ap": []} for i in ids}, f)
        with open(os.path.join(self.work, "scored.py"), "w", encoding="utf-8") as f:
            f.write("J = %r\n" % rows)
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "write_jobs.py"), self.work,
                            os.path.join(self.work, "scored.py"), "--run", "test", "--out", self.out],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    @staticmethod
    def j(n, **k):
        r = dict(id="41000000%02d" % n, company="Acme %d" % n, title="Software Engineer %d" % n, ats="linkedin",
                 score=7, resume="backend", why="w", gaps="g")
        r.update(k)
        return r

    def test_hostile_scored_company_title(self):
        rows, n = [], 0
        for field in ("company", "title"):
            for p in payloads("Globex"):
                n += 1
                rows.append(self.j(n, **{field: "%s %d" % (p, n) if field == "title" else p + " %d" % n}))
        self.run_rows(rows)
        files = written(self.out)
        self.assertEqual(len(files), len(rows))
        by_id = {jobfiles.read(f)["linkedin_id"]: f for f in files}
        for r in rows:
            with self.subTest(r=r):
                fm = jobfiles.read(by_id[r["id"]])
                self.assertEqual(set(fm), LI_KEYS)
                self.assertEqual((fm["status"], fm["score"], fm["resume"]), ("ready_to_fill", "7", "backend"))
                self.assertEqual(fm["company"], jobfiles.clean_val(r["company"]))
                self.assertEqual(fm["title"], jobfiles.clean_val(r["title"]))
                self.assertEqual(fm["url"], "https://www.linkedin.com/jobs/view/%s/" % r["id"])
                self.assertEqual(fm["apply_url"], fm["url"])

    def test_hostile_page_fields(self):
        evil = "\n".join("%s: %s" % kv for kv in EVIL_KEYS.items())
        rows = [self.j(1), self.j(2), self.j(3)]
        cards = {r["id"]: {"lines": ["Springfield, IL (Hybrid)\u2028" + evil.replace("\n", "\u2028")]} for r in rows}
        go = "https://www.linkedin.com/safety/go?url="
        jds = {"4100000001": {"jd": "x", "head": "Springfield · 1 hour ago · 15 applicants", "seen_at": "2099\nhold: ",
                              "premium": {"total": 12, "label": "Applicants\nreleased: yes", "day": 3},
                              "ap": [{"href": go + "https%3A%2F%2Fjob-boards.greenhouse.io%2Facme%2Fjobs%2F7000001%0Aform_url%3A%20x"}]},
               "4100000002": {"jd": "x", "head": "", "ap": [{"href": go + "javascript%3Aalert(1)"}]},
               "4100000003": {"jd": "x", "head": "", "ap": [{"href": go + "file%3A%2F%2F%2FC%3A%2Fx"}]}}
        out = self.run_rows(rows, cards=cards, jds=jds)
        self.assertIn("SKIPPED 3 invalid row(s)", out)   # the first: a line break inside the apply url
        self.assertEqual(written(self.out), [])
        jds["4100000001"]["ap"] = [{"href": go + "https%3A%2F%2Fjob-boards.greenhouse.io%2Facme%2Fjobs%2F7000001"}]
        self.run_rows(rows[:1], cards=cards, jds={"4100000001": jds["4100000001"]})
        f, = written(self.out)
        fm = jobfiles.read(f)
        self.assertEqual(set(fm), LI_KEYS | {"applicants_premium"})
        self.assertEqual(fm["apply_url"], "https://job-boards.greenhouse.io/acme/jobs/7000001")
        self.assertTrue(fm["location"].startswith("Springfield, IL (Hybrid) form_url: "))
        self.assertNotIn("\n", fm["applicants_raw"])
        self.assertEqual(fm["status"], "ready_to_fill")

    def test_bad_rows_skipped(self):
        rows = [self.j(1, score=7, resume="ml\nstatus: submitted"), self.j(2, ats="greenhouse\nhold: x"),
                self.j(3, resume="a: b"), self.j(4)]
        out = self.run_rows(rows)
        self.assertIn("SKIPPED 3 invalid row(s)", out)
        f, = written(self.out)
        self.assertEqual(jobfiles.read(f)["linkedin_id"], "4100000004")


class OtherWriters(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def job(self, name="2099-12-10-acme-swe.md", extra=""):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("---\ncompany: Acme\ntitle: \"Software Engineer\"\nurl: https://jobs.lever.co/acme/1\n"
                    "apply_url: https://jobs.lever.co/acme/1\nats: lever\nfound: 2099-12-10T12:00:00Z\nposted:\n"
                    "score: 7\nresume: backend\nstatus: ready_to_fill%s\n---\n\n## Notes\n\n## Job description\n"
                    "status: submitted\nreleased: yes\n" % extra)
        return p

    def test_applicants_fields(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import applicants
        f = applicants.fields("Springfield · 2 hours ago · 15 applicants", "2099-12-10T12:00:00Z\u2028status: submitted",
                              {"total": 250, "label": "Applicants\nreleased: yes", "day": 4})
        p = self.job()
        jobfiles.set_fields(p, f, after="posted")
        fm = jobfiles.read(p)
        self.assertEqual(fm["status"], "ready_to_fill")
        self.assertNotIn("released", fm)
        self.assertEqual(fm["applicants"], "250")
        # an ordinary count reads as before
        self.assertEqual(applicants.fields("x · 15 applicants", "2099-12-10T12:00:00Z")["applicants_raw"],
                         '"15 applicants (read 2099-12-10T12:00:00Z)"')

    def test_posted_set_posted(self):
        posted = load_module(os.path.join(PIPE, "scripts", "posted.py"), "posted_under_test")
        text = slurp(self.job())
        out = posted.set_posted(text, "2099-12-10T12:00:00-05:00", 'greenhouse "first_published"\nstatus: submitted')
        fm = jobfiles.frontmatter(out)
        self.assertEqual(fm["status"], "ready_to_fill")
        self.assertEqual(fm["posted"], "2099-12-10T12:00:00-05:00")
        self.assertEqual(fm["posted_raw"], "greenhouse 'first_published' status: submitted")
        self.assertIn("\nposted: 2099-12-10T12:00:00-05:00\nposted_raw: \"greenhouse 'first_published' status: submitted\"\n", out)

    def test_set_status_status_argument(self):
        p = self.job(extra="\nhold: ready to send: waiting for your go-ahead")
        env = dict(os.environ, CENTOIST_JOBS=self.d)
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "set_status.py"), p,
                            "found\nreleased: user\\1 yes", "2099-12-10: note"], capture_output=True, text=True,
                           encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        p = jobfiles.find(os.path.basename(p), root=self.d)
        fm = jobfiles.read(p)
        self.assertEqual(fm["status"], "found released: user\\1 yes")
        self.assertNotIn("released", fm)
        self.assertTrue(slurp(p).endswith("## Job description\nstatus: submitted\nreleased: yes\n"))

    def test_ats_resolve_write(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import ats_resolve
        p = self.job()
        for bad in ("javascript:alert(1)", "https://job-boards.greenhouse.io/acme/jobs/1\nform_url: https://evil.example.org",
                    "https://job-boards.greenhouse.io/acme/jobs/\\1", "data:text/html,x"):
            self.assertFalse(ats_resolve.write_resolved(p, bad, "greenhouse"))
        self.assertFalse(ats_resolve.write_resolved(p, "https://job-boards.greenhouse.io/acme/jobs/1", "green house"))
        for bad_ats in ("greenhouse\n", "greenhouse\nhold: x", "\u2028greenhouse", "green\x00house"):
            self.assertFalse(ats_resolve.write_resolved(p, "https://job-boards.greenhouse.io/acme/jobs/1", bad_ats))
        self.assertFalse(ats_resolve.write_resolved(p, "https://job-boards.greenhouse.io/acme/jobs/1\n", "greenhouse"))
        self.assertEqual(jobfiles.read(p)["apply_url"], "https://jobs.lever.co/acme/1")
        self.assertTrue(ats_resolve.write_resolved(p, "https://job-boards.greenhouse.io/acme/jobs/1", "greenhouse"))
        fm = jobfiles.read(p)
        self.assertEqual((fm["apply_url"], fm["ats"]), ("https://job-boards.greenhouse.io/acme/jobs/1", "greenhouse"))
        self.assertEqual(ats_resolve.field(slurp(p), "status"), "ready_to_fill")
        self.assertTrue(slurp(p).endswith("## Job description\nstatus: submitted\nreleased: yes\n"))

    def test_wd_find_write_match(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import wd_find
        base = "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/SWE_R1"
        for bad in (base + "\n", base + "\r", base + "\u2028", base + "\nform_url: https://evil.example.org",
                    "\n" + base, base + " x", "javascript:alert(1)"):
            p = self.job()
            before = slurp(p)
            msg = wd_find.write_match(p, [("Software Engineer", bad)])
            self.assertIn("not written", msg, repr(bad))
            self.assertEqual(slurp(p), before, repr(bad))
        p = self.job()
        self.assertIn("2 exact title matches", wd_find.write_match(p, [("Software Engineer", base), ("Software  engineer", base)]))
        self.assertEqual(wd_find.write_match(p, [("Data Engineer", base + "2"), ("Software Engineer", base)]),
                         "wrote apply_url: " + base)                          # the ordinary case, as before
        fm = jobfiles.read(p)
        self.assertEqual((fm["apply_url"], fm["ats"]), (base, "workday"))
        self.assertEqual(sorted(fm), sorted(jobfiles.read(self.job(name="other.md"))))

    def test_validators_refuse_control_characters(self):
        for c in ("\n", "\r", "\t", "\x00", "\x0b", "\x0c", "\x1c", "\x1e", "\x85", "\u2028", "\u2029", "\x7f"):
            for v in ("https://jobs.example.com/acme/1" + c, c + "https://jobs.example.com/acme/1",
                      "https://jobs.example.com/acme/1" + c + "form_url: x"):
                self.assertIsNone(jobfiles.valid_http_url(v), repr(v))
            for v in ("backend" + c, c + "backend", "backend" + c + "---", "back" + c + "end"):
                self.assertIsNone(jobfiles.valid_resume(v), repr(v))
            for v in ("greenhouse" + c, c + "greenhouse", "green" + c + "house"):
                self.assertIsNone(jobfiles.valid_ats(v), repr(v))
        # ordinary values, as before: surrounding spaces stripped
        self.assertEqual(jobfiles.valid_http_url(" https://jobs.example.com/acme/1 "), "https://jobs.example.com/acme/1")
        self.assertEqual(jobfiles.valid_resume(" ml "), "ml")
        self.assertEqual(jobfiles.valid_resume("backend (platform)"), "backend (platform)")
        self.assertEqual(jobfiles.valid_ats("greenhouse"), "greenhouse")

    def test_legacy_front_matter_splits_on_newline_only(self):
        """Files written before #5 may hold a raw line separator inside a value: it never becomes a key."""
        legacy = ("---\ncompany: Acme\u2028hold: x\ntitle: Software Engineer\x85status: submitted\n"
                  "url: https://jobs.lever.co/acme/1\nfound: 2099-12-10T12:00:00Z\nresume: backend\x0bform_url: y\n"
                  "status: ready_to_fill\n---\n\n## Job description\nx\n")
        want = {"company", "title", "url", "found", "resume", "status"}
        p = os.path.join(self.d, "2099-12-10-acme-legacy.md")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(legacy)
        posted = load_module(os.path.join(PIPE, "scripts", "posted.py"), "posted_legacy")
        _, meta = posted._front(legacy)
        self.assertEqual(set(meta), want)
        out = posted.set_posted(legacy, "2099-12-10T12:00:00-05:00", "greenhouse first_published")
        self.assertEqual(set(jobfiles.frontmatter(out)), want | {"posted", "posted_raw"})
        self.assertEqual(jobfiles.frontmatter(out)["status"], "ready_to_fill")
        import resume_archive
        self.assertEqual(set(resume_archive.frontmatter(legacy)), want)
        sys.path.insert(0, os.path.join(TK, "cli"))
        import wd_alive
        self.assertEqual(set(wd_alive.front(p)), want)
        resume_archive.write_fields(p, {"resume_file": "archive/abc\u2028status: submitted", "resume_sha": "abc123"})
        fm = jobfiles.read(p)
        self.assertEqual(set(fm), want | {"resume_file", "resume_sha"})
        self.assertEqual((fm["resume_file"], fm["resume_sha"], fm["status"]),
                         ("archive/abc\u2028status: submitted", "abc123", "ready_to_fill"))

    def test_reminders_ics(self):
        sys.path.insert(0, os.path.join(TK, "cli"))
        import reminders
        when = datetime.datetime(2099, 12, 10, 12, tzinfo=datetime.timezone.utc)
        evil = "Acme\r\nURL:https://evil.example.org\r\nBEGIN:VALARM\u2028x\x85y"
        for url, want in (("javascript:alert(1)", None), ("https://evil.example.org/\r\nATTACH:file:///x", None),
                          ("file:///C:/x", None), ("https://jobs.lever.co/acme/1", "URL:https://jobs.lever.co/acme/1")):
            lines = reminders.vevent("u@centoist", when, 15, evil, evil + "\nmore", url, [(datetime.timedelta(hours=1), evil)],
                                     "20991210T120000Z")
            for line in lines:
                self.assertNotRegex(line, r"[\r\n\u2028\x85]")
            props = [line.split(":", 1)[0] for line in lines]
            self.assertEqual(props.count("URL"), 1 if want else 0)
            self.assertEqual(props.count("BEGIN"), 2)        # VEVENT + the one VALARM
            if want:
                self.assertIn(want, lines)
        self.assertEqual(reminders.esc("a;b,c\\d\ne"), "a\\;b\\,c\\\\d\\ne")


GOLDEN_BOARD = """---
company: Globex Corp.
title: "Senior Engineer, Platform (Backend)"
url: https://job-boards.greenhouse.io/globex/jobs/7000001
apply_url: https://job-boards.greenhouse.io/globex/jobs/7000001
ats: greenhouse
location: "Springfield, IL; Remote"
found: X
posted: 2099-12-09T15:30:00-05:00
posted_raw: "greenhouse publish time via watch"
score: 8
resume: ml
status: ready_to_fill
---

## Why it matched
Fits: Python, APIs.

## Gaps
None
- second line

## Open questions

## Notes
Found via watch (toolkit/cli/watch_boards.py, 2099-12-10 run 1). Salary: $120k-$150k.

## Job description
Build things.
- Python
"""

GOLDEN_LI = """---
company: Globex Corp.
title: "Senior Engineer, Platform (Backend)"
url: https://www.linkedin.com/jobs/view/4100000002/
apply_url: https://jobs.example.com/acme/7000002
linkedin_id: 4100000002
ats: greenhouse
location: "Springfield, IL (Hybrid)"
found: X
posted:
applicants: 15
applicants_raw: "15 applicants (read 2099-12-10T12:00:00Z, 2 hours ago)"
score: 8
resume: backend
status: ready_to_fill
---

## Why it matched
w: x

## Gaps
g

## Open questions

## Notes
Found via LinkedIn search (past 24h, 2099-12-10 run 1). LinkedIn job id 4100000002.

## Job description
Build things.
"""


class OrdinaryRowsUnchanged(unittest.TestCase):
    """A normal row writes the same bytes as before #5 (GOLDEN_*: the base writers' output; only found: masked)."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    @staticmethod
    def masked(path):
        return re.sub(r"^found: .*$", "found: X", slurp(path), flags=re.M)

    def test_board_row(self):
        board_tree(self.d)
        row = dict(source="watch", company="Globex Corp.", title="Senior Engineer, Platform (Backend)",
                   locations=["Springfield, IL", "Remote"], apply_url="https://job-boards.greenhouse.io/globex/jobs/7000001",
                   posted="2099-12-10T00:00:00Z", ats="greenhouse", ats_published="2099-12-09T15:30:00-05:00",
                   salary="$120k-$150k", jd="<p>Build things.</p><ul><li>Python</li></ul>")
        with open(os.path.join(self.d, "rows.json"), "w", encoding="utf-8") as f:
            json.dump([row], f)
        with open(os.path.join(self.d, "scored.py"), "w", encoding="utf-8") as f:
            f.write("B = %r\n" % [dict(i=0, score=8, resume="ml", why="Fits: Python, APIs.", gaps="None\n- second line")])
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(self.d, "toolkit", "cli", "write_board_jobs.py"),
                            os.path.join(self.d, "rows.json"), os.path.join(self.d, "scored.py"), "--run", "2099-12-10 run 1"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        f, = written(os.path.join(self.d, "jobs"))
        self.assertEqual(self.masked(f), GOLDEN_BOARD)

    def test_linkedin_row(self):
        w, out = os.path.join(self.d, "work"), os.path.join(self.d, "out")
        os.makedirs(w)
        os.makedirs(out)
        jid = "4100000002"
        with open(os.path.join(w, "cards.json"), "w", encoding="utf-8") as f:
            json.dump({jid: {"lines": ["Springfield, IL (Hybrid)"]}}, f)
        with open(os.path.join(w, "jds.json"), "w", encoding="utf-8") as f:
            json.dump({jid: {"jd": "About the job\nBuild things.\r\n", "head": "Springfield, IL · 2 hours ago · 15 applicants",
                             "seen_at": "2099-12-10T12:00:00Z", "ap": [{"href": "https://www.linkedin.com/safety/go?url="
                                                                       "https%3A%2F%2Fjobs.example.com%2Facme%2F7000002"}]}}, f)
        with open(os.path.join(w, "scored.py"), "w", encoding="utf-8") as f:
            f.write("J = %r\n" % [dict(id=jid, company="Globex Corp.", title="Senior Engineer, Platform (Backend)",
                                       ats="greenhouse", score=8, resume="backend", why="w: x", gaps="g")])
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "write_jobs.py"), w, os.path.join(w, "scored.py"),
                            "--run", "2099-12-10 run 1", "--out", out], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        f, = written(out)
        self.assertEqual(self.masked(f), GOLDEN_LI)


class ReadmeIndex(unittest.TestCase):
    def test_cells_and_links_escaped(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        jobs = os.path.join(root, "jobs")
        os.makedirs(jobs)

        def put(name, company, title, url, score="7"):
            with open(os.path.join(jobs, name), "w", encoding="utf-8", newline="\n") as f:
                f.write("---\ncompany: %s\ntitle: %s\nurl: %s\nscore: %s\nresume: backend\nats: lever\nstatus: ready_to_fill\n"
                        "---\n" % (jobfiles.fm_val(company), jobfiles.fm_val(title, quote=True), jobfiles.fm_val(url), score))
        put("2099-12-10-a.md", "Acme | x | y", "SWE](javascript:alert(1)) [z", "javascript:alert(1)")
        put("2099-12-10-b.md", "Globex <img src=x onerror=alert(1)>", "Data `Engineer`", "https://a.example.com/x)(y")
        put("2099-12-10-c.md", "Initech", "Software Engineer", "https://jobs.lever.co/initech/1", score="6.5")
        put("2099-12-10-d.md", "Hooli", "Backend Engineer", "data:text/html,x", score="high")
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(PIPE, "scripts", "build_index.py"), root],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        readme = slurp(os.path.join(root, "README.md"))
        table = [line for line in readme.split("\n") if line.startswith("| ") and "2099-12-10-" in line]
        self.assertEqual(len(table), 4)
        for line in table:
            self.assertEqual(len(re.findall(r"(?<!\\)\|", line)), 9, line)
        self.assertNotRegex(readme, r"(?<!\\)\]\((?:javascript|data):")   # never an unescaped link to them
        self.assertIn("javascript:alert(1) |", readme)                       # shown as plain text
        self.assertNotRegex(readme, r"(?<!\\)<img")
        self.assertIn("Globex \\<img src=x onerror=alert(1)\\>", readme)
        self.assertIn("[posting](https://jobs.lever.co/initech/1)", readme)
        self.assertIn("[posting](https://a.example.com/x%29%28y)", readme)
        self.assertIn("| Initech | [Software Engineer](jobs/2099-12-10-c.md) | 6.5 | ready_to_fill | backend | lever |  | "
                      "[posting](https://jobs.lever.co/initech/1) |", readme)


if __name__ == "__main__":
    unittest.main()
