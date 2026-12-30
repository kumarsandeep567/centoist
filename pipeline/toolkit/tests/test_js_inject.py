"""Tests for Centoist issue #8: untrusted strings formatted into browser JavaScript.

- Runtime tests with hostile strings (quotes, slashes, backslashes, newlines, CSS selector breakouts)
  against hardened ATS modules and runners, stubbing browser primitives (no browser, no network).
- Real JS engine evaluation tests (when `node` is on PATH) proving generated JS parses cleanly
  and delivers hostile payloads intact without code execution.
- Static AST scanner across toolkit/**/*.py that fails on %r or quoted/selector/regex %s,
  str.format(), or f-string interpolations in JS expressions, and flags any CSS attribute
  selector, #id/.class selector start, or bare regex literal interpolation anywhere in toolkit
  regardless of sink function, allowing only true constants.
  Note: unquoted `===%s` passed a raw Python variable cannot be distinguished statically from
  a pre-built JS expression variable; callers must still pass dynamic values through json.dumps().
"""
import ast
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)

HOSTILE_ID = 'q"]);alert(1);//'
HOSTILE_TEXT = "O'Brien/alert(1)/\n\"back\\slash\""
HOSTILE_PROBES = [
    '"',
    "'",
    "\\",
    "</script>",
    "/",
    "]",
    "\n",
    "line1\nline2",
    "${1+1}",
    "a/; alert(1); //",
    HOSTILE_ID,
    HOSTILE_TEXT,
]


def _exec_module(rel_path, extra=None):
    """Exec a toolkit browser module the way core.load() does, with stubbed browser primitives."""
    recorded = {"js": [], "click": [], "type": [], "upload": []}

    def fake_js(expr):
        recorded["js"].append(expr)
        return None

    def fake_click(expr, *a, **k):
        recorded["click"].append(expr)

    def fake_type(expr, val):
        recorded["type"].append((expr, val))

    def fake_upload(expr, path=None, **k):
        recorded["upload"].append((expr, path))

    from sensitive_fields import safe_fields
    ns = {
        "__file__": os.path.join(TK, rel_path),
        "TOOLKIT": TK,
        "json": json,
        "os": os,
        "re": re,
        "safe_fields": safe_fields,
        "js": fake_js,
        "click_expr": fake_click,
        "raw_click": fake_click,
        "click_at_xy": lambda x, y: None,
        "type_into": fake_type,
        "type_text": lambda t: None,
        "press_key": lambda *a, **k: None,
        "wait": lambda *a, **k: None,
        "wait_for_load": lambda *a, **k: None,
        "upload": fake_upload,
        "upload_file": fake_upload,
        "select_text": lambda expr, text, **k: recorded["js"].append(expr) or text,
        "by_id": lambda id_: "document.getElementById(%s)" % json.dumps(id_),
        "page_info": lambda: {"url": "https://example.com/form"},
        "submit_guard": lambda *a, **k: None,
        "control_guard": lambda *a, **k: None,
        "require_public_field": lambda *a, **k: None,
        "field_value": lambda expr: recorded["js"].append(expr) or "",
        "open_tab": lambda *a, **k: None,
        "stub_dialogs": lambda *a, **k: None,
    }
    if extra:
        ns.update(extra)
    with open(os.path.join(TK, rel_path), encoding="utf-8") as fh:
        exec(fh.read(), ns)
    return ns, recorded


