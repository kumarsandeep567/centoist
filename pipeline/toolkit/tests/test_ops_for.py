"""cli/ops_for.py: every file and heading it names exists, every ops/ file is reachable, real url shapes reach their
vendor, hostile input never reaches one by substring, and the line ranges and --show cut out exactly one section."""
import io
import os
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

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


def file_lines(rel):
    with open(os.path.join(PIPE, rel), encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    return lines[:-1] if lines[-1] == "" else lines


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
        "https://github.com/SimplifyJobs": ("discovery-sources", "freehire, VC boards, Simplify, and YC"),
        "//jobs.lever.co/acme/1": ("lever", "Lever"),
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

    def test_query_keys_need_a_public_looking_host(self):
        hosts = ("foo", "localhost", "http://localhost:8000", "https://app.localhost", "https://printer.local",
                 "https://db.internal", "https://box.localdomain", "127.0.0.1", "https://192.168.1.10:8080",
                 "https://127.0.0.1.", "https://2130706433", "https://0x7f.0.0.0x1", "https://[::1]",
                 "https://[::ffff:127.0.0.1]:8080", "https://[2001:db8::1]")
        for host in hosts:
            for key in ("gh_jid", "ashby_jid"):
                url = "%s/jobs?%s=1" % (host, key)
                self.assertEqual(ops_for.lookup(url), [], url)
        for url in ("careers.example.com/?gh_jid=1", "https://acme.xn--p1ai/?ashby_jid=1"):
            self.assertTrue(ops_for.lookup(url), url)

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
                    "https://github.com/simplifyjobs-evil/x",
                    "https://evil-greenhouse.io/x",
                    "https://greenhouse.io.../acme",
                    "//user@jobs.lever.co/acme",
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


FIXTURE = """# Title

## Alpha
alpha text
```bash
# Beta
## not a heading either
```
### Alpha child
child text

---

## Beta
beta text

### Gamma
gamma text"""


class Sections(unittest.TestCase):
    def test_a_section_ends_before_the_next_heading_of_its_level_or_higher(self):
        for tail in ("", "\n"):        # the last heading's section, with and without the final newline
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "x.md"), "w", encoding="utf-8") as fh:
                    fh.write(FIXTURE + tail)
                with mock.patch.object(ops_for, "PIPE", tmp):
                    all_lines = FIXTURE.split("\n")
                    for heading, first, last in (("Alpha", 3, 13), ("Alpha child", 9, 13), ("Beta", 14, 18),
                                                 ("Gamma", 17, 18), ("Title", 1, 18)):
                        self.assertEqual(ops_for.section("x.md", heading),
                                         (first, last, all_lines[first - 1:last]), heading)
                    self.assertIsNone(ops_for.section("x.md", "not a heading either"))
                    self.assertIsNone(ops_for.section("missing.md", "Alpha"))

    def test_every_target_ends_where_the_next_section_starts(self):
        for rel, heading in targets():
            all_lines, heads = file_lines(rel), headings(rel)
            i = [h for _, h in heads].index(heading)
            level = heads[i][0]
            following = ["#" * lv + " " + h for lv, h in heads[i + 1:] if lv <= level]
            first, last, lines = ops_for.section(rel, heading)
            self.assertEqual(lines, all_lines[first - 1:last], (rel, heading))
            self.assertEqual(lines[0], "#" * level + " " + heading)
            if following:
                self.assertEqual(all_lines[last], following[0], (rel, heading))
            else:
                self.assertEqual(last, len(all_lines), (rel, heading))

    def test_the_last_heading_of_a_real_file_runs_to_its_end(self):
        heading = headings(ops_for.UNKNOWN_FILE)[-1][1]
        lines = file_lines(ops_for.UNKNOWN_FILE)
        first, last, got = ops_for.section(ops_for.UNKNOWN_FILE, heading)
        self.assertEqual((last, got), (len(lines), lines[first - 1:]))


def where(rel, heading):
    """The line ops_for prints for a target."""
    first, last, _ = ops_for.section(rel, heading)
    return "  %s:%d-%d: %s" % (rel, first, last, heading)


class Cli(unittest.TestCase):
    def test_general_first_then_the_vendor(self):
        code, out = run("https://jobs.lever.co/acme/1", "https://careers.example.com/1")
        self.assertEqual(code, 0)
        self.assertEqual(out, ["https://jobs.lever.co/acme/1", "  ops/general.md", where("ops/lever.md", "Lever"),
                               "https://careers.example.com/1", "  ops/general.md",
                               "  ops/other-ats.md: " + ops_for.UNKNOWN_NOTE])

    def test_show_prints_the_section_and_never_general(self):
        url = "https://careers-acme.icims.com/jobs/1"
        code, out = run("--show", url)
        self.assertEqual(code, 0)
        body = ops_for.section(ops_for.UNKNOWN_FILE, "iCIMS")[2]
        self.assertEqual(out, [url, "  ops/general.md", where(ops_for.UNKNOWN_FILE, "iCIMS")] + body)
        self.assertEqual(run(url, "--show"), (code, out))
        _, unknown = run("--show", "https://careers.example.com/1")
        self.assertEqual(len(unknown), 3)

    def test_control_characters_are_not_echoed(self):
        _, out = run("https://example.com/\x1b]0;x\x07")
        self.assertEqual(out[0], "https://example.com/?]0;x?")

    def test_list_prints_every_target(self):
        code, out = run("--list")
        self.assertEqual(code, 0)
        self.assertEqual(len(out), len(targets()))
        self.assertIn("lever.co  ops/lever.md: Lever", out)

    def test_usage(self):
        for argv in ((), ("--help",), ("--list", "x"), ("--show",), ("--list", "--show")):
            code, out = run(*argv)
            self.assertEqual((code, out), (2, [ops_for.USAGE]))


if __name__ == "__main__":
    unittest.main()
