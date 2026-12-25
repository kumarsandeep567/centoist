"""Years of Python come from the Python rule (all coding years) unless the question says professional / work, which
takes the total-experience rule. Made-up rules shaped like form-answers.json entries; no file is read."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import form_rules as fr

PY = {"q": "python.{0,40}\\b(years?|yrs)\\b|\\b(years?|yrs)\\b.{0,60}python", "years": 7,
      "not": "professional|work(ing)? experience|\\bwork\\b|industry|production|commercial|paid|employ|job", "src": "py"}
TOTAL = {"q": "years of (professional |relevant |industry |work )?experience|how many years|at least \\d+\\+? years",
         "years": 4, "src": "total",
         "not": "\\bwith\\b|\\busing\\b|\\bin (python|java|react|sql|aws|go|c\\+\\+|typescript|javascript|kubernetes|ml|ai)\\b"}
RULES = [PY, TOTAL]


def field(label, options=(), typ="multi_value_single_select"):
    return {"name": "question_1", "label": label, "type": typ if options else "input_text", "required": True,
            "options": list(options)}


def ans(label, options=()):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: {"rules": RULES}):
        return fr.decide(field(label, options), RULES, "X", False)[1]


class PythonYearsTest(unittest.TestCase):
    def test_yes_no(self):
        self.assertEqual(ans("Do you possess 5 years or more of Python experience?", ["Yes", "No"]), "Yes")

    def test_plus_form(self):
        self.assertEqual(ans("Do you have 5+ years of Python experience?", ["Yes", "No"]), "Yes")

    def test_bucket(self):
        self.assertEqual(ans("Years of Python experience", ["None", "1-2", "3-5", "5+"]), "5+")

    def test_free_text(self):
        self.assertEqual(ans("How many years of experience do you have with Python?"), "7")

    def test_professional_takes_the_total(self):
        self.assertEqual(ans("How many years of professional experience do you have?"), "4")
        self.assertNotEqual(ans("Years of professional Python experience", ["1-2", "3-5", "5+"]), "5+")

    def test_total_years_never_yes(self):
        # total experience is 4: never Yes to "5 or more" (no rule matches this wording, so it is asked)
        self.assertNotEqual(ans("Do you have 5 years or more of experience?", ["Yes", "No"]), "Yes")
        self.assertEqual(ans("Do you have at least 5 years of experience?", ["Yes", "No"]), "No")


if __name__ == "__main__":
    unittest.main()
