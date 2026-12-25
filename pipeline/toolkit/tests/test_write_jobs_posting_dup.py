"""write_jobs.py: a LinkedIn row whose employer posting is already on file is a duplicate whatever its title.
Runs the script on a temp --out tree with made-up rows."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(TK, "cli", "write_jobs.py")


def go(url):
    return "https://www.linkedin.com/safety/go?url=" + urllib.parse.quote(url, safe="")


def job_file(path, company, title, url, apply_url):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write('---\ncompany: %s\ntitle: "%s"\nurl: %s\napply_url: %s\nats: greenhouse\nstatus: submitted\n---\n'
                % (company, title, url, apply_url))


class WriteJobsPostingDup(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.out = os.path.join(self.d, "jobs")
        self.work = os.path.join(self.d, "work")
        os.makedirs(self.out)
        os.makedirs(self.work)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_rows(self, rows):
        """rows = [(id, company, title, apply href or None)]: returns stdout of a --dry run."""
        with open(os.path.join(self.work, "cards.json"), "w", encoding="utf-8") as f:
            json.dump({i: {"lines": ["Springfield, IL"]} for i, *_ in rows}, f)
        with open(os.path.join(self.work, "jds.json"), "w", encoding="utf-8") as f:
            json.dump({i: {"jd": "Build things.", "head": "", "ap": [{"href": h}] if h else []}
                       for i, _, _, h in rows}, f)
        scored = os.path.join(self.work, "scored.py")
        with open(scored, "w", encoding="utf-8") as f:
            f.write("J = %r\n" % [dict(id=i, company=c, title=t, ats="greenhouse", score=7, resume="ml", why="w",
                                       gaps="g") for i, c, t, _ in rows])
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", SCRIPT, self.work, scored, "--run", "test",
                            "--out", self.out, "--dry"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_same_posting_other_title_is_dup_posting(self):
        job_file(os.path.join(self.out, "closed", "applied", "2099-10-05-acmeninja-platform-team-alpha.md"), "AcmeNinja",
                 "Solutions Engineer (Team Alpha)", "https://www.linkedin.com/jobs/view/4100000001/",
                 "https://boards.greenhouse.io/acmeninja/jobs/4700000006")
        out = self.run_rows([("4100000002", "AcmeNinja", "Solutions Engineer - Entry Level",
                              go("https://job-boards.greenhouse.io/acmeninja/jobs/4700000006?gh_src=LinkedIn"))])
        self.assertIn("DUP-POSTING AcmeNinja | Solutions Engineer - Entry Level -> "
                      "2099-10-05-acmeninja-platform-team-alpha.md (same employer posting gh#4700000006)", out)
        self.assertNotIn("ready_to_fill", out)

    def test_company_page_gh_jid_matches_board_url_on_url_field(self):
        job_file(os.path.join(self.out, "2099-12-01-acme-swe.md"), "Acme", "Software Engineer",
                 "https://boards.greenhouse.io/acme/jobs/7000001234", "")
        out = self.run_rows([("4100000003", "Acme", "Backend Engineer",
                              go("https://acme.com/careers/job?gh_jid=7000001234&utm_source=linkedin"))])
        self.assertIn("DUP-POSTING Acme | Backend Engineer", out)

    def test_same_title_different_posting_still_written(self):
        job_file(os.path.join(self.out, "2099-12-01-acme-swe.md"), "Acme", "Software Engineer",
                 "https://www.linkedin.com/jobs/view/4100000004/",
                 "https://boards.greenhouse.io/acme/jobs/7000000001")
        out = self.run_rows([("4100000005", "Acme", "Software Engineer",
                              go("https://boards.greenhouse.io/acme/jobs/7000000002"))])
        self.assertNotIn("DUP", out)
        self.assertIn("NEW POSTING, same title as 2099-12-01-acme-swe.md", out)
        self.assertIn("ready_to_fill 7", out)

    def test_linkedin_urls_never_match_by_posting_key(self):
        job_file(os.path.join(self.out, "2099-12-01-acme-swe.md"), "Acme", "Software Engineer",
                 "https://www.linkedin.com/jobs/view/4100000006/", "https://www.linkedin.com/jobs/view/4100000006/")
        out = self.run_rows([("4100000009", "Acme", "ML Engineer", None)])   # no off-site apply: linkedin url (a different LinkedIn id; the same id is DUP-POSTING)
        self.assertNotIn("DUP", out)
        self.assertIn("ready_to_fill 7", out)

    def test_ashby_jid_company_page(self):
        a, b = "a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e006", "a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e007"
        job_file(os.path.join(self.out, "2099-12-01-acme-robotics.md"), "Acme", "Robotics Engineer",
                 "https://jobs.ashbyhq.com/acme/" + b, "https://jobs.ashbyhq.com/acme/" + b)
        out = self.run_rows([
            # another posting on the same company listing page: not a duplicate (the page path alone is no posting)
            ("4100000010", "Acme", "Automation Engineer",
             go("https://www.acme.com/careers/joblistings?ashby_jid=%s&utm_source=jobwrapping" % a)),
            # the filed Ashby posting reached through the company page
            ("4100000011", "Acme", "Platform Engineer",
             go("https://www.acme.com/careers/joblistings?ashby_jid=%s&utm_source=jobwrapping" % b))])
        self.assertIn("ready_to_fill 7", out)
        self.assertNotIn("DUP-POSTING Acme | Automation Engineer", out)
        self.assertIn("DUP-POSTING Acme | Platform Engineer -> 2099-12-01-acme-robotics.md "
                      "(same employer posting ashby#%s)" % b, out)

    def test_board_root_is_not_a_posting(self):
        job_file(os.path.join(self.out, "2099-12-01-acme-swe.md"), "Acme", "Software Engineer",
                 "https://www.linkedin.com/jobs/view/4100000007/", "https://jobs.ashbyhq.com/acme")
        out = self.run_rows([("4100000008", "Acme", "Data Engineer", go("https://jobs.ashbyhq.com/acme"))])
        self.assertNotIn("DUP", out)
        self.assertIn("ready_to_fill 7", out)


if __name__ == "__main__":
    unittest.main()
