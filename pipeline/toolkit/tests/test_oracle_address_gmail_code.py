"""The Oracle address step (o_address / o_run), ocombo without aria-controls, Gmail sentence codes
("123456 is your verification code."), ApplicantPro ap_page masking address values.
Standard library only; no browser, no network, no private files. The address below is fake."""
import builtins
import json
import os
import re
import sys
import types
import unittest
from profile_fixture import profile
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import gmail as gm  # noqa: E402

# the profile address (fake). Its Apt 4B and "Springfield, IL" are values no street / ZIP shape catches: only the
# profile masks them. NO_LINE2 is the same address with Address Line 2 and county left empty.
ADDR = dict(address1="1 Fake Main St", address2="Apt 4B", city="Springfield", state="IL", state_name="Illinois",
            zip="00001", county="Fake", country="United States", csz="Springfield, IL 00001", filled=True)
NO_LINE2 = dict(ADDR, address2="", county="")
# a stale value already on a form (left by an earlier application), not the profile's
STALE = {"postalCode-": "00002", "addressLine1-": "5 Old Test Ave", "addressLine2-": "Unit 9"}


class FakeForm:
    """Oracle address block: inputs by id prefix with values; records typing and combo picks."""

    def __init__(self, values, req=None, combo_returns=None):
        self.values = dict(values)     # prefix -> value
        self.req = req or {}           # prefix -> required (default True)
        self.combo_returns = combo_returns
        self.typed, self.combos, self.exprs, self.combo_kw = [], [], [], []

    def _pre(self, e):
        # issue #8: require CSS.escape("...") quoting added to oracle.py selectors
        m = re.search(r'id\^=\\?"\'\+CSS\.escape\("([A-Za-z0-9]+-)', e)
        return m.group(1) if m else None

    def js(self, e):
        self.exprs.append(e)
        if "country-" in e:
            return None
        p = self._pre(e)
        if p and "closest('.input-row')" in e:
            return self.req.get(p, True)
        if p and "getBoundingClientRect().width>0" in e:
            return p in self.values
        if p and e.endswith(".value"):
            return self.values.get(p)
        return None

    def type_into(self, e, v):
        p = self._pre(e)
        self.typed.append((p, v))
        self.values[p] = v

    def ocombo(self, idprefix, typed, want, *a, **k):
        self.combos.append((idprefix, typed, want))
        self.combo_kw.append(dict(k))
        got = self.combo_returns or typed
        self.values[idprefix] = got
        return got


