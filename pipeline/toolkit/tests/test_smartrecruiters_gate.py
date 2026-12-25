"""SmartRecruiters one-click forms in the pre-submit gate (GATE_JS alone cannot see shadow-root fields, so
the gate would read 0 answers and fail 'essay draft ... is not in any box'). GATE_JS stays the one reader: on a
one-click page it calls smartrecruiters.SR_FORM_JS (built on the filler's walker _ALL) and gate.sr_fold() maps the
snapshot with smartrecruiters.sr_gate_fold() (pure, tested here on SR_FORM_JS-shaped records). SR_FORM_JS itself runs
in node against the small fake DOM in sr_fakedom.js when node is on PATH (skipped otherwise); it is not a real browser.
Standard library only; no network, browser, real job files or private files.
"""
import builtins
import json
import re
import os
import shutil
import subprocess
import sys
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC, use_profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):     # gate.py expects harness helpers
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import gate as g  # noqa: E402
import smartrecruiters as sm  # noqa: E402

CERT = "I certify that all information provided is truthful, complete, and accurate."
AUTH = "Are you legally authorized to work in the United States?"
SPON = "Will you now or in the future require visa sponsorship?"
WHY = "Why do you want to work at Example Corp?"
ESSAY = ("I want to build clinical software at Example Corp because the work reaches patients.\n\n"
         "Second paragraph about agents.")
EMAIL = SYNTHETIC["profile"]["email"]
FAKEDOM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sr_fakedom.js")


def definition(*qs):
    return json.dumps({"questions": [{"id": qid, "label": lab, "fields": fields} for qid, lab, fields in qs]})


def yn(fid, req=True):
    return [{"id": fid, "type": "RADIO", "required": req, "values": [{"id": "y", "label": "Yes"}, {"id": "n", "label": "No"}]}]


def fld(id_, v="", tag="INPUT", vis=True, label="", qh="", req=False):
    return {"id": id_, "tag": tag, "type": "text", "v": v, "req": req, "vis": vis, "label": label, "qh": qh, "name": ""}


def grp(checked, near=(), qh="", vis=True, label=""):
    return {"id": "", "qh": qh, "opts": ["Yes", "No"], "checked": checked, "req": False, "vis": vis, "label": label,
            "near": list(near)}


DEFS = [definition(
    ("cert-1", CERT, yn("f0")),
    ("auth-2", AUTH, yn("f1")),
    ("spon-3", SPON, yn("f2")),
    ("why-4", WHY, [{"id": "f3", "type": "TEXTAREA", "required": True}]),
    ("src-5", "How did you hear about us?", [{"id": "f4", "type": "SINGLE_SELECT", "required": True,
                                              "values": [{"id": "s1", "label": "LinkedIn"}, {"id": "s2", "label": "Other"}]}]),
    ("race-6", "Race", [{"id": "f5", "type": "MULTI_SELECT", "required": False,
                         "values": [{"id": "r1", "label": "Group A"}, {"id": "r2", "label": "Group B"}, {"id": "r3", "label": "Other"}]}]),
    ("zip-7", "Postal code", [{"id": "f6", "type": "INPUT_TEXT", "required": True}]),
    ("info-8", "Privacy notice", [{"id": "f7", "type": "INFORMATION"}]),
)]


def raw(**over):
    r = {"sr": 1, "defs": DEFS, "files": ["Resume-Backend.pdf"], "honey": [], "body": "Resume-Backend.pdf\nSubmit",
         "radios": [grp("Yes", ["Resume", CERT + " *"]), grp("Yes", [CERT, AUTH + " *"]), grp("No", [AUTH, SPON + " *"])],
         "checks": [],
         "fields": [fld("first-name-input", "Alex", label="First name"),
                    fld("email-input", EMAIL, label="Email"),
                    fld("question_why-4", ESSAY, tag="TEXTAREA", label=WHY),
                    fld("question_src-5", "Other", tag="SPL-AUTOCOMPLETE"),
                    fld("spl-form-element_9", "Oth", qh="question_src-5"),
                    fld("question_race-6", '["r1","r3"]', tag="SPL-MULTISELECT-AUTOCOMPLETE"),
                    fld("question_zip-7", "62701", label="Postal code"),
                    fld("question_zip-7", "", vis=False)]}
    r.update(over)
    return r


def qa_map(d):
    return {x["q"]: x["a"] for x in d["qa"]}


