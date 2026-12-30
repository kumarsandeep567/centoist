"""Hold by default (toolkit/submit_policy.py, run/approve.py, cli/approve.py, core.control_guard): no final submit click
without the user's approval unless settings.json says exactly "submit": "auto". An approval is bound to the tab the
finished form was on (its CDP target id) and the host at approval; a page that shows another posting is refused.
Behavior, not presence: every bypass the reviews found is a stubbed browser run that must end with zero clicks or
keystrokes, and the approved paths must still click. CONTROL_JS itself runs in node against a small fake DOM
(control_fakedom.js) when node is on PATH. Offline: the fixture profile, temp job files, every browser helper stubbed;
every company, url and answer is made up."""
import ast
import datetime
import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
sys.path.insert(0, os.path.join(TK, "cli"))
import approve  # noqa: E402
import jobfiles  # noqa: E402
import submit_policy as sp  # noqa: E402

UTC = datetime.timezone.utc
NAME = "2099-12-28-northwind-analytics-backend-engineer.md"
OTHER = "2099-12-28-contoso-platform-engineer.md"
JOB_URL = "https://job-boards.greenhouse.io/northwind/jobs/4012345"
WD_URL = "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote/Backend-Engineer_R0012345"
OR_URL = "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45678"
PH = "https://northwind.phenompro.com/apply?jobSeqNo=NW12345&step=1&stepname=personalInformation"
ROUTE = "https://northwind.example/careers/#/jobs/10011"
SHARED = "https://wd5.myworkdaysite.com/en/recruiting/northwind/Careers/job/Remote/SWE_R1"
TALEO = "https://northwind.taleo.net/careersection/1/jobapply.ftl"
EMPLOYER = "https://northwind.example/careers?gh_jid=4012345"
EMBED = "https://job-boards.greenhouse.io/embed/job_app?for=northwind&token=4012345"
AMAZON = "https://www.amazon.jobs/en/jobs/2841234/sde"
ACCOUNT = "https://account.amazon.jobs/en-US/applicant/jobs/2841234/apply"
CMS = "https://careers.northwind.example/jobs/123"
TM = "https://apply.talemetry.com/application/11111111-2222-3333-4444-555555555555"
WFN = "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html"
TENANT_FORMS = [
    ("https://jobs.dayforcehcm.com/en-US/northwind/CANDIDATEPORTAL", "https://jobs.dayforcehcm.com/en-US/"),
    ("https://www.paycomonline.net/v4/ats/web.php/portal/northwind", "https://www.paycomonline.net/v4/ats/web.php/portal/"),
    ("https://app.dover.com/apply/northwind", "https://app.dover.com/apply/"),
    ("https://www.comeet.co/jobs/northwind", "https://www.comeet.co/jobs/"),
    ("https://www.comeet.com/jobs/northwind", "https://www.comeet.com/jobs/"),
    (WFN + "?cid=northwind", WFN),
    ("https://northwind.keka.com/careers/applyjob", "https://keka.com/careers/applyjob"),
    ("https://northwind.zohorecruit.com/jobs/Careers", "https://www.zohorecruit.com/jobs/Careers"),
    ("https://northwind.careers.hibob.com/jobs", "https://careers.hibob.com/jobs"),
    ("https://northwind.inforcloudsuite.com/hcm", "https://inforcloudsuite.com/hcm"),
    ("https://northwind.teamtailor.com/jobs", "https://teamtailor.com/jobs"),
]
PH_JOB = "https://northwind.phenompro.com/us/en/job/R12345/Backend-Engineer"
PH_FORM = "https://northwind.phenompro.com/us/en/apply?jobSeqNo=NWUSR12345EXTERNALENUS"
GH_SLUG = EMPLOYER.replace("careers?", "careers/jobs/backend-engineer-2?")
MIXED = JOB_URL.replace("4012345", "4999999") + "?gh_jid=4012345"
CONFLICTS = [(PH, PH.split("&")[0].replace("NW12345", "NW12346") + "&step=5&stepname=summary"),
             (ROUTE, ROUTE.replace("10011", "10012")), (SHARED, SHARED.replace("northwind", "contoso")),
             (JOB_URL, MIXED), (EMPLOYER, EMBED.replace("4012345", "4999999"))]
TAB, TAB2 = "TAB-AAAA-1111", "TAB-BBBB-2222"
NOW = datetime.datetime(2099, 12, 28, 10, 0, 0, tzinfo=UTC)
SUBMIT = {"label": "Submit application", "tag": "button", "type": "submit", "in_form": True, "form_filled": 5,
          "page_filled": 5, "page_files": 1}
NEXT = {"label": "Next", "tag": "button", "type": "button", "in_form": True, "form_filled": 5, "page_filled": 5,
        "page_files": 0}


def job_text(status="ready_for_review", url=JOB_URL, apply_url="", extra=""):
    return ("---\ncompany: Northwind Analytics\ntitle: Backend Engineer\nurl: %s\napply_url: %s\nstatus: %s\n%s---\n\n"
            "## Notes\n\n## Job description\nBuild services.\n" % (url, apply_url, status, extra))


class _Settings:
    """Write the fixture profile's settings.json "submit" key for one test (None = absent), isolate the approvals
    store, and give each test a temp folder for job files."""

    def set_submit(self, value):
        path = profile.PROFILE / "settings.json"
        original = path.read_bytes()
        self.addCleanup(path.write_bytes, original)
        data = json.loads(original)
        data.pop("submit", None)
        if value is not None:
            data["submit"] = value
        path.write_text(json.dumps(data), encoding="utf-8")

    def isolate(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.approvals = Path(self.tmp) / "submit-approvals.json"
        p = mock.patch.object(sp, "APPROVALS", self.approvals)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {sp.ENV: "", "JOB": ""})
        p.start()
        self.addCleanup(p.stop)

    def job(self, name=NAME, **kw):
        """A job file in the temp folder (its full path is what guard() and approve() take)."""
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(job_text(**kw))
        return path


class Mode(_Settings, unittest.TestCase):
    def setUp(self):
        self.isolate()

    def test_hold_is_the_default(self):
        for value in (None, "", "hold", "HOLD", "yes", "true", "submit", ["auto"], {"auto": True}, 1):
            self.set_submit(value)
            self.assertEqual(sp.mode(), "hold", value)

    def test_only_the_literal_auto_opts_in(self):
        self.set_submit("auto")
        self.assertEqual(sp.mode(), "auto")
        for value in ("Auto", "AUTO", " auto", "auto ", " AUTO "):
            self.set_submit(value)
            self.assertEqual(sp.mode(), "hold", repr(value))

    def test_environment_only_tightens(self):
        self.set_submit("auto")
        with mock.patch.dict(os.environ, {sp.ENV: "hold"}):          # the hold-all run option
            self.assertEqual(sp.mode(), "hold-all")
        self.set_submit("hold")
        with mock.patch.dict(os.environ, {sp.ENV: "auto"}):          # never turns auto on
            self.assertEqual(sp.mode(), "hold")

    def test_example_settings_document_the_key(self):
        example = json.loads((Path(profile.EXAMPLE_PROFILE) / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(example.get("submit"), "hold")
        self.assertIn("submit", example["_doc"])


class PersistentHold(_Settings, unittest.TestCase):
    def setUp(self):
        self.isolate()
        self.set_submit("auto")
        self.root = Path(self.tmp) / "private"
        self.marker = self.root / "hold-all.json"
        self.enterContext(mock.patch.object(sp, "HOLD_ALL", self.marker))

    def cli(self, *args, root=None, script="hold_all.py"):
        env = dict(os.environ, CENTOIST_PROFILE=str(root or self.root))
        return subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", os.path.join(TK, "cli", script), *args],
                              env=env, capture_output=True, encoding="utf-8")

    def test_persists_across_processes_and_obeys_both_switches(self):
        self.assertEqual(sp.mode(), "auto")
        result = self.cli("on", "--words", "Pause for review")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("hold-all is on", result.stdout)
        record = json.loads(self.marker.read_text(encoding="utf-8"))
        self.assertIsNotNone(sp._when(record))
        self.assertEqual(record["words"], "Pause for review")
        self.assertEqual(sp.mode(), "hold-all")
        for script, args in (("hold_all.py", ["status"]), ("setup_check.py", [])):
            output = self.cli(*args, script=script).stdout
            self.assertIn("hold-all is on", output)
            self.assertNotIn(record["words"], output)
        with mock.patch.dict(os.environ, {sp.ENV: "hold"}):
            self.assertEqual(sp.mode(), "hold-all")
            self.assertIn("hold-all.json", sp.hold_all_status())
            self.assertIn(sp.ENV, sp.hold_all_status())
            self.assertIn("hold-all is on", self.cli("off").stdout)
            self.assertFalse(self.marker.exists())
            self.assertEqual(sp.mode(), "hold-all")
        self.assertIn("hold-all is off", self.cli("status").stdout)
        self.assertEqual(sp.mode(), "auto")

    def test_file_blocks_live_approval_and_final_control(self):
        self.set_submit("hold")
        job = self.job()
        sp.approve(job, "Send this one", TAB, JOB_URL, now=NOW)
        self.assertIn(NAME, sp.guard(JOB_URL, job, TAB, now=NOW))
        sp.set_hold_all(True)
        for setting in ("hold", "auto"):
            self.set_submit(setting)
            with self.assertRaisesRegex(sp.Refused, "hold-all.json"):
                sp.guard(JOB_URL, job, TAB, now=NOW)
            with self.assertRaisesRegex(sp.Refused, "hold-all.json"):
                sp.decide(SUBMIT)

    def test_damaged_marker_only_tightens(self):
        self.root.mkdir()
        for raw in ("{", "[]", '{"date":"bad"}', '{"submit":"auto"}', "false"):
            self.marker.write_text(raw, encoding="utf-8")
            self.assertEqual(sp.mode(), "hold-all")
            self.assertIn("malformed", sp.hold_all_status())
        self.set_submit("hold")
        self.assertEqual(sp.mode(), "hold-all")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError):
            self.assertEqual(sp.mode(), "hold-all")
            self.assertIn("unreadable", sp.hold_all_status())
        self.assertIn("hold-all is off", self.cli("off").stdout)
        self.assertEqual(sp.mode(), "hold")

    def test_sample_profile_refused(self):
        result = self.cli("on", root=profile.EXAMPLE_PROFILE)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ProfilePathError", result.stderr)


class PostingIds(unittest.TestCase):
    """posting_ids(): known positions only. Locations, career sites, tenants and tracking keys never count."""

    def test_known_positions(self):
        cases = {
            PH_FORM: {"seq:nwusr12345externalenus"},
            GH_SLUG: {"4012345"},
            GH_SLUG + "&jobid=5512345": {"4012345"},
            TM: {"11111111-2222-3333-4444-555555555555"},
            WD_URL: {"r0012345"},
            WD_URL + "/apply/applyManually": {"r0012345"},
            "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote-US-1/Backend-Engineer_R0012345": {"r0012345"},
            "https://northwind.wd1.myworkdayjobs.com/en-US/Northwind_Careers_1/job/USA-NY-New-York-10001/SWE_JR-12345/apply":
                {"jr-12345"},
            "https://northwind.wd5.myworkdayjobs.com/en-US/External/userHome?session=12345678": set(),
            JOB_URL: {"4012345"},
            JOB_URL + "?gh_src=a1b2c3d4e5f&utm_source=12345678": {"4012345"},
            "https://job-boards.greenhouse.io/embed/job_app?for=northwind&token=4012345": {"4012345"},
            "https://www.northwind.example/careers?gh_jid=4012345": {"4012345"},
            "https://www.northwind.example/careers?token=4012345": set(),           # token only on Greenhouse embed
            OR_URL + "/apply/section/3": {"45678"},
            "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/Careers_2026/job/12": {"12"},
            OR_URL + "/apply/section/3?token=1234567890": {"45678"},
            "https://northwind.taleo.net/careersection/external_101/jobapply.ftl?job=260001&lang=en": {"260001"},
            "https://jobs.smartrecruiters.com/Northwind/744000012345678-backend-engineer": {"744000012345678"},
            "https://www.jobs.smartrecruiters.com/Northwind/744000012345678-backend-engineer": {"744000012345678"},
            "https://jobs.smartrecruiters.com/oneclick-ui/company/Northwind/publication/"
            "11111111-2222-3333-4444-555555555555": {"pub:11111111-2222-3333-4444-555555555555"},
            "https://www.northwind.example/careers?ashby_jid=11111111-2222-3333-4444-555555555555":
                {"11111111-2222-3333-4444-555555555555"},
            "https://recruiting.ultipro.com/NOR1000/JobBoard/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e003/OpportunityDetail"
            "?opportunityId=0a1b2c3d-1111-2222-3333-444455556666": {"0a1b2c3d-1111-2222-3333-444455556666"},
            "https://applytojob.com/apply/AbC123/Backend-Engineer": {"abc123"},
            "https://www.linkedin.com/jobs/view/4012345678/": {"4012345678"},
            "https://careers.northwind.example/n/0012345678": set(),                # no marker: not a posting id
        }
        for url, want in cases.items():
            self.assertEqual(sp.posting_ids(url), want, url)

    def test_conflict_is_by_kind(self):
        self.assertEqual(sp.id_conflict({"4999999", "4012345"}, {"4012345"}), ["4999999"])
        self.assertEqual(sp.id_conflict({"pub:1111"}, {"744000012345678"}), [])
        self.assertEqual(sp.id_conflict(set(), {"4012345"}), [])
        self.assertEqual(sp.id_conflict({"4012345"}, set()), [])


