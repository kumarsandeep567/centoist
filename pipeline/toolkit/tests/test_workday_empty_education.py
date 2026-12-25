"""workday.py: Education is filled when the resume parse adds no panels, and the Workday runner never
prints the street address. Standard library only; no browser, no network, no private files
(form_rules.load_rules is stubbed; every address here is made up)."""
import builtins
import json
import os
import re
import sys
import types
import unittest
from profile_fixture import SAMPLE, profile, profile_answers
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import form_rules as fr  # noqa: E402


def wd_ns():
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = lambda *a, **k: None
    exec(src, g)
    g["by_id"] = lambda i: "document.getElementById(%s)" % json.dumps(i)
    g["wait"] = lambda *a, **k: None
    return g


# two synthetic schools
EDU = [{"school": "State University", "degree": "Master's Degree",
        "discipline": ["Computer Science", "Computer and Information Science"], "start_year": "2095", "end_year": "2097"},
       {"school": "Lakeside College", "degree": "Bachelor's Degree", "discipline": ["Computer Science"]}]
EDU_PROFILE = dict(SAMPLE, education=EDU)


def fake_form_rules(rules):
    m = types.ModuleType("form_rules")
    m.load_rules = lambda *a, **k: rules
    return m


# ---- wd_fix_education adds the schools when there is no education panel ---------------------------------------
class EmptyEducationPage:
    """My Experience with an Education section and no panel. Add / Add Another opens a panel with a plain
    --schoolName text input and a --fieldOfStudy box; `add_works=False` is a page where Add opens nothing.
    heading / add_button split `section`: an Education heading with no Add button found."""

    def __init__(self, g, add_works=True, section=True, heading=None, add_button=None, fos_field=True):
        self.g, self.add_works = g, add_works
        self.heading = section if heading is None else heading
        self.add_button = section if add_button is None else add_button
        self.fos_field = fos_field
        self.panels = {}            # panel id -> school typed
        self.fos = {}               # panel id -> field of study picked
        self.fos_calls = []         # (field id, terms) asked of _wd_field_replace
        self.digits = []            # (panel, field, digits)
        self.edu_required = []
        g["js"] = self.js
        g["click_expr"] = self.click
        g["type_into"] = self.type_into
        g["wd_digits"] = self.wd_digits
        g["wd_edu_required"] = lambda errors=None: self.edu_required.append(errors) or []
        g["_wd_field_replace"] = self.field_replace
        g["_wd_field_pills"] = lambda input_id: [self.fos[input_id.split("--")[0]]] if input_id.split("--")[0] in self.fos else []

    def field_replace(self, input_id, terms, fos):
        self.fos_calls.append((input_id, list(terms)))
        self.fos[input_id.split("--")[0]] = terms[0]
        return terms[0]

    def js(self, expr):
        g = self.g
        if expr == g["WD_EDU_STATE"]:
            return [[p, s, "Select One", self.fos.get(p, "")] for p, s in self.panels.items()]
        if expr == "!!(%s)" % g["WD_EDU_ADD"]:
            return self.add_button
        if expr == "document.body.innerText":
            return "My Experience\nWork Experience\nEducation\nAdd\n" if self.heading else "My Experience\n"
        m = re.match(r'^!!document\.getElementById\("(education-\d+)--(\w+)"\)$', expr)
        if m:
            return m.group(1) in self.panels and (m.group(2) == "schoolName" or (m.group(2) == "fieldOfStudy" and self.fos_field))
        m = re.match(r'^!!\(document\.getElementById\("(education-\d+)--\w+-dateSectionYear-input"\)\)$', expr)
        if m:
            return m.group(1) in self.panels
        if expr.endswith(".value"):
            return ""
        return None

    def click(self, expr):
        if expr == self.g["WD_EDU_ADD"] and self.add_works:
            self.panels["education-%d" % (len(self.panels) + 1)] = ""

    def type_into(self, el, value):
        m = re.search(r'"(education-\d+)--schoolName"', el)
        if m:
            self.panels[m.group(1)] = value

    def wd_digits(self, expr, digits):
        m = re.search(r'"(education-\d+)--(\w+)-dateSectionYear-input"', expr)
        self.digits.append((m.group(1), m.group(2), digits))


