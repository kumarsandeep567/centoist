"""Safety guards: sensitive fields are never read or logged, SAVE= stays inside pipeline/WORK, every
submit runner needs a gate pass, Dice / Wellfound need the user's opt-in, and the digest push is redacted. Offline;
every value here is made up."""
import ast
import builtins
import importlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from profile_fixture import consents, profile

TK = Path(__file__).resolve().parents[1]
for _p in (str(TK), str(TK / "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import answers_log  # noqa: E402
import gate as g  # noqa: E402
import sensitive_fields as sf  # noqa: E402

RUN = TK / "run"


def common_functions(*names, **namespace):
    """The named functions from run/_common.py, defined in `namespace` (the rest of _common.py is not run)."""
    tree = ast.parse((RUN / "_common.py").read_text(encoding="utf-8"))
    defs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names
            or isinstance(n, ast.Assign) and any(getattr(t, "id", "") in names for t in n.targets)]
    assert len(defs) == len(names), names
    exec(compile(ast.Module(body=defs, type_ignores=[]), "_common.py", "exec"), namespace)
    return namespace


# --- sensitive fields ------------------------------------------------------------------------------------------------
class SensitiveFields(unittest.TestCase):
    SENSITIVE = [{"type": "password", "q": "Choose something"}, {"k": "password", "q": "x"},
                 {"autocomplete": "one-time-code", "q": "Code"}, {"q": "Verification code"},
                 {"q": "Enter the one-time passcode we sent"}, {"q": "Password"}, {"n": "confirmPassword"},
                 {"id": "new_password"}, {"q": "Passphrase"}, {"q": "SSN"}, {"q": "Social Security Number"}]
    ORDINARY = [{"q": "Do you hold a valid passport?"}, {"q": "What are you passionate about?"},
                {"q": "Email"}, {"q": "Why Example Corp?"}, {"q": "Typing speed score"}]

    def test_sensitive_by_metadata(self):
        for f in self.SENSITIVE:
            self.assertTrue(sf.sensitive(f), f)
        for f in self.ORDINARY:
            self.assertFalse(sf.sensitive(f), f)

    def test_never_logged(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        qa = [dict(f, a="s3cret-482913") for f in self.SENSITIVE] + [{"q": "Do you hold a valid passport?", "a": "Yes"}]
        with mock.patch.object(answers_log, "LOG_DIR", d):
            p = answers_log.record("jobs/2099-01-01-example-corp-engineer.md", "https://example.com/apply", qa)
            self.assertTrue(p)
            raw = open(p, encoding="utf-8").read()
            self.assertNotIn("s3cret", raw)
            self.assertEqual([x["q"] for x in answers_log.entries("jobs/2099-01-01-example-corp-engineer.md")[0]["qa"]],
                             ["Do you hold a valid passport?"])
        for q in ("Verification code", "Password", "One-time passcode"):
            self.assertIsNone(answers_log.redact(q, "482913"), q)        # the Answers sent block leaves them out
        self.assertEqual(answers_log.redact("Do you hold a valid passport?", "Yes"), "Do you hold a valid passport? -> Yes")

    def test_gate_never_reads_them(self):
        leak = "Draft: waiting for review"
        data = {"qa": [{"q": "Verification code", "a": leak, "k": "textarea"},
                       {"q": "Password", "a": leak, "k": "textarea"}],
                "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "jd", "", data, company="Acme")
        self.assertFalse([x for x in f + w if "review" in x.lower() or "ESSAY" in x], (f, w))
        data["qa"].append({"q": "What are you passionate about?", "a": leak, "k": "textarea"})
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "jd", "", data, company="Acme")
        self.assertTrue([x for x in f if x.startswith("ESSAY: reviewer-note text in a box")], f)

    def test_dom_readers_share_the_rule(self):
        js = sf.safe_fields("x")
        self.assertIn("one-time-code", js)
        self.assertIn("e.type==='password'", js)
        self.assertIn(sf._PATTERN, js)


# --- SAVE= stays inside pipeline/WORK ---------------------------------------------------------------------------------
class SaveConfinement(unittest.TestCase):
    def setUp(self):
        self.pipe = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.pipe)
        (self.pipe / "WORK").mkdir()
        self.envd = {}
        self.ns = common_functions("save_answers", _profile=type("P", (), {"PIPELINE": self.pipe}), Path=Path,
                                   _json=json, env=lambda k, d=None, required=False: self.envd.get(k, d))

    def save(self, target):
        self.envd["SAVE"] = target
        with mock.patch("builtins.print"):
            self.ns["save_answers"]([{"prompt": "Why us?", "answer": "Because."}])

    def test_inside_work(self):
        self.save("WORK/answers.json")
        self.save("sub/more.json")
        self.assertTrue((self.pipe / "WORK" / "answers.json").is_file())
        self.assertTrue((self.pipe / "WORK" / "sub" / "more.json").is_file())

    def test_escapes_are_refused(self):
        outside = str(self.pipe / "elsewhere.json")
        for target in ("WORK/../answers.json", "../answers.json", "WORK/sub/../../x.json", outside, "WORK"):
            with self.assertRaises(SystemExit) as e:
                self.save(target)
            self.assertIn("REFUSED", str(e.exception), target)
        self.assertFalse((self.pipe / "answers.json").exists())
        self.assertFalse(Path(outside).exists())

    def test_runners_use_it(self):
        for name in ("greenhouse.py", "wellfound.py"):
            src = (RUN / name).read_text(encoding="utf-8")
            self.assertIn("save_answers(", src, name)
            self.assertNotIn("open(env(\"SAVE\")", src, name)


# --- submit runners need a gate pass ----------------------------------------------------------------------------------
class RunnerGate(unittest.TestCase):
    STEPS = {"amazon": ["submit"], "ea": ["submit"], "oracle": ["submit", "code"], "revolut": ["submit"],
             "sr": ["send"], "talemetry": ["submit"], "taleo": ["submit"]}

    def gate_ns(self, passed, fails, force=False):
        log = type(sys)("answers_log")
        log.passed = lambda path, url, loaded: passed
        self.gate_calls = []

        def gate(path):
            self.gate_calls.append(path)
            return list(fails), []
        envd = {"JOB": "jobs/x.md", "FORCE": "1" if force else ""}
        self.guard_calls = []
        self.control = None
        import submit_policy
        ns = common_functions("require_gate", "check_click", "run_job", "gate_blocks", "HARD_FAILS",
                              load=lambda *a: None, js=lambda *a: "https://example.com/apply",
                              env=lambda k, d=None, required=False: envd.get(k, d), job_path=lambda p: p,
                              gate_job_for=lambda url: "jobs/x.md", gate=gate, _re=__import__("re"), _os=os,
                              page_url=lambda: "https://example.com/apply", _submit_policy=submit_policy,
                              control_info=lambda expr: self.control, submit_guard=self.guard_calls.append,
                              page_signals=lambda: {"host": "example.com"}, tab_id=lambda: "TAB1",
                              wait=lambda *a: None)
        return ns, log

    def call(self, ns, log, fn="require_gate", *args):
        with mock.patch.dict(sys.modules, {"answers_log": log}), mock.patch.dict(os.environ, {}):
            return ns[fn](*args)

    def test_no_logged_pass_refuses_without_running_the_gate(self):
        ns, log = self.gate_ns(passed=False, fails=[])
        with self.assertRaises(SystemExit) as e:
            self.call(ns, log)
        self.assertIn("GATE PASS required", str(e.exception))
        self.assertEqual(self.gate_calls, [])

    def test_live_gate_fail_refuses(self):
        ns, log = self.gate_ns(passed=True, fails=["SPONSOR: answer contradicts the profile"])
        with self.assertRaises(SystemExit):
            self.call(ns, log)

    def test_pass_and_clean_gate(self):
        ns, log = self.gate_ns(passed=True, fails=[])
        self.assertIsNone(self.call(ns, log))
        self.assertEqual(self.gate_calls, ["jobs/x.md"])
        self.assertEqual(self.guard_calls, ["jobs/x.md"])   # then the submit hold, for the same job

    def test_gate_fail_never_reaches_the_submit_hold(self):
        ns, log = self.gate_ns(passed=True, fails=["SPONSOR: answer contradicts the profile"])
        with self.assertRaises(SystemExit):
            self.call(ns, log)
        self.assertEqual(self.guard_calls, [])

    def test_force_does_not_skip_the_submit_hold(self):
        ns, log = self.gate_ns(passed=False, fails=["LOCATION: the user's call"], force=True)
        self.call(ns, log)
        self.assertEqual(self.guard_calls, ["jobs/x.md"])

    def test_force_over_decided_fails_only(self):
        ns, log = self.gate_ns(passed=False, fails=["LOCATION: the user's call"], force=True)
        self.assertIsNone(self.call(ns, log))
        for hard in ("GATE: employer bars AI help", "RESUME: no resume attached", "HOLD: essay drafts waiting"):
            ns, log = self.gate_ns(passed=False, fails=[hard], force=True)
            with self.assertRaises(SystemExit):
                self.call(ns, log)
            self.assertEqual(self.guard_calls, [], hard)

    def test_generic_click_on_submit_needs_the_gate(self):
        ns, log = self.gate_ns(passed=False, fails=[])
        for label in ("Submit application", "Send", "Complete application", "One-click apply", "Apply without saving",
                      "Apply"):
            with self.assertRaises(SystemExit, msg=label):
                self.call(ns, log, "check_click", label)
        for label in ("Next", "Send code", "Easy Apply"):
            self.assertIsNone(self.call(ns, log, "check_click", label), label)

    def test_generic_click_reads_the_resolved_control(self):
        ns, log = self.gate_ns(passed=False, fails=[])
        # an Apply link that opens the form is navigation
        self.control = {"label": "Apply", "tag": "a", "href": "/jobs/123/apply", "page_filled": 0, "page_files": 0}
        self.assertIsNone(self.call(ns, log, "check_click", "Apply", "EXPR"))
        # the same label on a submit button of a filled form is the final click
        self.control = {"label": "Apply", "tag": "button", "type": "submit", "in_form": True, "form_filled": 4,
                        "page_filled": 4, "page_files": 1}
        with self.assertRaises(SystemExit):
            self.call(ns, log, "check_click", "Apply", "EXPR")
        # the caller's pattern does not decide: CLICK=Sub resolving to Submit application is final
        self.control = {"label": "Submit application", "tag": "button", "type": "submit"}
        with self.assertRaises(SystemExit):
            self.call(ns, log, "check_click", "Sub", "EXPR")

    def test_every_submit_step_starts_with_require_gate(self):
        for name, steps in self.STEPS.items():
            tree = ast.parse((RUN / (name + ".py")).read_text(encoding="utf-8"))
            found = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.If) and isinstance(node.test, ast.Compare) \
                        and isinstance(node.test.left, ast.Name) and node.test.left.id == "step" \
                        and isinstance(node.test.ops[0], ast.Eq) and isinstance(node.test.comparators[0], ast.Constant):
                    found[node.test.comparators[0].value] = node.body[0]
            for step in steps:
                first = found.get(step)
                self.assertIsNotNone(first, (name, step))
                if (name, step) == ("oracle", "code"):
                    # the start-of-flow identity code needs no gate; the final code does (o_code_final)
                    self.assertTrue(isinstance(first, ast.If) and "o_code_final" in ast.unparse(first.test), first)
                    first = first.body[0]
                self.assertTrue(isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
                                and getattr(first.value.func, "id", "") == "require_gate", (name, step))


