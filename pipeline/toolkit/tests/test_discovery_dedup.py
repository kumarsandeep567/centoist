"""Discovery dedup and filters (boards_common, write_board_jobs, board_prefilter, wellfound_search,
wf_filter, jobfiles, merge_scored). No network, no real job files: every file test uses a temp dir."""
import json
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
sys.path.insert(0, TK)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import boards_common as bc  # noqa: E402
import board_prefilter  # noqa: E402
import jobfiles  # noqa: E402
import wf_filter as wf  # noqa: E402

PY = sys.executable


def job_file(d, name, company, title, url, apply_url=None, body=""):
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(f'---\ncompany: {company}\ntitle: "{title}"\nurl: {url}\napply_url: {apply_url or url}\n'
                f"status: submitted\n---\n\n## Notes\n\n## Job description\n{body}\n")


class KnownUrls(unittest.TestCase):
    """known() kept only the part before '?', so every gh_jid / token / ashby_jid posting behind one page looked filed."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = bc.HERE
        bc.HERE = self.tmp
        jobs = os.path.join(self.tmp, "jobs")
        job_file(jobs, "a.md", "Example Data", "Software Engineer",
                 "https://exampledata.example.com/careers/job?gh_jid=8500000002&gh_src=00000a001",
                 body="See all roles at https://jobs.ashbyhq.com/examplestack and https://boards.greenhouse.io/newco")
        job_file(jobs, "b.md", "NewCo", "ML Engineer", "https://job-boards.greenhouse.io/embed/job_app?for=newco&token=1234567")
        job_file(os.path.join(jobs, "closed"), "c.md", "Acme", "Backend Engineer",
                 "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=a0a0a0a0-b0b0-4c0c-8d0d-"
                 "e0e0e0e0e002&ccId=19000101_000001&jobId=600001&source=LI")

    def tearDown(self):
        bc.HERE = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def filed(self, url, urls, ids):
        """What vc_boards.py / watch_boards.py ask of a board row."""
        k = bc.posting_key(url)
        return bool((k and k in urls) or (bc.url_ids(url) & ids))

    def test_query_ids_and_board_roots(self):
        urls, _ = bc.known()
        ids = set().union(*[bc.url_ids(u) for u in urls])
        # the same postings, with other tracking params, are filed
        self.assertTrue(self.filed("https://exampledata.example.com/careers/job?gh_jid=8500000002&utm_source=x", urls, ids))
        self.assertTrue(self.filed("https://job-boards.greenhouse.io/embed/job_app?token=1234567&for=newco", urls, ids))
        self.assertTrue(self.filed("https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=a0a0a0a0-"
                                   "b0b0-4c0c-8d0d-e0e0e0e0e002&jobId=600001&lang=en_US", urls, ids))
        # other postings behind the same page / board are not
        self.assertFalse(self.filed("https://exampledata.example.com/careers/job?gh_jid=9999999002", urls, ids))
        self.assertFalse(self.filed("https://job-boards.greenhouse.io/embed/job_app?for=newco&token=7654321", urls, ids))
        self.assertFalse(self.filed("https://jobs.ashbyhq.com/examplestack?ashby_jid=a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e001", urls, ids))
        self.assertFalse(self.filed("https://jobs.ashbyhq.com/examplestack/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e001", urls, ids))
        # ADP's constant ccId and a tenant cid are not posting ids
        self.assertFalse(self.filed("https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=a0a0a0a0-"
                                    "b0b0-4c0c-8d0d-e0e0e0e0e002&ccId=19000101_000001&jobId=999999", urls, ids))
        self.assertNotIn("19000101", ids)
        # a LinkedIn posting url keeps the exact form li_prefilter.py looks up
        self.assertEqual(bc.posting_key("https://www.linkedin.com/jobs/view/4800000043/?refId=x"),
                         "https://www.linkedin.com/jobs/view/4800000043")
        # Paycom's tenant blob and UKG's JobBoard uuid are not job ids
        self.assertEqual(bc.url_ids("https://www.paycomonline.net/v4/ats/web.php/portal/A0B1C2D3E4F5A6B7C8D9E0F1A2B3C4D5/jobs/300001"), set())
        self.assertEqual(bc.url_ids("https://x.rec.pro.ukg.net/t1/JobBoard/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e003/OpportunityDetail"
                                    "?opportunityId=a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e004"), {"a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e004"})


class Ckey(unittest.TestCase):
    def test_legal_and_label_words(self):
        for a, b in [("Example6 Investments, L.P.", "Example6"), ("XYZ Careers", "XYZ"), ("Globex LLP", "Globex"),
                     ("Initech AI", "Initech"), ("Hooli AI", "Hooli"), ("Vandelay, PBC", "Vandelay"),
                     ("Acme Careers Page", "Acme"), ("Acme Jobs", "Acme")]:
            self.assertEqual(bc.ckey(a), bc.ckey(b), (a, b))
        self.assertEqual(bc.ckey("OmniAI"), "omniai")          # word-level only
        self.assertNotEqual(bc.ckey("OmniAI"), bc.ckey("Omni"))
        self.assertEqual(bc.ckey("Q3 AI"), "q3ai")             # len < 3 guard
        self.assertEqual(bc.ckey("Help"), "help")
        self.assertNotEqual(bc.ckey("Globex Bank"), bc.ckey("Initech"))   # no built-in aliases


def wbj_tree():
    """A temp pipeline with copies of write_board_jobs.py, boards_common.py and jobfiles.py: PIPE is the temp dir."""
    tmp = tempfile.mkdtemp()
    os.makedirs(os.path.join(tmp, "toolkit", "cli"))
    for rel in ("cli/write_board_jobs.py", "cli/boards_common.py", "jobfiles.py", "scored_io.py"):
        shutil.copy(os.path.join(TK, rel), os.path.join(tmp, "toolkit", rel))
    return tmp


def run_wbj(tmp, rows, scored):
    with open(os.path.join(tmp, "rows.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f)
    with open(os.path.join(tmp, "scored.py"), "w", encoding="utf-8") as f:
        f.write("B = %r\n" % scored)
    p = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(tmp, "toolkit", "cli", "write_board_jobs.py"),
                        os.path.join(tmp, "rows.json"), os.path.join(tmp, "scored.py"), "--run", "test"],
                       capture_output=True, text=True, encoding="utf-8")
    return p.stdout + p.stderr


def row(company, title, url, **kw):
    r = dict(source="freehire", company=company, title=title, locations=["Remote (US)"], apply_url=url,
             posted="2099-12-10T12:00:00Z", ats="other", ats_published=None, salary=None, jd="JD text")
    r.update(kw)
    return r


S = dict(score=7, resume="backend", why="w", gaps="g")


class WriteBoardJobsUrlDedup(unittest.TestCase):
    def setUp(self):
        self.tmp = wbj_tree()
        self.jobs = os.path.join(self.tmp, "jobs")
        job_file(self.jobs, "2099-12-10-globex-bank-software-engineer-i.md", "Globex Bank",
                 "Software Engineer I", "https://globex.wd5.myworkdayjobs.com/Globex_Careers/job/Springfield/Software-Engineer-I_R123456")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_watch_source_in_notes(self):
        rows = [row("Example Corp", "Backend Engineer", "https://job-boards.greenhouse.io/example/jobs/1234567",
                    source="watch")]
        run_wbj(self.tmp, rows, [dict(S, i=0)])
        job, = glob.glob(os.path.join(self.jobs, "*example-corp*.md"))
        with open(job, encoding="utf-8") as f:
            self.assertIn("Found via watch (toolkit/cli/watch_boards.py", f.read())

    def test_same_url_other_company_and_host_company(self):
        rows = [row("Globex Financial", "Software Engineer I (Digital)",
                    "https://globex.wd5.myworkdayjobs.com/Globex_Careers/job/Springfield/Software-Engineer-I_R123456?source=LinkedIn"),
                row("Examplehq.wd1.myworkdayjobs.com/careers", "Backend Engineer",
                    "https://examplehq.wd1.myworkdayjobs.com/careers/job/Remote/Backend-Engineer_R999"),
                row("jobs.examplerobotics.com", "ML Engineer", "https://jobs.examplerobotics.com/job/1234567"),
                row("Acme.ai", "ML Engineer", "https://jobs.ashbyhq.com/acme/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e001")]
        out = run_wbj(self.tmp, rows, [dict(S, i=i) for i in range(4)])
        self.assertIn("DUP-URL", out)
        self.assertIn("FIX COMPANY: row 1", out)
        self.assertIn("FIX COMPANY: row 2", out)
        written = sorted(os.listdir(self.jobs))
        self.assertEqual(len(written), 2, (written, out))   # the existing file + Acme.ai (a dotted real name)
        self.assertTrue(any("acme-ai" in w for w in written), written)
        self.assertFalse(any("globex-financial" in w for w in written), written)
        self.assertFalse(any("myworkdayjobs" in w or "examplerobotics" in w for w in written), written)


class MemberOfTechnicalStaff(unittest.TestCase):
    def test_mts_not_senior(self):
        self.assertIsNone(board_prefilter.SENIOR.search("Member of Technical Staff, Applied AI"))
        self.assertIsNotNone(board_prefilter.SENIOR.search("Staff Software Engineer"))
        self.assertIsNotNone(board_prefilter.SENIOR.search("Member of Technical Staff, Senior"))
        with open(os.path.join(TK, "run", "wellfound_search.py"), encoding="utf-8") as f:
            src = f.read()
        rx = re.compile(re.search(r'SENIOR = _re\.compile\(r"(.*?)", _re\.I\)', src).group(1), re.I)
        self.assertIsNone(rx.search("Member of Technical Staff"))
        self.assertIsNotNone(rx.search("Staff Engineer"))
        with open(os.path.join(TK, "cli", "vc_boards.py"), encoding="utf-8") as f:   # the Dice filter, same rule
            vrx = re.compile(re.search(r'\nSENIOR = re\.compile\(r"(.*?)", re\.I\)', f.read()).group(1), re.I)
        self.assertIsNone(vrx.search("Member of Technical Staff - ML"))
        self.assertIsNotNone(vrx.search("Staff ML Engineer"))


class StaffingPlacements(unittest.TestCase):
    def setUp(self):
        self.tmp = wbj_tree()
        self.jobs = os.path.join(self.tmp, "jobs")
        os.makedirs(self.jobs)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_two_ids_same_title_both_written(self):
        base = "https://jobs.example-staffing.com/apps/jobs?id="
        rows = [row("Example Staffing", "Java Developer", base + "a0X000000000002AAA", source="examplestaffing", job_nbr="J-00002",
                    client="Example County"),
                row("Example Staffing", "Java Developer", base + "a0X000000000001AAA", source="examplestaffing", job_nbr="J-00001",
                    client="Example Partners"),
                row("Example Staffing", "Java Developer", base + "a0X000000000001AAA", source="examplestaffing", job_nbr="J-00001")]
        out = run_wbj(self.tmp, rows, [dict(S, i=i) for i in range(3)])
        written = sorted(os.listdir(self.jobs))
        self.assertEqual(len(written), 2, (written, out))
        self.assertEqual(len(set(written)), 2)
        self.assertIn("DUP-URL", out)                      # the same id twice is still one posting
        txt = ""
        for w in written:
            with open(os.path.join(self.jobs, w), encoding="utf-8") as f:
                txt += f.read()
        self.assertIn("Client: Example County.", txt)
        self.assertIn("Job Nbr: J-00001.", txt)


class WellfoundFilter(unittest.TestCase):
    @staticmethod
    def fake(boards):
        def get(url):
            for k, v in boards.items():
                if k in url:
                    return v
            raise OSError("404")
        return get

    def test_watched_needs_title_and_imported_needs_watched_ats(self):
        watched = {wf.ckey("Acme Robotics"): ["greenhouse:acmerobotics"]}
        row = dict(company="Acme Robotics", title="Data Engineer", company_size="SIZE_11_50", ats_source="")
        other = self.fake({"boards/acmerobotics/jobs": {"jobs": [{"title": "Quant Researcher"}]}})
        self.assertEqual(wf.reason(row, watched, other), "")            # watched company, Wellfound-only role
        self.assertEqual(wf.reason(row, watched, self.fake({})), "")    # board did not load: keep
        same = self.fake({"boards/acmerobotics/jobs": {"jobs": [{"title": "Data Engineer"}]}})
        self.assertEqual(wf.reason(row, watched, same), "watched")
        workable = dict(company="Tiny", title="ML Engineer", company_size="SIZE_11_50",
                        ats_source="AtsIntegration::Workable::Listing")
        self.assertEqual(wf.reason(workable, {}, self.fake({})), "")    # watch_boards does not poll Workable
        gh = dict(workable, ats_source="AtsIntegration::Greenhouse::Listing")
        self.assertEqual(wf.reason(gh, {}, self.fake({})), "imported")


class FrontmatterValues(unittest.TestCase):
    def test_newline_and_edge_quotes_roundtrip(self):
        tmp = tempfile.mkdtemp()
        try:
            p = os.path.join(tmp, "j.md")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write("---\ncompany: X\nstatus: found\n---\n\nbody\n")
            vals = {"hold": '"Why us" box empty', "detail": "line1\nline2", "outcome": 'said "no"',
                    "applicants_raw": '"Over 100 applicants"'}
            jobfiles.set_fields(p, vals)
            fm = jobfiles.read(p)
            self.assertEqual(fm["hold"], '"Why us" box empty')
            self.assertEqual(fm["detail"], "line1\nline2")
            self.assertEqual(fm["outcome"], 'said "no"')
            self.assertEqual(fm["applicants_raw"], "Over 100 applicants")   # already-quoted passthrough kept
            self.assertEqual(fm["company"], "X")
            # values that were already safe are written exactly as before
            for v in ("ready_to_fill", "2099-12-11", "a: b", " lead", "x #3", "plain text"):
                old = json.dumps(v, ensure_ascii=False) if re.search(r"[:#;]|^\s|\s$", v) else v
                self.assertEqual(jobfiles._val(v), old)
            self.assertEqual(jobfiles._val('"abc"'), '"abc"')
            self.assertEqual(jobfiles._val(7), 7)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class MergeScored(unittest.TestCase):
    def run_merge(self, parts, var):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        files = []
        for i, txt in enumerate(parts):
            files.append(os.path.join(tmp, "p%d.py" % i))
            with open(files[-1], "w", encoding="utf-8") as f:
                f.write(txt)
        out = os.path.join(tmp, "out.py")
        p = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "merge_scored.py"), out] + files + ["--var", var],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode, os.path.exists(out)

    def test_wrong_var_and_missing_key_fail(self):
        self.assertNotEqual(self.run_merge(["J = [dict(id='1', score=7)]\n"], "B"), (0, True))
        self.assertEqual(self.run_merge(["J = [dict(id='1', score=7)]\n"], "B")[1], False)
        rc, wrote = self.run_merge(["B = [dict(score=7), dict(score=6)]\n"], "B")
        self.assertNotEqual(rc, 0)
        self.assertFalse(wrote)
        self.assertEqual(self.run_merge(["B = [dict(i=0, score=7)]\n", "B = [dict(i=0, score=5), dict(i=1, score=6)]\n"], "B"),
                         (0, True))


if __name__ == "__main__":
    unittest.main()
