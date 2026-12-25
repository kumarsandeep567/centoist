"""Heads-up flags on the triage row (culture red flags, JDs asking for links to the applicant's own writing)
and form prep naming a likely knockout (no-visa JD + a visa-status question) and a required writing link. No score
changes. There are no built-in employer lists: company_rules and portal_only flag nobody by default."""
import builtins
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import heads_up as h  # noqa: E402

AGENT_SHOP = ("Go and Redis. Last quarter our AI agents produced 120K lines of code. You must already build this way.")


class Culture(unittest.TestCase):
    def test_agent_volume_and_hours(self):
        c = h.culture(AGENT_SHOP)
        self.assertIn("CULTURE HEADS-UP", c)
        self.assertIn("agent-written code boasted by volume", c)
        self.assertIn("expects agent-first workflow", c)
        self.assertIn("weeks beyond 40 hours",
                      h.culture("Shifts often run beyond a normal 40-hour week. Does that work for you?"))

    def test_code_volume_wordings(self):
        for jd in ("We have shipped 1.2M lines of code written by Claude.", "Our 50,000 LOC codebase is maintained by AI agents.",
                   "Coding agents wrote 80% of our code last quarter.", "AI generated 300k lines in a month."):
            self.assertIn("agent-written code", h.culture(jd), jd)

    def test_code_volume_needs_thousands_and_agents(self):
        for jd in ("Write 3 lines of code a day with AI.", "Our codebase has 200K lines of Go.",
                   "Maintain 10 lines of business with AI tools.", "We build AI agents for finance teams."):
            self.assertEqual(h.culture(jd), "", jd)

    def test_hours_wordings(self):
        for jd in ("Expect 50+ hour work weeks.", "We work 60 hours a week.", "a 70-hour week is normal",
                   "Shifts may run in excess of 40 hours when a release is close.",
                   "You will regularly work well past 40 hours per week."):
            self.assertIn("weeks beyond 40 hours", h.culture(jd), jd)

    def test_hours_not_flagged(self):
        for jd in ("This is a 40 hours per week position.", "Full-time, 40-hour week.",
                   "Non-exempt employees receive overtime for hours worked over 40 hours in a workweek.",
                   "Choose anywhere from 15 to 55 hours each week.", "Weekly hours: 25-65 hours per week, set by you.",
                   "Some on-call shifts fall on nights and weekends.",
                   "You have been hacking on agents on nights and weekends.", "80 hours of PTO per year."):
            self.assertEqual(h.culture(jd), "", jd)

    def test_round2_wordings(self):
        # a range above 40, "/week", long days, six-day weeks, 996, "% of our code ... by AI"
        for jd in ("Expect to work 50-60 hours per week.", "This is a hardcore, in-office, 70 hours/week role.",
                   "Our engineers routinely put in 12-hour days.", "We work 6 days a week.", "We work six days per week.",
                   "We embrace a 996 work culture.", "Most of the team is working 996.", "90% of our code is written by AI.",
                   "Our last staff poll put the typical load at 58 hours/week."):
            self.assertTrue(h.culture(jd), jd)
        for jd in ("Process 500k lines of logs with AI tools.", "Team of 996 people.", "Hours: 30-50 hours per week.",
                   "40 to 60 hours per week depending on season", "8-hour days, 5 days a week.", "Our code is 90% tested with AI help."):
            self.assertEqual(h.culture(jd), "", jd)

    def test_already_work_that_way_wordings(self):
        self.assertTrue(h.culture("You must already work this way."))
        self.assertEqual(h.culture("You will learn to work that way."), "")

    def test_agent_first_workflow_phrases(self):
        # one neutral label for several agent-first culture phrases
        for jd in ("You already ship this way, with agents in the loop.", "You need to already code the same way.",
                   "We run an agent-first workflow on every team.", "Agent-first development is how we plan sprints.",
                   "Mandatory use of coding agents on every ticket."):
            self.assertIn("expects agent-first workflow", h.culture(jd), jd)
        for jd in ("We build agents first for retail customers.", "Coding agents are optional here.",
                   "You will work this way once onboarded."):
            self.assertEqual(h.culture(jd), "", jd)


class CompanyRules(unittest.TestCase):
    def test_others_none(self):
        for c in ("Example Corp", "Acme Robotics", "", None):
            self.assertEqual(h.company_rules(c), [])
            self.assertEqual(h.company_rules(c, "Join our data security team"), [])
            self.assertEqual(h.portal_only(c, "https://www.linkedin.com/jobs/view/1"), "")