class TestRunnersJsQuoting(unittest.TestCase):
    def test_li_msg_pane_no_regex_breakout(self):
        with open(os.path.join(TK, "run", "li_msg.py"), encoding="utf-8") as fh:
            src = fh.read()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "run"))
            with open(os.path.join(tmp, "run", "_common.py"), "w", encoding="utf-8") as fh:
                fh.write("import json\n")
            fake_profile = types.SimpleNamespace(linkedin_consent=lambda: True)
            for full_name, expect_sub in (
                ("Jane O'Brien/alert(1)/", "(e.innerText||'').includes(%s)" % json.dumps("O'Brien/alert(1)/")),
                ("Alice a/; alert(1); //", "(e.innerText||'').includes(%s)" % json.dumps("//")),
                ("Jane a/;alert(1);//", "(e.innerText||'').includes(%s)" % json.dumps("a/;alert(1);//")),
                ("Jane Smith", '(e.innerText||\'\').includes("Smith")'),
                ("", "/./.test(e.innerText||'')"),
            ):
                with self.subTest(name=full_name):
                    env_map = {"STEP": "thread", "NAME": full_name}
                    js_calls = []
                    ns = {
                        "_profile": fake_profile,
                        "env": lambda k, d="", required=False: env_map.get(k, d),
                        "attach": lambda *a, **k: None,
                        "js": lambda expr: js_calls.append(expr) or "",
                    }
                    old_tk = os.environ.get("TOOLKIT")
                    os.environ["TOOLKIT"] = tmp
                    try:
                        exec(src, ns)
                    finally:
                        if old_tk is None:
                            os.environ.pop("TOOLKIT", None)
                        else:
                            os.environ["TOOLKIT"] = old_tk
                    pane = ns["PANE"]
                    self.assertIn(expect_sub, pane)
                    self.assertNotIn("/O'Brien/alert(1)//", pane)

    def test_wellfound_paste_escapes_textarea_name(self):
        with open(os.path.join(TK, "run", "wellfound.py"), encoding="utf-8") as fh:
            src = fh.read()
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "run"))
            with open(os.path.join(tmp, "run", "_common.py"), "w", encoding="utf-8") as fh:
                fh.write("import json\nfrom sensitive_fields import safe_fields\n")
            js_calls = []

            def fake_js(expr):
                js_calls.append(expr)
                if "querySelectorAll('textarea')" in expr:
                    return [{"name": HOSTILE_ID, "label": "Why us?", "value": "", "required": True}]
                if expr.startswith("!!("):
                    return True
                if expr.endswith(".value"):
                    return "Draft answer"
                return None

            class _JF:
                @staticmethod
                def essays(p):
                    return [("Why us?", "Draft answer")]

            env_map = {"STEP": "paste", "JOB": "jobs/2099-12-29-acme-swe.md"}
            ns = {
                "_profile": types.SimpleNamespace(wellfound_consent=lambda: True),
                "env": lambda k, d="", required=False: env_map.get(k, d),
                "job": lambda p: {"url": "https://wellfound.com/jobs/12345", "company": "Acme"},
                "job_path": lambda p: p,
                "jobfiles": _JF,
                "attach": lambda *a, **k: None,
                "wait": lambda *a, **k: None,
                "check_application_policy": lambda *a, **k: None,
                "js": fake_js,
            }
            old_tk = os.environ.get("TOOLKIT")
            os.environ["TOOLKIT"] = tmp
            try:
                exec(src, ns)
            finally:
                if old_tk is None:
                    os.environ.pop("TOOLKIT", None)
                else:
                    os.environ["TOOLKIT"] = old_tk

            write_calls = [c for c in js_calls if "HTMLTextAreaElement.prototype" in c]
            read_calls = [c for c in js_calls if c.endswith(".value")]
            self.assertEqual(len(write_calls), 1)
            self.assertEqual(len(read_calls), 1)
            expected = "CSS.escape(%s)" % json.dumps(HOSTILE_ID)
            self.assertIn(expected, write_calls[0])
            self.assertIn(expected, read_calls[0])
            self.assertNotIn('textarea[name="' + HOSTILE_ID, write_calls[0])


