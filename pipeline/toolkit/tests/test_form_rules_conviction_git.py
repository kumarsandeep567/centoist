"""The conviction question No also as a text box, Git / GitHub years questions never get the
GitHub profile URL, and load_rules validates a rule's "job_location" pattern. Fixture rules are made up;
ProfileFile uses temporary rules."""
import os
import re
import sys
import unittest
from profile_fixture import fixture_rules
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
import form_rules as fr  # noqa: E402

D = {"rules": [], "profile": {}}
YN = ["Yes", "No"]


def run(label, typ="input_text", opts=(), loc="Springfield, IL (Hybrid)", rules=D, src=False):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: rules):
        fr.set_job(loc, rules=rules)
        try:
            out = fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select" if opts else typ,
                             "required": True, "options": list(opts)}, rules["rules"], "X", False)
            return out if src else out[:2]
        finally:
            fr.set_job("", rules=rules)


class LoadRulesChecks(unittest.TestCase):
    def test_bad_rule_pattern_fails_at_load(self):
        import json
        import tempfile
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "rules.json")
            for bad in ({"q": "(", "text": "y"}, {"q": "x", "text": "y", "avoid": "["}, {"q": "x", "a": ["(?"]}):
                with open(p, "w", encoding="utf-8") as fh:
                    json.dump({"rules": [bad]}, fh)
                with self.assertRaises(re.error, msg=bad):
                    fr.load_rules(p)
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"rules": [{"q": "springfield", "text": "y", "a": ["^yes"]}]}, fh)
            self.assertEqual(len(fr.load_rules(p)["rules"]), 1)
        finally:
            import shutil
            shutil.rmtree(d)


class ProfileFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rules = [{"q": "convicted|criminal record|pleaded guilty", "text": "No", "a": ["^No"],
                  "not": "background|record (check|review)|authorize|undergo|willing|pending|including|included|count|DUI|DWI|moving violation|arrested|charged|driving under",
                  "src": "ever convicted of a crime"},
                 {"q": "years of experience with Git", "a": ["3-5 years"]},
                 {"q": "^GitHub( profile URL)?$", "text": "https://example.invalid/profile"},
                 {"q": "portfolio", "text": "https://example.invalid/work"}]
        cls.R = fixture_rules(dict(D, rules=rules))

    def real(self, *a, **k):
        return run(*a, rules=self.R, **k)

    def src(self, *a, **k):
        """The src of the rule that answered (another, correct rule may answer once the new rule steps aside)."""
        return str(run(*a, rules=self.R, src=True, **k)[2] or "")

    def test_conviction(self):
        self.assertEqual(self.real("Have you ever been convicted of a crime?", opts=YN), ("auto", "No"))
        self.assertEqual(self.real("Have you ever been convicted of a felony? If yes, please explain", "textarea"), ("auto", "No"))
        self.assertEqual(self.real("Do you have a criminal record?", opts=YN), ("auto", "No"))
        self.assertEqual(self.real("Have you ever pleaded guilty or no contest to a crime?", opts=YN), ("auto", "No"))
        for lab in ("Have you been convicted of a crime, including traffic violations?",
                    "Have you been convicted of a DUI?", "Have you ever been arrested or convicted?",
                    "Convicted of driving under the influence?", "Convicted of a moving violation?", "Convicted of a DWI?",
                    "Do you have pending or past convictions?", "Have you been charged with or convicted of a felony?",
                    "Convicted of a felony (traffic violations are included)?", "Convicted of a crime (traffic violations count)?",
                    "Have you been convicted of a crime or do you have any pending cases?"):
            self.assertNotIn("ever convicted of a crime", self.src(lab, opts=YN), lab)
        # wordings that leave out minor traffic offenses: No
        for lab in ("Setting aside minor traffic violations, have you ever been convicted of a crime?",
                    "Have you been convicted of a criminal offense (other than traffic)?",
                    "Have you been convicted of a crime, except minor traffic offenses?",
                    "Convicted of a crime except for traffic tickets?", "Convicted of a crime, excluding traffic tickets?",
                    "Convicted of a crime (other than minor traffic offenses)?", "Convicted of a crime, except traffic tickets?",
                    "Convicted of a crime, except for minor traffic violations?",
                    "Have you ever been convicted of a crime? Please check yes or no.",
                    # each instruction the \bcheck\b guard lets through
                    "Have you ever been convicted of a crime? Check no if not.", "Convicted of a felony? Check one.",
                    "Convicted of a felony? Check all that apply.", "Convicted of a felony? Check the box.",
                    "Convicted of a felony? Check a box.", "Convicted of a felony? Check below."):
            self.assertEqual(self.real(lab, opts=YN), ("auto", "No"), lab)

    def test_consent_wording_takes_the_consent_path(self):
        # why the conviction rule needs no "consent" term: decide() stops at the consent check before any rule
        self.assertEqual(self.real("Do you consent to a criminal record review?", opts=YN)[0], "consent")

    def test_background_check_is_not_a_conviction_question(self):
        # a "criminal record check" consent must never get No (a knockout)
        for lab in ("Are you willing to undergo a background check, including a criminal record check?",
                    "Do you consent to a criminal record check?", "Will you submit to a criminal record check?",
                    "Do you authorize a criminal record background check?", "Criminal record check: willing?",
                    # one exclusion word each
                    "Background: criminal record review",
                    "Criminal record check", "Are you willing to have your criminal record reviewed?",
                    "Do you authorize review of your criminal record?", "Will you submit to a criminal record review?",
                    "Will you undergo a criminal record review?"):
            self.assertNotEqual(self.real(lab, opts=YN)[1], "No", lab)
            self.assertNotIn("ever convicted of a crime", self.src(lab, opts=YN), lab)

    def test_github(self):
        buckets = ["0-2 years", "3-5 years", "6+ years"]
        self.assertEqual(self.real("Years of experience with Git and GitHub?", opts=buckets), ("auto", "3-5 years"))
        self.assertEqual(self.real("Years of experience with Git and GitHub?", "input_number")[0], "ask")
        for lab in ("How proficient are you with GitHub?", "Rate your GitHub skills", "How long have you used GitHub?",
                    "GitHub experience level", "GitHub years", "GitHub yrs", "GitHub experience", "How familiar are you with GitHub?",
                    "GitHub: rate yourself", "GitHub rating", "GitHub skill", "GitHub skills", "GitHub level"):
            self.assertFalse(re.match(r"https?://", str(self.real(lab, "input_text")[1] or "")), lab)
        # "GitHub or portfolio link" goes to the portfolio rule, not the GitHub rule
        self.assertEqual(self.real("GitHub or portfolio link", "input_text"), self.real("Portfolio", "input_text"))
        for lab in ("GitHub", "GitHub profile URL"):
            k, a = self.real(lab, "input_text")
            self.assertEqual(k, "auto", lab)
            self.assertTrue(re.match(r"https?://", a or ""), lab)


if __name__ == "__main__":
    unittest.main()
