"""Form writers refuse sensitive fields, and the Talemetry runner needs a gate pass before the last NEXT.

dayforce.df_text / df_q_text and icims.ic_text go through core.require_public_field before they touch a field, so a
password, one-time-code or sensitive-named field raises SystemExit and nothing is typed. run/talemetry.py STEP=next (and
STEP=click CLICK=NEXT) calls require_gate() on the last step, or when the step counter cannot be read. Offline: the
page is a stub that answers the sensitive() check by field name; every value is made up."""
import ast
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)

TK = Path(__file__).resolve().parents[1]
if str(TK) not in sys.path:
    sys.path.insert(0, str(TK))
import sensitive_fields  # noqa: E402
from sensitive_fields import safe_fields  # noqa: E402

SENSITIVE_IDS = ("password", "otp", "ssn", "verification")


class Page:
    """A stub page. sensitive(<expr>) is true when the expression names a sensitive field; every call is logged."""

    def __init__(self):
        self.log = []

    def js(self, expr):
        self.log.append(("js", expr))
        if "sensitive(" in expr:
            target = expr.replace(sensitive_fields._JS, "")       # the field expression, not the predicate's own regex
            hit = any(s in target.lower() for s in SENSITIVE_IDS)
            if re.search(r"sensitive\(e\)\?null:e\.value", expr):
                return None if hit else "typed"
            if "sensitive(e))return" in expr:
                return None
            return hit
        return None

    def action(self, name):
        return lambda *a, **k: self.log.append((name, a))

    def typed(self):
        return [entry for entry in self.log if entry[0] in ("type_text", "press_key", "type_into", "click_expr")
                or (entry[0] == "js" and ".value=" in entry[1] and "sensitive(e))return" not in entry[1])]


def core_functions(page):
    """core.require_public_field and core.field_value, bound to the stub page."""
    tree = ast.parse((TK / "core.py").read_text(encoding="utf-8"))
    defs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("require_public_field", "field_value")]
    assert len(defs) == 2
    ns = {"js": page.js, "safe_fields": safe_fields}
    exec(compile(ast.Module(body=defs, type_ignores=[]), "core.py", "exec"), ns)
    return ns


def load_helper(name, page):
    ns = core_functions(page)
    ns.update(json=json, wait=lambda *a, **k: None, by_id=lambda i: "document.getElementById(%s)" % json.dumps(i),
              click_at_xy=page.action("click_at_xy"))
    for n in ("type_text", "press_key", "type_into", "click_expr"):
        ns[n] = page.action(n)
    exec(compile((TK / (name + ".py")).read_text(encoding="utf-8"), name + ".py", "exec"), ns)
    return ns


class DayforceRefuses(unittest.TestCase):
    def test_df_text_refuses_sensitive_ids(self):
        for fid in ("jobPostingApplication_personalInfo_password", "verification_code", "ssn"):
            page = Page()
            ns = load_helper("dayforce", page)
            with self.assertRaises(SystemExit, msg=fid) as e:
                ns["df_text"](fid, "482913")
            self.assertIn("REFUSED", str(e.exception))
            self.assertEqual(page.typed(), [], fid)

    def test_df_text_types_an_ordinary_field(self):
        page = Page()
        ns = load_helper("dayforce", page)
        self.assertEqual(ns["df_text"]("jobPostingApplication_personalInfo_city", "Springfield"), "typed")
        self.assertIn(("type_text", ("Springfield",)), page.log)

    def test_df_q_text_refuses_a_sensitive_question(self):
        page = Page()
        ns = load_helper("dayforce", page)
        with self.assertRaises(SystemExit):
            ns["df_q_text"]("Enter the OTP we sent", "482913")
        self.assertEqual(page.typed(), [])

    def test_df_q_text_answers_an_ordinary_question(self):
        page = Page()
        ns = load_helper("dayforce", page)
        self.assertEqual(ns["df_q_text"]("Years of Python experience", "3"), "typed")
        self.assertIn(("type_text", ("3",)), page.log)