class TestAtsModulesJsQuoting(unittest.TestCase):
    def test_greenhouse(self):
        ns, rec = _exec_module("greenhouse.py")
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), ns["css_id"](HOSTILE_ID))
        ns["click_radio"](HOSTILE_ID)
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))
        ns["_gh_checkbox_group"](HOSTILE_ID, [HOSTILE_TEXT])
        self.assertTrue(any(
            "CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e and json.dumps(HOSTILE_TEXT) in e
            for e in rec["js"]
        ))
        self.assertFalse(any('fieldset[id="' + HOSTILE_ID in e for e in rec["js"]))
        self.assertEqual(
            ns["css_id"]("first_name"),
            'document.querySelector(\'[id="\'+CSS.escape("first_name")+\'"]\')',
        )

    def test_linkedin(self):
        js_calls, clicks = [], []
        pages = [
            {"fields": [{"type": "radio", "id": HOSTILE_ID, "label": "new.pdf", "value": "[ ] 2"}]},
            {"fields": [{"type": "radio", "id": HOSTILE_ID, "label": "new.pdf", "value": "[x] 2"}]},
        ]
        pi = [0]

        def fake_js(expr):
            js_calls.append(expr)
            if expr == "window.__dlg.innerText":
                return "Upload resume Review your application Follow Acme"
            if "querySelectorAll('button')" in expr:
                return ["Submit application"]
            if "querySelectorAll('input[type=checkbox]')" in expr:
                return [HOSTILE_ID]
            if expr.endswith(".checked"):
                return True
            if expr.startswith("!!("):
                return True
            if expr == "document.body.innerText":
                return "Application submitted"
            return None

        ns, _ = _exec_module("linkedin.py", {
            "js": fake_js,
            "click_expr": lambda e, *a, **k: clicks.append(e),
        })
        ns["_profile"] = types.SimpleNamespace(linkedin_consent=lambda: True)

        def fake_ea_page():
            idx = min(pi[0], len(pages) - 1)
            pi[0] += 1
            return pages[idx]

        ns["ea_page"] = fake_ea_page
        ns["ea_upload"] = lambda *a, **k: None
        ns["ea_click"] = lambda *a, **k: None
        ns["ea_resume"]("/tmp/new.pdf")
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in clicks))
        self.assertFalse(any('label[for="' + HOSTILE_ID in e for e in clicks))

        js_calls.clear()
        clicks.clear()
        ns["ea_submit"]()
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in js_calls))
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in clicks))
        self.assertFalse(any("#" + HOSTILE_ID in e for e in js_calls))

    def test_workday(self):
        js_calls, clicks = [], []

        def fake_js(expr):
            js_calls.append(expr)
            if "getBoundingClientRect" in expr and "x:" in expr:
                return {"x": 10, "y": 10}
            if "querySelectorAll('input[id$=" in expr:
                return []
            if "querySelectorAll('a,button')" in expr:
                return False
            if "wd-popup-frame" in expr:
                return ""
            return None

        ns, _ = _exec_module("workday.py", {
            "js": fake_js,
            "click_expr": lambda e, *a, **k: clicks.append(e),
        })
        ns["wd_step"] = lambda: (1, 1, "ok")
        ns["wd_open"]("https://acme.wd5.myworkdayjobs.com/job/1")
        self.assertTrue(any("new RegExp(" in e for e in js_calls))
        self.assertFalse(any("/^apply$/i" in e for e in js_calls))

        js_calls.clear()
        ns["wd_dedupe"]()
        self.assertTrue(any("CSS.escape(" in e for e in js_calls))

        js_calls.clear()
        clicks.clear()
        row = {"kind": "radio", "name": HOSTILE_ID, "label": "Work auth", "i": 0}
        ns["wd_scan"] = lambda: [row]
        ns["_wd_fill"](row, HOSTILE_TEXT)
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in js_calls))
        self.assertFalse(any('name=' + json.dumps(HOSTILE_ID) + ']' in e for e in js_calls))

    def test_successfactors(self):
        bad_qid = HOSTILE_ID + "_No"
        js_calls = []

        def fake_js(expr):
            js_calls.append(expr)
            if "fbjq_question_" in expr and "map(" in expr:
                return [[bad_qid, "radio", ""], [HOSTILE_ID, "text", "How many years of experience on Python?"]]
            if "parentElement" in expr and "innerText" in expr:
                return "Will you now or in the future require sponsorship?"
            if "getBoundingClientRect" in expr:
                return {"x": 10, "y": 10, "width": 20, "height": 20}
            if expr.startswith("!!("):
                return True
            if expr.endswith(".checked"):
                return True
            if expr.endswith(".value"):
                return "0"
            return None

        ns, _ = _exec_module("successfactors.py", {"js": fake_js})
        import form_rules
        old_po, old_pc, old_lr = form_rules.profile_only, form_rules.profile_choice, form_rules.load_rules
        form_rules.profile_only = lambda q: True
        form_rules.profile_choice = lambda q, r: "No"
        form_rules.load_rules = lambda: {}
        try:
            ns["sf_job_questions"](years={"python": "3"})
        finally:
            form_rules.profile_only = old_po
            form_rules.profile_choice = old_pc
            form_rules.load_rules = old_lr
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(bad_qid) in e for e in js_calls))
        self.assertTrue(any("document.getElementById(%s)" % json.dumps(HOSTILE_ID) in e for e in js_calls))
        self.assertFalse(any("document.getElementById('" + HOSTILE_ID in e for e in js_calls))

    def test_other_ats_modules(self):
        # ADP
        ns, rec = _exec_module("adp.py", {"js": lambda e: rec["js"].append(e) or {"x": 1, "y": 1}})
        ns["field_after"](HOSTILE_TEXT, "SDF-INPUT")
        ns["sdf_pick"](HOSTILE_TEXT)
        for expr in rec["js"]:
            self.assertIn(json.dumps(HOSTILE_TEXT), expr)
            self.assertNotIn(repr(HOSTILE_TEXT), expr)

        # iCIMS
        ns, rec = _exec_module("icims.py", {
            "js": lambda e: rec["js"].append(e) or ({"x": 1, "y": 1, "w": 10} if "getBoundingClientRect" in e else True)
        })
        ns["ic_sel"](HOSTILE_ID, HOSTILE_TEXT)
        ns["ic_text"](HOSTILE_ID, HOSTILE_TEXT)
        self.assertTrue(any(json.dumps(HOSTILE_ID) in e and json.dumps(HOSTILE_TEXT) in e for e in rec["js"]))
        self.assertFalse(any(repr(HOSTILE_TEXT) in e for e in rec["js"]))

        # Oracle
        ns, rec = _exec_module("oracle.py", {"js": lambda e: rec["js"].append(e) or HOSTILE_ID})
        ns["yn"](HOSTILE_TEXT, "Yes")
        ns["pill"](HOSTILE_TEXT, "Yes")
        ns["oopts"](HOSTILE_ID, "")
        ns["opick"](HOSTILE_ID, HOSTILE_TEXT)
        ns["edit_item"](HOSTILE_TEXT)
        ns["clear_combo"](HOSTILE_ID)
        all_o = rec["js"] + rec["click"]
        self.assertTrue(any(json.dumps(HOSTILE_TEXT) in e for e in all_o))
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in all_o))
        self.assertFalse(any(repr(HOSTILE_TEXT) in e for e in all_o))
        self.assertFalse(any('input[id^="' + HOSTILE_ID in e for e in all_o))

        # Taleo
        ns, rec = _exec_module("taleo.py")
        ns["tsel"](HOSTILE_ID, HOSTILE_TEXT)
        ns["ttext"](HOSTILE_ID, "val")
        ns["tlabel"](HOSTILE_ID)
        ns["t_clear"](HOSTILE_ID)
        all_t = rec["js"] + [e for e, _ in rec["type"]]
        self.assertTrue(any(
            "CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e and json.dumps(HOSTILE_TEXT) in e
            for e in all_t
        ))
        self.assertFalse(any(repr(HOSTILE_TEXT) in e for e in all_t))
        self.assertFalse(any('[id$="' + HOSTILE_ID in e for e in all_t))

        # Avature
        ns, rec = _exec_module("avature.py")
        ns["av_select2"](HOSTILE_ID, "q", HOSTILE_TEXT)
        ns["av_choice"](HOSTILE_ID, HOSTILE_TEXT)
        ns["av_checked"](HOSTILE_ID)
        all_av = rec["js"] + rec["click"]
        self.assertTrue(any("CSS.escape(%s)" % json.dumps("select2Container" + HOSTILE_ID) in e for e in all_av))
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in all_av))
        self.assertFalse(any('input[name="' + HOSTILE_ID in e for e in all_av))

        # Workable
        ns, rec = _exec_module("workable.py")
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), ns["_f"](HOSTILE_ID))
        ns["wk_yes"]([HOSTILE_ID], want=HOSTILE_TEXT)
        self.assertTrue(any(
            "CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e and json.dumps(HOSTILE_TEXT) in e
            for e in rec["js"]
        ))
        self.assertFalse(any('input[name="' + HOSTILE_ID in e for e in rec["js"]))

        # Paycom
        ns, rec = _exec_module("paycom.py")
        ns["pc_qradio"](HOSTILE_ID, HOSTILE_TEXT)
        ns["pc_country"](HOSTILE_ID, "United States")
        ns["pc_qselect"](HOSTILE_ID, "Yes")
        all_pc = rec["js"] + rec["click"]
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in all_pc))
        self.assertTrue(any("document.getElementById(%s)" % json.dumps(HOSTILE_ID + "-input") in e for e in all_pc))
        self.assertFalse(any("#" + HOSTILE_ID in e for e in all_pc))

        # SmartRecruiters
        ns, rec = _exec_module("smartrecruiters.py")
        expr = ns["sr_deep_id"](HOSTILE_ID)
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), expr)
        self.assertNotIn("[id='" + HOSTILE_ID, expr)

        # ApplicantPro
        ns, rec = _exec_module("applicantpro.py")
        ns["ap_select"](HOSTILE_ID, "Yes")
        ns["ap_eeo"](HOSTILE_ID, "a", "0", "Decline")
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))

        # Ashby
        ns, rec = _exec_module("ashby.py")
        ns["mark"] = lambda *a, **k: True
        ns["choose"]("Q", HOSTILE_TEXT, kind=HOSTILE_ID)
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))

        # Dayforce
        ns, rec = _exec_module("dayforce.py", {"js": lambda e: rec["js"].append(e) or []})
        ns["df_sel"](HOSTILE_ID, "", "Yes")
        self.assertTrue(any(
            "CSS.escape(%s)" % json.dumps(ns["DF_PREFIX"] + HOSTILE_ID + "_list") in e
            for e in rec["js"]
        ))

        # Eightfold
        ns, rec = _exec_module("eightfold.py")
        ns["ef_check"](HOSTILE_ID)
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))

        # Jobvite
        ns, rec = _exec_module("jobvite.py")
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), ns["_jv_el"](HOSTILE_ID))

        # Pinpoint
        ns, rec = _exec_module("pinpoint.py")
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), ns["_byname"](HOSTILE_ID))
        ns["pp_yn"](0, HOSTILE_ID)
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))

        # Lever
        ns, rec = _exec_module("lever.py")
        ns["_set"](HOSTILE_ID, "val")
        self.assertTrue(any("CSS.escape(%s)" % json.dumps(HOSTILE_ID) in e for e in rec["js"]))

        # Rippling
        ns, rec = _exec_module("rippling.py")
        self.assertIn("CSS.escape(%s)" % json.dumps(HOSTILE_ID), ns["_tid"](HOSTILE_ID))

        # Paylocity (missed by original audit)
        ns, rec = _exec_module("paylocity.py", {"js": lambda e: rec["js"].append(e) or (True if e.startswith("!!(") else False)})
        ns["py_radio"](HOSTILE_TEXT, "Yes")
        self.assertTrue(any("CSS.escape(" in e for e in rec["click"]))
        self.assertFalse(any("label[for=\"'+" in e and "CSS.escape" not in e for e in rec["click"]))

    def test_lever_lv_file_edge_cases(self):
        fake_q = [{"field": "INPUT:file:cards[" + HOSTILE_ID + "]", "label": "Cover letter", "value": "", "req": False}]

        # 1. path=None raises TypeError (never falls back to track resume)
        ns, rec = _exec_module("lever.py")
        ns["lv_questions"] = lambda: fake_q
        with self.assertRaises(TypeError):
            ns["lv_file"]("Cover letter", None)
        self.assertEqual(rec["upload"], [])

        # 2. Missing cover-letter file raises FileNotFoundError naming the file, without CENTOIST_PROFILE
        missing = os.path.join(tempfile.gettempdir(), "centoist_missing_cover_letter_99999.pdf")
        with self.assertRaises(FileNotFoundError) as ctx:
            ns["lv_file"]("Cover letter", missing)
        self.assertIn("centoist_missing_cover_letter_99999.pdf", str(ctx.exception))
        self.assertNotIn("CENTOIST_PROFILE", str(ctx.exception))
        self.assertEqual(rec["upload"], [])

        # 3. Missing DOM input raises RuntimeError("no file input ..."), not KeyError('objectId')
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            pdf_path = tf.name
        try:
            ns, rec = _exec_module("lever.py", {"js": lambda e: rec["js"].append(e) or False})
            ns["lv_questions"] = lambda: fake_q
            with self.assertRaises(RuntimeError) as ctx:
                ns["lv_file"]("Cover letter", pdf_path)
            self.assertIn("no file input", str(ctx.exception))
            self.assertEqual(rec["upload"], [])

            # 4. Present DOM input uploads with CSS.escape(json.dumps(name))
            ns, rec = _exec_module("lever.py", {
                "js": lambda e: rec["js"].append(e) or (True if e.startswith("!!(") else "cover.pdf")
            })
            ns["lv_questions"] = lambda: fake_q
            got = ns["lv_file"]("Cover letter", pdf_path)
            self.assertEqual(got, "cover.pdf")
            self.assertEqual(len(rec["upload"]), 1)
            self.assertIn("CSS.escape(%s)" % json.dumps("cards[" + HOSTILE_ID + "]"), rec["upload"][0][0])
            self.assertEqual(rec["upload"][0][1], pdf_path)
        finally:
            if os.path.exists(pdf_path):
                os.unlink(pdf_path)


