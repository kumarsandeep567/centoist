"""Workday Degree pick: a 'Masters Degree required or current enrollment ...' requirement line must not be picked over
"Master's Degree", and a diploma never counts. The degree patterns come from the profile's education entries.
Standard library only; no browser."""
import json
import os
import re
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC, use_profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

LONG_LIST = ["Computer Science", "Mathematics", "Select One",
             "Masters Degree required or current enrollment in and good standing with an accredited Masters Degree "
             "program", "Enrollment in Bachelor's Degree", "Enrollment in Bachelor's Degree in Related Field",
             "Some High School", "High School Diploma or Equivalent (GED)", "Associate's Degree",
             "Graduate from Specialty Training Program", "Bachelor's Degree", "Master's Degree", "Doctoral Degree"]
SHORT_LIST = ["Professional Diploma (non-degree)", "Bachelors", "Masters", "MBA"]
EDUCATION = [{"school": "State University", "degree": "Master of Science", "major": "Computer Science"},
             {"school": "Lakeside College", "degree": "Bachelor of Science",
              "major": "Computer Science"}]


def ns():
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "click_at_xy", "open_tab", "wait_for_load", "js"):
        g[n] = lambda *a, **k: None
    exec(src, g)
    return g


class DegreePickTests(unittest.TestCase):
    def setUp(self):
        use_profile(self, dict(SYNTHETIC, education=EDUCATION))
        self.g = ns()
        self.masters, self.bachelors = (row[1] for row in self.g["_wd_education"]())

    def test_plain_masters_over_requirement_line(self):
        self.assertEqual(self.g["_wd_pick_degree"](LONG_LIST, self.masters), "Master's Degree")
        self.assertEqual(self.g["_wd_pick_degree"](LONG_LIST, self.bachelors), "Bachelor's Degree")

    def test_never_a_diploma(self):
        self.assertEqual(self.g["_wd_pick_degree"](SHORT_LIST, self.masters), "Masters")

    def test_no_match_returns_none(self):
        self.assertIsNone(self.g["_wd_pick_degree"](["High School Diploma", "Some College"], self.masters))


if __name__ == "__main__":
    unittest.main()