class WritingLinks(unittest.TestCase):
    def test_writing_jd(self):
        jd = "Application extras: send links to code you wrote, demos, and technical writing you have published."
        self.assertIn("PUBLIC WRITING LINKS ASKED", h.writing_jd(jd))
        self.assertTrue(h.writing_jd("Please share 2 writing samples."))
        self.assertEqual(h.writing_jd("You will write docs and blog posts for developers."), "")
        # duties, not application asks
        self.assertEqual(h.writing_jd("Share articles and best practices with the team."), "")
        self.assertEqual(h.writing_jd("Provide documentation and articles for customers."), "")
        self.assertTrue(h.writing_jd("Please send us a few articles you have published."))
        self.assertTrue(h.writing_jd("Include URLs for blog posts you wrote."))

    def test_fields(self):
        for lab in ("Link to a blog post or article you've written", "Writing sample", "Please share a URL to your technical writing",
                    "Tutorial or article link", "Have you written any technical blog posts? If so, share links"):
            self.assertTrue(h.writing_link_field(lab), lab)
        for lab in ("Website, blog, or portfolio URL", "LinkedIn URL", "GitHub profile", "Link to your written consent form",
                    "Personal website"):
            self.assertFalse(h.writing_link_field(lab), lab)


class VisaKnockout(unittest.TestCase):
    def test_no_visa_jd(self):
        for jd in ("Applicants must be authorized to work in the U.S. without requirement of employment sponsorship/visa.",
                   "Heads-up: the company cannot offer visa sponsorship for any opening on this team.",
                   "Please note there is no visa sponsorship tied to this req.",
                   "Sponsorship is not available.", "Candidates must not require sponsorship now or in the future.",
                   # more no-sponsorship wordings
                   "This role is not eligible for visa sponsorship.", "Acme does not sponsor.",
                   "Applicants are hired as employees without sponsorship of any kind.", "Fair warning: we don't sponsor.",
                   "Visa sponsorship: not available", "We are unable to sponsor work authorization.",
                   "The hiring team is not able to sponsor new hires.",
                   "Role type: contract-to-hire, not eligible for immigration sponsorship."):
            self.assertTrue(h.no_visa_jd(jd), jd)
        for jd in ("We sponsor visas for qualified candidates.", "Must be authorized to work in the United States.", "",
                   "We are able to sponsor H-1B visas.", "Sponsorship available for the right candidate."):
            self.assertEqual(h.no_visa_jd(jd), "", jd)

    def test_visa_status_question(self):
        for lab in ("Are you currently on an EAD or a visa?", "What is your current visa status?",
                    "Are you currently on an H-1B? If yes, will you require sponsorship?", "Immigration status",
                    "What is your current work authorization status?", "Which visa do you currently hold?",
                    "Do you currently hold a visa?", "Are you a U.S. citizen, permanent resident, or on a visa?",
                    "EAD extension end date"):
            self.assertTrue(h.visa_status_question(lab), lab)
        for lab in ("Will you now or in the future require sponsorship for employment visa status (e.g., H-1B)?",
                    "Would you like to opt in to text messages?", "Opt-out of marketing emails",
                    "Are you legally authorized to work in the United States?", "Do you need sponsorship (H-1B) to work here?",
                    "Would you like to opt into text message updates?", "If you opt to receive SMS, check here",
                    "Opt in to SMS"):
            self.assertFalse(h.visa_status_question(lab), lab)


class RowsMdFlags(unittest.TestCase):
    def test_flags_line(self):
        d = tempfile.mkdtemp()
        try:
            src = os.path.join(d, "rows.json")
            with open(src, "w", encoding="utf-8") as f:
                json.dump([{"company": "Example Corp", "title": "Founding Engineer", "jd": AGENT_SHOP},
                           {"company": "Acme Robotics", "title": "DevRel", "jd": "Please share 2 writing samples."},
                           {"company": "Example Payments", "title": "SWE", "jd": "Build payments."}], f)
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TK, "cli", "rows_md.py"), "board", src, d,
                                "--name", "T", "--no-keywords"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            rows = open(os.path.join(d, "T", "rows.md"), encoding="utf-8").read().split("======== ROW")
            self.assertIn("CULTURE HEADS-UP", rows[1])
            self.assertIn("PUBLIC WRITING LINKS ASKED", rows[2])
            self.assertNotIn("flags:", rows[3])
        finally:
            shutil.rmtree(d)