class Guard(_Settings, unittest.TestCase):
    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.path = self.job()

    def refused(self, *args, **kw):
        kw.setdefault("now", NOW)
        with self.assertRaises(sp.Refused) as e:
            sp.guard(*args, **kw)
        msg = str(e.exception)
        self.assertIsInstance(e.exception, SystemExit)               # the harness prints one line, no traceback
        self.assertNotIn("\n", msg)
        self.assertTrue(msg.startswith("SUBMIT HOLD: "), msg)
        return msg

    def ok(self, page, job=None, tab=TAB, **kw):
        kw.setdefault("now", NOW)
        r = sp.guard(page, job, tab=tab, **kw)
        self.assertTrue(r.startswith("approved: "), r)
        return r

    def approve(self, url=JOB_URL, tab=TAB, path=None, **kw):
        kw.setdefault("now", NOW)
        return sp.approve(path or self.path, "yes, submit the Northwind one", tab, url, **kw)

    def test_auto_needs_no_approval_but_never_resends(self):
        self.set_submit("auto")
        self.assertEqual(sp.guard("https://example.com/apply", NAME, now=NOW), "auto")
        self.assertEqual(sp.guard("https://example.com/apply", self.path, now=NOW), "auto")
        self.job(status="submitted")
        self.assertIn("already submitted", self.refused("https://example.com/apply", self.path))

    def test_hold_without_approval_refuses_and_says_what_to_do(self):
        msg = self.refused(JOB_URL, self.path, tab=TAB)
        self.assertIn("no approval recorded for " + NAME, msg)
        self.assertIn("run/approve.py", msg)
        self.assertIn("SUB=", msg)
        self.assertNotIn('"submit": "auto"', msg)

    def test_same_tab_same_host_passes_path_changes(self):
        self.approve()
        self.ok(JOB_URL, self.path)
        self.ok(JOB_URL + "/confirmation?code=1", self.path)
        self.ok(JOB_URL)                                              # the one approval bound to this tab

    def test_other_tab_refused(self):
        self.approve()
        for job in (self.path, None):
            self.refused(JOB_URL, job, tab=TAB2)
            self.refused(JOB_URL, job, tab=None)                      # the tab id could not be read
        self.assertIn("not the tab the form was approved on", self.refused(JOB_URL, self.path, tab=TAB2))

    def test_other_host_refused(self):
        self.approve()
        for page in ("https://other.example/jobs/4012345", "https://boards.greenhouse.io/northwind/jobs/4012345",
                     "https://www.job-boards.greenhouse.io/northwind/jobs/4012345"):
            self.assertIn("re-approve on the form's tab", self.refused(page, self.path, tab=TAB))

    def test_conflicting_posting_refused(self):
        cases = [
            (WD_URL, "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote/Backend-Engineer_R0099999/apply"),
            ("https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote-US-1/Backend-Engineer_R0012345",
             "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote-US-1/Backend-Engineer_R0099999/apply"),
            ("https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote/SWE_R1234",
             "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Remote/SWE_R9999"),
            ("https://northwind.wd1.myworkdayjobs.com/en-US/Northwind_Careers_1/job/Remote/SWE_JR-12345",
             "https://northwind.wd1.myworkdayjobs.com/en-US/Northwind_Careers_1/job/Remote/SWE_JR-99999/apply"),
            (JOB_URL, "https://job-boards.greenhouse.io/northwind/jobs/4999999?gh_jid=4012345"),
            ("https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/12",
             "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/34/apply/section/1"),
            ("https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/Careers_2026/job/45678",
             "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/Careers_2026/job/99999/apply/section/3"),
            ("https://northwind.taleo.net/careersection/external_101/jobdetail.ftl?job=1",
             "https://northwind.taleo.net/careersection/external_101/jobapply.ftl?job=2"),
            ("https://www.northwind.example/careers?ashby_jid=11111111-2222-3333-4444-555555555555",
             "https://www.northwind.example/careers?ashby_jid=99999999-2222-3333-4444-555555555555"),
            ("https://recruiting.ultipro.com/NOR1000/JobBoard/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e003/OpportunityDetail"
             "?opportunityId=0a1b2c3d-1111-2222-3333-444455556666",
             "https://recruiting.ultipro.com/NOR1000/JobBoard/a0a0a0a0-b0b0-4c0c-8d0d-e0e0e0e0e003/OpportunityDetail"
             "?opportunityId=0a1b2c3d-9999-2222-3333-444455556666"),
        ]
        for approved, page in cases:
            self.approve(approved)
            for job in (self.path, None):
                self.assertIn("another posting", self.refused(page, job, tab=TAB), page)

    def test_id_less_steps_on_the_same_tab_pass(self):
        self.approve(WD_URL + "/apply/applyManually")
        self.ok("https://northwind.wd5.myworkdayjobs.com/en-US/External/userHome?session=12345678", self.path)
        self.approve(OR_URL + "/apply/section/1")
        self.ok(OR_URL + "/apply/section/4", self.path)
        self.ok(OR_URL + "/apply/section/4?token=1234567890", self.path)   # a session token is not a posting id
        self.ok("https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/my-profile", self.path)

    def test_shared_tenant_required_at_approval_and_send(self):
        for form, missing in TENANT_FORMS:
            with self.subTest(form=form):
                self.assertEqual(sp.board(form)[1], "northwind")
                self.assertIsNone(sp.board(missing)[1])
                self.assertFalse(sp.posting_ids(form))
                self.approve(form)
                step = form + ("&" if "?" in form else "?") + "step=review"
                sp.approval_source({"url": form}, step)
                self.ok(step)
                for changed in (form.replace("northwind", "contoso"), missing):
                    for left, right in ((form, changed), (changed, form)):
                        reason = ("URL shape not recognized" if missing in (left, right) else
                                  r"\(tenant \w+\).*tab names .*\(tenant \w+\)")
                        with self.assertRaisesRegex(ValueError, reason):
                            sp.approval_source({"url": left}, right)
                    reason = ("tenant changed or cannot be verified" if sp.board(form)[0] == sp.board(changed)[0]
                              else "this tab is now on")
                    self.assertIn(reason, self.refused(changed, tab=TAB))

    def test_unreadable_tenant_cannot_use_matching_id(self):
        form = WFN + "?jobId=123&cid=northwind"
        self.approve(form)
        for cid in ("", "%20", "%2F", "northwind&cid=contoso", "northwind&cid="):
            self.assertIn("tenant changed or cannot be verified", self.refused(form.replace("northwind", cid), tab=TAB))
        self.approve(EMBED)
        self.assertIn("tenant changed or cannot be verified", self.refused(EMBED.replace("for=northwind&", ""), tab=TAB))

    def test_shared_site_without_tenants_needs_positive_id(self):
        for form in (TM, "https://recruiting.paylocity.com/Recruiting/Jobs/Apply/123",
                     "https://app.jazz.co/apply/job/Nw123"):
            with self.subTest(form=form):
                self.approve(form)
                self.ok(form + "?step=review")
                alias = form.replace("https://", "https://www.")
                self.assertTrue(sp.tenant_conflict(form, alias))
                self.assertIn("this tab is now on", self.refused(alias, tab=TAB))
                missing = form.rsplit("/", 1)[0] + "/"
                self.assertIn("site-wide posting ID changed or is missing", self.refused(missing, tab=TAB))
                with self.assertRaisesRegex(ValueError, "URL shape not recognized"):
                    sp.approval_source({"url": missing}, missing + "review")

    def test_paylocity_details_and_jazzhr_tokens(self):
        root = "https://recruiting.paylocity.com/Recruiting/Jobs/"
        for source, form, posting in [
            (root + "Details/1234567", root + "Apply/1234567", "1234567"),
            ("https://app.jazz.co/apply/job/AbCdEfGhIj", "https://app.jazz.co/apply/AbCdEfGhIj", "AbCdEfGhIj"),
        ]:
            with self.subTest(form=form):
                for url in (source, form):
                    self.assertEqual(sp.posting_ids(url), {posting})
                for extra in ({}, {"form_url": form}):
                    sp.approval_source({"url": source, **extra}, form)
                self.approve(source)
                self.ok(form)
                other = form.replace(posting, "9876543" if posting.isdigit() else posting.lower())
                with self.assertRaisesRegex(ValueError, "url names " + posting + ".*tab names " + other.split("/")[-1]):
                    sp.approval_source({"url": source}, other)
                self.assertIn("site-wide posting ID changed", self.refused(other, tab=TAB))

    def test_static_hosts_and_routes_cannot_authorize_another_form(self):
        for left, right in [
            ("recruit.zohorecruit.com/recruit/Apply.na?digest=AAAA", "recruit.zohorecruit.com/recruit/Apply.na?digest=BBBB"),
            ("mingle-portal.inforcloudsuite.com/hcm/a", "mingle-portal.inforcloudsuite.com/hcm/b"),
            ("www.www.keka.com/careers/a", "www.www.keka.com/careers/b"),
            ("careers.hibob.com/jobs/123", "careers.hibob.com/jobs/123/apply"),
            ("careers.teamtailor.com/jobs/123", "careers.teamtailor.com/jobs/123/apply"),
            ("jobs.workable.com/view/abcdef/role-a", "jobs.workable.com/view/zyxwvu/role-b"),
            ("jobs.jobvite.com/careers/job/apply", "jobs.jobvite.com/job/apply"),
            ("jobs.jobvite.com/careers/%20/job/oX1", "jobs.jobvite.com/%20/job/oX1"),
            ("job-boards.greenhouse.io/jobs/123", "job-boards.greenhouse.io/jobs/123/apply"),
            ("myjobs.adp.com/auth/apply", "myjobs.adp.com/auth/cx"),
            ("app.dover.com/apply/a/" + TM.split("/")[-1], "app.dover.com/apply/a/" + TM.split("/")[-1]),
            ("jobs.dayforcehcm.com/unknown/jobs/123", "jobs.dayforcehcm.com/elsewhere/jobs/123"),
            ("jobs.dayforcehcm.com/en-US/CandidatePortal/jobs/123", "jobs.dayforcehcm.com/CandidatePortal/jobs/123"),
            ("jobs.dayforcehcm.com/en-US/a%2Fb/CandidatePortal", "jobs.dayforcehcm.com/en-US/c%2Fd/CandidatePortal"),
            ("www.paycomonline.net/unknown/jobs/123", "www.paycomonline.net/elsewhere/jobs/123"),
        ]:
            a, b = "https://" + left, "https://" + right
            with self.subTest(a=a):
                self.assertIsNone(sp.board(a)[1])
                self.assertIsNone(sp.board(b)[1])
                self.assertFalse(sp._form_handoff(a, b))
                with self.assertRaisesRegex(ValueError, "URL shape not recognized"):
                    sp.approval_source({"url": a, "apply_url": b}, b)
                self.assertTrue(sp.approval_match({"url": a, "form_url": b}, b)[1])
                self.approve(a)  # Simulate a stored approval from before the policy change.
                self.assertIn("tenant changed or cannot be verified", self.refused(b, tab=TAB))

    def test_subdomain_company_and_regional_zoho(self):
        for suffix in ("careers.northwind.teamtailor.com", "careers.northwind.keka.com", "careers.northwind.hibob.com",
                       "northwind.careers.hibob.com", "northwind.zohorecruit.eu", "northwind.zohorecruit.in"):
            with self.subTest(suffix=suffix):
                form = "https://" + suffix + "/jobs/123"
                other = form.replace("northwind", "contoso")
                self.assertEqual(sp.board(form.upper())[1], "northwind")
                sp.approval_source({"url": form}, form + "/apply")
                with self.assertRaisesRegex(ValueError, r"\(tenant northwind\).*tab names .*\(tenant contoso\)"):
                    sp.approval_source({"url": form}, other)
                self.approve(form)
                self.ok(form + "/apply")
                self.assertIn("this tab is now on", self.refused(other, tab=TAB))

    def test_alternate_tenant_routes_with_matching_ids(self):
        day = "https://jobs.dayforcehcm.com/"
        pc = "https://www.paycomonline.net/v4/ats/web.php/"
        for form in (
            day + "northwind/CANDIDATEPORTAL/jobs/1002/apply",
            "https://US232.DAYFORCEHCM.COM/CandidatePortal/en-US/northwind/Posting/View/123",
            "https://us58.dayforcehcm.com/CandidatePortal/northwind/Posting/View/1234",
            pc + "jobs/ViewJobDetails?job=300001&clientkey=northwind",
            WFN.replace("//", "//www.") + "?jobId=9001&cid=northwind",
            WFN + "?jobId=9001&client=northwind",
            "https://recruiting.adp.com/srccar/public/RTI.home?r=123&c=northwind",
            "https://ats.rippling.com/en-gb/northwind/jobs/" + TM.split("/")[-1],
        ):
            with self.subTest(form=form):
                self.assertEqual(sp.board(form)[1], "northwind")
                self.assertTrue(sp.posting_ids(form))
                other = form.replace("northwind", "contoso")
                encoded = form.replace("northwind", "%4EORTHWIND")
                sp.approval_source({"url": form}, encoded)
                self.approve(form)
                self.ok(encoded)
                with self.assertRaisesRegex(ValueError, r"\(tenant northwind\).*tab names .*\(tenant contoso\)"):
                    sp.approval_source({"url": form, "form_url": other}, other)
                self.assertIn("tenant changed or cannot be verified", self.refused(other, tab=TAB))
        for left, right in (
            (day + "northwind/CANDIDATEPORTAL/jobs/1002", day + "en-US/northwind/CANDIDATEPORTAL/jobs/1002/apply"),
            (pc + "jobs/ViewJobDetails?job=300001&clientkey=AAA111", pc + "portal/AAA111/jobs/300001/apply"),
            (WFN + "?jobId=9001&client=northwind", WFN + "?jobId=9001&cid=northwind"),
        ):
            with self.subTest(left=left):
                sp.approval_source({"url": left}, right)
                self.approve(left)
                self.ok(right)

    def test_ambiguous_tenant_is_not_an_id_only_route(self):
        for url in (WFN + "?cid=a1&cid=b2&jobId=9001", WFN + "?cid=nw&client=lark&client=lark&jobId=86721",
                    WFN + "?cid=nw&cid=nw&client=lark&jobId=86721",
                    "https://www.paycomonline.net/portal/a1/jobs/9001?clientkey=b2",
                    "https://career4.successfactors.com/career?company=&career_job_req_id=9001",
                    "https://recruiting.paylocity.com/unknown?jobId=9001"):
            with self.subTest(url=url):
                self.assertIsNone(sp.board(url)[1])
                with self.assertRaisesRegex(ValueError, "URL shape not recognized"):
                    sp.approval_source({"url": url}, url)
                self.approve(url)
                reason = "site-wide posting ID changed" if "paylocity" in url else "tenant changed or cannot be verified"
                self.assertIn(reason, self.refused(url.replace("a1", "c3").replace("b2", "d4"), tab=TAB))

    def test_company_routes_and_locales(self):
        uid = "a1bf9d3e-123a-416c-b2c5-ff773dcb0ca8"
        for route in (
            "northwind.fa.oraclecloud.com/hcmUI/en/sites/CX_8/job/86721/apply/section/2",
            "jobs.ashbyhq.com/northwind%20Labs/" + uid + "/application#/review",
            "jobs.talemetry.com/northwind/jobs/86721",
            "jobs.dayforcehcm.com/en-US/northwind/SKYCAREERS/jobs/86721",
            "jobs.dayforcehcm.com/zh-Hant-TW/northwind/CandidatePortal/jobs/86721",
            "us83.dayforcehcm.com/CandidatePortal/zh-Hans/northwind/Posting/View/86721",
            "us83.dayforcehcm.com/CandidatePortal/zh-Hant-TW/northwind/Posting/View/86721",
            "jobs.dayforcehcm.com/en-US/hp/CandidatePortal/jobs/86721",
            "us83.dayforcehcm.com/CandidatePortal/hp/Posting/View/86721",
            "jobs.dayforcehcm.com/hp/CandidatePortal/en-US/jobs/86721",
            "phx2.tbe.taleo.net/phx2/ats/careers/requisition.jsp?org=northwind&cws=37&rid=86721&source=sky&gns=lark",
            "jobs.dover.com/northwind/" + uid,
            "northwind.na.teamtailor.com/jobs/86721",
            "northwind.us-west.paycomonline.net/jobs/86721",
            "apply.clearcompany.com/northwind?jobId=86721",
            "chp.tbe.taleo.net/career/application?org=northwind&jobId=86721",
            "workforcenow.adp.com/mascsr/default?client=sky&cid=northwind&jobId=86721",
            "jobs.lever.co/northwind/" + uid + "/apply#/step/2",
        ):
            with self.subTest(route=route):
                form = "https://" + route
                slug = "hp" if "/hp/" in route else "northwind"
                tenant = "northwind labs" if "%20" in route else slug
                self.assertEqual(sp.board(form)[1], tenant)
                other = form.replace(slug, "contoso")
                source = form.partition("#")[0]
                for extra in ({}, {"form_url": form}):
                    self.assertEqual(sp.approval_match({"url": source, **extra}, form), (None, False))
                    with self.assertRaisesRegex(ValueError, r"tenant .*tenant contoso"):
                        sp.approval_source({"url": source, **extra}, other)
                self.approve(source)
                self.ok(form)
                reason = "tenant changed" if sp.board(other)[0] == sp.board(form)[0] else "this tab is now on"
                self.assertIn(reason, self.refused(other, tab=TAB))

    def test_site_wide_routes_with_suffixes(self):
        uid = "f3ebc7b0-1855-4d03-8cc1-acb4ce96afef"
        pay = "https://recruiting.paylocity.com/Recruiting/Jobs/"
        jazz = "https://app.jazz.co/apply/"
        tm = "https://apply.talemetry.com/application/" + uid
        gh = "https://boards.greenhouse.io/embed/job_app?token=86721"
        for source, form, posting, other in [
            (pay + "Details/86721/Analyst", pay + "Apply/86721/Sky-Labs/Analyst%2FLead?source=Sky#/step2", "86721", "86722"),
            (pay.replace("//", "//2000") + "Details/86721", pay.replace("//", "//2000") + "Apply/86721#/step2",
             "86721", "86722"),
            (jazz + "job/SkYvAn", jazz + "SkYvAn/Data-Analyst", "SkYvAn", "skyvan"),
            (tm, tm + "/step/2", uid, uid.replace("f3eb", "f4eb")),
            (gh, gh + "&source=sky", "86721", "86722"),
            ("https://job-boards.greenhouse.io/northwind/jobs/86721", gh, "86721", "86722"),
        ]:
            with self.subTest(form=form):
                self.assertEqual(sp.posting_ids(form), {posting})
                changed = form.replace(posting, other)
                for extra in ({}, {"form_url": form}):
                    self.assertFalse(sp.approval_match({"url": source, **extra}, form)[1])
                    with self.assertRaisesRegex(ValueError, posting + ".*tab names " + other):
                        sp.approval_source({"url": source, **extra}, changed)
                self.approve(form)
                self.ok(form.partition("#")[0] + "#/review")
                self.assertIn("posting ID changed", self.refused(changed, tab=TAB))

    def test_shared_fragments_supply_no_evidence(self):
        for url in (
            WFN + "#/?cid=northwind&jobId=86721",
            "https://jobs.lever.co/#/northwind/86721",
            "https://recruiting.paylocity.com/#/Recruiting/Jobs/Apply/86721",
            "https://boards.greenhouse.io/embed/job_app#/?token=86721",
            "https://career8.successfactors.com/talentcommunity/apply/86721#/?company=northwind",
        ):
            with self.subTest(url=url):
                base = url.partition("#")[0]
                self.assertIsNone(sp.board(url)[1])
                self.assertIsNone(sp._route_id(*sp._split(url)))
                # The hash route's id is read, but only as conflict evidence: never a posting id, tenant or route.
                self.assertEqual(sp.posting_ids(url), sp.posting_ids(base))
                self.assertLessEqual(sp.fragment_ids(url), {"86721"})
                if "jobId" in url or "Apply" in url:
                    self.assertEqual(sp.fragment_ids(url), {"86721"})
                with self.assertRaisesRegex(ValueError, "URL shape not recognized"):
                    sp.approval_source({"url": url}, url)
                with self.assertRaisesRegex(ValueError, "URL shape not recognized"):
                    sp.approval_source({"url": base}, base)
        self.assertEqual(sp.posting_ids("https://northwind.example/#!/jobs/86721"), {"86721"})
        self.assertEqual(sp.fragment_ids("https://northwind.example/#!/jobs/86721"), set())

    def test_shared_hash_route_ids_only_refuse(self):
        careers = "https://northwind.bamboohr.com/careers"
        # At approval: a hash route id that differs from the job file's (or the tab's own) refuses.
        self.assertEqual(sp.sweep_verdict({"url": careers + "#/jobs/86721"}, careers + "#/jobs/86721"), "ok")
        self.assertRegex(sp.sweep_verdict({"url": careers + "#/jobs/86721"}, careers + "#/jobs/86722"),
                         "url names 86721.*tab names 86722")
        self.assertRegex(sp.sweep_verdict({"url": careers + "?jobId=86721"}, careers + "?jobId=86721#/jobs/86722"),
                         "hash route names posting 86722, not 86721")
        wfn = WFN + "?cid=northwind&jobId=86721"
        self.assertEqual(sp.sweep_verdict({"url": wfn}, wfn + "#/?cid=contoso&jobId=86721"), "ok")
        self.assertRegex(sp.sweep_verdict({"url": wfn}, wfn + "#/?jobId=86722"), "86722")
        # A fragment cannot rescue a pin either.
        form = "https://jobs.dayforcehcm.com/express/start"
        self.assertRegex(sp.sweep_verdict({"url": form + "#/jobs/86721", "form_url": form}, form + "#/jobs/86722"),
                         "url names 86721.*tab names 86722")
        # At send: the same tab moving to another posting of the same company refuses; SPA steps still pass.
        self.approve(careers + "#/jobs/111")
        for step in ("#/jobs/111", "#/jobs/111/apply", "#/step/2", "#/review", ""):
            self.ok(careers + step)
        self.assertIn("another posting (222)", self.refused(careers + "#/jobs/222", tab=TAB))
        self.assertIn("another posting (222)", self.refused(careers + "?jobId=222", tab=TAB))
        sp.clear(self.path)
        self.approve(careers)
        self.ok(careers + "#/jobs/222")  # nothing to compare: the approval named no posting
        sp.clear(self.path)
        self.approve(wfn)
        self.ok(wfn + "#/step/2")
        self.assertIn("another posting (86722)", self.refused(wfn + "#/?jobId=86722", tab=TAB))
        sp.clear(self.path)
        # The round-2 spoof routes still supply nothing that passes.
        for url in (WFN + "#/?company=northwind&jobId=86721", WFN + "#/?cid=northwind&jobId=86721",
                    "https://recruiting.paylocity.com/#/Recruiting/Jobs/Apply/86721"):
            with self.subTest(url=url):
                self.assertIn("URL shape not recognized", sp.sweep_verdict({"url": url}, url))

    def test_round4_route_fixes(self):
        embed = "https://app.greenhouse.io/embed/job_app?for=northwind&token=4411"
        self.assertEqual(sp.board(embed), ("app.greenhouse.io", "northwind"))
        self.assertEqual(sp.sweep_verdict({"url": "https://job-boards.greenhouse.io/northwind/jobs/4411"}, embed), "ok")
        self.assertRegex(sp.sweep_verdict({"url": "https://job-boards.greenhouse.io/contoso/jobs/4411"}, embed),
                         "tenant contoso.*tenant northwind")
        token = "https://boards.greenhouse.io/embed/job_app?token=4411"
        self.assertEqual(sp.sweep_verdict({"url": token}, token.replace("boards.", "app.")), "ok")
        self.assertRegex(sp.sweep_verdict({"url": token}, token.replace("boards.", "app.").replace("4411", "4412")),
                         "4411.*tab names 4412")
        for url in ("https://tbe.taleo.net/ats/a", "https://careers.tbe.taleo.net/ats/a",
                    "https://jobs.dayforcehcm.com/en/CandidatePortal/apply",
                    "https://jobs.dayforcehcm.com/CandidatePortal/en/Posting/View/123",
                    "https://jobs.dayforcehcm.com/en-US/sites/northwind/jobs/123"):
            with self.subTest(url=url):
                self.assertIsNone(sp.board(url)[1])
        self.assertEqual(sp.board("https://careers.tbe.taleo.net/ats/a?org=NORTHWIND")[1], "northwind")
        self.assertEqual(sp.board("https://jobs.dayforcehcm.com/en-US/hp/CandidatePortal/jobs/1")[1], "hp")
        tbe = "https://www.phx2.tbe.taleo.net/phx2/ats/careers/apply.jsp?org=NORTHWIND&rid=4411"
        self.assertEqual((sp.board(tbe)[1], sp.posting_ids(tbe)), ("northwind", {"4411"}))
        self.assertEqual(sp.posting_ids("https://www.jobs.talemetry.com/northwind/jobs/4411"), {"tm:4411"})
        uid = "a1bf9d3e-123a-416c-b2c5-ff773dcb0ca8"
        form = "https://apply.talemetry.com/application/" + uid
        self.assertEqual(sp.sweep_verdict({"url": "https://www.jobs.talemetry.com/northwind/jobs/4411", "form_url": form},
                                          form + "/step/2"), "ok")

    def test_more_static_routes_and_non_ascii_tenants(self):
        for route in (
            "olivia.paradox.ai", "hrmdirect.clearcompany.com", "pcs.eightfold.ai", "my.isolvedhire.com",
            "candidate.zohorecruit.com", "external.icims.com", "boards.greenhouse.io/confirmation",
            "jobs.lever.co/thanks", "jobs.ashbyhq.com/candidate", "jobs.smartrecruiters.com/confirmation",
            "jobs.jobvite.com/careers/signin", "jobs.jobvite.com/%E2%84%AAite/job/Sky86721",
            "workforcenow.adp.com/mascsr?cid=%E2%84%AAite", "\u212aite.keka.com/jobs",
            *("app.dover.com/apply/" + c + "/a1bf9d3e-123a-416c-b2c5-ff773dcb0ca8" for c in "abc"),
        ):
            with self.subTest(route=route):
                url = "https://" + route
                self.assertIsNone(sp.board(url)[1])
                self.assertIn("URL shape not recognized", sp.sweep_verdict({"url": url}, url))

    def test_sweep_verdict_only_checks_approval_urls(self):
        wrong = JOB_URL.replace("northwind", "contoso")
        fields = {"url": JOB_URL}
        with mock.patch.object(sp, "mode", side_effect=AssertionError), mock.patch.object(sp, "load", side_effect=AssertionError):
            self.assertEqual(sp.sweep_verdict(fields, JOB_URL), "ok")
            with self.assertRaisesRegex(ValueError, "tenant contoso") as err:
                sp.approval_source(fields, wrong)
            self.assertEqual(sp.sweep_verdict(fields, wrong), str(err.exception))
            self.assertIn("could not be read", sp.sweep_verdict(fields, "invalid"))
        self.assertEqual(fields, {"url": JOB_URL})
        self.assertFalse(self.approvals.exists())

    def test_tenant_tokens_are_not_posting_ids(self):
        for form in ("https://app.dover.com/apply/northwind2", "https://www.comeet.co/jobs/123.456",
                     "https://www.comeet.com/jobs/123.456"):
            self.assertFalse(sp.posting_ids(form), form)
            self.assertEqual(sp.posting_ids(form + "/" + TM.split("/")[-1]), sp.posting_ids(TM))

    def test_smartrecruiters_oneclick_form(self):
        form = ("https://jobs.smartrecruiters.com/oneclick-ui/company/Northwind/publication/"
                "11111111-2222-3333-4444-555555555555")
        self.approve(form)
        self.ok(form + "/screening", self.path)
        self.assertIn("another posting", self.refused(form.replace("555555555555", "999999999999"), self.path, tab=TAB))

    def test_hold_all_refuses_even_with_an_approval(self):
        self.approve()
        for settings in (None, "auto"):
            self.set_submit(settings)
            with mock.patch.dict(os.environ, {sp.ENV: "hold"}):
                for job in (self.path, None):
                    msg = self.refused(JOB_URL, job, tab=TAB)
                    self.assertIn("hold-all is on", msg)
                    self.assertIn("without CENTOIST_SUBMIT", msg)
                with self.assertRaises(sp.Refused):
                    sp.infer(TAB, now=NOW)

    def test_inference_needs_exactly_one_usable_approval_on_the_tab(self):
        other = self.job(OTHER, url="https://contoso.example/jobs/7000001")
        self.approve()
        self.approve("https://contoso.example/jobs/7000001", tab=TAB2, path=other)
        self.assertIn(NAME, self.ok(JOB_URL, tab=TAB))
        self.assertIn(OTHER, self.ok("https://contoso.example/jobs/7000001", tab=TAB2))
        self.assertEqual(sp.infer(TAB, now=NOW), self.path)
        self.assertIn("no approval is bound", self.refused(JOB_URL, tab="TAB-NONE"))
        # Simulate a legacy store containing two approvals on the same tab.
        data = sp.load()
        data[OTHER]["tab"] = TAB
        self.approvals.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("pass JOB=", self.refused(JOB_URL, tab=TAB))
        self.job(OTHER, status="submitted", url="https://contoso.example/jobs/7000001")
        self.assertIn(NAME, self.ok(JOB_URL, tab=TAB))                 # a closed job's record no longer counts
        with open(other, "w", encoding="utf-8") as f:
            f.write("")
        self.assertIn(NAME, self.ok(JOB_URL, tab=TAB))                 # nor an empty job file's
        os.remove(other)
        self.assertIn(NAME, self.ok(JOB_URL, tab=TAB))                 # nor a missing one's

    def test_window_is_zero_to_under_24_hours(self):
        self.approve()
        self.ok(JOB_URL, self.path, now=NOW)
        self.ok(JOB_URL, self.path, now=NOW + datetime.timedelta(hours=23, minutes=59))
        self.assertIn("expired", self.refused(JOB_URL, self.path, tab=TAB, now=NOW + datetime.timedelta(hours=24)))
        self.assertIn("future", self.refused(JOB_URL, self.path, tab=TAB, now=NOW - datetime.timedelta(minutes=1)))

    def test_bad_dates_never_count_and_never_raise(self):
        base = {"words": "go", "tab": TAB, "url": JOB_URL, "host": "job-boards.greenhouse.io", "ids": ["4012345"]}
        for date in ((NOW + datetime.timedelta(hours=3)).isoformat(), NOW.replace(tzinfo=None).isoformat(), "soon",
                     "0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00", None, 7):
            self.approvals.write_text(json.dumps({NAME: dict(base, date=date)}), encoding="utf-8")
            self.refused(JOB_URL, self.path, tab=TAB)
            self.refused(JOB_URL, tab=TAB)
            self.assertIsNotNone(sp.age_problem({"date": date}, NOW))
            out = io.StringIO()
            with redirect_stdout(out):
                approve.main(["--list"])
            self.assertIn(NAME, out.getvalue())

    def test_damaged_neighbours_do_not_break_a_valid_record(self):
        self.approve()
        data = json.loads(self.approvals.read_text(encoding="utf-8"))
        data["a.md"] = {"date": "2099-12-28T05:00:00-05:00", "words": "go", "tab": TAB2, "url": "https://x.example/j",
                        "host": "x.example", "ids": []}
        data["b.md"] = {"date": "2099-12-28T10:00:00", "words": "go", "tab": TAB, "url": JOB_URL,
                        "host": "job-boards.greenhouse.io"}                                     # naive: malformed
        data["c.md"] = {"date": NOW.isoformat(), "words": "go", "tab": TAB, "url": "not a url", "host": "x"}
        data["d.md"] = {"date": NOW.isoformat(), "words": "go", "tab": 7, "url": JOB_URL, "host": "job-boards.greenhouse.io"}
        data["e.md"] = "not a record"
        data["f.md"] = {"date": NOW.isoformat(), "words": "go", "urls": [JOB_URL]}                 # an old url-bound record
        self.approvals.write_text(json.dumps(data), encoding="utf-8")
        self.ok(JOB_URL, self.path)
        self.ok(JOB_URL)                                              # the only usable record bound to this tab
        self.assertTrue(sp.valid(data["a.md"], NOW))                  # an offset is a valid UTC instant

    def test_job_file_must_be_usable_at_use_time(self):
        self.approve()
        for status in ("submitted", "rejected", "skipped", "interviewing"):
            self.job(status=status)
            self.assertIn("already " + status, self.refused(JOB_URL, self.path, tab=TAB))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("")
        self.assertIn("no status", self.refused(JOB_URL, self.path, tab=TAB))
        with open(self.path, "wb") as f:
            f.write(b"\xff\xfe\x00not utf-8")
        self.assertIn("could not be read", self.refused(JOB_URL, self.path, tab=TAB))
        os.remove(self.path)
        self.assertIn("not found", self.refused(JOB_URL, self.path, tab=TAB))

    def test_one_approval_is_one_job(self):
        self.approve()
        other = self.job(OTHER)
        self.assertIn("no approval recorded for " + OTHER, self.refused(JOB_URL, other, tab=TAB))

    def test_unreadable_page_url_refused(self):
        self.approve()
        for page in ("", None, "about:blank", "not a url"):
            self.assertIn("could not be read", self.refused(page, self.path, tab=TAB))

    def test_clear(self):
        self.approve()
        self.assertIsNotNone(sp.clear("jobs/closed/applied/" + NAME))
        self.assertIsNone(sp.clear(NAME))
        self.refused(JOB_URL, self.path, tab=TAB)

    def test_approve_needs_words_tab_and_url(self):
        for words, tab, url in (("", TAB, JOB_URL), ("go", "", JOB_URL), ("go", None, JOB_URL), ("go", TAB, ""),
                                ("go", TAB, "about:blank")):
            with self.assertRaises(ValueError):
                sp.approve(self.path, words, tab, url)
        self.assertFalse(self.approvals.exists())


