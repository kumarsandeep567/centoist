"""Applied-before and GPA rules.

1. "Have you previously applied?" / "worked for or applied to X?" with no application on record: No; never No at a
   former employer (a company rule marked kind ask).
2. A GPA asked alone gets the profile's GPA rule (3.40 in the fixture); one-decimal lists get it rounded.
Fixture rules are made up; ProfileFile loads temporary rules."""
import json
import os
import sys
import unittest
from profile_fixture import fixture_rules
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import form_rules as fr  # noqa: E402
import same_company  # noqa: E402

YN = ("Yes", "No")
FORMER = {"company": "Globex|Initech ?Labs", "q": "(ever|previously|been)( been)? (worked|employed) (for|at|by|with)", "kind": "ask"}
COMBINED = {"q": r"(worked|been employed|employed).{0,40}\b(or|/|and)\b.{0,20}\b(applied|interviewed)\b|\bapplied\b.{0,40}\b(or|/|and)\b.{0,20}\b(worked|been employed|employed)\b",
            "applied_before": True, "no_when_unknown": True}
APPLIED = {"q": r"(previously|ever|already|before) (applied|submitted an application)|applied (to|at|with|for) .{0,60}\b(before|previously|in the past)\b|have you (ever )?applied|\bsubmitted an application\b",
           "not": "worked|employed|employee|interned|contractor", "applied_before": True, "no_when_unknown": True}
WORKED_NO = {"q": "(ever|previously)( been)? (worked|employed) (for|at|by|with)", "a": ["^No"], "text": "No"}
GPA = {"q": r"\b(gpa|grade point average|cgpa)\b",
       "not": r"bachelor|undergrad|high school|secondary|minimum|at least|or (higher|above|better|more)|above|below|greater than"
              r"|more than|less than|exceed|(?<![\d.])[0-3](\.\d+)?(?![\d.])|(what|which) (grading )?scale|scale (used|type)|format|if (any|applicable)|transcript|overall result|each degree|all degrees|per degree|both degrees",
       "a": [r"^\s*3\.40\b", r"^\s*3\.4(?![\d])"], "text": "3.40"}
RULES = {"rules": [FORMER, COMBINED, WORKED_NO, APPLIED, GPA], "profile": {}}
PRIOR = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": "2099-12-01"}]


def run(label, opts=YN, company="Acme", prior=(), rules=RULES):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: rules), \
         mock.patch.object(same_company, "earlier", lambda c, exclude=None: list(prior)):
        fr.set_job("Springfield, IL", today="2099-12-13", rules=rules)
        return fr.decide({"name": "q", "label": label, "type": "multi_value_single_select" if opts else "input_text",
                          "required": True, "options": list(opts), "group": ""}, rules["rules"], company, False)[:2]