# --- Dice / Wellfound need the user's opt-in --------------------------------------------------------------------------
class ConsentRefusals(unittest.TestCase):
    def test_profile_checks(self):
        with consents():
            for fn in (profile.dice_consent, profile.wellfound_consent):
                with self.assertRaises(SystemExit) as e:
                    fn()
                self.assertIn("granted=true", str(e.exception))
        with consents(dice=True):
            self.assertTrue(profile.dice_consent())
            with self.assertRaises(SystemExit):
                profile.wellfound_consent()
        with consents(wellfound=True):
            self.assertTrue(profile.wellfound_consent())

    def test_vc_boards_dice_source_refuses(self):
        import subprocess
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        with consents():
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(TK / "cli" / "vc_boards.py"),
                                os.path.join(d, "vc.json"), "--source", "dice"],
                               capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Dice", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(d, "vc.json")))

    def test_dice_functions_ask_first(self):
        tree = ast.parse((TK / "cli" / "vc_boards.py").read_text(encoding="utf-8"))
        fns = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        for name in ("dice", "dice_detail", "_dice_search"):
            calls = [n for n in fns[name].body if not isinstance(n, (ast.Import, ast.ImportFrom, ast.Expr))
                     or isinstance(getattr(n, "value", None), ast.Call)]
            first = calls[0]
            self.assertEqual(ast.unparse(first), "_profile.dice_consent()", name)

    def test_browser_runners_ask_first(self):
        for name, check in (("dice_key.py", "_profile.dice_consent()"), ("wellfound.py", "_profile.wellfound_consent()"),
                            ("wellfound_search.py", "_profile.wellfound_consent()")):
            src = (RUN / name).read_text(encoding="utf-8")
            body = src[src.index("/run/_common.py"):]
            at = body.find(check)
            self.assertGreater(at, 0, name)
            for action in ("open_tab(", "goto_url(", "js(", "attach("):
                i = body.find(action)
                self.assertTrue(i == -1 or i > at, (name, action))