class FormPrep(unittest.TestCase):
    JD = "## Job description\nApplicants must be authorized to work in the U.S. without sponsorship or a visa.\n"

    def _run(self, fields, jd=None, notes="n", plan_out=None, sponsor=True):
        """sponsor: what profile.needs_sponsorship() returns (the knockout flag shows only when True)."""
        import form_prep
        import form_rules
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            with open(p, "w", encoding="utf-8") as f:
                f.write("---\ncompany: X\ntitle: Y\nlocation: Springfield, IL\napply_url: https://boards.greenhouse.io/x/jobs/1\n"
                        "resume: backend\n---\n\n## Notes\n" + notes + "\n\n" + (self.JD if jd is None else jd))
            plan = {"company": "X", "title": "Y", "ats": "greenhouse", "token": "x", "job_id": "1",
                    "fields": [dict({"kind": "ask", "required": True, "options": [], "src": "", "answer": None}, **f) for f in fields]}
            out = io.StringIO()
            with mock.patch.object(form_rules, "load_rules", lambda *a, **k: {"rules": []}), \
                 mock.patch.object(form_rules, "plan_for", lambda *a, **k: dict(plan)), \
                 mock.patch.object(form_rules, "jd_range", lambda *a, **k: None), \
                 mock.patch.object(form_prep.jobfiles, "set_fields", lambda *a, **k: None), \
                 mock.patch.object(form_prep._profile, "needs_sponsorship", lambda: sponsor), \
                 mock.patch.object(sys, "argv", ["form_prep.py", p] + (["--out", plan_out] if plan_out else [])), \
                 contextlib.redirect_stdout(out):
                form_prep.main()
            return out.getvalue()
        finally:
            shutil.rmtree(d)

    def test_likely_knockout(self):
        o = self._run([{"label": "Are you currently on an EAD or a visa?"}])
        self.assertIn("LIKELY KNOCKOUT", o)
        self.assertNotIn("LIKELY KNOCKOUT", self._run([{"label": "Will you require sponsorship (e.g., H-1B)?"}]))
        self.assertNotIn("LIKELY KNOCKOUT", self._run([{"label": "Would you like to opt into text message updates?"}]))
        self.assertNotIn("LIKELY KNOCKOUT", self._run([{"label": "What is your current visa status?"}],
                                                      jd="## Job description\nWe sponsor visas.\n"))

    def test_plan_keys(self):
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "plan.json")
            self._run([{"label": "Are you currently on an EAD or a visa?"},
                       {"label": "Link to an article you've written"}], plan_out=out)
            plan = json.load(open(out, encoding="utf-8"))[0]
            self.assertIn("form: 'Are you currently on an EAD", plan["likely_knockout"])
            self.assertEqual(plan["writing_link"], "Link to an article you've written")
        finally:
            shutil.rmtree(d)

    def test_no_knockout_when_the_profile_needs_no_sponsorship(self):
        q = [{"label": "Are you currently on an EAD or a visa?"}]
        for sponsor in (False, None):
            self.assertNotIn("LIKELY KNOCKOUT", self._run(q, sponsor=sponsor))
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "plan.json")
            self._run(q, plan_out=out, sponsor=False)
            self.assertNotIn("likely_knockout", json.load(open(out, encoding="utf-8"))[0])
        finally:
            shutil.rmtree(d)

    def test_only_the_jd_section_counts(self):
        # "no visa sponsorship" in Notes (our own text) is not the JD
        o = self._run([{"label": "Are you currently on an EAD or a visa?"}],
                      jd="## Job description\nWe sponsor visas.\n", notes="Gap: no visa sponsorship mentioned anywhere")
        self.assertNotIn("LIKELY KNOCKOUT", o)

    def test_writing_link_required(self):
        self.assertIn("PUBLIC WRITING LINK REQUIRED", self._run([{"label": "Link to an article you've written"}]))
        self.assertNotIn("PUBLIC WRITING LINK REQUIRED",
                         self._run([{"label": "Link to an article you've written", "required": False}]))

    def test_culture_question(self):
        o = self._run([{"label": "Shifts often run beyond a normal 40-hour week. Does that work for you?"}])
        self.assertIn("CULTURE HEADS-UP", o)