class Mapping(unittest.TestCase):
    def setUp(self):
        use_profile(self)

    def test_questions_answers_and_kinds(self):
        d = sm.sr_gate_fold(raw())
        m = qa_map(d)
        self.assertEqual(m[CERT], "Yes")
        self.assertEqual(m[AUTH], "Yes")
        self.assertEqual(m[SPON], "No")
        self.assertEqual(m[WHY], ESSAY)
        self.assertEqual(m["How did you hear about us?"], "Other")      # the host's label, not the typed search 'Oth'
        self.assertEqual(m["Race"], "Group A; Other")                     # multiselect option ids -> labels
        self.assertEqual(m["Postal code"], "62701")                     # the visible copy, not the hidden blank one
        self.assertEqual(m["Email"], EMAIL)
        kinds = {x["q"]: x["k"] for x in d["qa"]}
        self.assertEqual((kinds[AUTH], kinds[WHY], kinds["Race"], kinds["Email"]), ("radio", "textarea", "select", "text"))
        self.assertNotIn("Privacy notice", m)                           # INFORMATION blocks are not questions
        self.assertEqual((d["blank"], d["reader_fails"], d["reader_warns"]), ([], [], []))

    def test_clean_form_passes_gate_check_with_essay(self):
        d = sm.sr_gate_fold(raw())
        fails, _ = g.gate_check({}, "", "", d, company="Example Corp", drafts=[(WHY, ESSAY)])
        self.assertEqual(fails, [])

    def test_blank_required_fields_fail(self):
        r = raw(radios=[grp("", ["x", CERT]), grp("Yes", [AUTH]), grp("No", [SPON])])
        r["fields"] = [f for f in r["fields"] if f["id"] != "question_why-4"] + [fld("question_why-4", "", tag="TEXTAREA")]
        r["fields"] = [dict(f, v="") if f["id"] == "question_src-5" else f for f in r["fields"]]
        d = sm.sr_gate_fold(r)
        fails, _ = g.gate_check({}, "", "", d, drafts=[(WHY, ESSAY)])
        self.assertIn("BLANK: required field empty: " + CERT, fails)
        self.assertIn("BLANK: required field empty: " + WHY, fails)
        self.assertIn("BLANK: required field empty: How did you hear about us?", fails)
        self.assertTrue(any(f.startswith("ESSAY: draft for 'Why do you want") for f in fails))

    def test_sponsorship_yes_fails_auth(self):
        d = sm.sr_gate_fold(raw(radios=[grp("Yes", [CERT]), grp("Yes", [AUTH]), grp("Yes", [SPON])]))
        fails, _ = g.gate_check({}, "", "", d, company="Example Corp", drafts=[(WHY, ESSAY)])
        self.assertTrue(any(f.startswith("AUTH") and SPON[:40] in f for f in fails), fails)

    def test_radio_groups_matched_by_order_when_no_text(self):
        d = sm.sr_gate_fold(raw(radios=[grp("Yes"), grp("No"), grp("No")]))
        m = qa_map(d)
        self.assertEqual((m[CERT], m[AUTH], m[SPON]), ("Yes", "No", "No"))

    def test_radio_group_matched_by_question_id_beats_order(self):
        d = sm.sr_gate_fold(raw(radios=[grp("No", qh="question_spon-3"), grp("Yes", qh="question_cert-1"),
                                     grp("Yes", qh="question_auth-2")]))
        m = qa_map(d)
        self.assertEqual((m[CERT], m[AUTH], m[SPON]), ("Yes", "Yes", "No"))

    def test_conditional_question_not_rendered(self):
        # spon-3 not on the page: groups match by their text, the missing required one is a WARN, not a BLANK
        d = sm.sr_gate_fold(raw(radios=[grp("Yes", [CERT]), grp("Yes", [AUTH])]))
        m = qa_map(d)
        self.assertEqual((m[CERT], m[AUTH]), ("Yes", "Yes"))
        self.assertNotIn(SPON, m)
        self.assertEqual(d["blank"], [])
        self.assertEqual(len(d["reader_warns"]), 1)
        self.assertIn(SPON[:40], d["reader_warns"][0])

    def test_unknown_multiselect_ids_are_counted(self):
        self.assertEqual(sm._sr_map_value('["a1","a2","a3","a4"]', {}), "4 option(s) chosen")
        self.assertEqual(sm._sr_map_value('["r1","zz"]', {"r1": "Group A"}), "Group A; +1 option(s) not in the definition")
        self.assertEqual(sm._sr_map_value("s2", {"s2": "Other"}), "Other")
        self.assertEqual(sm._sr_map_value("[]", {"s2": "Other"}), "")

    def test_nothing_matched_is_a_reader_fail(self):
        d = sm.sr_gate_fold(raw(fields=[fld("first-name-input", "Alex", label="First name")], radios=[]))
        self.assertEqual(len(d["reader_fails"]), 1)
        self.assertIn("SMARTRECRUITERS", d["reader_fails"][0])

    def test_page_one_without_definition(self):
        d = sm.sr_gate_fold({"fields": [fld("first-name-input", "Alex", label="First name"),
                                     fld("linkedin-input", "", label="LinkedIn", req=True)],
                          "files": [], "body": "Resume\nResume-ML.pdf"})
        self.assertEqual(qa_map(d), {"First name": "Alex"})
        self.assertEqual(d["blank"], ["LinkedIn"])
        self.assertEqual(d["reader_fails"], [])
        fails, _ = g.gate_check({}, "", "", dict(d, blank=[]), drafts=[])
        self.assertNotIn("RESUME: no matching resume PDF attached", fails)     # the dropzone's name in the shadow text

    def test_consent_checkbox_required_and_unticked_is_blank(self):
        d = sm.sr_gate_fold(raw(checks=[{"id": "", "qh": "", "label": "I have read the privacy declaration",
                                      "checked": False, "req": True, "vis": True, "near": []}]))
        self.assertIn("I have read the privacy declaration", d["blank"])
        d = sm.sr_gate_fold(raw(checks=[{"id": "", "qh": "", "label": "I have read the privacy declaration",
                                      "checked": True, "req": True, "vis": True, "near": []}]))
        self.assertEqual(qa_map(d)["I have read the privacy declaration"], "I have read the privacy declaration")

    def test_multi_field_question_mapped_by_suffix_or_order(self):
        defs = [definition(("eeo-9", "Voluntary self-identification", [
            {"id": "gender", "type": "SINGLE_SELECT", "label": "Gender", "values": [{"id": "m", "label": "Decline to self-identify"}]},
            {"id": "ethnicity", "type": "SINGLE_SELECT", "label": "Ethnicity", "values": [{"id": "a", "label": "Prefer not to say"}]}]))]
        d = sm.sr_gate_fold({"defs": defs, "fields": [fld("question_eeo-9_gender", "Decline to self-identify", tag="SPL-AUTOCOMPLETE"),
                                                   fld("question_eeo-9_ethnicity", "a", tag="SPL-AUTOCOMPLETE")]})
        m = qa_map(d)
        self.assertEqual(m["Voluntary self-identification Gender"], "Decline to self-identify")
        self.assertEqual(m["Voluntary self-identification Ethnicity"], "Prefer not to say")
        defs = [definition(("eeo-9", "EEO", [
            {"id": "u1", "type": "INPUT_TEXT", "label": "A"}, {"id": "u2", "type": "INPUT_TEXT", "label": "B"}]))]
        d = sm.sr_gate_fold({"defs": defs, "fields": [fld("question_eeo-9_x", "one"), fld("question_eeo-9_y", "two")]})
        self.assertEqual(qa_map(d), {"EEO A": "one", "EEO B": "two"})

    def test_honeypot_passes_through(self):
        d = sm.sr_gate_fold(raw(honey=[["leave this field blank", "x"]]))
        fails, _ = g.gate_check({}, "", "", d, drafts=[(WHY, ESSAY)])
        self.assertTrue(any(f.startswith("HONEYPOT") for f in fails))


