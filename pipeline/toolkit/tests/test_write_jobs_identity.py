"""write_jobs.py tests: tracking-param stripping, kept id params, positive posting identity for cross-title
DUP-POSTING, and LinkedIn slug / apply_url id matching. Temp dirs and made-up
companies only; no network, no browser."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import ast
import json
import os
import re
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


def load_funcs(*names):
    """Extract pure helper functions from write_jobs.py without running its top-level CLI."""
    with open(SCRIPT, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    wanted = set(names)
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
    ns = {"re": re}
    exec(compile(ast.Module(nodes, []), SCRIPT, "exec"), ns)
    return ns


def write_job_file(path, company, title, url, apply_url, status="submitted", linkedin_id=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [
        "---",
        "company: %s" % company,
        'title: "%s"' % title,
        "url: %s" % url,
        "apply_url: %s" % apply_url,
    ]
    if linkedin_id:
        lines.append("linkedin_id: %s" % linkedin_id)
    lines += [
        "ats: greenhouse",
        "score: 7",
        "resume: ml",
        "status: %s" % status,
        "---",
        "",
        "## Notes",
        "Prior record.",
        "",
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


class PostingKeyUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ns = load_funcs("posting_key", "has_posting_id", "posting_dup", "linkedin_id_of", "linkedin_dup")
        cls.posting_key = staticmethod(ns["posting_key"])
        cls.posting_dup = staticmethod(ns["posting_dup"])
        cls.has_posting_id = staticmethod(ns["has_posting_id"])
        cls.linkedin_id_of = staticmethod(ns["linkedin_id_of"])
        cls.linkedin_dup = staticmethod(ns["linkedin_dup"])

    def test_tracking_params_stripped_before_numeric_id_extraction(self):
        pk = self.posting_key
        # Greenhouse postings with 7-digit job ids and a longer numeric gh_src must not collide on gh_src
        a = pk("https://boards.greenhouse.io/acme/jobs/7000001?gh_src=1234567890")
        b = pk("https://boards.greenhouse.io/acme/jobs/7000002?gh_src=1234567890")
        self.assertEqual(a, "gh#7000001")
        self.assertEqual(b, "gh#7000002")
        self.assertNotEqual(a, b)

        # Greenhouse postings with 6-digit job ids and an 8-digit gh_src must not take gh_src as the id
        c = pk("https://boards.greenhouse.io/acme/jobs/123456?gh_src=12345678")
        d = pk("https://boards.greenhouse.io/acme/jobs/654321?gh_src=12345678")
        self.assertNotEqual(c, d)
        self.assertNotIn("12345678", c)
        self.assertNotIn("12345678", d)

        # Every listed tracking parameter with an 8-digit value must be ignored
        params = [
            "gh_src", "utm_source", "utm_campaign", "utm_term", "source", "src",
            "ref", "referrer", "lever-source", "lever-origin", "iis", "iisn",
            "trk", "refId", "trackingId",
        ]
        for p in params:
            u = "https://acme.example/careers/open-roles?%s=99887766" % p
            k = pk(u)
            self.assertEqual(k, "acme.example/careers/open-roles", (p, k))

        # ClearCompany UUID url with numeric source= tracking param keeps UUID path instead of host#<source>
        cc = pk("https://acme.clearcompany.com/careers/jobs/a0a0a0a0-b0b0-7c0c-8d0d-e0e0e0e0e008/apply?source=3000120")
        self.assertEqual(cc, "acme.clearcompany.com/careers/jobs/a0a0a0a0-b0b0-7c0c-8d0d-e0e0e0e0e008")

    def test_kept_id_params_and_stable_ordering(self):
        pk = self.posting_key
        self.assertNotEqual(
            pk("https://acme.example/careers/job?job=12345"),
            pk("https://acme.example/careers/job?job=54321"),
        )
        self.assertEqual(pk("https://acme.example/careers/job?job=12345"), "acme.example/careers/job?job=12345")

        for name in ("job", "jid", "req", "reqid", "requisition", "posting", "jobreq", "pid", "jobid", "id"):
            u = "https://acme.example/careers/job?%s=42424&utm_source=linkedin&gh_src=12345678" % name
            self.assertEqual(pk(u), "acme.example/careers/job?%s=42424" % name, name)

        # Stable ordering regardless of query string parameter order
        k1 = pk("https://acme.example/careers/job?req=99&job=12345&utm_medium=social")
        k2 = pk("https://acme.example/careers/job?job=12345&req=99")
        self.assertEqual(k1, k2)
        self.assertEqual(k1, "acme.example/careers/job?job=12345&req=99")

        # Blank kept param does not linger as an empty id
        self.assertEqual(pk("https://acme.example/careers/job?job=&utm_source=li"), "acme.example/careers/job")

    def test_posting_dup_requires_positive_identity(self):
        pk = self.posting_key
        pd = self.posting_dup

        def rec(apply_url, url=""):
            return ("Acme", "Prior Role", "2099-12-01-acme-prior.md", apply_url, url, "submitted", "", "")

        # Bare careers paths / non-id paths never trigger cross-title posting_dup
        non_ids = [
            "https://acme.example/careers/open-roles",
            "https://join.acme.example/global/en",
            "https://acme.example/careers/engineering/roles",
            "https://acme.example/careers/new-grad-2026",
            "https://acme.example/jobs/2026",
            "https://acme.example/careers/software-engineer#apply",
            "https://acme.example/careers/job?job=",
        ]
        for u in non_ids:
            k = pk(u)
            self.assertIsNone(pd(k, [rec(u)]), (u, k))

        # Positive identities DO trigger posting_dup
        positive = [
            "https://boards.greenhouse.io/acme/jobs/7000001",
            # opaque ATS tokens and ids after a jobs segment
            "https://jobs.jobvite.com/acme/job/oXmplJb1",
            "https://acme.applytojob.com/apply/a1b2c3d4e5/Software-Engineer",
            "https://apply.workable.com/acme/j/3F2A9C81D0/",
            "https://careers-acme.icims.com/jobs/1001/job?mode=job&iis=Job%2BBoard",
            "https://jobs.dayforcehcm.com/en-US/acme/CANDIDATEPORTAL/jobs/1002?src=LinkedIn",
            "https://recruiting2.ultipro.com/ACM1001/JobBoard/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e009/OpportunityDetail?opportunityId=a0b0c0d0-1111-2222-3333-444455556666",
            "https://jobs.ashbyhq.com/acme/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e006",
            "https://careers.acme.example/job/98765432",
            "https://acme.example/careers/job?job=12345",
            "https://acme.example/careers/job?req=R-99",
            "https://acme.example/jobs/12345",
            "https://jobs.lever.co/acme/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e00a",
            "https://acme.wd1.myworkdayjobs.com/External/job/Springfield/Software-Engineer_R12345",
            "https://acme.wd1.myworkdayjobs.com/External/job/Springfield/JR-12345",
            "https://acme.wd1.myworkdayjobs.com/External/job/Springfield/Software-Engineer_R-0000001-1",
            "https://acme.wd1.myworkdayjobs.com/External/job/Springfield/Applied-AI-Engineer_10001",
        ]
        for u in positive:
            k = pk(u)
            self.assertIsNotNone(pd(k, [rec(u)]), (u, k))

    def test_linkedin_id_of_slug_and_numeric_forms(self):
        lid = self.linkedin_id_of
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/4100000001/"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/4100000001"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/software-engineer-at-acme-4100000001/"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/software-engineer-at-acme-4100000001?trk=foo"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/swe-2026-at-acme-4100000001/"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/search/?currentJobId=4100000001"), "4100000001")
        self.assertEqual(lid("https://www.linkedin.com/jobs/view/software-engineer-at-acme/"), "")
        self.assertEqual(lid("https://boards.greenhouse.io/acme/jobs/4100000001"), "")

    def test_linkedin_dup_checks_both_url_and_apply_url(self):
        ld = self.linkedin_dup
        rec_apply_only = (
            "Acme", "Backend Engineer", "2099-12-01-acme-backend.md",
            "https://www.linkedin.com/jobs/view/backend-engineer-at-acme-4100000099/",
            "https://acme.example/careers/open-roles",
            "submitted", "", "",
        )
        self.assertEqual(ld("4100000099", [rec_apply_only]), rec_apply_only)

    def test_more_url_shapes(self):
        """More url shapes: Jobvite fragments, tracking-only query ids, Greenhouse embeds, ADP / AppOne / Dover."""
        pk, hp = self.posting_key, self.has_posting_id
        # 4: a LinkedIn word in a tracking param does not blank an ATS key
        self.assertEqual(pk("https://boards.greenhouse.io/acme/jobs/4700000006?utm_source=linkedin.com"), "gh#4700000006")
        self.assertEqual(pk("https://www.linkedin.com/jobs/view/4100000001/"), "")
        # 5: a fragment is dropped, a hash route is kept
        self.assertEqual(pk("https://jobs.jobvite.com/acme/job/oXmplJb1#apply"), pk("https://jobs.jobvite.com/acme/job/oXmplJb1"))
        self.assertTrue(hp(pk("https://jobs.jobvite.com/acme/job/oXmplJb1#apply")))
        self.assertNotEqual(pk("https://acme.example/careers/#/jobs/10011"), pk("https://acme.example/careers/#/jobs/10012"))
        # 6: an unknown numeric param never supplies the id
        self.assertNotEqual(pk("https://boards.greenhouse.io/acme/jobs/7000001?trid=998877665544"),
                            pk("https://boards.greenhouse.io/acme/jobs/7000002?trid=998877665544"))
        self.assertNotEqual(pk("https://app.dover.com/apply/a/a0a0a0a0-b0b0-4700-8d0d-e0e0e0e0e00b?rs=40000001"),
                            pk("https://app.dover.com/apply/b/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e00c?rs=40000001"))
        # ids in known params still count (Greenhouse embed token=, ADP r=, AppOne R_ID=)
        self.assertEqual(pk("https://job-boards.greenhouse.io/embed/job_app?for=acme&token=8000000003"), "gh#8000000003")
        self.assertTrue(hp(pk("https://recruiting.adp.com/srccar/public/RTI.home?r=5000000000506&c=1000001")))
        self.assertTrue(hp(pk("https://www.appone.com/MainInfoReq.asp?Ad=800001&B_ID=91&R_ID=7000009")))
        # 7: JazzHR token, whatever the title slug after it
        a, b = (pk("https://acme.applytojob.com/apply/A1b2C3d4E5/Software-Engineer"),
                pk("https://acme.applytojob.com/apply/A1b2C3d4E5/Backend-Engineer"))
        self.assertEqual(a, b)
        self.assertTrue(hp(a))
        # 17: a word + year landing page is not an id, an opaque token ending in digits is
        for u in ("https://acme.example/careers/grad2026", "https://acme.example/careers/fy2026"):
            self.assertFalse(hp(pk(u)), u)
        self.assertTrue(hp(pk("https://apply.workable.com/j/1A2B3C4D5E")))


class WriteJobsIdentityEndToEndTests(unittest.TestCase):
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
            f.write("J = %r\n" % [
                dict(id=i, company=c, title=t, ats="greenhouse", score=7, resume="ml", why="w", gaps="g")
                for i, c, t, _ in rows
            ])
        r = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", SCRIPT, self.work, scored, "--run", "test", "--out", self.out, "--dry"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_gh_src_does_not_collapse_two_greenhouse_postings(self):
        write_job_file(
            os.path.join(self.out, "2099-12-01-acme-ml.md"),
            "Acme", "ML Engineer",
            "https://www.linkedin.com/jobs/view/4300000001/",
            "https://boards.greenhouse.io/acme/jobs/7000001?gh_src=9876543210",
        )
        out = self.run_rows([(
            "4300000002", "Acme", "Platform Engineer",
            go("https://boards.greenhouse.io/acme/jobs/7000002?gh_src=9876543210"),
        )])
        self.assertNotIn("DUP-POSTING", out)
        self.assertIn("ready_to_fill 7", out)

    def test_job_query_param_distinguishes_short_ids_and_matches_same_id(self):
        write_job_file(
            os.path.join(self.out, "2099-12-01-acme-swe.md"),
            "Acme", "Software Engineer",
            "https://www.linkedin.com/jobs/view/4300000010/",
            "https://acme.example/careers/job?job=12345",
        )
        out = self.run_rows([
            # Different 5-digit job= id, same title -> NEW POSTING, not DUP / DUP-POSTING
            ("4300000011", "Acme", "Software Engineer", go("https://acme.example/careers/job?job=54321")),
            # Same 5-digit job= id, different title -> DUP-POSTING (positive identity via kept param)
            ("4300000012", "Acme", "Backend Engineer", go("https://acme.example/careers/job?job=12345&utm_source=li")),
        ])
        self.assertIn("NEW POSTING, same title as 2099-12-01-acme-swe.md", out)
        self.assertIn("DUP-POSTING Acme | Backend Engineer -> 2099-12-01-acme-swe.md", out)

    def test_bare_careers_path_skips_cross_title_dup_posting_but_keeps_same_title_dup(self):
        write_job_file(
            os.path.join(self.out, "2099-12-01-acme-swe.md"),
            "Acme", "Software Engineer",
            "https://www.linkedin.com/jobs/view/4300000020/",
            "https://acme.example/careers/open-roles",
        )
        out = self.run_rows([
            # Different title on same bare careers path -> must NOT be dropped as DUP-POSTING
            ("4300000021", "Acme", "Data Engineer", go("https://acme.example/careers/open-roles")),
            # Same company + title on same bare careers path -> still caught by same-title DUP
            ("4300000022", "Acme", "Software Engineer", go("https://acme.example/careers/open-roles")),
        ])
        self.assertNotIn("DUP-POSTING", out)
        self.assertIn("ready_to_fill 7", out)
        self.assertIn("DUP Acme | Software Engineer -> 2099-12-01-acme-swe.md", out)

    def test_linkedin_slug_in_url_and_apply_url_triggers_dup_posting(self):
        write_job_file(
            os.path.join(self.out, "2099-12-01-acme-slug-url.md"),
            "Acme", "Software Engineer",
            "https://www.linkedin.com/jobs/view/software-engineer-at-acme-4300000031/",
            "https://acme.example/careers/open-roles",
        )
        write_job_file(
            os.path.join(self.out, "2099-12-01-beta-slug-apply.md"),
            "Beta", "Systems Engineer",
            "https://beta.example/careers/open-roles",
            "https://www.linkedin.com/jobs/view/systems-engineer-at-beta-4300000032/",
        )
        out = self.run_rows([
            ("4300000031", "Acme", "Platform Engineer", None),
            ("4300000032", "Beta", "ML Engineer", None),
        ])
        self.assertIn("DUP-POSTING Acme | Platform Engineer -> 2099-12-01-acme-slug-url.md (same LinkedIn id 4300000031)", out)
        self.assertIn("DUP-POSTING Beta | ML Engineer -> 2099-12-01-beta-slug-apply.md (same LinkedIn id 4300000032)", out)
        self.assertNotIn("ready_to_fill", out)


if __name__ == "__main__":
    unittest.main()