class FlagPins(unittest.TestCase):
    """Alternatives and call-site details no earlier test pinned."""

    def test_culture_lists_a_pattern_once(self):
        c = h.culture("Expect 50+ hour work weeks. Some months we work 60 hours a week.")
        self.assertEqual(c.count("weeks beyond 40 hours"), 1)

    def test_you_already_work_that_way(self):
        c = h.culture("If you already work that way, apply.")
        self.assertIn("expects agent-first workflow", c)
        self.assertIn("already work that way", c)                 # the quoted context
        self.assertIn("weeks beyond 40 hours", h.culture("We have 60-hour weeks."))

    def test_writing_profile_exclusion_and_bare_phrases(self):
        self.assertFalse(h.writing_link_field("Portfolio or writing sample link"))
        self.assertTrue(h.writing_link_field("Writing sample link"))
        self.assertTrue(h.writing_jd("A writing sample is required."))
        self.assertTrue(h.writing_jd("We review a portfolio of technical writing."))

    def test_no_visa_first_alternative_and_abbreviations(self):
        # only the "authorized / eligible to work ... without ... visa / sponsor" alternative matches these; the U.S. and
        # the decimal need the period handling
        for jd in ("Hires need to be authorized to work in the U.S. on day one, without an employer-sponsored visa.",
                   "Must be eligible to work (about 3.5 days onsite) without an employer-sponsored visa.",
                   "Every hire is authorized to work in the US without being sponsored by us."):
            self.assertTrue(h.no_visa_jd(jd), jd)
        self.assertEqual(h.no_visa_jd("Staff are authorized to work in the US. Without exception, visa questions go to HR."), "")

    def test_no_visa_inner_alternatives(self):
        # wordings that exercise each inner alternative
        for jd in ("We do not offer immigration sponsorship.", "We cannot provide visa sponsorship.",
                   "Acme will not sponsor applicants for this role.", "Sponsorship not offered.",
                   "The company does not support visas for this role.", "We do not provide sponsorship for this role.",
                   "We do not support immigration cases.", "We are not providing visa sponsorship.",
                   "We will not offer visa sponsorship.", "Candidates should not require visa sponsorship to start."):
            self.assertTrue(h.no_visa_jd(jd), jd)

    def test_visa_status_single_alternatives(self):
        for lab in ("EAD expiration date", "H-1B start date", "J-1 status", "TN visa holder?"):
            self.assertTrue(h.visa_status_question(lab), lab)
        self.assertFalse(h.visa_status_question("Will sponsorship be required (H-1B)?"))
        # each _DIRECT verb / object decides alone: the label also asks about sponsorship
        for lab in ("Are you currently in J-1 status, and will you require sponsorship?",
                    "Are you holding an EAD, and will you need sponsorship?",
                    "Are you a holder of a J-1, and will you require sponsorship?",
                    "Are you working on an EAD now, and will you require sponsorship?",
                    "Are you employed on an H-1B, and will you need sponsorship?",
                    "Are you on an H-1B, and will you require sponsorship?",
                    "Are you on a visa, and will you require sponsorship?"):
            self.assertTrue(h.visa_status_question(lab), lab)


class FlagEdgePins(unittest.TestCase):
    """Each case is decided by one alternative only."""

    def test_no_visa_single_alternatives(self):
        for jd in ("Acme cannot transfer or sponsor a work visa.",                                 # sponsor (2nd alt)
                   "Applicants able to work in the US without any visa sponsored by an employer are welcome.",  # able (1st alt)
                   "Candidates are hired without the need for sponsorship.",                     # 'the need for'
                   "We offer no immigration sponsorship."):                                      # no immigration sponsorship
            self.assertTrue(h.no_visa_jd(jd), jd)

    def test_visa_status_single_alternatives(self):
        for lab in ("Are you on a work visa that requires sponsorship?",    # _DIRECT bare 'visa' object
                    "EAD eligible?", "H-1B holder?", "Visa category", "Current visa", "Type of work authorization",
                    "Do you currently hold a visa?", "Did you hold a visa before?",
                    "Currently on a student visa?", "Currently on a work visa?",
                    "What is your work authorization?", "What is your visa?", "Visa status", "Visa type"):
            self.assertTrue(h.visa_status_question(lab), lab)


if __name__ == "__main__":
    unittest.main()