class IcimsRefuses(unittest.TestCase):
    def test_ic_text_refuses_sensitive_ids(self):
        for fid in ("PortalProfileFields.Password", "PortalProfileFields.SSN", "otp_code"):
            page = Page()
            ns = load_helper("icims", page)
            with self.assertRaises(SystemExit, msg=fid):
                ns["ic_text"](fid, "s3cret")
            self.assertFalse([e for e in page.log if e[0] == "js" and "s3cret" in e[1]], fid)

    def test_ic_text_sets_an_ordinary_field_with_a_page_side_guard(self):
        page = Page()
        ns = load_helper("icims", page)
        self.assertEqual(ns["ic_text"]("PortalProfileFields.Email", "alex.rivera@example.com"), "typed")
        writes = [e[1] for e in page.log if e[0] == "js" and "alex.rivera@example.com" in e[1]]
        self.assertEqual(len(writes), 1)
        self.assertIn("if(sensitive(e))return", writes[0])      # re-checked in the page before the value is set


class TalemetryNextGate(unittest.TestCase):
    """run/talemetry.py: the NEXT that leaves the last step is a submit, so it needs require_gate()."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "run"))
        open(os.path.join(self.d, "run", "_common.py"), "w").close()
        self.addCleanup(shutil.rmtree, self.d, True)
        old = os.environ.get("TOOLKIT")
        os.environ["TOOLKIT"] = self.d
        self.addCleanup(lambda: os.environ.pop("TOOLKIT", None) if old is None else os.environ.__setitem__("TOOLKIT", old))

    def run_step(self, envs, step_label):
        calls = []

        def env(name, default=None, required=False):
            return envs.get(name, default)
        g = {"__name__": "talemetry_test", "env": env, "_re": re, "_json": json, "load": lambda *a: None,
             "attach": lambda *a: None, "stub_dialogs": lambda: None, "check_application_policy": lambda: None,
             "tm_step": lambda: step_label, "require_gate": lambda: calls.append("gate"),
             "tm_next": lambda: calls.append("next") or "ok", "check_click": lambda label, expr=None: calls.append("check_click"),
             "tm_button": lambda text, idx=0: "BUTTON",
             "tm_click": lambda label, idx=0: calls.append("click:" + label) or "ok",
             "page_info": lambda: {"url": "https://example.com/apply"}, "js": lambda *a: "", "tm_fields": lambda: [],
             "print": lambda *a, **k: None}
        src = (TK / "run" / "talemetry.py").read_text(encoding="utf-8")
        exec(compile(src, "talemetry.py", "exec"), g)
        return calls

    def test_next_on_the_last_step_runs_the_gate_first(self):
        calls = self.run_step({"STEP": "next"}, "STEP 3 OF 3")
        self.assertEqual(calls[:2], ["gate", "next"])

    def test_next_with_an_unreadable_step_runs_the_gate(self):
        self.assertIn("gate", self.run_step({"STEP": "next"}, ""))
        self.assertIn("gate", self.run_step({"STEP": "next"}, "Review your application"))

    def test_next_before_the_last_step_needs_no_gate(self):
        self.assertEqual(self.run_step({"STEP": "next"}, "STEP 1 OF 3"), ["next"])

    def test_click_next_on_the_last_step_runs_the_gate(self):
        calls = self.run_step({"STEP": "click", "CLICK": "Next"}, "STEP 3 OF 3")
        self.assertEqual(calls[0], "gate")
        self.assertNotIn("gate", self.run_step({"STEP": "click", "CLICK": "Next"}, "STEP 2 OF 3"))

    def test_runner_source_keeps_the_check(self):
        tree = ast.parse((TK / "run" / "talemetry.py").read_text(encoding="utf-8"))
        guarded = [n for n in ast.walk(tree) if isinstance(n, ast.If) and "next" in ast.unparse(n.test)
                   and any("require_gate" in ast.unparse(b) for b in n.body)]
        self.assertTrue(guarded, "STEP=next no longer calls require_gate()")


if __name__ == "__main__":
    unittest.main()