def oracle_ns(form, fake_combo=True, addr=NO_LINE2):
    with open(os.path.join(TK, "oracle.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "oracle_test", "TOOLKIT": TK}
    for n in ("wait", "click_expr", "press_key", "type_into", "open_tab", "wait_for_load", "page_info"):
        ns[n] = lambda *a, **k: None
    ns["js"] = form.js
    exec(src, ns)
    ns["_profile"] = types.SimpleNamespace(address=lambda: addr, FORM_ANSWERS=profile.FORM_ANSWERS)
    ns.update(js=form.js, type_into=form.type_into)
    if fake_combo:
        ns["ocombo"] = form.ocombo
    return ns


EMPTY = {"postalCode-": "", "addressLine1-": "", "addressLine2-": ""}


class OracleAddressEntry(unittest.TestCase):
    def test_uses_profile_even_for_another_location(self):
        f = FakeForm(EMPTY)
        out = oracle_ns(f)["o_address"]("Remote")
        self.assertEqual([c[1] for c in f.combos], ["00001"])
        self.assertEqual(f.typed, [("addressLine1-", "1 Fake Main St")])       # no Address Line 2 in this profile
        self.assertNotIn("mismatch", out)

    def test_blank_entry_types_nothing_and_o_run_pauses(self):
        f = FakeForm(EMPTY)
        ns = oracle_ns(f, addr={})
        out = ns["o_address"]("Denver, CO")
        self.assertEqual((f.typed, f.combos), ([], []))
        self.assertIn("form-answers.json", out.get("blocked", ""))
        ns.update(o_autofill=lambda *a, **k: {"done": [], "left": []}, o_issues=lambda: [])
        r = ns["o_run"]("Acme", False, max_steps=1, location="Denver, CO")
        self.assertTrue(any("form-answers.json" in str(p) for p in r["paused_for"]), r)

    def test_stale_value_already_filled_is_flagged_not_overwritten(self):
        f = FakeForm(STALE)
        out = oracle_ns(f)["o_address"]("Springfield, IL")
        self.assertEqual((f.typed, f.combos), ([], []))
        self.assertEqual(sorted(out.get("mismatch", [])), ["addressLine1-", "addressLine2-", "postalCode-"])
        self.assertNotIn("Old Test", json.dumps(out))


class OracleAddressMismatch(unittest.TestCase):
    def test_o_run_names_the_mismatched_fields(self):
        f = FakeForm({"postalCode-": "00001", "addressLine1-": "5 Old Test Ave", "addressLine2-": ""})
        ns = oracle_ns(f)
        ns.update(o_autofill=lambda *a, **k: {"done": [], "left": []}, o_issues=lambda: [], o_next=lambda: "NO NEXT",
                  page_info=lambda: {"url": "https://x/job/1"})
        r = ns["o_run"]("Acme", False, max_steps=1, location="Springfield, IL")
        self.assertTrue(any("addressLine1-" in str(p) and "profile" in str(p) for p in r["paused_for"]), r)
        self.assertEqual(f.typed, [])

    def test_zip_prefix_only_without_county(self):
        f = FakeForm(EMPTY)
        oracle_ns(f)["o_address"]("Springfield, IL")    # no county
        self.assertEqual(f.combo_kw[-1].get("prefix"), True)
        f = FakeForm(EMPTY)
        oracle_ns(f, addr=ADDR)["o_address"]("Springfield, IL")         # has a county
        self.assertEqual(f.combo_kw[-1].get("prefix"), False)

    def test_zip_not_set_when_the_combo_shows_another(self):
        f = FakeForm(EMPTY, combo_returns="99999")
        out = oracle_ns(f)["o_address"]("Springfield, IL")
        self.assertEqual(out["zip"], "not set")

    def test_optional_fields_left_blank(self):
        f = FakeForm(EMPTY, req={"addressLine2-": False})
        out = oracle_ns(f, addr=ADDR)["o_address"]("Springfield, IL")    # the profile has an Address Line 2, but the box is optional
        self.assertNotIn("addressLine2-", [p for p, _ in f.typed])
        self.assertEqual(out["addressLine2-"], "optional, left blank")
        self.assertIn(("addressLine1-", "1 Fake Main St"), f.typed)
        # an optional box already holding a stale value goes to the mismatch check, never "left blank"
        f = FakeForm({"postalCode-": "00001", "addressLine1-": "1 Fake Main St", "addressLine2-": "Unit 9"},
                     req={"addressLine2-": False})
        out = oracle_ns(f)["o_address"]("Springfield, IL")
        self.assertEqual(out.get("mismatch"), ["addressLine2-"])
        self.assertNotIn("addressLine2-", out)
        f = FakeForm(EMPTY, req={p: False for p in EMPTY})
        out = oracle_ns(f)["o_address"]("Denver, CO")  # all optional: nothing to type, no block
        self.assertNotIn("blocked", out)
        self.assertEqual((f.typed, f.combos), ([], []))


class RunOracleLocation(unittest.TestCase):
    def test_step_run_passes_the_job_location(self):
        import contextlib
        import io
        import tempfile
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "run"))
        open(os.path.join(d, "run", "_common.py"), "w").close()
        envs = {"JOB": "job.md", "STEP": "run"}
        calls = []

        def env(name, default=None, required=False):
            return envs.get(name, default)
        g = {"__name__": "oracle_run_test", "env": env, "re": re,
             "job": lambda p: {"company": "Acme", "track": "backend", "on_linkedin": False, "url": "https://x.oraclecloud.com/a"},
             "job_path": lambda p: p, "sub_for": lambda u: "x", "load": lambda *a: None,
             "jobfiles": type("JF", (), {"read": staticmethod(lambda p: {"location": "Denver, CO"})}),
             "attach": lambda s: None, "cdp": lambda *a, **k: None, "page_info": lambda: {"url": "https://x/job/1"},
             "o_run": lambda *a, **k: calls.append((a, k)) or {"paused_for": [], "issues": [], "log": []},
             "check_application_policy": lambda *a, **k: None}   # from run/_common.py, stubbed empty here
        fr = types.ModuleType("form_rules")
        fr.set_job = lambda *a, **k: []
        old = os.environ.get("TOOLKIT")
        os.environ["TOOLKIT"] = d
        try:
            with mock.patch.dict(sys.modules, {"form_rules": fr}), contextlib.redirect_stdout(io.StringIO()):
                exec(open(os.path.join(TK, "run", "oracle.py"), encoding="utf-8").read(), g)
        finally:
            if old is None:
                os.environ.pop("TOOLKIT", None)
            else:
                os.environ["TOOLKIT"] = old
        self.assertEqual(calls[0][1].get("location"), "Denver, CO", calls)


class OcomboNoAriaControls(unittest.TestCase):
    def combo_exprs(self, prefix=False):
        exprs = []

        def js(e):
            exprs.append(e)
            if "aria-controls" in e:
                return None
            return True if e.startswith("!!(") else "May" if e.endswith(".value") else None
        ns = oracle_ns(FakeForm({}), fake_combo=False)
        ns.update(js=js, click_expr=lambda e: None)
        ns["ocombo"]("month-startDate-", "May", "May", prefix=prefix)
        return [e for e in exprs if e.startswith("!!(")]

    def test_document_fallback_and_prefix(self):
        self.assertIn("||document)", self.combo_exprs()[0])
        self.assertNotIn("startsWith(", self.combo_exprs()[0])
        self.assertIn('startsWith("May")', self.combo_exprs(prefix=True)[0])

    def test_no_list_id_searches_the_document(self):
        exprs, clicks = [], []

        def js(e):
            exprs.append(e)
            if "aria-controls" in e:
                return None
            if e.startswith("!!("):
                return True
            if e.endswith(".value"):
                return "May"
            return None
        f = FakeForm({})
        ns = oracle_ns(f, fake_combo=False)
        ns.update(js=js, click_expr=lambda e: clicks.append(e))
        self.assertEqual(ns["ocombo"]("month-startDate-", "May", "May"), "May")
        self.assertFalse([e for e in exprs if "getElementById(None)" in e], exprs)
        self.assertTrue(any('"May"' in c or "'May'" in c for c in clicks), clicks)