class AppliedNoRecord(unittest.TestCase):
    def test_no_record_is_no(self):
        self.assertEqual(run("Have you previously applied to Acme?"), ("auto", "No"))
        self.assertEqual(run("Have you ever worked for or applied to Acme?"), ("auto", "No"))
        self.assertEqual(run("Have you applied to Acme in the last 12 months?"), ("auto", "No"))

    def test_record_is_yes(self):
        self.assertEqual(run("Have you previously applied to Acme?", prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(run("Have you ever worked for or applied to Acme?", prior=PRIOR), ("auto", "Yes"))

    def test_former_employer_never_no(self):
        for c in ("Globex Corp", "Initech Labs", "InitechLabs"):
            self.assertEqual(run("Have you previously applied to %s?" % c, company=c), ("ask", None), c)
            self.assertEqual(run("Have you ever applied to or worked for %s?" % c, company=c)[0], "ask", c)
        # a former employer with an application on record still says Yes
        self.assertEqual(run("Have you previously applied to Globex Corp?", company="Globex Corp", prior=PRIOR), ("auto", "Yes"))

    def test_guard_needs_kind_ask(self):
        not_ask = dict(FORMER, kind="auto", a=["^No"])
        rules = {"rules": [not_ask, COMBINED, APPLIED], "profile": {}}
        self.assertEqual(run("Have you previously applied to Globex Corp?", company="Globex Corp", rules=rules), ("auto", "No"))
        no_company = {k: v for k, v in FORMER.items() if k != "company"}
        rules = {"rules": [no_company, COMBINED, APPLIED], "profile": {}}
        self.assertEqual(run("Have you previously applied to Globex Corp?", company="Globex Corp", rules=rules), ("auto", "No"))

    def test_without_flag_still_asks(self):
        rules = {"rules": [dict(APPLIED, no_when_unknown=False)], "profile": {}}
        self.assertEqual(run("Have you previously applied to Acme?", rules=rules)[0], "ask")


class GpaAlone(unittest.TestCase):
    def test_answered(self):
        for lab in ("GPA", "What is your cumulative GPA?", "Graduate GPA", "Grade Point Average", "CGPA", "GPA (on a 4.0 scale)",
                    "Master's GPA", "GPA (most recent term)", "GPA (on a 4-point scale)", "GPA (on a 4.0 scale)",
                    "GPA (4.00 scale)", "GPA out of 4"):
            self.assertEqual(run(lab, ()), ("auto", "3.40"), lab)
        self.assertEqual(run("GPA", ("3.3", "3.4", "3.5")), ("auto", "3.4"))
        self.assertEqual(run("GPA", ("3.39", "3.40", "3.41")), ("auto", "3.40"))
        self.assertEqual(run("GPA", ("3.39", "3.41")), ("ask", None))

    def test_asks(self):
        for lab in ("Undergraduate GPA", "Bachelor's GPA", "Bachelor degree GPA", "undergraduate GPA", "High school GPA", "Secondary school GPA",
                    "Minimum GPA met?", "Do you have a GPA of at least 3.0?", "GPA 3.0 or higher?", "Is your GPA above 3.5?",
                    "Was your GPA below 3.0?", "What grading scale is your GPA on?", "Which scale does your GPA use?",
                    "GPA scale used", "GPA format", "GPA (if applicable)", "GPA, if any", "Upload transcript with GPA",
                    "Overall Result (GPA)", "GPA or better?", "GPA or more?", "GPA or above?",
                    "Do you have a GPA greater than 3?",
                    "GPA more than 3.5?", "GPA less than 3?", "Does your GPA exceed 3.5?",
                    "Please list your GPA for each degree", "GPA for all degrees",
                    "GPA per degree", "GPA for both degrees", "Is your GPA 3?", "GPA 3.25+?", "GPA (3 or more)"):
            self.assertEqual(run(lab, ())[0], "ask", lab)
        self.assertEqual(run("GPA", ("3.0-3.19", "3.2-4.0")), ("ask", None))


class GuardAndGpaPins(unittest.TestCase):
    """Each guard detail, fixture alternative and GPA word decides alone."""

    def test_guard_case_and_unanchored(self):
        self.assertEqual(run("Have you previously applied to GLOBEX CORP?", company="GLOBEX CORP"), ("ask", None))
        self.assertEqual(run("Have you previously applied to The Initech Labs?", company="The Initech Labs"), ("ask", None))

    def test_combined_flag(self):
        self.assertEqual(run("Have you applied to Acme or worked there?"), ("auto", "No"))
        rules = {"rules": [FORMER, dict(COMBINED, no_when_unknown=False), APPLIED], "profile": {}}
        self.assertEqual(run("Have you applied to Acme or worked there?", rules=rules)[0], "ask")

    def test_former_q(self):
        for lab in ("Have you ever worked for Globex Corp?", "Have you previously worked at Globex Corp?",
                    "Have you ever employed by Globex Corp?", "Have you ever worked with Globex Corp?"):
            self.assertEqual(run(lab, company="Globex Corp"), ("ask", None), lab)

    def test_worked_no(self):
        for lab in ("Have you ever worked for Acme?", "Have you previously worked at Acme?",
                    "Have you ever been employed by Acme?", "Have you ever worked with Acme?"):
            self.assertEqual(run(lab), ("auto", "No"), lab)
        self.assertEqual(run("Have you ever worked for Acme?", ()), ("auto", "No"))

    def test_gpa_words_without_numbers(self):
        for lab in ("Is your GPA at least a B?", "GPA or higher?", "Is your GPA above a B?", "Was your GPA below a B?",
                    "Is your GPA greater than a B?", "Is your GPA more than a B?", "Is your GPA less than a B?",
                    "Does your GPA exceed a B?", "GPA scale type", "GPAX"):
            self.assertEqual(run(lab, ())[0], "ask", lab)

    def test_gpa_options_anchored(self):
        self.assertEqual(run("GPA", ("3.0-3.40", "3.40-4.0")), ("auto", "3.40-4.0"))
        self.assertEqual(run("GPA", ("3.0-3.4", "3.4-4.0")), ("auto", "3.4-4.0"))
        self.assertEqual(run("GPA", ("3.405", "3.9")), ("ask", None))

    def test_gpa_number_edges(self):
        # a numbered form label ("3. GPA") is not a threshold; a 0 is
        self.assertEqual(run("3. GPA", ()), ("auto", "3.40"))
        self.assertEqual(run("Question 2. GPA", ()), ("auto", "3.40"))
        self.assertEqual(run("Is your GPA 0?", ())[0], "ask")


class ProfileFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = fixture_rules(RULES)

    def real(self, *a, **k):
        return run(*a, rules=self.R, **k)

    def test_flags_set(self):
        ab = [r for r in self.R["rules"] if r.get("applied_before")]
        self.assertEqual(len(ab), 2)
        self.assertTrue(all(r.get("no_when_unknown") is True for r in ab))

    def test_gpa_mirror(self):
        mine = [r for r in self.R["rules"] if "gpa" in r.get("q", "").lower()]
        self.assertEqual(len(mine), 1)
        self.assertEqual({k: v for k, v in mine[0].items() if k != "src"}, GPA)

    def test_answers(self):
        self.assertEqual(self.real("Have you previously applied to Acme?"), ("auto", "No"))
        self.assertEqual(self.real("Have you ever worked for or applied to Acme?"), ("auto", "No"))
        self.assertEqual(self.real("Have you previously applied to Acme?", prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(self.real("Have you previously applied to Example Corp?", company="Example Corp", prior=PRIOR), ("auto", "Yes"))
        for c in ("Globex Corp", "Initech Labs"):
            self.assertEqual(self.real("Have you previously applied to %s?" % c, company=c)[0], "ask")
            self.assertEqual(self.real("Have you ever worked for or applied to %s?" % c, company=c)[0], "ask")
        self.assertEqual(self.real("Have you previously worked at Acme?"), ("auto", "No"))
        self.assertEqual(self.real("What is your GPA?", ()), ("auto", "3.40"))
        self.assertEqual(self.real("Undergraduate GPA", ())[0], "ask")


if __name__ == "__main__":
    unittest.main()
