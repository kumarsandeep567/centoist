"""Workday speed-ups (applications paused on questions the answers already cover). No browser, no form-answers.json:
pure helpers, and js stubs for the page ones.

- form_rules.salary_bucket / salary_target / job_state, and decide() on a required salary dropdown
- workday.wd_audit_skills dropping skills parsed from degree names
- workday.wd_fill_required_locations
- workday.for_you (one grouped message per pause)
"""
import json
import os
import re
import sys
import tempfile
import unittest
from profile_fixture import profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import form_rules  # noqa: E402


class SalaryBucket(unittest.TestCase):
    def tearDown(self):
        form_rules.set_job("")

    def test_targets(self):
        for rng, want in (((80000, 110000), 85000), ((120000, 150000), 120000), ((60000, 80000), 80000), (None, 85000)):
            form_rules.set_job("Springfield, IL", salary=rng)
            self.assertEqual(form_rules.salary_target(), want, rng)

    def test_two_bucket_lists(self):
        form_rules.set_job("Springfield, Illinois, USA", salary=(80000, 110000))
        self.assertEqual(form_rules.salary_bucket(["Select One", "$65,000-$80,000", "$80,000-$95,000",
                                                   "$95,000-$115,000", "Over $225,000"]), "$80,000-$95,000")
        form_rules.set_job("Springfield, IL", salary=(90000, 160000))
        self.assertEqual(form_rules.salary_bucket(["<$30,000", "$80,000 - $85,000", "$90,000 - $95,000",
                                                   "$190,000 - $200,000+", "Other"]), "$90,000 - $95,000")

    def test_boundary_prefers_the_bucket_starting_there(self):
        form_rules.set_job("Springfield, IL", salary=(105000, 150000))
        self.assertEqual(form_rules.salary_bucket(["$90,000-$105,000", "$105,000-$125,000"]), "$105,000-$125,000")

    def test_no_range_option_holds_it(self):
        form_rules.set_job("Springfield, IL", salary=(250000, 300000))
        self.assertIsNone(form_rules.salary_bucket(["$90,000-$105,000", "Over $225,000"]))

    def test_decide_required_salary_dropdown(self):
        form_rules.set_job("Springfield, IL", salary=(90000, 160000))
        f = {"name": "c", "label": "What is your expected compensation range for this position?", "required": True,
             "type": "multi_value_single_select", "group": "question",
             "options": ["$70,000 - $80,000", "$90,000 - $95,000", "$100,000 - $110,000"]}
        kind, ans, src = form_rules.decide(f, [], "Example Corp", False)
        self.assertEqual((kind, ans), ("auto", "$90,000 - $95,000"))
        self.assertIn("90,000", src)

    def test_optional_salary_dropdown_stays_blank(self):
        f = {"name": "c", "label": "Desired salary range", "required": False, "type": "multi_value_single_select",
             "group": "question", "options": ["Under $100,000", "$100,000 - $120,000", "Over $120,000"]}
        self.assertEqual(form_rules.decide(f, [], "X", False)[0], "skip")


class JobState(unittest.TestCase):
    def tearDown(self):
        form_rules.set_job("")

    def test_names_and_codes(self):
        for loc, want in (("Dallas, Texas, USA", "Texas"), ("Dallas, TX", "Texas"), ("Denver, CO", "Colorado"),
                          ("New York, NY", "New York"), ("Remote", ""), ("", "")):
            form_rules.set_job(loc)
            self.assertEqual(form_rules.job_state(), want, loc)


def wd_ns(js_fn, rules=None):
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = js_fn
    exec(src, g)
    g["js"] = js_fn
    g["wait"] = lambda *a, **k: None
    return g