class GmailSentenceCode(unittest.TestCase):
    def test_sentence_lines(self):
        self.assertEqual(gm.pick_code("123456 is your verification code.\nUnsubscribe"), "123456")
        self.assertEqual(gm.pick_code("Hi,\nYour verification code is 246810.\nThanks"), "246810")
        self.assertEqual(gm.pick_code("Your code is: 7G2K9Q"), "7G2K9Q")

    def test_protections_kept(self):
        self.assertIsNone(gm.pick_code("Your code is ready\nWelcome is your code"))
        self.assertEqual(gm.pick_code("Your code is 111111\n222222"), "222222")      # a code-only line still wins
        body = "Hello Alex,\nCopy and paste this code\nVerified\nAB12CD34\nThanks,\nGreenhouse"
        self.assertEqual(gm.pick_code(body), "AB12CD34")
        self.assertIsNone(gm.pick_code("Your code is 123456", rx=r"^ZZ(\d+)$"))     # a custom shape: no sentences


def ap_ns():
    with open(os.path.join(TK, "applicantpro.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "ap_test"}
    exec(src, ns)
    return ns


class ApplicantProMask(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(profile, "address", return_value=ADDR)
        self.address = self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_page_text_masked(self):
        ns = ap_ns()
        text = ("Review\nSubmit Application\nAddress: 1 Fake Main St Apt 4B, Springfield, IL 00001\nFormer: 5 Old Test Ave\n"
                "Mailing: 77 Elm Street, Somewhere 12345-6789\nJob 4876543, 3 years Python")
        ns.update(js=lambda e: [], ap_text=lambda n=2500: text)
        head, _ = ns["ap_page"](location="Springfield, IL")
        for v in ("1 Fake Main St", "Apt 4B", "00001", "5 Old Test Ave", "77 Elm Street", "12345"):
            self.assertNotIn(v, head)
        self.assertIn("Job 4876543, 3 years Python", head)

    def test_job_entry_values_masked_any_case(self):
        ns = ap_ns()
        text = "Review\nSubmit Application\nLine 2: Apt 4B\nAgain: apt 4b\nCity line: Springfield, IL 00001\nDone"
        ns.update(js=lambda e: [], ap_text=lambda n=2500: text)
        head, _ = ns["ap_page"](location="Springfield, IL")
        self.assertNotIn("Apt 4B", head)
        self.assertNotIn("apt 4b", head.lower().replace("[address]", ""))
        self.assertNotIn("Springfield, IL", head)
        self.assertIn("Done", head)

    def test_value_straddling_the_cut_is_masked_whole(self):
        ns = ap_ns()
        start = "Submit Application"
        text = "Intro\n" + start + "x" * (1495 - len(start)) + "1 Fake Main St and more text"
        ns.update(js=lambda e: [], ap_text=lambda n=2500: text)
        head, _ = ns["ap_page"](location="Springfield, IL")
        self.assertEqual(len(head), 1500)
        self.assertNotIn("1 Fa", head)
        self.assertNotIn("1 F", head)

    def test_address_values_masked(self):
        ns = ap_ns()
        rows = [["INPUT", "text", "street_address", "street_address street_address", "1 Fake Main St"],
                ["INPUT", "text", "zip", "zip zip", "00001"], ["INPUT", "text", "city", "city city", "Springfield"],
                ["INPUT", "text", "addr2", "addr2 addr2", ""],
                ["SELECT", "select-one", "2345678", "2345678 ", "Yes"], ["INPUT", "radio", "sex_type", " sex_type", True]]
        raw = ["%s:%s:%s:%s" % (r[0], r[1], r[2], r[4]) for r in rows]

        def js(e):
            if "querySelectorAll('input,textarea,select')" in e:
                return rows if "[e.tagName" in e else raw
            return ""
        ns.update(js=js, ap_text=lambda n=2500: "Step 2")
        _, fields = ns["ap_page"](location="Springfield, IL")
        out = " ".join(map(str, fields))
        self.assertNotIn("Fake Main", out)
        self.assertNotIn("00001", out)
        self.assertIn("INPUT:text:street_address:set", fields)
        self.assertIn("INPUT:text:city:set", fields)
        self.assertIn("INPUT:text:addr2:", fields)
        self.assertNotIn("Springfield", out)
        self.assertIn("SELECT:select-one:2345678:Yes", fields)


if __name__ == "__main__":
    unittest.main()