@unittest.skipUnless(shutil.which("node"), "node not on PATH")
class TestNodeJsEvaluation(unittest.TestCase):
    """Evaluate generated JS in a real JS engine (Node) across hostile payloads."""

    def test_hostile_payloads_parse_and_arrive_intact_in_node(self):
        gh_ns, _ = _exec_module("greenhouse.py")
        wk_ns, _ = _exec_module("workable.py")
        sr_ns, _ = _exec_module("smartrecruiters.py")
        jv_ns, _ = _exec_module("jobvite.py")

        with open(os.path.join(TK, "run", "li_msg.py"), encoding="utf-8") as fh:
            li_src = fh.read()

        cases = []
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "run"))
            with open(os.path.join(tmp, "run", "_common.py"), "w", encoding="utf-8") as fh:
                fh.write("import json\n")
            fake_profile = types.SimpleNamespace(linkedin_consent=lambda: True)
            old_tk = os.environ.get("TOOLKIT")
            os.environ["TOOLKIT"] = tmp
            try:
                for payload in HOSTILE_PROBES:
                    # 1. Greenhouse css_id -> CSS.escape(payload)
                    cases.append(("greenhouse.css_id", payload, gh_ns["css_id"](payload)))
                    # 2. Workable _f -> CSS.escape(payload)
                    cases.append(("workable._f", payload, wk_ns["_f"](payload)))
                    # 3. Jobvite _jv_el -> CSS.escape(payload)
                    cases.append(("jobvite._jv_el", payload, jv_ns["_jv_el"](payload)))
                    # 4. SmartRecruiters sr_deep_id -> CSS.escape(payload)
                    cases.append(("smartrecruiters.sr_deep_id", payload, sr_ns["sr_deep_id"](payload)))
                    # 5. ADP field_after -> JSON-encoded equality comparison
                    adp_ns, adp_rec = _exec_module("adp.py")
                    adp_ns["field_after"](payload, "SDF-INPUT")
                    cases.append(("adp.field_after", payload, adp_rec["js"][0]))
                    # 6. iCIMS ic_text -> JSON-encoded getElementById + value assignment
                    ic_ns, ic_rec = _exec_module("icims.py")
                    ic_ns["ic_text"](payload, payload)
                    cases.append(("icims.ic_text", payload, ic_rec["js"][0]))
                    # 7. Taleo tsel -> CSS.escape(suffix) + JSON-encoded option text
                    t_ns, t_rec = _exec_module("taleo.py")
                    opt_text = payload if payload.strip() == payload else "opt"
                    t_ns["tsel"](payload, opt_text)
                    cases.append(("taleo.tsel", payload, t_rec["js"][0]))
                    # 8. li_msg.py actual generated PANE -> .includes(last) with no regex breakout
                    last = payload.split()[-1] if payload.split() else ""
                    if last:
                        env_map = {"STEP": "thread", "NAME": payload}
                        ns = {
                            "_profile": fake_profile,
                            "env": lambda k, d="", required=False: env_map.get(k, d),
                            "attach": lambda *a, **k: None,
                            "js": lambda expr: "",
                        }
                        exec(li_src, ns)
                        cases.append(("li_msg.PANE", last, ns["PANE"]))
            finally:
                if old_tk is None:
                    os.environ.pop("TOOLKIT", None)
                else:
                    os.environ["TOOLKIT"] = old_tk

        # Run all cases in a single Node invocation via stdin with an alert() trap and capture hooks
        harness = r"""
const fs = require("fs");
const cases = JSON.parse(fs.readFileSync(0, "utf8"));
globalThis.alert = () => { throw new Error("INJECTED alert() EXECUTED"); };
globalThis.Event = class Event { constructor(t, o) { this.type = t; this.opts = o; } };
let captured = [];
globalThis.CSS = { escape: (s) => { captured.push({kind: "css", val: s}); return "ESC_" + String(s).length; } };
const mkEl = (text) => {
  const el = {
    id: "x",
    name: "x",
    type: "text",
    tagName: "SDF-INPUT",
    innerText: text,
    textContent: text,
    value: "",
    childNodes: [{nodeType: 3, textContent: text}],
    options: [{text: text.trim() === text ? text : "opt", value: "v1"}],
    selectedIndex: 0,
    getAttribute: () => "",
    getBoundingClientRect: () => ({x: 1, y: 1, width: 10, height: 10}),
    dispatchEvent: () => {},
    querySelector: (sel) => { captured.push({kind: "qs", val: sel}); return el; },
    querySelectorAll: () => [el],
    scrollIntoView: () => {},
  };
  el.parentElement = el;
  el.contentDocument = {
    getElementById: (id) => { captured.push({kind: "byId", val: id}); return el; },
    querySelectorAll: () => [el],
  };
  return el;
};
for (const [label, payload, expr] of cases) {
  captured = [];
  const el = mkEl(payload);
  globalThis.document = {
    querySelector: (sel) => { captured.push({kind: "qs", val: sel}); return el; },
    querySelectorAll: () => [el],
    getElementById: (id) => { captured.push({kind: "byId", val: id}); return el; },
  };
  let res;
  try {
    res = eval(expr);
  } catch (err) {
    console.error("FAIL", label, JSON.stringify(payload), err.stack || err.message);
    process.exit(1);
  }
  let ok = false;
  if (label === "adp.field_after") {
    ok = (payload.trim() === payload ? res === 0 : res === -1);
  } else if (label === "icims.ic_text") {
    ok = captured.some(c => c.kind === "byId" && c.val === payload) && el.value === payload;
  } else if (label === "taleo.tsel") {
    ok = captured.some(c => c.kind === "css" && c.val === payload) && el.value === "v1";
  } else if (label === "li_msg.PANE") {
    ok = (res === el);
  } else {
    ok = captured.some(c => c.kind === "css" && c.val === payload);
  }
  if (!ok) {
    console.error("MISMATCH", label, JSON.stringify(payload), "res=", res, "captured=", JSON.stringify(captured));
    process.exit(2);
  }
}
console.log("OK " + cases.length);
"""
        proc = subprocess.run(
            ["node", "-e", harness],
            input=json.dumps(cases),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
        self.assertEqual(proc.returncode, 0, f"node failed:\nstdout: {proc.stdout}\nstderr: {proc.stderr}")
        self.assertEqual(proc.stdout.strip(), f"OK {len(cases)}")


# ---------------------------------------------------------------------------------------------------------------------
# Static AST scanner: fails on %r or quoted/selector/regex %s, .format(), or f-string interpolations in JS expressions
# ---------------------------------------------------------------------------------------------------------------------

JS_CALLS = {
    "js", "click_expr", "raw_click", "type_into", "upload", "upload_file",
    "set_value", "select_text", "hit_test", "fill_input", "sr_deep", "sr_all",
}
JS_HINT_RX = re.compile(
    r"document\.|querySelector|getElementById|getElementsBy|innerText|textContent|"
    r"getAttribute|getBoundingClientRect|scrollIntoView|dispatchEvent|shadowRoot|"
    r"closest\(|=>|window\.|HTML\w*Element"
)

# Explicit allowlist of true static constants only: (rel_path, template_substring) -> reason
STATIC_CONSTANT_ALLOWLIST = {
    (
        "pinpoint.py",
        'input[type=radio][name^="%s[answers_attributes][%d]"]',
    ): 'PP = "application_form[application]" is a module-level constant; val uses CSS.escape(json.dumps(val))',
    (
        "pinpoint.py",
        '[name^="%s[answers_attributes][%d]"][name$="[text_answer]"]',
    ): 'PP = "application_form[application]" is a module-level constant and k is %d',
}


def _is_allowlisted(rel, tmpl):
    return any(rel == ar and sub in tmpl for ar, sub in STATIC_CONSTANT_ALLOWLIST)


def _is_json_dumps_call(node):
    if isinstance(node, ast.Call):
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == "dumps" and isinstance(f.value, ast.Name):
            return f.value.id in ("json", "_json", "_tj", "_wkj", "_apj", "_icj", "_jvjson")
    return False


def _extract_template_str(node):
    """Extract a template string from a string Constant, safe_fields(str), or str + ... concatenation."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "safe_fields" and node.args):
        return _extract_template_str(node.args[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _extract_template_str(node.left)
        right = _extract_template_str(node.right)
        if left is not None or right is not None:
            return (left or "") + (right or "")
    return None


def _classify_slot(before, after, is_js):
    """Classify whether a placeholder slot between `before` and `after` sits in a dangerous JS/selector/regex context."""
    # 1) Directly wrapped in quotes or inside a quoted getElementById literal (JS templates only)
    b_ch = before[-1:]
    a_ch = after[:1]
    direct_quoted = b_ch in ("'", '"', "`") and a_ch == b_ch
    in_quoted_id = bool(
        re.search(r"getElementById\s*\(\s*['\"][^'\"()]*$", before)
        and re.match(r"^[^'\"()]*['\"]\s*\)", after)
    )
    # 2) Inside a CSS attribute selector (anywhere in toolkit, with or without JS hint)
    css_attr = bool(
        re.search(r"\[[A-Za-z_][A-Za-z0-9_-]*(?:[~|^$*]?=)\s*['\"]?[^'\"\]\n()]*$", before)
        and re.match(r"^[^'\"\]\n()]*['\"]?\]", after)
    )
    # #id / .class selector fragment inside quotes (JS templates) or at start of a standalone selector string
    css_id_class_js = bool(
        re.search(r"['\"][#.][A-Za-z0-9_-]*$", before)
        and re.match(r"^[A-Za-z0-9_-]*(?:[\s'\"\[.:>+~]|$)", after)
    )
    css_id_class_bare = bool(
        re.match(r"^[#.][A-Za-z0-9_-]*$", before)
        and re.match(r"^[A-Za-z0-9_-]*(?:[\s\[.:>+~]|$)", after)
    )
    # 3) Inside a JS regex literal /...%s.../ (inside JS templates, or a standalone bare /.../ regex literal anywhere)
    regex_js = bool(
        re.search(r"(?<![:<*])/[^/\n'\"\\()]*$", before)
        and re.match(r"^[^/\n'\"\\()]*/", after)
    )
    regex_bare = bool(
        re.match(r"^/[^/\n'\"\\()]*$", before)
        and re.match(r"^[^/\n'\"\\()]*/[gimsuy]*$", after)
    )
    if is_js:
        return (direct_quoted or in_quoted_id), (css_attr or css_id_class_js or css_id_class_bare), (regex_js or regex_bare)
    return False, (css_attr or css_id_class_bare), regex_bare


def _fstr_slice(parts):
    """Render a slice of ast.JoinedStr.values, keeping a sentinel for other expressions so boundaries stay accurate."""
    return "".join(
        v.value if isinstance(v, ast.Constant) and isinstance(v.value, str) else "__EXPR__"
        for v in parts
    )


def _scan_source(rel, src):
    """Return list of (rel, lineno, reason, template_snippet) violations in Python source."""
    tree = ast.parse(src, filename=rel)
    findings = []

    # Collect AST nodes directly passed to js()/click_expr()/... (arg 0), unwrapping safe_fields(...)
    direct_js_nodes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else None
            )
            if fn in JS_CALLS and node.args:
                arg0 = node.args[0]
                direct_js_nodes.add(arg0)
                if (isinstance(arg0, ast.Call) and isinstance(arg0.func, ast.Name)
                        and arg0.func.id == "safe_fields" and arg0.args):
                    direct_js_nodes.add(arg0.args[0])

    # 1. Check %-formatting
    for node in ast.walk(tree):
        if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)):
            continue
        tmpl = _extract_template_str(node.left)
        if tmpl is None:
            continue
        is_js = (node in direct_js_nodes) or bool(JS_HINT_RX.search(tmpl))
        args = list(node.right.elts) if isinstance(node.right, ast.Tuple) else [node.right]
        specs = list(re.finditer(r"%([#0 +-]*\d*(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa%])", tmpl))
        arg_i = 0
        for m in specs:
            conv = m.group(1)[-1]
            if conv == "%":
                continue
            arg = args[arg_i] if arg_i < len(args) else None
            arg_i += 1
            if conv == "r":
                if not is_js or _is_allowlisted(rel, tmpl):
                    continue
                findings.append((rel, node.lineno, "%r in JS template", tmpl[:100]))
                continue
            if conv != "s":
                continue
            quoted, css_selector, regex_lit = _classify_slot(tmpl[:m.start()], tmpl[m.end():], is_js)
            if not (quoted or css_selector or regex_lit):
                continue
            if _is_allowlisted(rel, tmpl):
                continue
            if quoted and _is_json_dumps_call(arg):
                findings.append((rel, node.lineno, "quoted %s around json.dumps", tmpl[:100]))
            elif css_selector:
                findings.append((rel, node.lineno, "raw %s in CSS selector (use CSS.escape(json.dumps(...)))", tmpl[:100]))
            elif regex_lit:
                findings.append((rel, node.lineno, "raw %s in JS regex literal (use .includes or new RegExp)", tmpl[:100]))
            else:
                findings.append((rel, node.lineno, "quoted %s in JS template (use json.dumps without outer quotes)", tmpl[:100]))

    # 2. Check str.format(...) templates
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "format"
                and isinstance(node.func.value, ast.Constant)
                and isinstance(node.func.value.value, str)):
            continue
        tmpl = node.func.value.value
        is_js = (node in direct_js_nodes) or bool(JS_HINT_RX.search(tmpl))
        if _is_allowlisted(rel, tmpl):
            continue
        # Scan { ... } fields (ignoring escaped {{ and }})
        for m in re.finditer(r"(?<!\{)\{([^{}]*)\}(?!\})", tmpl):
            field = m.group(1)
            if "!r" in field:
                if is_js:
                    findings.append((rel, node.lineno, "{!r} in JS .format() template", tmpl[:100]))
                continue
            quoted, css_selector, regex_lit = _classify_slot(tmpl[:m.start()], tmpl[m.end():], is_js)
            if css_selector:
                findings.append((rel, node.lineno, "raw {} in CSS selector via .format()", tmpl[:100]))
            elif regex_lit:
                findings.append((rel, node.lineno, "raw {} in JS regex literal via .format()", tmpl[:100]))
            elif quoted:
                findings.append((rel, node.lineno, "quoted {} in JS .format() template", tmpl[:100]))

    # 3. Check f-strings (ast.JoinedStr)
    for node in ast.walk(tree):
        if not isinstance(node, ast.JoinedStr):
            continue
        literal_text = "".join(
            v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)
        )
        is_js = (node in direct_js_nodes) or bool(JS_HINT_RX.search(literal_text))
        if _is_allowlisted(rel, literal_text):
            continue
        for idx, part in enumerate(node.values):
            if not isinstance(part, ast.FormattedValue):
                continue
            if part.conversion == ord("r"):
                if is_js:
                    findings.append((rel, node.lineno, "f-string !r in JS template", literal_text[:100]))
                continue
            before = _fstr_slice(node.values[:idx])
            after = _fstr_slice(node.values[idx + 1:])
            quoted, css_selector, regex_lit = _classify_slot(before, after, is_js)
            if css_selector:
                findings.append((rel, node.lineno, "raw f-string interpolation in CSS selector", literal_text[:100]))
            elif regex_lit:
                findings.append((rel, node.lineno, "raw f-string interpolation in JS regex literal", literal_text[:100]))
            elif quoted:
                findings.append((rel, node.lineno, "quoted f-string interpolation in JS template", literal_text[:100]))

    return findings


class TestStaticJsFormatScan(unittest.TestCase):
    def test_scanner_catches_hostile_patterns(self):
        bad_samples = [
            'js("e.innerText===%r" % label)',
            'js("document.getElementById(\'%s\')" % qid)',
            'js("document.getElementById(\'%s-input\')" % qid)',
            'js("document.querySelector(\'textarea[name=\\"%s\\"]\')" % name)',
            'click_expr("window.__dlg.querySelector(\'#%s\')" % cid)',
            'PANE = "e&&/%s/.test(e.innerText)" % last',
            'click_expr("document.querySelector(\'.select2Container%s\')" % id_)',
            'js(safe_fields("document.querySelector(\'input[name=\\"%s\\"]\')") % name)',
            # Standalone selector / regex strings without JS hints (S1)
            'pat = "/%s/" % last',
            'el = sr_deep("[id=\'%s\']" % qid)',
            'sel = \'input[type=file][name="%s"]\' % name',
            'q = json.dumps(\'[id="%s"]\' % id_)',
            'q = json.dumps(\'label[for="%s"]\' % id_)',
            'sel = "#%s" % cid',
            'sel = ".select2Container%s" % id_',
            'pat = "/{}/".format(last)',
            'sel = "input[name=\'{}\']".format(name)',
            'sel = f"input[id^=\'{prefix}\']"',
            'sel = f"#{cid}"',
            'pat = f"/{last}/i"',
            # .format() and f-strings inside js()
            'js("document.getElementById(\'{}\')".format(qid))',
            'js("e.innerText==={!r}".format(label))',
            'js("document.querySelector(\'input[name=\\"{}\\"]\')".format(name))',
            'js(f"document.getElementById(\'{qid}\')")',
            'js(f"e.innerText==={label!r}")',
            'js(f"document.querySelector(\'input[name=\\"{name}\\"]\')")',
            'js(f"/{last}/.test(document.body.innerText)")',
        ]
        for sample in bad_samples:
            with self.subTest(sample=sample):
                hits = _scan_source("synthetic.py", sample)
                self.assertTrue(hits, f"scanner missed: {sample}")

        good_samples = [
            'js("e.innerText===%s" % json.dumps(label))',
            'js("document.getElementById(%s)" % json.dumps(qid))',
            'js("document.querySelector(\'textarea[name=\\"\'+CSS.escape(%s)+\'\\"]\')" % json.dumps(name))',
            'click_expr("window.__dlg.querySelector(\'#\'+CSS.escape(%s))" % json.dumps(cid))',
            'PANE = "e&&(e.innerText||\'\').includes(%s)" % json.dumps(last)',
            'js(f"document.getElementById({json.dumps(qid)})")',
            'js("document.getElementById({})".format(json.dumps(qid)))',
            'url = f"{API}/bot{token}/{method}"',
            'name = f"{stem}.{ext}"',
            'path = "/careersection/%s/" % section',
        ]
        for sample in good_samples:
            with self.subTest(sample=sample):
                hits = _scan_source("synthetic.py", sample)
                self.assertEqual(hits, [], f"false positive on {sample}: {hits}")

    def test_toolkit_has_no_unsafe_js_formatting(self):
        files = sorted(glob.glob(os.path.join(TK, "**", "*.py"), recursive=True))
        all_hits = []
        for fp in files:
            rel = os.path.relpath(fp, TK).replace("\\", "/")
            if rel.startswith("tests/"):
                continue
            with open(fp, encoding="utf-8-sig") as fh:
                src = fh.read()
            all_hits.extend(_scan_source(rel, src))
        self.assertEqual(
            all_hits, [],
            "Unsafe JS string formatting found:\n"
            + "\n".join(f"  {r}:{ln}: {why} | {s}" for r, ln, why, s in all_hits),
        )


if __name__ == "__main__":
    unittest.main()
