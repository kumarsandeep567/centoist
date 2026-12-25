"""The Workday Review address mask (by value and by shape: no street line when the profile pass misses), an
empty parser panel leaving Education empty, and a past employer's Paycom Can Contact. Standard library only; no
browser, no network, no private files: profile and form_rules are stubbed and every address here is made up."""
import builtins
import json
import os
import sys
import types
import unittest
from profile_fixture import profile
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (HERE, os.path.join(TK, "cli"), TK):
    if p not in sys.path:
        sys.path.insert(0, p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import test_paycom_radios as ta  # noqa: E402
import test_workday_empty_education as tb  # noqa: E402


def mask(text, addr=None):
    g = tb.wd_ns()
    with mock.patch.object(profile, "address", return_value=addr, side_effect=None if addr else FileNotFoundError()):
        return g["_wd_mask_address"](text)


# ---- the Workday Review address mask ----------------------------------------------------------------------
class WorkdayAddressMask(unittest.TestCase):
    def test_bare_zip_after_a_digitless_line(self):
        for text in ("Address\n12 Elm Street\nSpringfield, IL\n62704\nUnited States of America",
                     "Address\n12 Elm Street\nSpringfield\nIllinois\n62704\nPhone"):
            out = mask(text)
            self.assertNotIn("62704", out, out)
            self.assertNotIn("12 Elm", out, out)
            self.assertIn("Springfield", out, out)

    def test_more_layouts(self):
        for text in ("My Information\nCurrent Address\n12 Elm Street\nSpringfield, IL 62704\nMy Experience\n",
                     "My Information\nAddress\n12 Elm Street, Springfield IL 62704\nPhone\n555-0100\n",
                     "My Information\nAddress 1\n12 Elm Street\nZip/Postal Code\n62704\nMy Experience\n"):
            out = mask(text)
            self.assertNotIn("62704", out, out)
            self.assertNotIn("12 Elm", out, out)
        self.assertIn("Springfield, IL #####", mask("Current Address\n12 Elm Street\nSpringfield, IL 62704"))
        self.assertIn("Phone\n555-0100", mask("Address\n12 Elm Street, Springfield IL 62704\nPhone\n555-0100\n"))

    def test_by_value_from_the_profile(self):
        # a street with no number and a ZIP inside running text: only the book's values can catch them
        book = {"address1": "Rue des Quatre Vents", "address2": "", "zip": "13579"}
        out = mask("My Information\nMailing street: Rue des Quatre Vents\nnote 13579 here\nMy Experience\n", book)
        self.assertNotIn("Quatre", out)
        self.assertNotIn("13579", out)
        # a failed load is skipped: the shape rules still run
        out = mask("My Information\nAddress\n12 Elm Street\nMy Experience\n")
        self.assertNotIn("12 Elm", out)

    def test_shape_rules_stay_inside_my_information(self):
        out = mask("My Information\n12 Elm Street\nMy Experience\nWork Experience 1\n12345 users / 3 Main St launch\n")
        self.assertNotIn("12 Elm", out)
        self.assertIn("12345 users / 3 Main St launch", out)       # after My Experience: untouched


# ---- the Workday mask's shape fallback --------------------------------------------------------------------------
class MaskShape(unittest.TestCase):
    def test_street_lines_masked_without_the_profile(self):
        cases = [("My Information\nAddress Line 1*\n45 Broadway\nCity*\nCapital City\nPostal Code*\n62704\nMy Experience",
                  "45 Broadway"),
                 ("My Information\nAddress\nCountry\nUnited States of America\nAddress Line 1*\nUnit 5\nCity\nCapital City\n"
                  "My Experience", "Unit 5"),
                 ("My Information\nAddress\nOne Example Square\nCapital City, IL 62704\nMy Experience", "Example Square"),
                 ("My Information\nAddress Line 1: 45 Broadway\nMy Experience", "45 Broadway"),
                 ("My Information\nStreet Address *: Rue des Lilas\nMy Experience", "Lilas")]
        for text, street in cases:
            out = mask(text)
            self.assertNotIn(street, out, out)
            self.assertNotIn("62704", out, out)
            if "Capital City" in text:
                self.assertIn("Capital City", out, out)        # city stays readable
        self.assertIn("Address Line 1: [street masked]", mask("My Information\nAddress Line 1: 45 Broadway\nMy Experience"))
        # labels with a required star still read as labels: the city value is not masked
        self.assertIn("City*\nCapital City", mask(cases[0][0]))



# ---- an empty parser panel no longer leaves Education silently empty ------------------------------------------
class EmptyParserPanel(unittest.TestCase):
    def run_fix(self, deletable=True):
        g = tb.wd_ns()
        pg = tb.EmptyEducationPage(g)
        pg.panels["education-1"] = ""          # the parser added one EMPTY panel only

        def delete(fid):
            p = fid.split("--")[0]
            if deletable and p in pg.panels:
                del pg.panels[p]
                return True
            return False
        g["_wd_delete_panel"] = delete
        rep = {}
        with mock.patch.dict(sys.modules, {"form_rules": tb.fake_form_rules({})}):
            g["wd_fix_education"](report=rep)
        return pg, rep

    def test_empty_panel_deleted_then_schools_added(self):
        with tb.profile_answers(tb.EDU_PROFILE):
            pg, rep = self.run_fix()
        self.assertEqual(sorted(pg.panels.values()), ["Lakeside College", "State University"])
        self.assertEqual(rep["problems"], [])

    def test_no_school_anywhere_is_a_problem(self):
        pg, rep = self.run_fix(deletable=False)        # the empty panel would not delete: nothing was added either
        self.assertEqual(pg.panels, {"education-1": ""})
        self.assertEqual(len([p for p in rep["problems"] if p.startswith("Education is empty")]), 1, rep)


# ---- a past employer's Can Contact goes to the report ---------------------------------------------------------
class PaycomPastCanContact(unittest.TestCase):
    def test_past_employer_can_contact_is_asked_not_ticked(self):
        page = ta.FakePaycomPage(2)
        out = ta.load_paycom(page)["pc_history"](json.loads(json.dumps(ta.FA)))
        self.assertIn(("can contact", 2, "ASK: employer contact, user's call"), out)
        self.assertIsNone(page.state("employment-can-contact-field-2"))

    def test_no_field_no_line(self):
        page = ta.FakePaycomPage(2, with_ids=False)
        out = ta.load_paycom(page)["pc_history"](json.loads(json.dumps(ta.FA)))
        self.assertFalse([r for r in out if isinstance(r, tuple) and r[0] == "can contact"])


if __name__ == "__main__":
    unittest.main()