class DegreeNameSkills(unittest.TestCase):
    MD = ("# **Alex Rivera**\n\n# **EXPERIENCE**\n\n* Built Python services with Git and GitHub Actions\n\n"
          "# **EDUCATION**\n\n## **State University** \\- *Master of Science in Computer Science*\n\n"
          "## **Lakeside College** \\- *Bachelor of Science in Computer Science*\n\n"
          "# **SKILLS**\n\n**Languages:** Python, Java\n")

    def test_drops_degree_words_keeps_real_skills(self):
        removed = []

        def js(expr):
            if "formField-skills" in expr and ".map(" in expr:
                return ["Computer Science", "Python (Programming Language)", "Git",
                        "GitHub Actions", "Java (Programming Language)"]
            return None
        g = wd_ns(js)
        g["wd_remove_pills"] = lambda names: removed.extend(names) or list(names)
        class FR:   # no local form-answers.json needed
            @staticmethod
            def load_rules():
                return {"skills_deny": []}
        real = sys.modules.get("form_rules")
        sys.modules["form_rules"] = FR
        try:
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, "Resume-Backend.md")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(self.MD)
                g["wd_audit_skills"]("backend", p)
        finally:
            sys.modules["form_rules"] = real
        self.assertEqual(sorted(removed), ["Computer Science"])


class RequiredLocations(unittest.TestCase):
    def test_fills_from_employment(self):
        set_calls = []
        rows = [["workExperience-10--location", "", True, "Acme Robotics"],
                ["workExperience-68--location", "", True, "Example Corp"],
                ["workExperience-70--location", "", False, "Acme Robotics"],
                ["workExperience-71--location", "", True, "Unknown Co"]]
        g = wd_ns(lambda e: rows if "--location" in e and ".map(" in e else None)
        g["wd_set_text"] = lambda i, v: set_calls.append((i, v)) or True

        class FR:
            @staticmethod
            def load_rules():
                return {"employment": [{"company": "Acme Robotics", "city": "Springfield", "state": "IL",
                                        "country": "United States"},
                                       {"company": "Example Corp", "city": "Exampleton", "state": "",
                                        "country": "Canada"}]}
        sys.modules["form_rules_real"] = sys.modules.get("form_rules")
        sys.modules["form_rules"] = FR
        try:
            out = g["wd_fill_required_locations"]()
        finally:
            sys.modules["form_rules"] = sys.modules.pop("form_rules_real")
        self.assertEqual(set_calls, [("workExperience-10--location", "Springfield, IL"),
                                     ("workExperience-68--location", "Exampleton, Canada")])
        self.assertIn(("workExperience-71--location", "Unknown Co", None), out)


class ForYou(unittest.TestCase):
    def test_groups(self):
        g = wd_ns(lambda e: None)
        lines = g["for_you"]([("confirm", "Will you require sponsorship?", "filled 'No'"),
                              ("consent", "Submit electronically?", ""), ("essay", "Why us?", ""),
                              "did not advance past My Information"])
        text = "\n".join(lines)
        self.assertTrue(lines[0] == "FOR YOU:")
        for part in ("Decide:", "Tick yourself in the tab:", "Essays to review:", "Blockers:", "did not advance"):
            self.assertIn(part, text)
        self.assertEqual(g["for_you"]([]), [])


class GpaRequired(unittest.TestCase):
    def test_fills_empty_boxes_from_the_gpa_map(self):
        state = [["education-25", "State University", "Master of Science (M.S.)", "Computer Science"],
                 ["education-26", "Lakeside College", "Bachelor of Science (B.S.)",
                  "Computer Science"],
                 ["education-27", "Some College", "Associate", ""]]

        def js(expr):
            if "new Set" in expr:
                return state
            if expr.startswith("!!document.getElementById"):
                return True
            if ".value" in expr:
                return ""
            return None
        g = wd_ns(js)
        set_calls = []
        g["wd_set_text"] = lambda i, v: set_calls.append((i, v)) or True

        class FR:
            @staticmethod
            def load_rules():
                return {"gpa": {"_about": "x", "state university": "3.4", "lakeside": "3.6"}}
        real = sys.modules.get("form_rules")
        sys.modules["form_rules"] = FR
        try:
            out = g["wd_gpa_required"]()
        finally:
            sys.modules["form_rules"] = real
        self.assertEqual(set_calls, [("education-25--gradeAverage", "3.4"), ("education-26--gradeAverage", "3.6")])
        self.assertIn(("education-27", "Some College", None), out)


if __name__ == "__main__":
    unittest.main()
