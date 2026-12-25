"""ats_from_url / ats_fix / fix_ats and set_status.py on submit: ats: linkedin becomes the vendor named by the apply
url's host. set_status runs in-process with resume_archive and answers_log stubbed and
jobfiles.place kept in the temp folder, and open() refuses any private file, so no test reads ../form-answers.json."""
import builtins
import io
import os
import runpy
import shutil
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import jobfiles

PRIVATE = ("form-answers", "answers-private", "answers.md")
_real_open = builtins.open


def _guarded_open(file, *a, **k):
    if isinstance(file, (str, os.PathLike)) and any(p in os.fspath(file).replace("\\", "/") for p in PRIVATE):
        raise AssertionError("test touched a private file: %s" % file)
    return _real_open(file, *a, **k)


class AtsFromUrlTest(unittest.TestCase):
    def test_known_hosts(self):
        cases = {
            "https://jobs.jobvite.com/acme/job/oAbCd123?__jvst=Job%20Board": "jobvite",
            "https://app.jazz.co/apply/job/Zz9Yy8Xx7W": "jazzhr",
            "https://acme.applytojob.com/apply/AbC123/Engineer": "jazzhr",
            "https://acme.wd5.myworkdayjobs.com/en-US/Careers/job/Springfield/Eng_R1": "workday",
            "https://wd3.myworkdaysite.com/recruiting/acme/Careers/job/x": "workday",
            "https://jobs.ashbyhq.com/acme/11111111-2222-3333-4444-555555555555": "ashby",
            "https://boards.greenhouse.io/acme/jobs/123": "greenhouse",
            "https://job-boards.greenhouse.io/acme/jobs/123?gh_src=li": "greenhouse",
            "https://jobs.lever.co/acme/abc-def": "lever",
            "https://apply.workable.com/acme/j/ABC123/": "workable",
            "https://jobs.smartrecruiters.com/Acme/7440000000000-engineer": "smartrecruiters",
            "https://careers-acme.icims.com/jobs/1234/engineer/job": "icims",
            "https://ats.rippling.com/acme/jobs/1": "rippling",
            "HTTPS://JOBS.LEVER.CO/acme/1": "lever",
            '"https://jobs.lever.co/acme/1"': "lever",
            "https://jobs.lever.co:443/acme/1": "lever",
        }
        for url, vendor in cases.items():
            self.assertEqual(jobfiles.ats_from_url(url), vendor, url)

    def test_host_only_never_substring(self):
        for url in ("https://careers.example.com/apply?next=https://jobs.lever.co/acme/1",
                    "https://example.com/jobs.ashbyhq.com/acme",
                    "https://notmyworkdayjobs.com/x",
                    "https://jobs.lever.co.evil.example/acme",
                    "https://evilicims.com/x",
                    "https://www.linkedin.com/jobs/view/123?src=boards.greenhouse.io"):
            self.assertIsNone(jobfiles.ats_from_url(url), url)

    def test_unknown_or_not_url(self):
        for url in ("", None, "Easy Apply", "mailto:jobs@example.com", "jobs.lever.co/acme/1",
                    "https://careers.example.com/job/1", "https://www.linkedin.com/jobs/view/1",
                    "https://acme.bamboohr.com/careers/1", "https://emp.jobylon.com/jobs/1"):
            self.assertIsNone(jobfiles.ats_from_url(url), url)

    def test_new_vendors_count_as_ats_channel(self):
        self.assertIn("jobvite", jobfiles._ATS_VENDORS)
        self.assertIn("jazzhr", jobfiles._ATS_VENDORS)
        self.assertEqual(jobfiles.channel({"ats": "jobvite"}), "ats")
        self.assertEqual(jobfiles.channel({"ats": "jazzhr"}), "ats")
        for vendor in set(jobfiles._ATS_HOSTS.values()) | {v for _, v in jobfiles._ATS_HOST_SUFFIXES}:
            self.assertIn(vendor, jobfiles._ATS_VENDORS)


class AtsFixTest(unittest.TestCase):
    def test_only_linkedin_is_rewritten(self):
        url = "https://jobs.jobvite.com/acme/job/x1"
        self.assertEqual(jobfiles.ats_fix({"ats": "linkedin", "apply_url": url}), ("linkedin", "jobvite"))
        self.assertEqual(jobfiles.ats_fix({"ats": '"linkedin"', "apply_url": url}), ("linkedin", "jobvite"))
        self.assertIsNone(jobfiles.ats_fix({"ats": "other", "apply_url": url}))
        self.assertIsNone(jobfiles.ats_fix({"ats": "greenhouse", "apply_url": url}))
        self.assertIsNone(jobfiles.ats_fix({"ats": "", "apply_url": url}))
        self.assertIsNone(jobfiles.ats_fix({"ats": "linkedin", "apply_url": "https://careers.example.com/1"}))
        self.assertIsNone(jobfiles.ats_fix({"ats": "linkedin", "apply_url": ""}))