# --- digest push is redacted ------------------------------------------------------------------------------------------
class DigestRedaction(unittest.TestCase):
    def test_push_text_is_redacted(self):
        import digest
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        job = d / "2099-01-01-example-corp-engineer.md"
        job.write_text("---\ncompany: Example Corp\ntitle: Engineer\nstatus: ready_for_review\n"
                       "hold: verification code: 482913 from the email\n---\n\n## Notes\nn\n", encoding="utf-8")
        sent = {}

        def send(body, title=None, **kw):
            sent.update(body=body, title=title)
            return True
        argv = ["digest.py", "--dry", "--push", "--extra", "Mail it to 12 Elm Street, Springfield",
                "--extra", "password: hunter2xyz"]
        with mock.patch.object(digest.jobfiles, "paths", lambda closed=False: [str(job)]), \
                mock.patch.object(digest, "OUT", str(d / "NEEDS-YOU.md")), \
                mock.patch.object(digest, "STATE", str(d / "state.json")), \
                mock.patch.object(digest.tg, "send", send), mock.patch.object(sys, "argv", argv), \
                mock.patch("builtins.print"):
            digest.main()
        self.assertIn("Example Corp: Engineer", sent["body"])
        for secret in ("482913", "12 Elm Street", "hunter2xyz"):
            self.assertNotIn(secret, sent["body"])
        self.assertNotIn("482913", (d / "NEEDS-YOU.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