SR_URL = "https://jobs.smartrecruiters.com/oneclick-ui/company/ExampleCorp/publication/abc/screening"


class Fold(unittest.TestCase):
    def setUp(self):
        use_profile(self)

    def test_snapshot_folds_into_gate_data(self):
        data = {"qa": [], "blank": [], "bn": [], "files": [], "honey": [], "body": "light", "sr": raw()}
        fails, warns = g.sr_fold(data, SR_URL)
        self.assertEqual((fails, warns), ([], []))
        self.assertNotIn("sr", data)
        self.assertEqual(qa_map(data)[AUTH], "Yes")
        self.assertEqual(data["files"], ["Resume-Backend.pdf"])
        self.assertNotEqual(data["body"], "light")                      # the shadow-root text replaces the light body

    def test_missing_snapshot_on_a_one_click_page_fails(self):
        for sr in (None, {"error": "TypeError: x is null"}):
            data = {"qa": [], "body": ""}
            if sr is not None:
                data["sr"] = sr
            fails, _ = g.sr_fold(data, SR_URL)
            self.assertEqual(len(fails), 1)
            self.assertTrue(fails[0].startswith("SMARTRECRUITERS: the shadow-DOM reader did not run"), fails)

    def test_a_snapshot_with_nothing_in_it_fails(self):
        fails, _ = g.sr_fold({"qa": [], "sr": {"defs": [], "fields": [], "radios": [], "checks": []}}, SR_URL)
        self.assertTrue(any("found no fields" in f for f in fails), fails)

    def test_other_pages_are_untouched(self):
        for u in ("https://job-boards.greenhouse.io/x/jobs/1", "https://jobs.ashbyhq.com/x/abc",
                  "https://jobs.smartrecruiters.com/ExampleCorp/744000"):     # the posting page, not the one-click form
            data = {"qa": [{"q": "a", "a": "b"}], "body": "light"}
            self.assertEqual(g.sr_fold(data, u), ([], []))
            self.assertEqual(data, {"qa": [{"q": "a", "a": "b"}], "body": "light"})