def body(ats, apply_url, status="ready_to_fill"):
    return ("---\ncompany: Acme\ntitle: Software Engineer\nurl: https://www.linkedin.com/jobs/view/1\n"
            "apply_url: %s\nats: %s\nscore: 7\nresume: backend\nstatus: %s\n---\n\n## Notes\n\n"
            "## Job description\nBuild things.\n" % (apply_url, ats, status))


class SetStatusTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def run_cli(self, text, *args):
        path = os.path.join(self.dir, "2099-01-01-acme-selftest.md")
        with _real_open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        stubs = {
            "resume_archive": types.SimpleNamespace(record_submit=lambda fn, p=None: (None, "stub")),
            "answers_log": types.SimpleNamespace(write_block=lambda fn: False),
        }
        out = io.StringIO()
        with mock.patch.dict(sys.modules, stubs), \
                mock.patch.object(jobfiles, "place", lambda p, today=None: p), \
                mock.patch("builtins.open", _guarded_open), \
                mock.patch.object(sys, "argv", ["set_status.py", path] + list(args)), \
                redirect_stdout(out):
            runpy.run_path(os.path.join(TK, "cli", "set_status.py"), run_name="__main__")
        return jobfiles.read(path), out.getvalue()

    def test_submitted_rewrites_linkedin_to_vendor(self):
        fm, out = self.run_cli(body("linkedin", "https://jobs.jobvite.com/acme/job/oX1?src=li"),
                               "submitted", "2099-01-01: SUBMITTED selftest", "--date", "2099-01-01")
        self.assertEqual(fm["ats"], "jobvite")
        self.assertEqual(fm["channel"], "ats")
        self.assertIn("ats: linkedin -> jobvite", out)

    def test_workday_subdomain(self):
        fm, _ = self.run_cli(body("linkedin", "https://acme.wd5.myworkdayjobs.com/Careers/job/x"),
                             "submitted", "2099-01-01: SUBMITTED selftest")
        self.assertEqual(fm["ats"], "workday")

    def test_unknown_host_left_alone(self):
        fm, out = self.run_cli(body("linkedin", "https://careers.example.com/job/1"),
                               "submitted", "2099-01-01: SUBMITTED selftest")
        self.assertEqual(fm["ats"], "linkedin")
        self.assertEqual(fm["channel"], "ats")
        self.assertNotIn("ats: linkedin ->", out)

    def test_linkedin_url_stays_easy_apply(self):
        fm, _ = self.run_cli(body("linkedin", "https://www.linkedin.com/jobs/view/1"),
                             "submitted", "2099-01-01: SUBMITTED selftest")
        self.assertEqual(fm["ats"], "linkedin")
        self.assertEqual(fm["channel"], "easy_apply")

    def test_easy_apply_channel_keeps_linkedin(self):
        fm, _ = self.run_cli(body("linkedin", "https://jobs.ashbyhq.com/acme/1"),
                             "submitted", "2099-01-01: SUBMITTED selftest", "--channel", "easy_apply")
        self.assertEqual(fm["ats"], "linkedin")
        self.assertEqual(fm["channel"], "easy_apply")

    def test_other_ats_untouched(self):
        fm, _ = self.run_cli(body("other", "https://jobs.lever.co/acme/1"),
                             "submitted", "2099-01-01: SUBMITTED selftest")
        self.assertEqual(fm["ats"], "other")

    def test_not_on_other_statuses(self):
        fm, _ = self.run_cli(body("linkedin", "https://jobs.lever.co/acme/1"),
                             "ready_for_review", "2099-01-01: held selftest", "--hold", "essay draft")
        self.assertEqual(fm["ats"], "linkedin")


class AtsReportTest(unittest.TestCase):
    def test_report_counts_by_vendor(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        files = {
            "a.md": body("linkedin", "https://jobs.lever.co/acme/1"),
            "parked/b.md": body("linkedin", "https://boards.greenhouse.io/acme/jobs/2"),
            "closed/applied/c.md": body("linkedin", "https://jobs.lever.co/acme/3"),
            "d.md": body("linkedin", "https://www.linkedin.com/jobs/view/4"),
            "e.md": body("other", "https://jobs.lever.co/acme/5"),
        }
        for rel, text in files.items():
            p = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with _real_open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        before = {rel: _real_open(os.path.join(root, *rel.split("/")), encoding="utf-8").read() for rel in files}
        self.assertEqual(jobfiles.ats_report(root=root), {"lever": 2, "greenhouse": 1})
        for rel, text in before.items():   # read-only
            self.assertEqual(_real_open(os.path.join(root, *rel.split("/")), encoding="utf-8").read(), text)


if __name__ == "__main__":
    unittest.main()