class EmptyEducation(unittest.TestCase):
    def run_fix(self, rules, **page):
        g = wd_ns()
        pg = EmptyEducationPage(g, **page)
        rep = {}
        old = sys.modules.get("form_rules")
        sys.modules["form_rules"] = fake_form_rules(rules)
        try:
            g["wd_fix_education"](report=rep)
        finally:
            sys.modules["form_rules"] = old
        return pg, rep

    @profile_answers(EDU_PROFILE)
    def test_no_panels_adds_both_schools_and_degrees(self):
        pg, rep = self.run_fix({})
        self.assertEqual(pg.panels, {"education-1": "State University", "education-2": "Lakeside College"})
        self.assertEqual(pg.edu_required, [["The field Degree is required"]])
        # no years typed here: they go in only through wd_edu_required when the form demands them
        self.assertEqual(pg.digits, [])
        self.assertEqual(rep["problems"], [])
        # the Field of Study step runs on the added panels too
        self.assertEqual(pg.fos_calls, [("education-1--fieldOfStudy", ["Computer Science", "Computer and Information Science"]),
                                        ("education-2--fieldOfStudy", ["Computer Science"])])
        self.assertEqual(pg.fos, {"education-1": "Computer Science", "education-2": "Computer Science"})

    def test_heading_without_add_button_is_one_problem(self):
        pg, rep = self.run_fix({}, heading=True, add_button=False)
        self.assertEqual(pg.panels, {})
        self.assertEqual(len(rep["problems"]), 1, rep)
        self.assertTrue(rep["problems"][0].startswith("Education is empty"), rep)

    def test_add_that_opens_nothing_pauses_with_education_is_empty(self):
        pg, rep = self.run_fix({}, add_works=False)
        self.assertTrue(rep["problems"] and all("Education is empty" in p for p in rep["problems"]), rep)

    def test_no_education_section_is_left_alone(self):
        pg, rep = self.run_fix({}, section=False)
        self.assertEqual((pg.panels, rep["problems"]), ({}, []))


# ---- street line and ZIP never printed ------------------------------------------------------------------------
REVIEW = ("Review\nMy Information\nLegal Name\nTesty Placeholder\nAddress\n12 Elm Street\nApt 9\nSpringfield, IL 62704\n"
          "United States of America\nPhone\n555-0100\nMy Experience\n")


class ReviewMasked(unittest.TestCase):
    def review(self, text):
        g = wd_ns()
        g["js"] = lambda expr: text if expr == "document.body.innerText" else None
        with mock.patch.object(profile, "address", return_value={}):
            return g["wd_review"]()

    def test_review_masks_street_and_zip_keeps_city_state(self):
        out = self.review(REVIEW)
        for leak in ("12 Elm", "Apt 9", "62704"):
            self.assertNotIn(leak, out)
        self.assertIn("Address\n[street masked]\nSpringfield, IL #####\nUnited States of America", out)
        self.assertIn("Phone\n555-0100", out)       # nothing after the address block is touched

    def test_review_one_line_and_labelled_layouts(self):
        out = self.review("Review\nMy Information\nAddress\n123 Oak Street, Capital City, OR 97999\nPhone\n555-0100\n")
        self.assertNotIn("123 Oak", out); self.assertNotIn("97999", out)
        self.assertIn("Capital City, OR #####", out)
        out = self.review("Review\nMy Information\nAddress\nAddress Line 1\n9 Pine Rd\nCity\nOgdenville\n"
                          "Postal Code\n01234\nPhone\n555-0100\n")
        self.assertNotIn("9 Pine", out); self.assertNotIn("01234", out)
        self.assertIn("City\nOgdenville", out)


class ProfileLogMasked(unittest.TestCase):
    RULES = {"rules": [], "profile": {},
             "address": {"address1": "12 Elm Street", "city": "Springfield", "zip": "62704"}}
    ROWS = [{"kind": "text", "label": "Address Line 1", "value": "", "req": True, "name": None, "i": 1, "aid": "address--addressLine1"},
            {"kind": "text", "label": "City", "value": "", "req": True, "name": None, "i": 2, "aid": "address--city"},
            {"kind": "text", "label": "Postal Code", "value": "", "req": True, "name": None, "i": 3, "aid": "address--postalCode"},
            {"kind": "text", "label": "Address Line 2", "value": "Apt 9", "req": False, "name": None, "i": 4, "aid": "address--addressLine2"}]

    def test_profile_and_cleared_entries_hide_street_and_zip(self):
        g = wd_ns()
        g["page_info"] = lambda: {"url": "https://acme.wd5.myworkdayjobs.com/x"}
        g["wd_scan"] = lambda: [dict(r) for r in self.ROWS]
        g["_wd_options"] = lambda row: []
        g["wd_errors"] = lambda: []
        g["_wd_fill"] = lambda row, ans: ans            # read-back = the value typed
        g["_wd_clear"] = lambda row: "Apt 9"            # a clear that did not take: its read-back is still private
        with mock.patch.object(fr, "load_rules", lambda *a, **k: self.RULES), \
                mock.patch.dict(sys.modules, {"form_rules": fr}):
            fr.JOB.update({"location": "", "today": None})
            r = g["wd_autofill_page"]("Acme", on_linkedin=False, passes=1)
        text = str(r["done"])
        for leak in ("12 Elm", "62704", "Apt 9"):
            self.assertNotIn(leak, text)
        self.assertIn(("profile", "City", "Springfield", "Springfield"), r["done"])
        self.assertIn(("profile", "Address Line 1", "[address]", "[address]"), r["done"])
        self.assertIn(("profile", "Postal Code", "[address]", "[address]"), r["done"])
        self.assertTrue(any(d[0] == "cleared optional" and d[2] == "[masked]" for d in r["done"]), r["done"])


if __name__ == "__main__":
    unittest.main()
