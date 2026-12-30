"""cli/ops_for.py: every file and heading it names exists, every ops/ file is reachable, real url shapes reach their
vendor, and hostile input never reaches one by substring."""
import io
import os
import re
import sys
import unittest
from contextlib import redirect_stdout

PIPE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PIPE, "toolkit", "cli"))
import ops_for  # noqa: E402

OPS = os.path.join(PIPE, "ops")


def headings(rel):
    """(level, text) of every markdown heading in a pipeline file, code fences skipped."""
    out, fenced = [], False
    with open(os.path.join(PIPE, rel), encoding="utf-8") as fh:
        for line in fh.read().split("\n"):
            if line.lstrip().startswith("```"):
                fenced = not fenced
            m = None if fenced else re.match(r"(#{1,6}) (.+)$", line)
            if m:
                out.append((len(m.group(1)), m.group(2).strip()))
    return out


def slug(heading):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def targets():
    found = [t for _, _, ts in ops_for.TABLE for t in ts]
    return found + [t for _, ts in ops_for.QUERY_KEYS for t in ts]


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ops_for.main(list(argv))
    return code, buf.getvalue().splitlines()


class Table(unittest.TestCase):
    def test_every_named_heading_exists(self):
        for rel, heading in targets():
            self.assertIn(heading, [h for _, h in headings(rel)], "%s: %s" % (rel, heading))

    def test_every_ops_file_is_reachable(self):
        files = {"ops/" + f for f in os.listdir(OPS) if f.endswith(".md")}
        self.assertEqual({f for f, _ in targets()} | {ops_for.GENERAL}, files)

    def test_every_vendor_heading_in_other_ats_has_a_row(self):
        parents = {"Jobvite and Talemetry", "Other ATSs and portals"}     # only group the headings under them
        vendors = {h for level, h in headings(ops_for.UNKNOWN_FILE) if level > 1} - parents
        self.assertEqual(vendors - {h for f, h in targets() if f == ops_for.UNKNOWN_FILE}, set())

    def test_index_links_every_ops_file(self):
        with open(os.path.join(PIPE, "claude-operations.md"), encoding="utf-8") as fh:
            linked = set(re.findall(r"\]\((ops/[^)#]+)\)", fh.read()))
        self.assertEqual(linked, {"ops/" + f for f in os.listdir(OPS) if f.endswith(".md")})

    def test_no_row_is_hidden_by_an_earlier_one(self):
        for i, (rule, prefix, want) in enumerate(ops_for.TABLE):
            if isinstance(rule, str):
                self.assertEqual(ops_for.lookup("https://" + rule + prefix), want, "row %d: %s" % (i, rule))


class Links(unittest.TestCase):
    def test_links_into_ops_resolve(self):
        ops = ["ops/" + f for f in os.listdir(OPS) if f.endswith(".md")]
        seen = 0
        for page in ops + ["claude-operations.md", "../README.md"]:
            with open(os.path.join(PIPE, page), encoding="utf-8") as fh:
                links = re.findall(r"\]\(([^)\s]+\.md)(?:#([^)\s]+))?\)", fh.read())
            for link, anchor in links:
                path = os.path.normpath(os.path.join(PIPE, os.path.dirname(page), link))
                if os.path.dirname(path) != OPS:
                    continue
                seen += 1
                self.assertTrue(os.path.isfile(path), "%s: %s" % (page, link))
                if anchor:
                    self.assertIn(anchor, [slug(h) for _, h in headings(path)], "%s: %s#%s" % (page, link, anchor))
        self.assertGreater(seen, len(ops))


