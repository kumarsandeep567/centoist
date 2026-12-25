"""Jobvite label anchoring, the State second pass, blank state patterns and blank options,
select-by-key, JazzHR visible errors, Greenhouse gcombo whitespace. Offline; every value is made up."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import greenhouse as gh  # noqa: E402
import jazzhr as jz  # noqa: E402
import jobvite as jv  # noqa: E402
import optmatch  # noqa: E402


def ctx(address=None):
    return dict(profile={"first_name": "Finn", "last_name": "Example", "linkedin": "https://example.invalid/in/finn"},
                rules={"eeo": {}, "rules": []}, address=address, address_name="Home", company="Example Co",
                linkedin=False, today=datetime.date(2099, 12, 24))


ADDR = {"address1": "1 Sample Way", "city": "Testville", "state": "VT", "state_name": "Vermont", "zip": "05000",
        "country": "United States"}


class LabelAnchoring(unittest.TestCase):
    def test_not_the_users_fields(self):
        for lab in ["How did you hear about us? (LinkedIn, Indeed, Referral)", "Did you find us on LinkedIn?",
                    "First Name of Reference", "Last Name of Reference", "City of birth"]:
            self.assertIsNone(jv.jv_kind(lab), lab)

    def test_own_labels_still_match(self):
        cases = {"First Name *": "profile:first_name", "Legal First Name": "profile:first_name",
                 "Last Name*": "profile:last_name", "LinkedIn Profile": "profile:linkedin",
                 "LinkedIn Profile URL": "profile:linkedin", "LinkedIn": "profile:linkedin",
                 "City *": "address:city", "City": "address:city"}
        for lab, kind in cases.items():
            self.assertEqual(jv.jv_kind(lab), kind, lab)


class BlankOptions(unittest.TestCase):
    def test_optmatch_never_picks_blank_label(self):
        self.assertIsNone(optmatch.pick_option(["", "Vermont"], ["^$"]))
        self.assertIsNone(optmatch.pick_option(["  ", "Vermont"], [""]))
        self.assertIsNone(optmatch.pick_option([" ", "Vermont"], ["^\\s*$"]))
        self.assertEqual(optmatch.pick_option(["", "Vermont"], ["^$", "^Vermont$"]), 1)

    def test_state_blank_state_name_does_not_pick_placeholder(self):
        f = dict(id="k1", type="select", label="State", required=True, set=False, value="",
                 options=[("", ""), ("VT", "VT"), ("NH", "NH")])
        entry = dict(ADDR, state_name="")
        self.assertEqual(jv._jv_answer(f, ctx(entry)), ("VT", ""))
        entry = dict(ADDR, state_name="", state="")
        self.assertEqual(jv._jv_answer(f, ctx(entry))[0], None)


class StateSecondPass(unittest.TestCase):
    def test_state_set_on_second_pass_is_not_left(self):
        state_before = dict(id="ks", type="select", label="State", required=True, set=False, value="",
                            options=[("na", "Not Applicable")])
        country = dict(id="kc", type="select", label="Country", required=True, set=False, value="",
                       options=[("US", "United States")])
        state_after = dict(state_before, options=[("na", "Not Applicable"), ("VT", "Vermont")])
        c = ctx(ADDR)
        with patch.object(jv, "jv_context", return_value=c), \
                patch.object(jv, "jv_fields", side_effect=[[state_before, country], [state_after, dict(country, set=True)]]), \
                patch.object(jv, "_jv_put", return_value=True) as put:
            left, failed = jv.jv_fill("job.md")
        self.assertEqual(left, [])
        self.assertEqual(failed, [])
        self.assertEqual([x.args[1] for x in put.call_args_list], ["United States", "Vermont"])


class SelectByKey(unittest.TestCase):
    def test_select_uses_option_value_key(self):
        f = dict(id="ks", type="select", label="State", required=True, options=[("vt-key", "Vermont")])
        seen = []

        def js(expr):
            seen.append(expr)
            return "Vermont"
        with patch.multiple(jv, create=True, js=js, wait=lambda *_: None,
                            select_text=lambda *a: self.fail("select_text must not be used")):
            self.assertTrue(jv._jv_put(f, "Vermont"))
        self.assertIn('o.value==="vt-key"', seen[0])

    def test_select_value_not_an_option(self):
        f = dict(id="ks", type="select", label="State", required=True, options=[("vt-key", "Vermont")])
        with patch.multiple(jv, create=True, js=lambda e: self.fail("no js"), wait=lambda *_: None):
            self.assertFalse(jv._jv_put(f, "Texas"))


class JazzErrors(unittest.TestCase):
    def test_status_filters_visible_errors(self):
        seen = []

        def js(expr):
            seen.append(expr)
            return {"error": "Bad value from a@example.com"}
        with patch.multiple(jz, create=True, js=js):
            s = jz.jz_status()
        self.assertIn("getClientRects().length", seen[0])
        self.assertIn("querySelectorAll('.dv_message.msg_error,#recaptcha-required-error", seen[0])
        self.assertNotIn("a@example.com", s["error"])


class GcomboWhitespace(unittest.TestCase):
    def test_dom_label_collapsed(self):
        seen = []

        def js(expr):
            seen.append(expr)
            return {"x": 1, "y": 1} if len(seen) == 1 else "I am not a protected veteran"
        noop = lambda *a, **k: None  # noqa: E731
        with patch.multiple(gh, create=True, json=__import__("json"), js=js, click_expr=noop, wait=noop, click_at_xy=noop,
                            press_key=noop, type_text=noop):
            gh.gcombo("question_1", None, "I am not a  protected veteran")
        self.assertIn("e.innerText.replace(/\\s+/g,' ').trim()===\"I am not a protected veteran\"", seen[0])
        self.assertNotIn("e.innerText.trim()===", seen[0])


if __name__ == "__main__":
    unittest.main()