class Store(_Settings, unittest.TestCase):
    def setUp(self):
        self.isolate()

    def test_overlapping_approve_and_clear_never_undo_each_other(self):
        sp.approve(OTHER, "go", TAB2, "https://jobs.example.org/jobs/7000001")
        real = sp.load
        reading = threading.Event()

        def slow_load(path=None):
            data = real(path)
            if threading.current_thread().name == "approver":
                reading.set()
                time.sleep(0.3)                                       # the clear arrives while this read is held
            return data
        with mock.patch.object(sp, "load", slow_load):
            t = threading.Thread(target=lambda: sp.approve(NAME, "submit it", TAB, JOB_URL), name="approver")
            t.start()
            self.assertTrue(reading.wait(5))
            sp.clear(OTHER)
            t.join(10)
        data = sp.load()
        self.assertIn(NAME, data)
        self.assertNotIn(OTHER, data)                                 # the cleared record did not come back

    def test_unique_temp_names_and_no_leftovers(self):
        names = []
        real = tempfile.mkstemp

        def spy(*a, **k):
            fd, p = real(*a, **k)
            names.append(p)
            return fd, p
        with mock.patch.object(tempfile, "mkstemp", spy):
            sp.approve(NAME, "go", TAB, JOB_URL)
            sp.approve(OTHER, "go", TAB2, JOB_URL)
        self.assertEqual(len(set(names)), 2)
        self.assertEqual([p for p in os.listdir(self.tmp) if p.endswith((".tmp", ".lock"))], [])

    def test_stale_lock_is_taken_over(self):
        lock = self.approvals.with_name(self.approvals.name + ".lock")
        lock.write_text("1", encoding="utf-8")
        old = time.time() - sp.LOCK_STALE - 5
        os.utime(lock, (old, old))
        sp.approve(NAME, "go", TAB, JOB_URL)
        self.assertIn(NAME, sp.load())