class Urls(unittest.TestCase):
    CASES = {
        "https://acme.wd5.myworkdayjobs.com/en-US/External/job/Springfield/Engineer_R123": ("workday", "Workday"),
        "https://wd3.myworkdaysite.com/recruiting/acme/External/job/x/Engineer_R1": ("workday", "Workday"),
        "https://boards.greenhouse.io/acme/jobs/1": ("greenhouse", "Greenhouse"),
        "https://job-boards.eu.greenhouse.io/embed/job_app?for=acme&token=1": ("greenhouse", "Greenhouse"),
        "https://grnh.se/abc123": ("greenhouse", "Greenhouse"),
        "https://careers.example.com/openings?gh_jid=12345": ("greenhouse", "Greenhouse"),
        "https://jobs.ashbyhq.com/acme/11111111-2222-3333-4444-555555555555/application": ("ashby", "Ashby"),
        "https://example.com/careers?ashby_jid=11111111-2222-3333-4444-555555555555": ("ashby", "Ashby"),
        "https://jobs.lever.co/acme/abc-def/apply": ("lever", "Lever"),
        "https://acme.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/42": ("oracle", "Oracle Cloud HCM"),
        "https://acme.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX/job/42": ("oracle", "Oracle Cloud HCM"),
        "https://acme.taleo.net/careersection/2/jobdetail.ftl?job=123": ("taleo", "Taleo"),
        "https://jobs.smartrecruiters.com/Acme/7440000000000-engineer": ("smartrecruiters", "SmartRecruiters"),
        "https://www.linkedin.com/jobs/view/1": ("linkedin", "LinkedIn"),
        "linkedin.com/jobs/view/1": ("linkedin", "LinkedIn"),
        "https://careers-acme.icims.com/jobs/1234/engineer/job": ("other-ats", "iCIMS"),
        "https://acme.applytojob.com/apply/AbC123/Engineer": ("other-ats", "JazzHR"),
        "https://jobs.jobvite.com/acme/job/oAbCd123": ("other-ats", "Jobvite (`jobs.jobvite.com`)"),
        "https://apply.talemetry.com/application/1": ("other-ats", "Jobvite Talemetry (`apply.talemetry.com`)"),
        "https://www.paycomonline.net/v4/ats/web.php/portal/ABC/jobs/1": ("other-ats", "Paycom"),
        "https://recruiting.paylocity.com/Recruiting/Jobs/Apply/1": ("other-ats", "Paylocity"),
        "https://myjobs.adp.com/acme/cx/job-details?reqId=1": ("other-ats", "ADP myjobs (`myjobs.adp.com/<company>/cx/...`)"),
        "https://tcs.adp.com/txcs-ui/taxcredits/x": ("other-ats", "ADP WOTC (`tcs.adp.com/txcs-ui/taxcredits/...`)"),
        "https://workforcenow.adp.com/mascsr/default/x.html?cid=a": ("other-ats", "ADP"),
        "https://acme.phenompro.com/us/en/apply?jobSeqNo=A1": ("other-ats", "Phenom"),
        "https://ats.rippling.com/acme/jobs/1": ("other-ats", "Rippling"),
        "https://acme.avature.net/careers/JobDetail/1": ("other-ats", "Avature"),
        "https://acme.eightfold.ai/careers/job/1": ("other-ats", "Eightfold"),
        "https://jobs.dayforcehcm.com/en-US/acme/CANDIDATEPORTAL/jobs/1": ("other-ats", "Dayforce"),
        "https://career4.successfactors.com/career?company=acme": ("other-ats", "SAP SuccessFactors"),
        "https://apply.workable.com/acme/j/ABC123/": ("other-ats", "Workable"),
        "https://acme.clearcompany.com/careers/jobs/1/apply": ("other-ats", "ClearCompany"),
        "https://jobs.gem.com/acme/1": ("other-ats", "Gem"),
        "https://recruiting2.ultipro.com/ACM1000/JobBoard/x": ("other-ats", "UKG / UltiPro"),
        "https://www.amazon.jobs/en/jobs/1/engineer": ("other-ats", "amazon.jobs"),
        "https://acme.zohorecruit.com/jobs/Careers/1": ("other-ats", "Zoho Recruit"),
        "https://wellfound.com/jobs/1": ("discovery-sources", "Wellfound"),
        "https://www.dice.com/job-detail/abc": ("discovery-sources", "Dice"),
        "https://github.com/SimplifyJobs/New-Grad-Positions": ("discovery-sources", "freehire, VC boards, Simplify, and YC"),
        "https://mail.google.com/mail/u/0/": ("services", "Gmail verification codes and links"),
        "HTTPS://JOBS.LEVER.CO:443/acme/1": ("lever", "Lever"),
        "jobs.lever.co:443/acme/1": ("lever", "Lever"),
        '"https://jobs.lever.co./acme/1"': ("lever", "Lever"),
    }

    def test_real_shapes(self):
        for url, (name, heading) in self.CASES.items():
            self.assertEqual(ops_for.lookup(url)[:1], [("ops/%s.md" % name, heading)], url)

    def test_yc_reads_both(self):
        self.assertEqual({f for f, _ in ops_for.lookup("https://www.ycombinator.com/companies/acme/jobs/1")},
                         {"ops/discovery-sources.md", "ops/other-ats.md"})

    def test_hostile_and_unknown_never_reach_a_vendor(self):
        for url in ("https://careers.example.com/jobs/1",
                    "http://acme.greenhouse.io.evil.example/",
                    "https://jobs.lever.co.evil.example/acme",
                    "https://evilicims.com/x",
                    "https://notmyworkdayjobs.com/x",
                    "https://acme.fa.oraclecloud.com.evil.example/",
                    "https://objectstorage.us-ashburn-1.oraclecloud.com/x",
                    "https://zohorecruit.evil.example/",
                    "https://example.com/jobs.ashbyhq.com/acme",
                    "https://example.com/apply?next=https://jobs.lever.co/acme/1",
                    "https://github.com/acme/simplifyjobs/",
                    "javascript:alert(1)",
                    "javascript:jobs.lever.co",
                    "javascript://jobs.lever.co/%0aalert(1)",
                    "data:text/html,jobs.lever.co",
                    "file://jobs.lever.co/x",
                    "https://jobs.lever.co@evil.example/acme",
                    "https://user:pw@jobs.lever.co/acme",
                    "https://evil.example\\.lever.co/",
                    "https://evil.example%2F.lever.co/",
                    "https://jobs.lever.co:abc/",
                    "https://[jobs.lever.co/",
                    "?gh_jid=1",
                    ""):
            self.assertEqual(ops_for.lookup(url), [], url)


class Cli(unittest.TestCase):
    def test_general_first_then_the_vendor(self):
        code, out = run("https://jobs.lever.co/acme/1", "https://careers.example.com/1")
        self.assertEqual(code, 0)
        self.assertEqual(out, ["https://jobs.lever.co/acme/1", "  ops/general.md", "  ops/lever.md: Lever",
                               "https://careers.example.com/1", "  ops/general.md",
                               "  ops/other-ats.md: " + ops_for.UNKNOWN_NOTE])

    def test_control_characters_are_not_echoed(self):
        _, out = run("https://example.com/\x1b]0;x\x07")
        self.assertEqual(out[0], "https://example.com/?]0;x?")

    def test_list_prints_every_target(self):
        code, out = run("--list")
        self.assertEqual(code, 0)
        self.assertEqual(len(out), len(targets()))
        self.assertIn("lever.co  ops/lever.md: Lever", out)

    def test_usage(self):
        for argv in ((), ("--help",), ("--list", "x")):
            code, out = run(*argv)
            self.assertEqual((code, out), (2, [ops_for.USAGE]))


if __name__ == "__main__":
    unittest.main()