class OneReaderOneWalker(unittest.TestCase):
    """No duplicates: one form reader (GATE_JS), one shadow-root walker
    (smartrecruiters._ALL), one definition parser (smartrecruiters.sr_definition)."""

    def test_gate_js_carries_the_sr_reader_and_the_filler_walker(self):
        self.assertNotIn("__SR_FORM__", g.GATE_JS)
        self.assertIn(sm.SR_FORM_JS, g.GATE_JS)
        self.assertIn(sm._ALL, sm.SR_FORM_JS)
        self.assertNotIn("__ALL__", sm.SR_FORM_JS)

    def test_no_second_walker(self):
        # every shadowRoot recursion in GATE_JS is the one in _ALL; SR_FORM_JS's others are one-level reads / text render
        walks = lambda s: len(re.findall(r"if\(e\.shadowRoot\)walk\(e\.shadowRoot\)", s))
        self.assertEqual(walks(g.GATE_JS), 1)
        self.assertEqual(walks(sm._ALL), 1)
        self.assertFalse(os.path.exists(os.path.join(TK, "sr_gate.py")))

    def test_filler_and_gate_share_the_definition_parser(self):
        import inspect
        self.assertIn("sr_definition(", inspect.getsource(sm.sr_questions))
        self.assertIn("sr_definition(", inspect.getsource(sm.sr_gate_fold))
        q = sm.sr_definition(DEFS)
        self.assertEqual(q[1][:5], ("auth-2", "f1", "RADIO", True, AUTH))
        self.assertEqual(q[5][5], {"r1": "Group A", "r2": "Group B", "r3": "Other"})


class ScriptShape(unittest.TestCase):
    def test_reader_walks_shadow_roots_and_reads_definition(self):
        js = sm.SR_FORM_JS
        self.assertIn("getRootNode", js)
        self.assertIn("SR-SCREENING-QUESTIONS-FORM", js)
        self.assertIn("SPL-RADIO-GROUP", js)
        self.assertIn("assignedNodes", js)

    @unittest.skipUnless(shutil.which("node"), "node not on PATH")
    def test_reader_runs_on_fake_shadow_dom(self):
        p = subprocess.run(["node", FAKEDOM],
                           input="JSON.stringify((%s)())" % sm.SR_FORM_JS, capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        d = sm.sr_gate_fold(json.loads(p.stdout))
        m = qa_map(d)
        self.assertEqual(m[CERT], "Yes")
        self.assertEqual(m[AUTH], "Yes")
        self.assertEqual(m[SPON], "No")
        self.assertEqual(m["How did you hear about us?"], "Other")
        self.assertEqual(m["Race"], "Group A")
        with open(FAKEDOM, encoding="utf-8") as fh:
            dom_email = re.search(r"email\.value = '([^']+)'", fh.read())[1]
        self.assertEqual(m["Email"], dom_email)
        why = [q for q in m if q.startswith("Why do you want to work at")]
        self.assertEqual(len(why), 1, m)
        self.assertTrue(m[why[0]].startswith("I want to build clinical software"))
        self.assertEqual(d["files"], ["Resume-Backend.pdf"])
        self.assertEqual(sorted(d["blank"]), ["I have read the privacy declaration", "Postal code"])
        self.assertIn("Are you legally authorized to work in the United States?", d["body"])


if __name__ == "__main__":
    unittest.main()