class ApproveCli(_Settings, unittest.TestCase):
    """cli/approve.py: the shared approve / revoke logic run/approve.py uses, plus --list and --revoke."""

    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.path = os.path.join(self.tmp, NAME)

    def write(self, path=None, **kw):
        with open(path or self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write(job_text(**kw))

    def main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(jobfiles, "find", lambda p, root=None: p):
            code = approve.main(list(argv))
        return out.getvalue(), code

    def run_approve(self, words="send it", tab=TAB, url=JOB_URL, path=None):
        """What run/approve.py does after reading the tab: approve(), then report()."""
        path = path or self.path
        with mock.patch.object(jobfiles, "find", lambda p, root=None: p):
            rec, notes = approve.approve(path, words, tab, url)
            return rec, "\n".join(approve.report(path, rec, notes))

    def test_records_words_date_tab_url_and_ids(self):
        self.write(apply_url=WD_URL)
        rec, out = self.run_approve("Yes, send it", url=WD_URL + "/apply/applyManually")
        data = json.loads(self.approvals.read_text(encoding="utf-8"))[NAME]
        self.assertEqual((data["words"], data["tab"], data["host"], data["ids"]),
                         ("Yes, send it", TAB, "northwind.wd5.myworkdayjobs.com", ["r0012345"]))
        self.assertIsNotNone(datetime.datetime.fromisoformat(data["date"]).tzinfo)
        self.assertTrue(out.startswith("approved: "), out)
        self.assertTrue(sp.guard(WD_URL + "/apply/applyManually", self.path, tab=TAB))

    def test_report_says_when_the_approval_is_pinned(self):
        form = "https://jobs.dayforcehcm.com/express/start"
        self.write(extra="form_url: %s\n" % form)
        rec, out = self.run_approve(url=form)
        self.assertTrue(rec["pinned"])
        self.assertIn("pinned to this exact form URL", out)
        self.write()
        rec, out = self.run_approve()
        self.assertNotIn("pinned", out)

    def test_refusals(self):
        self.write()
        for words in ("", "   "):
            with self.assertRaises(SystemExit):
                approve.approve(self.path, words, TAB, JOB_URL)
        for status in ("submitted", "skipped", "rejected"):
            self.write(status=status)
            with self.assertRaises(SystemExit) as e:
                approve.approve(self.path, "submit it", TAB, JOB_URL)
            self.assertIn(status, str(e.exception))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("")
        with self.assertRaises(SystemExit):
            approve.approve(self.path, "submit it", TAB, JOB_URL)
        self.write()
        for tab, url in ((None, JOB_URL), ("", JOB_URL), (TAB, ""), (TAB, "about:blank")):
            with self.assertRaises(SystemExit):
                approve.approve(self.path, "submit it", tab, url)
        with self.assertRaises(SystemExit):
            approve.approve(os.path.join(self.tmp, "missing.md"), "submit it", TAB, JOB_URL)
        self.write(extra='hold: "%s"\n' % jobfiles.AI_HOLD)
        with self.assertRaises(SystemExit):
            approve.approve(self.path, "submit it", TAB, JOB_URL)
        self.assertFalse(self.approvals.exists())

    def test_tab_showing_another_posting_of_the_job_host_is_refused(self):
        self.write()
        with self.assertRaises(SystemExit) as e:
            approve.approve(self.path, "submit it", TAB, "https://job-boards.greenhouse.io/northwind/jobs/4999999")
        self.assertIn("names 4012345", str(e.exception))
        self.assertFalse(self.approvals.exists())

    def test_cli_does_not_approve_without_a_tab(self):
        self.write()
        out, code = self.main(self.path, "send it")
        self.assertEqual(code, 2)
        self.assertIn("run/approve.py", out)
        self.assertFalse(self.approvals.exists())

    def test_releases_the_ready_to_send_hold_by_prefix(self):
        import gate
        for hold in (sp.READY_HOLD, "Ready to send (clean form checked 12-28)", "READY TO SEND"):
            self.write(extra='hold: "%s"\n' % hold)
            with open(self.path, encoding="utf-8") as f:
                held = gate.hold_check(f.read())
            self.assertEqual(len(held), 1)
            self.assertIn("run/approve.py", held[0])
            _, out = self.run_approve()
            self.assertTrue(out.startswith("approved: "), out)
            with open(self.path, encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("hold:", text.split("\n---\n")[0], hold)
            self.assertIn(": approved to send on the user's go-ahead: send it", text)
            self.assertEqual(gate.hold_check(text), [])

    def test_another_hold_is_said_plainly(self):
        import gate
        self.write(extra='hold: "essay draft: why Northwind"\n')
        _, out = self.run_approve()
        self.assertNotIn("approved:", out)
        self.assertIn("still held: essay draft: why Northwind", out)
        self.assertIn("release_hold.py", out)
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('hold: "essay draft: why Northwind"', text)
        self.assertIn("release_hold.py", gate.hold_check(text)[0])

    def test_list_and_revoke_restores_the_hold(self):
        self.write(extra='hold: "%s"\n' % sp.READY_HOLD)
        self.run_approve()
        out = self.main("--list")[0] + self.main("--revoke", self.path)[0]
        self.assertIn(NAME, out)
        self.assertIn("tab " + TAB[:12], out)
        self.assertIn("revoked", out)
        self.assertIn("hold restored", out)
        self.assertEqual(sp.load(), {})
        self.assertEqual(jobfiles.read(self.path).get("hold"), sp.READY_HOLD)
        self.assertIn("submit approval revoked", Path(self.path).read_text(encoding="utf-8"))
        self.assertIn("no approval for", self.main("--revoke", self.path)[0])

    def test_reapprove_then_revoke_restores_the_hold(self):
        self.write(extra='hold: "%s"\n' % sp.READY_HOLD)
        self.run_approve()
        self.run_approve("yes, send it now", url=JOB_URL + "/confirm")     # again, after the hold is gone
        self.assertEqual(sp.load()[NAME]["cleared_hold"], sp.READY_HOLD)
        self.assertIn("hold restored", self.main("--revoke", self.path)[0])
        self.assertEqual(jobfiles.read(self.path).get("hold"), sp.READY_HOLD)

    def test_a_tab_carries_one_approval(self):
        other = os.path.join(self.tmp, OTHER)
        self.write(extra='hold: "%s"\n' % sp.READY_HOLD)
        self.write(other, url="https://contoso.example/jobs/7000001", extra='hold: "%s"\n' % sp.READY_HOLD)
        self.run_approve()
        with self.assertRaisesRegex(SystemExit, "live approval"):
            self.run_approve(url="https://contoso.example/jobs/7000001", path=other)
        self.assertEqual(sorted(sp.load()), [NAME])
        self.assertEqual(jobfiles.read(other).get("hold"), sp.READY_HOLD)


class ClearedOnSubmitted(_Settings, unittest.TestCase):
    """set_status.py ... submitted spends the approval before it writes the status (in-process; resume_archive /
    answers_log stubbed)."""

    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.path = os.path.join(self.tmp, NAME)
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write(job_text())

    def run_status(self, status, archive=None, log=None):
        stubs = {"resume_archive": types.SimpleNamespace(record_submit=archive or (lambda fn, p=None: (None, "stub"))),
                 "answers_log": types.SimpleNamespace(write_block=log or (lambda fn: False))}
        out = io.StringIO()
        with mock.patch.dict(sys.modules, stubs), mock.patch.object(jobfiles, "place", lambda p, today=None: p), \
                mock.patch.object(sys, "argv", ["set_status.py", self.path, status, "2099-12-28: note"]), \
                redirect_stdout(out):
            runpy.run_path(os.path.join(TK, "cli", "set_status.py"), run_name="__main__")
        return out.getvalue()

    def test_submitted_clears_and_other_statuses_keep_it(self):
        sp.approve(self.path, "submit it", TAB, JOB_URL)
        self.run_status("ready_for_review")
        self.assertIn(NAME, sp.load())
        out = self.run_status("submitted")
        self.assertIn("submit approval: cleared", out)
        self.assertNotIn(NAME, sp.load())

    def test_a_failure_after_submitted_leaves_no_live_approval(self):
        for failing in ("archive", "log"):
            with open(self.path, "w", encoding="utf-8", newline="\n") as f:
                f.write(job_text())
            sp.approve(self.path, "submit it", TAB, JOB_URL)

            def boom(*a, **k):
                raise FileNotFoundError("no such resume")
            with self.assertRaises(FileNotFoundError):
                self.run_status("submitted", **{failing: boom})
            self.assertEqual(jobfiles.read(self.path)["status"], "submitted")
            self.assertNotIn(NAME, sp.load())
            with self.assertRaises(sp.Refused):
                sp.guard(JOB_URL, self.path, tab=TAB)


class Classifier(unittest.TestCase):
    """submit_policy.final_action: the resolved control and the page decide, not the caller's pattern."""

    def final(self, info, any_element=False):
        return sp.final_action(info, any_element)[0]

    def test_labels(self):
        for label in ("Submit", "Submit application", "SUBMIT", "Send application", "Send", "Finish",
                      "Complete application", "Quick apply", "One-click apply", "Apply without saving",
                      "Apply and save", "Review and submit"):
            self.assertTrue(self.final({"label": label}), label)
        for label in ("Next", "Continue", "Save", "Send code", "Send verification email", "Resend", "Review", "Back",
                      "Save and finish later", "Easy Apply", "Previous", "", None):
            self.assertFalse(self.final({"label": label}), label)

    def test_only_button_like_controls_in_the_low_level_wrappers(self):
        for info in ({"label": "I helped submit the RFC", "tag": "textarea"},
                     {"label": "Portfolio URL you want to submit", "tag": "input", "type": "text"},
                     {"label": "Yes, I agree to submit my info", "tag": "label"},
                     {"label": "Quick Apply", "tag": "li", "role": "option"},
                     {"label": "Submit", "tag": "select"}, {"label": "Submit", "tag": "option"},
                     {"label": "Submit", "tag": "div"}):
            self.assertFalse(self.final(info), info)
            self.assertTrue(self.final(info, any_element=True), info)          # a generic helper's click target
        for info in ({"label": "Submit", "tag": "div", "role": "button"}, {"label": "Submit", "tag": "input",
                     "type": "submit"}, {"label": "Submit", "tag": "sdf-button"}, {"label": "Submit", "tag": "a"}):
            self.assertTrue(self.final(info), info)

    def test_apply(self):
        link = {"label": "Apply", "tag": "a", "href": "https://careers.northwind.example/jobs/123/apply",
                "page_filled": 6, "page_files": 1}
        self.assertFalse(self.final(link))                                     # a link navigates
        opener = {"label": "Apply now", "tag": "button", "type": "button", "in_form": False, "page_filled": 0,
                  "page_files": 0}
        self.assertFalse(self.final(opener))                                   # opens the form
        self.assertTrue(self.final(dict(opener, page_filled=1)))               # a one-field JS application
        self.assertTrue(self.final(dict(opener, page_files=1)))
        review = {"label": "Apply", "tag": "button", "type": "submit", "in_form": True, "form_filled": 0,
                  "page_filled": 0, "page_files": 0}
        self.assertTrue(self.final(review))                                    # a read-only review step
        self.assertFalse(self.final(dict(review, search=True)))                # a search / filter form
        self.assertTrue(self.final({"label": "Apply"}))                        # label only: the page could not be read

    def test_adp_electronic_signature_is_the_users(self):
        esign = {"label": "Next", "tag": "sdf-button", "esign": True, "host": "myjobs.adp.com"}
        final, why = sp.final_action(esign)
        self.assertTrue(final)
        self.assertTrue(why.startswith(sp.USER_STEP))
        self.assertFalse(self.final(dict(esign, esign=False)))
        self.assertFalse(self.final(dict(esign, host="jobs.northwind.example")))   # another site's signature field
        with self.assertRaises(sp.Refused):
            sp.decide(esign)

    def test_talemetry_and_numbered_last_steps(self):
        nxt = {"label": "NEXT", "tag": "button", "host": "apply.talemetry.com"}
        self.assertTrue(self.final(dict(nxt, step=["4", "4"])))
        self.assertFalse(self.final(dict(nxt, step=["2", "4"])))
        self.assertTrue(self.final(dict(nxt, step=None)))                      # a step the page does not number
        self.assertFalse(self.final(dict(nxt, host="jobs.northwind.example", step=None)))
        self.assertTrue(self.final(dict(nxt, host="jobs.northwind.example", step=["3", "3"])))

    def test_decide_refuses_finals_under_hold_all_first(self):
        with mock.patch.dict(os.environ, {sp.ENV: "hold"}):
            with self.assertRaises(sp.Refused) as e:
                sp.decide(SUBMIT)
            self.assertIn("hold-all", str(e.exception))
            self.assertFalse(sp.decide(NEXT))


NODE = shutil.which("node")
FAKEDOM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "control_fakedom.js")


@unittest.skipUnless(NODE, "node is not on PATH")
class ControlJsOnAFakeDom(unittest.TestCase):
    """core.CONTROL_JS run in node against control_fakedom.js pages: the selector and page signals themselves."""

    @classmethod
    def setUpClass(cls):
        src = Path(TK, "core.py").read_text(encoding="utf-8")
        body = src.split('CONTROL_JS = r"""', 1)[1].split('"""', 1)[0]
        cls.js = body % "window.__target"

    def info(self, page):
        r = subprocess.run([NODE, FAKEDOM, page], input=self.js, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def final(self, page, any_element=False):
        return sp.final_action(self.info(page), any_element)

    def test_apply_contexts(self):
        self.assertTrue(self.final("review")[0])
        self.assertTrue(self.info("search")["search"])
        self.assertFalse(self.final("search")[0])
        self.assertFalse(self.final("searchrole")[0])
        self.assertFalse(self.final("link")[0])
        self.assertTrue(self.final("jsapply")[0])
        self.assertEqual(self.info("listing")["page_filled"], 0)
        self.assertFalse(self.final("listing")[0])

    def test_fields_and_options_are_not_buttons(self):
        for page in ("textarea", "textinput", "label", "option"):
            self.assertFalse(self.final(page)[0], page)
        info = self.info("inner_span")                                         # a span inside the submit button
        self.assertEqual((info["tag"], info["label"]), ("button", "Submit application"))
        self.assertTrue(sp.final_action(info)[0])

    def test_adp_signals(self):
        for page in ("adp_design", "adp_progress"):
            self.assertFalse(self.info(page)["esign"], page)
            self.assertFalse(self.final(page)[0], page)
        for page in ("adp_esign", "adp_current", "adp_sigfield"):
            final, why = self.final(page)
            self.assertTrue(final and why.startswith(sp.USER_STEP), page)

    def test_talemetry_step(self):
        self.assertEqual(self.info("tm_last")["step"], ["4", "4"])
        self.assertTrue(self.final("tm_last")[0])
        self.assertFalse(self.final("tm_mid")[0])

    def test_apply_openers_ignore_a_default_select(self):
        info = self.info("locale")
        self.assertEqual(info["page_filled"], 0)
        for module, fn in (("oracle", "o_open"), ("successfactors", "sf_open_apply")):
            ns, clicks, _ = browser(page(control=info))
            ns["load"](module)
            original = ns["js"]

            def js(expr):
                if "primary-email" in expr or "dropdown-menu" in expr:
                    return None
                return original(expr)
            ns.update(js=js, open_tab=lambda *a: None, goto_url=lambda *a: None)
            with mock.patch.dict(os.environ, {sp.ENV: "hold"}):
                ns[fn](OR_URL)
            self.assertEqual(len(clicks), 1)

    def test_missing_control_reads_none(self):
        self.assertIsNone(self.info("missing"))


def browser(page):
    """core.py exec'd with the browser stubbed. page: SimpleNamespace(url, control, text, step, href, tab). Returns the
    namespace plus the click and keystroke logs."""
    clicks, keys = [], []

    def js(expr, *a):
        e = str(expr)
        if e.startswith("/*control*/"):
            return page.control
        if e.startswith("!!"):
            return True
        if "STEP [0-9]+ OF" in e:
            return page.step
        if "location.href" in e:
            return page.url
        if "elementFromPoint" in e:
            return True
        if ").href" in e:
            return page.href
        if "{x:" in e:
            return {"x": 1, "y": 2}
        if "document.body.innerText" in e:
            return page.text
        if ".map(" in e:
            return []
        return None

    def cdp(method, **k):
        if k.get("type") == "mousePressed":
            clicks.append(("cdp", k.get("x"), k.get("y")))

    def current_tab():
        if page.tab is None:
            raise RuntimeError("no tab")
        return {"targetId": page.tab, "url": page.url}
    noop = lambda *a, **k: None                                       # noqa: E731
    ns = {"T": TK, "js": js, "wait": noop, "page_info": lambda: {"url": page.url}, "cdp": cdp,
          "click_at_xy": lambda x, y: clicks.append((x, y)), "press_key": lambda k, **kw: keys.append(k),
          "type_text": lambda t: keys.append(t), "upload_file": noop, "goto_url": noop, "wait_for_load": noop,
          "new_tab": noop, "list_tabs": lambda: [], "switch_tab": noop, "current_tab": current_tab}
    with open(os.path.join(TK, "core.py"), encoding="utf-8") as fh:
        exec(compile(fh.read(), "core.py", "exec"), ns)
    return ns, clicks, keys


def page(url=JOB_URL, control=None, text="", step="", href="", tab=TAB):
    return types.SimpleNamespace(url=url, control=control, text=text, step=step, href=href, tab=tab)


class ApprovalRunner(_Settings, unittest.TestCase):
    """Run the real approval script, core.attach and the submit helper. Only the browser is fake."""

    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.pg = page(control=SUBMIT)
        self.ns, self.clicks, self.keys = browser(self.pg)
        self.ns["list_tabs"] = lambda: [{"url": self.pg.url, "targetId": TAB}]
        self.script = Path(TK, "run/approve.py").read_text(encoding="utf-8")

    def record(self, path, sub=None, take=False):
        env = dict(TOOLKIT=TK, LOCALAPPDATA=self.tmp, BU_NAME="default", JOB=path, WORDS="send it",
                   SUB=self.pg.url if sub is None else sub, TAKE="1" if take else "")
        with mock.patch.dict(os.environ, env), redirect_stdout(io.StringIO()):
            exec(compile(self.script, "run/approve.py", "exec"), self.ns)

    def send(self, path, allowed):
        before = len(self.clicks)
        for job in (path, ""):
            with mock.patch.dict(os.environ, {"JOB": job}), redirect_stdout(io.StringIO()):
                if allowed:
                    self.assertTrue(self.ns["submit_button"](do=True))
                else:
                    with self.assertRaises(sp.Refused):
                        self.ns["submit_button"](do=True)
        self.assertEqual(len(self.clicks) - before, 2 if allowed else 0)
        self.assertFalse(self.keys)

    def test_invalid_destinations_do_not_clear_holds(self):
        for source, url in CONFLICTS + [(JOB_URL, OR_URL), (JOB_URL, WD_URL), (JOB_URL, "https://mail.example/"),
                                       (EMPLOYER, "https://notgreenhouse.io.example/jobs/4012345"),
                                       (JOB_URL, JOB_URL.replace("northwind", "contoso")),
                                       (TALEO + "?job=21", TALEO + "?job=21&job=22")]:
            with self.subTest(url=url):
                path = self.job(url=source, extra='hold: "%s"\n' % sp.READY_HOLD)
                self.pg.url = url
                with self.assertRaisesRegex(SystemExit, "REFUSED"):
                    self.record(path)
                self.assertEqual(sp.load(), {})
                self.assertEqual(jobfiles.read(path)["hold"], sp.READY_HOLD)
                self.send(path, False)

    def test_conflicting_urls_in_one_job(self):
        import gate
        for source in (EMPLOYER, JOB_URL):
            self.pg.url = EMBED.replace("4012345", "4999999")
            path = self.job(url=source, extra="form_url: %s\n" % self.pg.url)
            with mock.patch.object(jobfiles, "paths", return_value=[path]):
                self.assertIsNone(gate.gate_job_for(self.pg.url))
            with self.assertRaisesRegex(SystemExit, "REFUSED"):
                self.record(path)
            self.send(path, False)

    def test_conflicts_name_the_field_and_both_ids(self):
        for field in ("url", "apply_url", "form_url"):
            path = self.job(url=CMS)
            jobfiles.set_fields(path, {field: AMAZON})
            self.pg.url = ACCOUNT.replace("2841234", "2841235")
            with self.assertRaisesRegex(SystemExit, field + r" names 2841234.*tab names 2841235"):
                self.record(path)
            self.send(path, False)
        path = self.job(url=TALEO + "?job=11", apply_url=TALEO + "?job=22")
        self.pg.url = TALEO
        with self.assertRaisesRegex(SystemExit, "url names 11.*apply_url names 22"):
            self.record(path)
        self.send(path, False)

    def test_other_live_job_with_stronger_evidence(self):
        for url in (PH_FORM, TALEO):
            path = self.job(url=PH_JOB if url == PH_FORM else TALEO + "?job=12", extra='hold: "%s"\n' % sp.READY_HOLD)
            other = self.job(OTHER, url=url)
            self.pg.url = url
            with mock.patch.object(jobfiles, "paths", return_value=[path, other]):
                with self.assertRaisesRegex(SystemExit, "matches " + OTHER + " better"):
                    self.record(path)
                self.assertEqual(jobfiles.read(path)["hold"], sp.READY_HOLD)
                self.send(path, False)
                jobfiles.set_fields(other, {"status": "submitted"})
                self.record(path)
                self.send(path, True)
                sp.clear(path)

    def test_cross_domain_forms_need_recorded_evidence(self):
        for source, form in [(CMS, WD_URL), (CMS, TALEO), (CMS, TM), (JOB_URL, TM),
                             ("https://northwind.example/jobs/21", "https://apply.talemetry.com/apply/21"),
                             ("https://www.comeet.com/jobs/northwind/123", "https://www.comeet.co/jobs/northwind/123"),
                             (CMS, "https://career4.successfactors.eu/apply?company=northwind&jobId=234"),
                             (CMS, "https://apply.vendor.example/jobs/22")]:
            with self.subTest(form=form):
                path = self.job(url=source, extra='hold: "%s"\n' % sp.READY_HOLD)
                self.pg.url = form
                with self.assertRaisesRegex(SystemExit, r"tab names .*; url names .* form_url:"):
                    self.record(path)
                self.assertEqual(jobfiles.read(path)["hold"], sp.READY_HOLD)
                self.send(path, False)
                jobfiles.set_fields(path, {"form_url": form})
                self.record(path)
                self.assertNotIn("source_url", sp.load()[NAME])
                self.send(path, True)
                sp.clear(path)

    def test_sibling_sites_and_shared_tenants_never_match(self):
        for source, form in [(WD_URL, WD_URL.replace("northwind.wd5", "contoso.wd1")),
                             (TALEO, TALEO.replace("northwind", "contoso")),
                             (JOB_URL, EMBED.replace("northwind", "contoso").replace("job-boards.", "boards.")),
                             ("https://northwind.co.uk/jobs/21", "https://contoso.co.uk/jobs/21"),
                             ("https://northwind.github.io/jobs/21", "https://contoso.github.io/jobs/21"),
                             ("https://career4.successfactors.eu/apply?company=northwind",
                              "https://career5.successfactors.eu/apply?company=contoso")]:
            with self.subTest(form=form):
                self.pg.url = form
                path = self.job(url=source)
                with self.assertRaisesRegex(SystemExit, "REFUSED"):
                    self.record(path)
                self.send(path, False)

    def test_shapes_outside_the_table_require_an_exact_url_pin(self):
        unknown = "https://jobs.dayforcehcm.com/express/teams/northwind?role=sky"
        known = "https://jobs.dayforcehcm.com/en-US/northwind/CandidatePortal/jobs/86721"
        for source, form in (
            (unknown, unknown),
            (known, unknown),
            (unknown, known),
            (CMS, "https://jobs.ashbyhq.com/forms/sky/preview/start?lang=en"),
            (CMS, "https://apply.workable.com/teams/northwind/quick?role=sky"),
            (CMS, "https://recruiting.paylocity.com/candidate/start?role=sky"),
            (CMS, "https://app.dover.com/apply/b/a1bf9d3e-123a-416c-b2c5-ff773dcb0ca8"),
        ):
            with self.subTest(source=source, form=form):
                path = self.job(url=source, apply_url=form)
                self.pg.url = form + "#/review"
                hint = sp._UNKNOWN_FORM
                self.assertEqual(sp.sweep_verdict({"url": source, "apply_url": form}, self.pg.url), hint)
                with self.assertRaisesRegex(SystemExit, hint):
                    self.record(path)
                self.send(path, False)
                drift = form + ("&" if "?" in form else "?") + "step=next"
                self.assertEqual(sp.sweep_verdict({"url": source, "form_url": drift}, form), hint)
                sp.approval_source({"url": source}, form, opening=True)
                jobfiles.set_fields(path, {"form_url": form + "#/start"})
                self.record(path)
                record = sp.load()[NAME]
                self.assertTrue(record["pinned"])
                source_ids = set() if source == CMS else sp.posting_ids(source)
                self.assertEqual(set(record["ids"]), source_ids | sp.posting_ids(form))
                self.send(path, True)
                self.pg.url = form + "#/step/2"
                self.send(path, True)
                for changed in (drift, form.replace("https:", "http:"), form.replace(".com/", ".com/other/")):
                    with self.assertRaisesRegex(sp.Refused, "outside the approved exact form URL"):
                        sp.guard(changed, path, tab=TAB)
                self.pg.url = drift
                self.send(path, False)
                sp.clear(path)

    def test_sweep_shapes_from_saved_job_urls(self):
        hint = ("URL shape not recognized: verify this is the job's company and posting, then record this exact form URL "
                "as form_url: and approve again")
        self.assertEqual(sp._UNKNOWN_FORM, hint)
        tbe = "https://phx2.tbe.taleo.net/phx2/ats/careers/"
        listing = tbe + "requisition.jsp?org=NORTHWIND&cws=37&rid=4411&source=sky&gns=lark"
        form = tbe + "apply.jsp?org=NORTHWIND&cws=37&rid=4411"
        self.assertEqual(sp.board(form)[1], "northwind")
        self.assertEqual(sp.posting_ids(form), {"4411"})
        self.assertEqual(sp.sweep_verdict({"url": listing}, form), "ok")
        self.assertRegex(sp.sweep_verdict({"url": listing}, form.replace("4411", "4412")), "url names 4411.*tab names 4412")
        self.assertRegex(sp.sweep_verdict({"url": listing}, form.replace("NORTHWIND", "CONTOSO")),
                         "tenant northwind.*tenant contoso")
        for embed in ("https://boards.greenhouse.io/embed/job_app?token=4411&gh_src=sky12",
                      "https://app.greenhouse.io/embed/job_app?token=4411&gh_src=sky12"):
            for source in (embed, "https://job-boards.greenhouse.io/northwind/jobs/4411"):
                self.assertEqual(sp.sweep_verdict({"url": source}, embed), "ok")
                self.assertRegex(sp.sweep_verdict({"url": source}, embed.replace("4411", "4412")), "4411.*tab names 4412")
        self.assertEqual(sp.posting_ids("https://app.greenhouse.io/embed/job_app?token=4411"), {"4411"})
        # Tabs that name no company need the exact-URL pin.
        for source, tab in (
            ("https://myjobs.adp.com/apply/cx/job/4411", "https://myjobs.adp.com/apply/cx/job/4411"),
            (WFN + "?cid=northwind&jobId=4411", "https://myjobs.adp.com/apply/cx/job/4411"),
        ):
            with self.subTest(tab=tab):
                self.assertEqual(sp.sweep_verdict({"url": source, "apply_url": tab}, tab), hint)
                self.assertEqual(sp.sweep_verdict({"url": source, "form_url": tab}, tab), "ok")
                self.assertTrue(sp.approval_match({"url": source, "form_url": tab}, tab)[1])
                self.assertRegex(sp.sweep_verdict({"url": source, "form_url": tab}, tab.replace("4411", "4412")),
                                 hint + "|4411.*4412")

    def test_talemetry_posting_opens_a_site_wide_application(self):
        uid = "a1bf9d3e-123a-416c-b2c5-ff773dcb0ca8"
        source = "https://jobs.talemetry.com/northwind/jobs/4411"
        form = "https://apply.talemetry.com/application/" + uid
        self.pg.url = form + "/step/4"
        path = self.job(url=source, apply_url=form)
        with self.assertRaisesRegex(SystemExit, "record its URL as form_url:"):
            self.record(path)  # a scraped apply_url does not verify the handoff
        self.send(path, False)
        sp.approval_source({"url": source}, form, opening=True)  # what the toolkit opener checks
        jobfiles.set_fields(path, {"apply_url": "", "form_url": form})
        self.record(path)
        record = sp.load()[NAME]
        self.assertNotIn("pinned", record)
        self.assertEqual(record["source_url"], source)
        self.assertEqual(set(record["ids"]), {"tm:4411", uid})
        self.send(path, True)
        self.pg.url = form + "/step/3"
        self.send(path, True)
        self.pg.url = form.replace("a1bf", "b2bf") + "/step/4"
        self.send(path, False)
        sp.clear(path)
        other = form.replace("a1bf", "b2bf")
        with self.assertRaisesRegex(ValueError, "form_url names .*tab names b2bf"):
            sp.approval_source({"url": source, "form_url": form}, other + "/step/4")

    def test_workable_short_link_is_a_global_posting(self):
        short = "https://apply.workable.com/j/SKY4411"
        form = "https://apply.workable.com/northwind/j/SKY4411/apply"
        self.assertEqual(sp._route_id(*sp._split(short)), "sky4411")
        for tab in (form, form.removesuffix("apply"), short):
            with self.subTest(tab=tab):
                self.assertFalse(sp.approval_match({"url": short}, tab)[1])
        self.assertRegex(sp.sweep_verdict({"url": short}, form.replace("SKY4411", "SKY4412")), "sky4411.*tab names sky4412")
        # The code is global, so another company label alone is not evidence; a known tenant that disagrees is.
        self.assertEqual(sp.sweep_verdict({"url": short}, form.replace("northwind", "contoso")), "ok")
        self.assertRegex(sp.sweep_verdict({"url": short, "apply_url": form}, form.replace("northwind", "contoso")),
                         "apply_url names .*tenant northwind.*tenant contoso")
        self.assertEqual(sp.posting_ids("https://apply.workable.com/j/%E2%84%AA4411"), set())
        self.pg.url = form
        path = self.job(url=short)
        self.record(path)
        self.assertNotIn("pinned", sp.load()[NAME])
        self.send(path, True)
        self.pg.url = form.replace("SKY4411", "SKY4412")
        self.send(path, False)
        self.pg.url = form.replace("northwind", "contoso")
        self.send(path, False)
        sp.clear(path)

    def test_pin_cannot_override_conflicting_evidence(self):
        form = "https://jobs.dayforcehcm.com/express/start"
        source = "https://jobs.dayforcehcm.com/en-US/northwind/CandidatePortal/jobs/86721"
        for wrong, reason in ((source.replace("northwind", "contoso"), "tenant northwind.*tenant contoso"),
                              (source.replace("86721", "86722"), "url names 86721.*apply_url names 86722")):
            with self.assertRaisesRegex(ValueError, reason):
                sp.approval_source({"url": source, "apply_url": wrong, "form_url": form}, form)
        with self.assertRaisesRegex(ValueError, "url names 86721.*tab names 86722"):
            sp.approval_source({"url": source, "form_url": form + "?jobId=86722"}, form + "?jobId=86722")

    def test_scraped_destination_cannot_verify_a_handoff(self):
        for source, wrong in (
            (WFN + "?cid=northwind&jobId=86721", "https://myjobs.adp.com/contoso/cx/apply"),
        ):
            with self.subTest(source=source):
                self.pg.url = wrong
                path = self.job(url=source, apply_url=wrong)
                with self.assertRaisesRegex(SystemExit, "record its URL as form_url:"):
                    self.record(path)
                self.send(path, False)
                self.pg.url = wrong.replace("contoso", "northwind")
                jobfiles.set_fields(path, {"form_url": self.pg.url})
                with self.assertRaisesRegex(SystemExit, "apply_url names .*tenant contoso.*tenant northwind"):
                    self.record(path)
                self.send(path, False)

    def test_successfactors_requires_verified_form_and_company_requisition(self):
        base = "https://career4.successfactors.com/"
        source = base + "career?company=northwind&career_job_req_id=83761"
        form = base + "talentcommunity/apply/83761"
        self.pg.url = form
        path = self.job(url=source)
        for apply_url in ("", form):
            jobfiles.set_fields(path, {"apply_url": apply_url})
            with self.assertRaisesRegex(SystemExit, "URL shape not recognized.*form_url:"):
                self.record(path)
            self.send(path, False)
        sp.approval_source({"url": source}, form, opening=True)
        jobfiles.set_fields(path, {"form_url": form})
        self.record(path)
        self.assertEqual(sp.load()[NAME]["source_url"], source)
        self.send(path, True)
        sp.guard(form + "#/review", path, tab=TAB)
        for changed in (form + "?company=contoso", form + "?locale=en", form.replace("83761", "83762"), base + "career"):
            with self.assertRaisesRegex(sp.Refused, "outside the approved SuccessFactors form"):
                sp.guard(changed, path, tab=TAB)
        sp.clear(path)
        self.assertTrue(sp.approval_match({"url": form, "form_url": form}, form)[1])
        for bad in (source.replace("83761", "83762"), source.replace("northwind", "")):
            with self.assertRaisesRegex(ValueError, "cannot verify the tenant"):
                sp.approval_source({"url": bad, "form_url": form}, form)
        with self.assertRaisesRegex(ValueError, "tenant contoso.*tenant northwind"):
            sp.approval_source({"url": source.replace("northwind", "contoso"), "apply_url": source,
                                "form_url": form}, form)

    def test_secondary_links_with_and_without_a_recorded_company_form(self):
        uid = "11111111-2222-3333-4444-555555555555"
        for source, form, posting in [
            ("https://apply.workable.com/j/ABCDEFAB", "https://apply.workable.com/northwind/j/ABCDEFAB/apply", "abcdefab"),
            ("https://northwind.example/2026/careers?ashby_jid=" + uid, "https://jobs.ashbyhq.com/northwind/" + uid, uid),
            (CMS + "?ashby_jid=" + uid, "https://jobs.ashbyhq.com/northwind/" + uid + "/application", uid),
            ("https://jobs.jobvite.com/careers/northwind/job/oX1", "https://jobs.jobvite.com/northwind/job/oX1/apply", "ox1"),
            (WFN + "?cid=" + uid + "&jobId=123", "https://myjobs.adp.com/northwind/cx/apply", "123"),
        ]:
            with self.subTest(source=source):
                path = self.job(url=source, extra='hold: "%s"\n' % sp.READY_HOLD)
                self.pg.url = form
                for apply_url in ("", form):
                    jobfiles.set_fields(path, {"apply_url": apply_url})
                    if "ashby_jid" in source or "jobvite.com" in source or "workable.com" in source:
                        self.record(path)
                        self.send(path, True)
                        sp.clear(path)
                    else:
                        with self.assertRaisesRegex(SystemExit, "record its URL as form_url:"):
                            self.record(path)
                        self.assertEqual(jobfiles.read(path)["hold"], sp.READY_HOLD)
                        self.send(path, False)
                sp.approval_source({"url": source}, form, opening=True)
                jobfiles.set_fields(path, {"apply_url": "", "form_url": form})
                self.pg.url = form.replace("northwind", "contoso")
                with self.assertRaisesRegex(SystemExit, "tenant northwind.*tenant contoso"):
                    self.record(path)
                self.send(path, False)
                self.pg.url = form
                self.record(path)
                self.assertEqual(sp.load()[NAME]["ids"], [posting])
                self.send(path, True)
                self.pg.url = form.replace("northwind", "contoso")
                self.send(path, False)
                self.pg.url = source
                # Both Jobvite paths still identify the approved host, tenant and posting.
                self.send(path, source.startswith("https://jobs.jobvite.com/"))
                sp.clear(path)

    def test_secondary_links_cannot_override_conflicting_sources(self):
        for source, form, reason in [
            ("https://apply.workable.com/j/ABC123", "https://apply.workable.com/northwind/j/ABC456/apply",
             "url names abc123.*tab names abc456"),
            (CMS + "?ashby_jid=11111111-2222-3333-4444-555555555555",
             "https://jobs.ashbyhq.com/northwind/99999999-2222-3333-4444-555555555555/application",
             "url names 11111111.*tab names 99999999"),
            ("https://jobs.jobvite.com/careers/contoso/job/oX1", "https://jobs.jobvite.com/northwind/job/oX1/apply",
             "tenant contoso.*tenant northwind"),
            (WFN + "?cid=nw123&jobId=123", "https://myjobs.adp.com/northwind/cx/apply?jobId=456",
             "url names 123.*tab names 456"),
        ]:
            with self.subTest(source=source):
                self.pg.url = form
                path = self.job(url=source, extra="form_url: %s\n" % form)
                with self.assertRaisesRegex(SystemExit, reason):
                    self.record(path)
                self.send(path, False)
        adp = "https://myjobs.adp.com/northwind/cx/apply"
        with self.assertRaisesRegex(ValueError, "tenant nw123.*tenant co456"):
            sp.approval_source({"url": WFN + "?cid=nw123", "apply_url": WFN + "?cid=co456", "form_url": adp}, adp)

    def test_form_openers_record_the_destination(self):
        plan = Path(self.tmp, "plan.json")
        plan.write_text(json.dumps([dict(company="Northwind", title="Engineer", track="backend",
                                         job_id="4012345", token="northwind")]))
        for runner, env, source, form in [
            ("amazon", dict(STEP="open", JID="2841234"), AMAZON, ACCOUNT),
            ("talemetry", dict(STEP="launch", SUB="northwind"), CMS, TM),
            ("greenhouse", dict(STEP="fill", JID="4012345", PLAN=str(plan), RESUME="resume.pdf"), CMS, EMBED),
            ("phenom", {}, CMS, PH_FORM)]:
            with self.subTest(runner=runner):
                path = self.job(url=source)
                self.pg.url = form
                ns = self.ns
                noop = lambda *args, **kw: None
                with mock.patch.dict(os.environ, dict(env, TOOLKIT=TK, JOB=path)), redirect_stdout(io.StringIO()):
                    common = Path(TK, "run/_common.py").read_text(encoding="utf-8")
                    exec(common, ns)
                    ns.update(attach=noop, open_tab=noop, amz_step=noop, amz_fields=noop, tm_launch=lambda: TM,
                              tm_step=noop, tm_fields=noop, gh_autofill=lambda *a, **k: {}, gh_consents=noop,
                              gh_values_redacted=lambda _: [], gh_values=noop, gh_unset=noop, gh_submit=noop)
                    if runner == "phenom":
                        ns["load"]("phenom")
                        ns["ph_apply"](form)
                    else:
                        ns["load"] = noop
                        script = Path(TK, "run", runner + ".py").read_text(encoding="utf-8")
                        exec(re.sub(r"^exec\(open\(.*_common\.py.*\n", "", script, flags=re.M), ns)
                self.assertEqual(jobfiles.read(path)["form_url"], form)
                self.record(path)
                self.send(path, True)

    def test_form_opener_cannot_overwrite_a_conflicting_form(self):
        path = self.job(url=CMS, extra="form_url: %s\n" % TM)
        with self.assertRaisesRegex(SystemExit, "REFUSED"):
            self.ns["record_form_url"](TM.replace("11111111", "99999999"), path)
        self.assertEqual(jobfiles.read(path)["form_url"], TM)

    def test_missing_wrong_and_stale_sub_and_handoff(self):
        path = self.job()
        for sub in ("", "   ", "contoso"):
            with self.assertRaisesRegex(SystemExit, "SUB="):
                self.record(path, sub)
        self.ns["list_tabs"] = lambda: [{"url": JOB_URL, "targetId": TAB}]
        self.pg.tab = TAB2  # stale attachment, even though the URL matches
        with self.assertRaisesRegex(SystemExit, "SUB="):
            self.record(path, JOB_URL)
        self.pg.tab = TAB
        self.pg.url = OR_URL
        with self.assertRaisesRegex(SystemExit, "SUB="):
            self.record(path, JOB_URL)
        self.assertEqual(sp.load(), {})
        self.send(path, False)
        self.pg.url = JOB_URL
        owner = Path(self.tmp, "browser-harness/tab-owners.json")
        owner.write_text(json.dumps({TAB: "fill-a"}), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "owned by fill-a"):
            self.record(path)
        self.record(path, take=True)
        self.assertEqual(json.loads(owner.read_text())[TAB], "default")
        self.send(path, True)

    def test_already_bound_to_another_live_job(self):
        path = self.job()
        self.record(path)
        other = self.job(OTHER, url=WD_URL, extra='hold: "%s"\n' % sp.READY_HOLD)
        self.pg.url = WD_URL
        with self.assertRaisesRegex(SystemExit, "live approval"):
            self.record(other)
        self.assertEqual(list(sp.load()), [NAME])
        self.assertEqual(jobfiles.read(other)["hold"], sp.READY_HOLD)
        self.send(other, False)

    def test_job_file_with_bad_bytes(self):
        path = self.job()
        Path(path).write_bytes(b"\xff")
        with self.assertRaisesRegex(SystemExit, "^REFUSED: .*could not be read[^\n]*$"):
            self.record(path)
        self.send(path, False)

    def test_bad_ids_do_not_authorize(self):
        path = self.job()
        self.record(path)
        original = sp.load()[NAME]
        self.pg.url = JOB_URL.replace("4012345", "4999999")
        for ids in (None, [], [{}], [1], ["4999999"], ["4012345", "4999999"]):
            rec = dict(original, ids=ids)
            if ids is None:
                rec.pop("ids")
            self.approvals.write_text(json.dumps({NAME: rec}), encoding="utf-8")
            self.assertEqual(sp.problem(rec), "bad ids")
            self.send(path, False)

    def test_reused_tab(self):
        for url, other in CONFLICTS[:-1]:
            path = self.job(url=url)
            self.pg.url = url
            self.record(path)
            self.pg.url = other
            self.send(path, False)
        path = self.job(url=TALEO + "?job=21")
        self.pg.url = TALEO
        self.record(path)
        self.assertEqual(sp.load()[NAME]["ids"], ["21"])
        self.pg.url = TALEO + "?job=22"
        self.send(path, False)

    def test_toolkit_url_load_invalidates_only_this_tab(self):
        path = self.job(url=TALEO)
        other = self.job(OTHER)
        sp.approve(other, "yes", TAB2, JOB_URL)
        self.pg.url = TALEO
        for helper, url in (("goto_url", TALEO), ("open_tab", TALEO + "?next"), ("open_tab", TALEO)):
            self.record(path)
            with mock.patch.dict(self.ns, {"_claim": lambda tid: True, "tabs": lambda sub: self.ns["list_tabs"]()}):
                self.ns[helper](url)
            data = sp.load()
            self.assertEqual(sorted(data), sorted([NAME, OTHER]))
            self.assertTrue(sp.valid(data[OTHER]))
            self.assertEqual(set(data[NAME]), {"cleared", "tab", "date"})      # the user's words are not kept
            self.assertFalse(sp.valid(data[NAME]))
            self.assertEqual(sp.bound(TAB), [])
            for job in (path, None):
                with self.assertRaisesRegex(sp.Refused, "navigation on (its|it) .*cleared.*new approval.*never reuse"):
                    sp.guard(url, job, TAB)
            self.send(path, False)
        # A job never approved, or a tab no navigation touched, is not blamed on a navigation.
        for job, tab in ((OTHER.replace("contoso", "fabrikam"), TAB), (None, "TAB-CCCC-3333")):
            with self.assertRaises(sp.Refused) as cm:
                sp.guard(url, job, tab)
            self.assertNotIn("navigation", str(cm.exception))
        # Re-approving replaces the marker; set_status's clear removes either.
        self.record(path)
        self.assertTrue(sp.valid(sp.load()[NAME]))
        self.send(path, True)
        self.ns["goto_url"](TALEO)
        self.assertEqual(approve.revoke(path), "revoked " + NAME)
        self.assertNotIn(NAME, sp.load())

    def test_approval_redirects_keep_exact_host_at_send(self):
        for source, form in [(PH_JOB.replace("northwind.phenompro.com", "careers.northwind.example"),
                              PH_FORM.replace("northwind.phenompro.com", "careers.northwind.example")),
                             ("https://northwind.co.uk/jobs/21", "https://account.northwind.co.uk/jobs/21"),
                             ("https://linkedin.com/jobs/view/4012345678/", "https://www.linkedin.com/jobs/view/4012345678/"),
                             ("https://wellfound.com/jobs/12345", "https://www.wellfound.com/jobs/12345"),
                             ("https://northwind.example/jobs/12345", "https://www.northwind.example/jobs/12345"),
                             (WD_URL, WD_URL.replace(".wd5.", ".wd1.")),
                             (JOB_URL, EMBED.replace("job-boards.", "boards."))]:
            with self.subTest(form=form), mock.patch.object(profile, "linkedin_consent"), \
                    mock.patch.object(profile, "wellfound_consent"):
                path = self.job(url=source)
                self.pg.url = form
                self.record(path)
                self.send(path, True)
                self.pg.url = source if sp._host(source) != sp._host(form) else form.replace("12345", "98765")
                self.send(path, False)

    def test_positive_flows(self):
        uid = "11111111-2222-3333-4444-555555555555"
        sr = "https://jobs.smartrecruiters.com/oneclick-ui/company/Northwind/publication/" + uid
        lever = "https://jobs.lever.co/northwind/" + uid
        ashby = "https://jobs.ashbyhq.com/northwind/" + uid
        for source, form, final in [
            (WD_URL, WD_URL + "/apply", WD_URL.split("/job/")[0] + "/userHome"),
            (SHARED, SHARED, SHARED.split("/job/")[0] + "/userHome"),
            (OR_URL, OR_URL + "/apply/section/1", OR_URL + "/apply/section/4"),
            (TALEO + "?job=21", TALEO, TALEO + "?job=21"),
            (AMAZON, ACCOUNT, ACCOUNT),
            (AMAZON.replace("www.", ""), ACCOUNT, ACCOUNT),
            (CMS, CMS.replace("careers.", "www."), CMS.replace("careers.", "www.")),
            (PH_JOB, PH_FORM, PH_FORM + "&step=5&stepname=summary"),
            (GH_SLUG, EMBED, EMBED), (GH_SLUG, GH_SLUG, GH_SLUG),
            (GH_SLUG.replace("backend-engineer-2", "5512345"), EMBED, EMBED),
            (GH_SLUG.replace("backend-engineer-2", "5512345"),) * 3,          # embed iframe: the tab stays put
            ("https://jobs.smartrecruiters.com/Northwind/744000012345678-backend", sr, sr + "/screening"),
            (EMPLOYER, EMBED, EMBED + "#apply"), (lever, lever + "/apply", lever + "/apply"),
            (ashby, ashby + "/application", ashby + "/application"),
            ("https://people-jobs.com/northwind/apply/12", "https://revolutpeople.com/northwind/public/careers/apply/12",
             "https://revolutpeople.com/northwind/public/careers/apply/12")]:
            with self.subTest(form=form):
                path = self.job(url=source)
                self.pg.url = form
                self.record(path)
                self.pg.url = final
                self.send(path, True)


class CoreHelpers(_Settings, unittest.TestCase):
    """core.submit_button / submit_guard / control_guard / click_expr / type_into with the browser stubbed."""

    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.path = self.job()
        self.page = page(control=SUBMIT)
        self.ns, self.clicks, self.keys = browser(self.page)
        os.environ["JOB"] = self.path

    def approve(self, url=JOB_URL, tab=TAB):
        sp.approve(self.path, "submit it", tab, url)

    def test_hit_test_works_in_hold_mode(self):
        self.assertTrue(self.ns["submit_button"](do=False))
        self.assertEqual(self.clicks, [])

    def test_click_refused_then_approved_on_this_tab_only(self):
        with self.assertRaises(SystemExit):
            self.ns["submit_button"](do=True)
        self.assertEqual(self.clicks, [])
        self.approve(tab=TAB2)                                        # approved on another tab
        with self.assertRaises(SystemExit):
            self.ns["submit_button"](do=True)
        self.assertEqual(self.clicks, [])
        self.approve()
        self.assertTrue(self.ns["submit_button"](do=True))
        self.assertEqual(self.clicks, [(1, 2)])
        self.page.url = "https://other.example/jobs/4012345"          # the same tab, now on another host
        with self.assertRaises(SystemExit):
            self.ns["submit_button"](do=True)
        self.page.url, self.page.tab = JOB_URL, None                  # the tab id cannot be read
        with self.assertRaises(SystemExit):
            self.ns["submit_button"](do=True)
        self.assertEqual(self.clicks, [(1, 2)])

    def test_auto_clicks(self):
        self.set_submit("auto")
        self.ns["submit_button"](do=True)
        self.assertEqual(self.clicks, [(1, 2)])

    def test_click_expr_classifies_the_control(self):
        with self.assertRaises(SystemExit):
            self.ns["click_expr"]("EXPR")                             # a Submit control
        with self.assertRaises(SystemExit):
            self.ns["raw_click"]("EXPR")
        self.assertEqual(self.clicks, [])
        self.page.control = NEXT
        self.ns["click_expr"]("EXPR")
        self.ns["raw_click"]("EXPR")
        self.assertEqual(len(self.clicks), 2)
        self.page.control = {"label": "Apply", "tag": "a", "href": "/jobs/4012345/apply", "page_filled": 0}
        self.ns["click_expr"]("EXPR")                                 # an Apply link opens the form
        self.assertEqual(len(self.clicks), 3)
        self.approve()
        self.page.control = SUBMIT
        self.ns["click_expr"]("EXPR")                                 # approved: the final click goes through
        self.assertEqual(len(self.clicks), 4)

    def test_typing_and_picking_never_trigger_the_guard(self):
        for control in ({"label": "I helped submit the RFC", "tag": "textarea"},
                        {"label": "Portfolio URL you want to submit", "tag": "input", "type": "text"}):
            self.page.control = control
            self.ns["require_public_field"] = lambda e: None
            self.ns["field_value"] = lambda e: "typed text"
            self.ns["type_into"]("EXPR", "typed text")
        self.assertEqual(len(self.clicks), 2)
        self.assertIn("typed text", self.keys)
        for control in ({"label": "Yes, I agree to submit my info for consideration", "tag": "label"},
                        {"label": "Quick Apply", "tag": "li", "role": "option"}):
            self.page.control = control
            self.ns["click_expr"]("EXPR")
            self.ns["raw_click"]("EXPR")
        self.assertEqual(len(self.clicks), 6)

    def test_unreadable_control(self):
        self.page.control = None
        self.ns["click_expr"]("EXPR")                                 # low level, no label: passes (documented)
        self.assertEqual(len(self.clicks), 1)
        for kw in ({"strict": True}, {"label": "Submit"}):
            with self.assertRaises(SystemExit):
                self.ns["click_expr"]("EXPR", **kw)
        self.assertEqual(len(self.clicks), 1)

    def test_point_guard_reads_the_element_at_the_point(self):
        with self.assertRaises(SystemExit):
            self.ns["point_guard"](10, 20)
        self.page.control = NEXT
        self.assertIsNone(self.ns["point_guard"](10, 20))

    def test_unreadable_url_refused_then_location_href(self):
        self.approve()
        self.ns["page_info"] = lambda: (_ for _ in ()).throw(RuntimeError("no tab"))
        self.assertTrue(self.ns["submit_guard"]().startswith("approved"))   # location.href fallback
        self.page.url = ""
        with self.assertRaises(SystemExit):
            self.ns["submit_guard"]()


class HelperPaths(_Settings, unittest.TestCase):
    """The helpers the reviews named: each final click ends with zero clicks or keystrokes in hold mode without an
    approval and under hold-all with one, whatever pattern the caller passed; navigation still clicks."""

    def setUp(self):
        self.isolate()
        self.set_submit(None)
        self.path = self.job()
        os.environ["JOB"] = self.path
        self.page = page(control=SUBMIT)
        self.ns, self.clicks, self.keys = browser(self.page)
        p = mock.patch.object(profile, "linkedin_consent", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def load(self, name):
        self.ns["load"](name)
        return self.ns

    def refused(self, fn, *args, **kw):
        """Zero clicks and keys without an approval, and under hold-all with one."""
        for hold_all in (False, True):
            if hold_all:
                sp.approve(self.path, "submit it", self.page.tab or TAB, self.page.url or JOB_URL)
            with mock.patch.dict(os.environ, {sp.ENV: "hold" if hold_all else ""}):
                with self.assertRaises(SystemExit) as e:
                    fn(*args, **kw)
            self.assertIn("SUBMIT HOLD", str(e.exception))
            if hold_all and "user step" not in str(e.exception):
                self.assertIn("hold-all", str(e.exception))
            sp.clear(self.path)
        self.assertEqual(self.clicks, [])
        self.assertEqual(self.keys, [])

    def test_ap_click_pattern_reaching_submit(self):
        ns = self.load("applicantpro")
        self.refused(ns["ap_click"], "^Sub")
        self.page.control = NEXT
        ns["ap_click"]("^Next$")
        self.assertEqual(len(self.clicks), 1)

    def test_ph_click_pattern_reaching_submit(self):
        ns = self.load("phenom")
        self.refused(ns["ph_click"], "^Sub")
        self.page.control = NEXT
        ns["ph_click"](r"^next$")
        self.assertEqual(len(self.clicks), 1)

    def test_amz_click_prefix_and_goto(self):
        ns = self.load("amazon")
        self.refused(ns["amz_click"], "Sub", exact=False)
        self.refused(ns["amz_goto"], "Submit application")
        self.page.control = {"label": "Job-specific questions", "tag": "a", "href": "#questions"}
        ns["amz_goto"]("Job-specific questions")
        self.assertEqual(len(self.clicks), 1)

    def test_adp_paths(self):
        ns = self.load("adp")
        self.refused(ns["sdf_click"], "Submit")
        self.refused(ns["adp_click"], "Submit")
        self.refused(ns["adp_expand"], "Submit")
        self.page.control = {"label": "Next", "tag": "sdf-button", "esign": True, "host": "myjobs.adp.com"}
        for fn in (ns["adp_click"], ns["sdf_click"], ns["adp_expand"]):
            self.refused(fn, "Next")                                  # the Electronic Signature step is the user's
        sp.approve(self.path, "submit it", TAB, JOB_URL)
        with self.assertRaises(SystemExit) as e:                      # even approved
            ns["adp_click"]("Next")
        self.assertIn("user step", str(e.exception))
        sp.clear(self.path)
        self.page.control = {"label": "Next", "tag": "sdf-button", "esign": False, "host": "myjobs.adp.com"}
        ns["adp_click"]("Next")                                       # "Product Design Engineer": not the e-sign step
        self.page.control = {"label": "Employer 2", "tag": "div", "host": "myjobs.adp.com"}
        ns["adp_expand"]("Employer 2")
        self.assertEqual(len(self.clicks), 2)

    def test_talemetry(self):
        ns = self.load("talemetry")
        self.page.control = {"label": "NEXT", "tag": "button", "host": "apply.talemetry.com"}
        for step in ("STEP 4 OF 4", ""):                              # the last step, or one the page does not number
            self.page.step = step
            self.refused(ns["tm_click"], "NEXT")
            self.refused(ns["tm_next"])
        self.page.control = SUBMIT
        self.page.step = "STEP 4 OF 4"
        self.refused(ns["tm_click"], "SUBMIT")
        self.page.control = {"label": "NEXT", "tag": "button", "host": "apply.talemetry.com", "step": ["2", "4"]}
        self.page.step = "STEP 2 OF 4"
        ns["tm_click"]("NEXT")
        self.assertEqual(len(self.clicks), 1)

    def test_explicit_submits_guard_whatever_the_control_read(self):
        ns = self.load("smartrecruiters")
        self.load("talemetry")
        self.page.control = None                                      # the control read is lost
        self.refused(ns["sr_submit"])
        self.refused(ns["tm_submit"])
        sp.approve(self.path, "submit it", TAB, JOB_URL)
        for fn in ("sr_submit", "tm_submit"):
            with self.assertRaisesRegex(sp.Refused, "cannot read"):
                ns[fn]()
        self.assertEqual(self.clicks, [])
        self.page.control = SUBMIT
        ns["sr_submit"]()
        self.assertEqual(len(self.clicks), 1)

    def test_oracle_codes(self):
        ns = self.load("oracle")
        self.page.control = {"label": "VERIFY", "tag": "button"}
        self.page.url = OR_URL + "/easy-apply"
        self.refused(ns["pin_code"], "123456")
        self.refused(ns["o_code"], "123456")
        self.page.url = OR_URL + "/apply/section/4"                   # the code mailed after SUBMIT
        self.page.text = "A verification code was sent to your email"
        self.refused(ns["pin_code"], "123456")
        self.ns["page_info"] = lambda: {"url": ""}                    # page_info lost the url; location.href has it
        self.page.url = OR_URL + "/easy-apply"
        self.page.text = "Confirm Your Identity. Enter the code we sent."
        self.refused(ns["pin_code"], "123456")
        self.page.url = ""                                            # no url at all: uncertain, so final
        self.refused(ns["pin_code"], "123456")
        self.page.url = OR_URL + "/apply/section/2"                   # identity text, but not the initial step
        self.refused(ns["pin_code"], "123456")
        self.page.url = OR_URL + "/apply/email"                       # the start-of-flow identity challenge
        ns["pin_code"]("123456")
        self.assertEqual(self.keys, list("123456"))

    def test_icims_and_linkedin(self):
        ns = self.load("icims")
        self.refused(ns["ic_click"], "EXPR")
        ns = self.load("linkedin")
        self.refused(ns["ea_click"], "Submit application")
        self.page.control = NEXT
        ns["ea_click"]("Next")
        self.assertEqual(len(self.clicks), 1)

    def test_ea_upload_clicks_only_upload_controls(self):
        ns = self.load("linkedin")
        ns["upload_via_chooser"] = lambda click_fn, path=None: click_fn()
        for label in ("Submit application", "Send", "Apply", "Next"):
            with self.assertRaises(SystemExit) as e:
                ns["ea_upload"](label, "x.pdf")
            self.assertIn("only an upload control", str(e.exception))
        self.assertEqual(self.clicks, [])
        self.page.control = {"label": "Upload resume", "tag": "button"}
        ns["ea_upload"]("Upload resume", "x.pdf")
        self.assertEqual(len(self.clicks), 1)

    def test_unreadable_even_with_permission(self):
        self.load("clearcompany")
        self.page.control = None
        sp.approve(self.path, "yes", TAB, JOB_URL)
        for mode in ("hold", "auto"):
            self.set_submit(mode)
            for fn, args in (("cc_click", ("Next",)), ("submit_button", ("Submit", True))):
                with self.assertRaisesRegex(sp.Refused, "cannot read"):
                    self.ns[fn](*args)
        self.assertEqual(self.clicks, [])

    def test_approved_helper_clicks(self):
        sp.approve(self.path, "submit it", TAB, JOB_URL)
        ns = self.load("applicantpro")
        ns["ap_click"]("^Submit Application$")
        self.assertEqual(len(self.clicks), 1)


class RunnerClickSteps(_Settings, unittest.TestCase):
    """run/peek.py STEP=click, run/amazon.py STEP=goto, run/adp.py STEP=expand|click, run/clearcompany.py STEP=next,
    run/talemetry.py STEP=click: the runner checks the element it will click (run/_common.check_click); a final one
    needs the gate (stubbed here to refuse), so nothing is clicked."""

    def run_step(self, runner, envs, control, text="", url="https://myjobs.adp.com/northwind/apply", hold_all=False, permission=None):
        self.isolate()
        self.set_submit(permission)
        if permission == "hold":
            sp.approve(self.job(), "yes", TAB, url)
        pg = page(url=url, control=control, text=text)
        ns, clicks, keys = browser(pg)
        common = Path(TK, "run", "_common.py").read_text(encoding="utf-8")
        common = common.replace('exec(open(T + "/core.py", encoding="utf-8").read())', "")
        gates = []

        def require_gate():
            gates.append(1)
            raise SystemExit("REFUSED: run toolkit/run/gate.py for this tab and job first (GATE PASS required)")
        src = Path(TK, "run", runner).read_text(encoding="utf-8")
        src = re.sub(r"^exec\(open\(.*_common\.py.*\n", "", src, flags=re.M)
        noop = lambda *a, **k: None                                   # noqa: E731
        env = dict(envs, TOOLKIT=TK, **({sp.ENV: "hold"} if hold_all else {}))
        with mock.patch.dict(os.environ, env), redirect_stdout(io.StringIO()):
            exec(compile(common, "_common.py", "exec"), ns)
            stubs = dict(attach=noop, open_tab=noop, stub_dialogs=noop, check_application_policy=noop,
                         require_gate=require_gate, _check_site=noop, adp_groups=lambda: [], amz_step=lambda: "step",
                         amz_fields=lambda: {}, cc_errors=lambda: [], cc_page=lambda: "", tm_fields=lambda: [])
            ns.update(stubs)
            real_load = ns["load"]

            def load(*names):
                real_load(*names)
                ns.update(stubs)
            ns["load"] = load
            try:
                exec(compile(src, runner, "exec"), ns)
            except SystemExit as e:
                return clicks, gates, str(e)
        return clicks, gates, ""

    @unittest.skipUnless(NODE, "node is not on PATH")
    def test_peek_with_live_classifier_output(self):
        dom = ControlJsOnAFakeDom()
        dom.setUpClass()
        guarded = ("research", "postal", "verify", "active_step", "q_1", "qAnswer", "q_form", "query_answer",
                   "keywordAnswer", "search_answer", "empty_search")
        searches = ("type_search", "search", "searchrole", "search_form", "exact_q", "exact_query", "exact_keyword",
                    "exact_search")
        for name in guarded + searches + ("initial", "unrelated_step", "anchor", "locale"):
            info = dom.info(name)
            env = {"STEP": "click", "SUB": "x", "CLICK": info["label"]}
            final = name in guarded
            self.assertEqual(info["search"], name in searches, name)
            for hold_all in (False, True):
                with self.subTest(name=name, hold_all=hold_all):
                    clicks, gates, msg = self.run_step("peek.py", env, info, hold_all=hold_all)
                    self.assertEqual(len(clicks), 0 if final else 1, msg)
                    self.assertEqual(gates, [1] if final and not hold_all else [])
                    if final and hold_all:
                        self.assertIn("hold-all", msg)

    def test_unreadable_is_refused_before_the_gate(self):
        for mode in ("hold", "auto"):
            clicks, gates, msg = self.run_step("peek.py", {"STEP": "click", "SUB": "x", "CLICK": "Next"},
                                               None, url=JOB_URL, permission=mode)
            self.assertIn("cannot read", msg)
            self.assertEqual((clicks, gates), ([], []))

    def test_peek_click(self):
        peek = lambda label, control, **kw: self.run_step("peek.py", {"STEP": "click", "SUB": "x", "CLICK": label},  # noqa: E731
                                                          control, **kw)
        review = {"label": "Apply", "tag": "button", "type": "submit", "in_form": True, "form_filled": 0,
                  "page_filled": 0, "page_files": 0}
        self.assertEqual(peek("Apply", review)[:2], ([], [1]))        # a read-only review step: final
        esign = {"label": "Next", "tag": "sdf-button", "esign": True, "host": "myjobs.adp.com"}
        clicks, gates, msg = peek("Next", esign)
        self.assertEqual((clicks, gates), ([], []))                   # the user's step: refused outright
        self.assertIn("user step", msg)
        tm = {"label": "NEXT", "tag": "button", "host": "apply.talemetry.com", "step": ["4", "4"]}
        self.assertEqual(peek("NEXT", tm, url="https://apply.talemetry.com/x")[:2], ([], [1]))
        jsapply = {"label": "Apply now", "tag": "button", "type": "button", "page_filled": 1}
        self.assertEqual(peek("Apply now", jsapply)[:2], ([], [1]))
        gem = {"label": "Apply and save", "tag": "button", "type": "submit", "in_form": True}
        self.assertEqual(peek("Apply and save", gem)[:2], ([], [1]))
        for label, control in (("Apply", {"label": "Apply", "tag": "a", "href": "https://careers.northwind.example/a"}),
                               ("Apply", dict(review, search=True)), ("Next", dict(esign, esign=False)),
                               ("Send code", {"label": "Send code", "tag": "button"})):
            clicks, gates, _ = peek(label, control)
            self.assertEqual((len(clicks), gates), (1, []), control)
        clicks, gates, msg = peek("Submit", SUBMIT, hold_all=True)
        self.assertEqual((clicks, gates), ([], []))                   # hold-all: before the gate
        self.assertIn("hold-all", msg)

    def test_amazon_goto(self):
        clicks, gates, _ = self.run_step("amazon.py", {"STEP": "goto", "JID": "1234567", "STEPNAME": "Submit application"},
                                         SUBMIT)
        self.assertEqual((clicks, gates), ([], [1]))
        nav = {"label": "Job-specific questions", "tag": "a", "href": "#q"}
        clicks, gates, _ = self.run_step("amazon.py", {"STEP": "goto", "JID": "1234567",
                                                       "STEPNAME": "Job-specific questions"}, nav)
        self.assertEqual((len(clicks), gates), (1, []))

    def test_adp_runner(self):
        clicks, gates, _ = self.run_step("adp.py", {"STEP": "expand", "ITEM": "Submit"}, SUBMIT)
        self.assertEqual((clicks, gates), ([], [1]))
        esign = {"label": "Next", "tag": "sdf-button", "esign": True, "host": "myjobs.adp.com"}
        for envs in ({"STEP": "expand", "ITEM": "Next"}, {"STEP": "click", "BTN": "Next"}):
            clicks, gates, msg = self.run_step("adp.py", envs, esign)
            self.assertEqual((clicks, gates), ([], []), envs)
            self.assertIn("electronic signature", msg.lower())
        design = dict(esign, esign=False)                             # "Product Design Engineer - Employment History"
        clicks, gates, _ = self.run_step("adp.py", {"STEP": "click", "BTN": "Next"}, design)
        self.assertEqual((len(clicks), gates), (1, []))
        clicks, gates, _ = self.run_step("adp.py", {"STEP": "expand", "ITEM": "Employer 2"},
                                         {"label": "Employer 2", "tag": "div"})
        self.assertEqual((len(clicks), gates), (1, []))

    def test_clearcompany_and_talemetry_pass_the_element(self):
        link = {"label": "Apply", "tag": "a", "href": "https://careers.northwind.example/apply"}
        clicks, gates, _ = self.run_step("clearcompany.py", {"STEP": "next", "BTN": "Apply", "SUB": "x"}, link)
        self.assertEqual((len(clicks), gates), (1, []))               # an Apply link: navigation, as in peek
        clicks, gates, _ = self.run_step("clearcompany.py", {"STEP": "next", "BTN": "Submit", "SUB": "x"}, SUBMIT)
        self.assertEqual((clicks, gates), ([], [1]))
        clicks, gates, _ = self.run_step("talemetry.py", {"STEP": "click", "CLICK": "Apply"}, link,
                                         url="https://apply.talemetry.com/x")
        self.assertEqual((len(clicks), gates), (1, []))


class GateUploadsAndJobPicking(_Settings, unittest.TestCase):
    """gate.logged_form_upload matches an upload to the form by tab or by whole posting ids in known positions;
    gate.gate_job_for picks a job only on the same exact host (and company on a shared board host)."""

    def setUp(self):
        self.isolate()
        import gate
        self.g = gate
        self.log = Path(self.tmp) / "uploads.jsonl"
        p = mock.patch.object(profile, "UPLOADS", self.log)
        p.start()
        self.addCleanup(p.stop)

    def uploads(self, *rows):
        now = datetime.datetime.now(UTC).isoformat()
        with open(self.log, "w", encoding="utf-8") as f:
            for url, tab in rows:
                rec = {"time": now, "url": url, "source": "resumes/Resume-Backend.pdf", "sha": "a1b2c3d4e5f6"}
                if tab:
                    rec["tab"] = tab
                f.write(json.dumps(rec) + "\n")

    def found(self, url, tab=None):
        return self.g.logged_form_upload(url, tab=tab)

    def test_another_postings_upload_never_counts(self):
        self.uploads(("https://job-boards.greenhouse.io/northwind/jobs/4012345?gh_src=12345678", TAB))
        self.assertIsNone(self.found("https://job-boards.greenhouse.io/northwind/jobs/4999999?gh_src=12345678"))
        self.assertIsNone(self.found("https://job-boards.greenhouse.io/northwind/jobs/4999999?gh_src=12345678", TAB))
        self.assertIsNotNone(self.found("https://job-boards.greenhouse.io/northwind/jobs/4012345"))

    def test_oracle_section_change_on_the_same_posting(self):
        self.uploads((OR_URL + "/apply/section/1", None))
        self.assertIsNotNone(self.found(OR_URL + "/apply/section/4"))
        self.uploads(("https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45/apply/section/1",
                      None))                                          # a short id is still an id: no digit threshold
        self.assertIsNotNone(self.found(
            "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45/apply/section/4"))

    def test_id_less_step_matches_by_tab_only(self):
        self.uploads((WD_URL + "/apply/applyManually", TAB))
        review = "https://northwind.wd5.myworkdayjobs.com/en-US/External/userHome"
        self.assertIsNotNone(self.found(review, TAB))
        self.assertIsNone(self.found(review, TAB2))
        self.assertIsNone(self.found(review))

    def gate(self, url, tab):
        path = self.job(url=url)
        data = json.dumps({"body": "Review your application", "qa": [], "files": []})
        with mock.patch.multiple(self.g, create=True, page_info=lambda: {"url": url}, js=lambda *a: data,
                                 _gate_tab=lambda: tab, posting_locations=lambda *a: ([], None),
                                 _ashby_tiers=lambda *a: []), \
                mock.patch.dict(sys.modules, {"answers_log": types.SimpleNamespace(record=lambda *a, **k: None)}):
            return self.g.gate(path, verbose=False)

    def test_gate_rejects_another_applications_resume(self):
        for source, page_url in CONFLICTS + [(TALEO, TALEO), (MIXED, JOB_URL),
                                              (EMPLOYER, "https://notgreenhouse.io.example/jobs/4012345"),
                                              (JOB_URL + "?gh_src=123456", JOB_URL.replace("4012345", "4999999")
                                               + "?gh_src=123456")]:
            with self.subTest(url=page_url):
                self.uploads((source, TAB))
                fails, warns = self.gate(page_url, TAB if source == PH else TAB2)
                self.assertIn(self.g._NO_RESUME, fails)
                self.assertFalse(any("uploaded earlier" in w for w in warns))

    def test_gate_accepts_same_application_resume(self):
        for source, url, tab in [(TALEO, TALEO, TAB), (EMPLOYER, EMBED, TAB2),
                                 (OR_URL + "/apply/section/1", OR_URL + "/apply/section/4", TAB2)]:
            self.uploads((source, TAB))
            fails, warns = self.gate(url, tab)
            self.assertEqual(fails, [])
            self.assertTrue(any("uploaded earlier" in w for w in warns))

    def test_idless_resume_uses_recorded_job_when_known(self):
        self.uploads((TALEO, TAB))
        row = json.loads(self.log.read_text())
        for name, tab, allowed in ((OTHER, TAB, False), (NAME, TAB2, True)):
            self.log.write_text(json.dumps(dict(row, job=name)), encoding="utf-8")
            self.assertEqual(self.g._NO_RESUME not in self.gate(TALEO, tab)[0], allowed)

    def test_auto_job_matching_after_redirect(self):
        path = self.job(url=AMAZON)
        with mock.patch.object(jobfiles, "paths", return_value=[path]):
            self.assertEqual(self.g.gate_job_for(ACCOUNT), path)
            self.assertIsNone(self.g.gate_job_for(ACCOUNT.replace("2841234", "2841235")))
        self.uploads((AMAZON, TAB))
        self.assertIsNone(self.found(ACCOUNT, TAB))

    def test_auto_job_matching_checks_conflicts_before_overlap(self):
        for source, url in CONFLICTS + [(EMPLOYER, "https://notgreenhouse.io.example/jobs/4012345")]:
            with mock.patch.object(jobfiles, "paths", return_value=[self.job(url=source)]):
                self.assertIsNone(self.g.gate_job_for(url))
        path = self.job(url=EMPLOYER)
        with mock.patch.object(jobfiles, "paths", return_value=[path]):
            self.assertEqual(self.g.gate_job_for(EMBED), path)

    def test_job_picking_stays_on_the_tenant_and_company(self):
        files = {
            "or.md": {"status": "ready_to_fill",
                      "url": "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45678"},
            "ab.md": {"status": "ready_to_fill",
                      "url": "https://jobs.ashbyhq.com/northwind/11111111-2222-3333-4444-555555555555"},
        }
        fake = types.ModuleType("jobfiles")
        fake.paths = lambda closed=False, **k: list(files)
        fake.read = lambda p: files[p]
        with mock.patch.dict(sys.modules, {"jobfiles": fake}):
            self.assertIsNone(self.g.gate_job_for(
                "https://ezzz.fa.em2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45678/apply/section/1"))
            self.assertIsNone(self.g.gate_job_for(
                "https://jobs.ashbyhq.com/contoso/11111111-2222-3333-4444-555555555555/application"))
            self.assertEqual(self.g.gate_job_for(
                "https://jobs.ashbyhq.com/northwind/11111111-2222-3333-4444-555555555555/application"), "ab.md")
            self.assertEqual(self.g.gate_job_for(
                "https://eabc.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/45678/apply/section/1"),
                "or.md")


class EverySubmitPathIsGuarded(unittest.TestCase):
    """A sweep, not a list: every function in toolkit/*.py and every function or STEP branch in toolkit/run/*.py that
    clicks with a raw primitive (click_at_xy, a CDP mouse event, an in-page .click()) must call a guard before its
    first click, or be listed in ALLOW with the reason its target is never a final control. click_expr / raw_click run
    the classifier themselves (core.control_guard), so clicks through them are covered and checked separately. The
    sweep reads code: it cannot see what a live page puts under the click."""
    GUARDS = {"control_guard", "submit_guard", "submit_click_guard", "point_guard", "require_gate", "check_click",
              "guard", "adp_final_guard"}
    PICK = "an option / radio / checkbox / text box pick inside a form step"
    UPLOAD = "opens the file chooser or the resume edit control"
    ALLOW = {
        "adp.py:sdf_type": PICK, "adp.py:sdf_select_open": PICK, "adp.py:sdf_pick": PICK, "adp.py:adp_resume": UPLOAD,
        "amazon.py:amz_radio": PICK, "amazon.py:amz_month": PICK,
        "amazon.py:amz_review": "expands 'Show all answers' on the review page",
        "clearcompany.py:_check": PICK, "dayforce.py:df_sel": PICK,
        "gmail.py:gm_read_first": "opens an email in the user's inbox (Gmail consent), not a form",
        "greenhouse.py:gcombo": PICK, "greenhouse.py:gh_consents": "ticks the GDPR boxes under the ats_terms consent",
        "jazzhr.py:jz_resume": UPLOAD, "jazzhr.py:_jz_put": PICK, "jobvite.py:jv_resume": UPLOAD,
        "jobvite.py:_jv_put": PICK, "jobvite.py:jv_next": "page 1 -> page 2 after the page-1 gate; the send is jv_submit",
        "linkedin.py:fetch_jds": "expands 'see more' on a job description",
        "linkedin.py:ea_upload": "clicks only an upload control: the label is checked (upload words, not final) and "
                                 "the element must be a file input's label or sit beside one",
        "linkedin.py:click": "ea_upload's chooser click (see linkedin.py:ea_upload)",
        "linkedin.py:ea_open": "opens the Easy Apply dialog (no form yet)",
        "linkedin.py:edit_edu": "the dialog's 'Edit, Education' button",
        "oracle.py:edit_item": "a timeline entry's edit button", "oracle.py:clear_combo": PICK,
        "oracle.py:o_edit_index": "a timeline entry's edit button",
        "paycom.py:pc_qradio": PICK, "paycom.py:pc_radio_after": PICK, "paycom.py:pc_idradio": PICK,
        "paylocity.py:py_pick": PICK, "paylocity.py:py_listbox": PICK, "smartrecruiters.py:sr_select": PICK,
        "successfactors.py:sf_pick": PICK, "successfactors.py:sf_date": PICK, "successfactors.py:sf_radio": PICK,
        "successfactors.py:sf_swap_resume": UPLOAD, "successfactors.py:sf_fill_dropdowns": PICK,
        "successfactors.py:sf_job_questions": PICK, "successfactors.py:click_opt": PICK,
        "talemetry.py:tm_launch": "the careers page's javascript Apply link that opens the iframe application",
        "taleo.py:t_radio": PICK, "vcboards.py:a16z_browser": "'show more jobs' on a job board",
        "workable.py:wk_yes": PICK, "workday.py:_wd_prompt_pick": PICK, "workday.py:_wd_fill": PICK,
        "workday.py:wd_source_linkedin": PICK, "workday.py:wd_source": PICK, "workday.py:wd_autofill_page": PICK,
        "workday.py:wd_disability": PICK, "workday.py:click_opt": PICK,
        "run/gcal.py:step=import": "Google Calendar's import dialog, not an application",
        "run/li_msg.py:step=compose": "LinkedIn message (its own linkedin / outreach consent gate, not an application)",
        "run/li_msg.py:step=send": "LinkedIn message (its own linkedin / outreach consent gate, not an application)",
        "run/revolut.py:put": "focuses a text box before typing",
        "run/revolut.py:step=open": "rejects the cookie banner", "run/revolut.py:step=radio": PICK,
        "run/wellfound.py:open_dialog": "opens the Apply dialog; STEP=send is guarded",
    }

    @staticmethod
    def name(call):
        f = call.func
        return f.id if isinstance(f, ast.Name) else getattr(f, "attr", "")

    def is_click(self, call):
        n = self.name(call)
        if n == "click_at_xy":
            return True
        if n == "cdp" and call.args and isinstance(call.args[0], ast.Constant) \
                and call.args[0].value == "Input.dispatchMouseEvent":
            return True
        return n == "js" and any(isinstance(c, ast.Constant) and isinstance(c.value, str) and "click()" in c.value
                                 for c in ast.walk(call))

    def units(self, rel):
        tree = ast.parse(Path(TK, rel).read_text(encoding="utf-8"))
        out = [(n.name, n.body) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        if rel.startswith("run/"):
            for n in ast.walk(tree):
                if isinstance(n, ast.If) and isinstance(n.test, ast.Compare) and isinstance(n.test.left, ast.Name) \
                        and n.test.left.id == "step" and isinstance(n.test.comparators[0], ast.Constant):
                    out.append(("step=%s" % n.test.comparators[0].value, n.body))
        return out

    def test_sweep(self):
        files = sorted(f for f in os.listdir(TK) if f.endswith(".py")) + \
            sorted("run/" + f for f in os.listdir(os.path.join(TK, "run")) if f.endswith(".py"))
        unguarded, seen = [], set()
        for rel in files:
            for unit, body in self.units(rel):
                calls = [c for s in body for c in ast.walk(s) if isinstance(c, ast.Call)]
                clicks = sorted(c.lineno for c in calls if self.is_click(c))
                if not clicks:
                    continue
                key = "%s:%s" % (rel, unit)
                if rel == "core.py" and unit in ("click_expr", "raw_click", "submit_button"):
                    continue                                          # checked in test_click_primitives_classify_first
                guards = sorted(c.lineno for c in calls if self.name(c) in self.GUARDS)
                if guards and guards[0] <= clicks[0]:
                    continue
                seen.add(key)
                if key not in self.ALLOW:
                    unguarded.append("%s line %d" % (key, clicks[0]))
        self.assertEqual(unguarded, [], "raw clicks with no guard before them (guard them, or add to ALLOW with why)")
        self.assertEqual(sorted(set(self.ALLOW) - seen), [], "ALLOW entries that no longer click unguarded")

    def test_click_primitives_classify_after_the_scroll(self):
        tree = ast.parse(Path(TK, "core.py").read_text(encoding="utf-8"))
        for fn in (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("click_expr", "raw_click")):
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
            guard = min(c.lineno for c in calls if self.name(c) == "control_guard")
            scroll = max(c.lineno for c in calls if self.name(c) == "center_of")
            click = min(c.lineno for c in calls if self.is_click(c))
            self.assertLess(scroll, click, fn.name)
            self.assertTrue(scroll <= guard < click, fn.name)

    def test_send_steps_resolve_one_job(self):
        """ashby / greenhouse / lever / wd / wellfound: run_job() once, the gate and the submit policy on that job."""
        for name, step in (("ashby", "send"), ("greenhouse", "send"), ("lever", "send"), ("wd", "submit"),
                           ("wellfound", "send")):
            src = Path(TK, "run", name + ".py").read_text(encoding="utf-8")
            body = src.split('step == "%s":' % step, 1)[1].split("\nelif step", 1)[0]
            self.assertIn("path = run_job()", body, name)
            self.assertIn("gate(path)", body, name)
            self.assertIn("gate_blocks(", body, name)
            self.assertIn("submit_guard(path)", body, name)
            self.assertNotIn('startswith("GATE:")', body, name)
        wf = Path(TK, "run", "wellfound.py").read_text(encoding="utf-8").split('elif step == "send":', 1)[1]
        self.assertLess(wf.index("submit_guard(path)"), wf.index("save_answers("))
        self.assertLess(wf.index("submit_guard(path)"), wf.index("Send application"))

    def test_explicit_submit_functions_guard_first(self):
        """Each named send guards before any click, whatever a control read returns."""
        sends = {"amazon.py": "amz_submit", "applicantpro.py": "ap_submit", "linkedin.py": "ea_submit",
                 "oracle.py": "o_submit", "paylocity.py": "py_send", "smartrecruiters.py": "sr_submit",
                 "talemetry.py": "tm_submit", "taleo.py": "t_submit", "workday.py": "wd_submit",
                 "jazzhr.py": "jz_submit", "jobvite.py": "jv_submit"}
        clicky = {"click_expr", "raw_click", "click_at_xy", "sr_next", "tm_click", "amz_click", "ap_click", "ea_click"}
        for rel, fn_name in sends.items():
            tree = ast.parse(Path(TK, rel).read_text(encoding="utf-8"))
            fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call)]
            guard = min(c.lineno for c in calls if self.name(c) in ("submit_guard", "guard"))
            first = min(c.lineno for c in calls if self.name(c) in clicky)
            self.assertLess(guard, first, fn_name)
        for rel, fn_name in (("greenhouse.py", "gh_submit"), ("gem.py", "gem_send"), ("lever.py", "lv_send"),
                             ("rippling.py", "rp_apply"), ("workable.py", "wk_submit")):
            src = ast.unparse(next(n for n in ast.walk(ast.parse(Path(TK, rel).read_text(encoding="utf-8")))
                                   if isinstance(n, ast.FunctionDef) and n.name == fn_name))
            self.assertIn("submit_button(", src, fn_name)             # submit_button(do=True) guards first


if __name__ == "__main__":
    unittest.main()
