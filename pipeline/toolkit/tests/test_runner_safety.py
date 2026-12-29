"""JazzHR / Jobvite runner safety. Offline: every browser global, the gate
and the answers log are stubbed; every name, email and phone below is made up."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import sys
import unittest
from pathlib import Path
from unittest import mock
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import form_rules
import jazzhr as jz
import jobvite as jv

URL = "https://jobs.jobvite.com/example/job/abc/apply"
JOB = "jobs/2099-12-24-example-engineer.md"
FAKE_EMAIL = "finn@example.com"
FAKE_PHONE = "555-010-0199"


def jv_state(**kw):
    s = dict(url=URL, next=False, send=True, resume=True, loading=False, errors=[], text="", captcha=None,
             page1At=1000, page2At=2000, loaded=0)
    s.update(kw)
    return s


class _Browser:
    """Patch the harness globals a module uses; self.click is the click function under test."""

    def stub(self, mod, **extra):
        self.click = Mock()
        self.js = Mock(return_value=extra.pop("js_value", None))
        p = patch.multiple(mod, create=True, js=self.js, wait=lambda *_: None, click_at_xy=self.click,
                           control_guard=Mock(), hit_test=lambda *_: (True, dict(x=3, y=4)), by_id=str, **extra)
        p.start()
        self.addCleanup(p.stop)


class JobviteNext(_Browser, unittest.TestCase):
    def setUp(self):
        self.stub(jv)
        for name, kw in (("jv_log_page", dict(return_value=4)),):
            p = patch.object(jv, name, **kw)
            p.start()
            self.addCleanup(p.stop)

    def test_page1_gate_fail_refuses_next(self):
        with patch.object(jv, "jv_status", return_value=jv_state(next=True, send=False, page1At=0, page2At=0)), \
                patch.object(jv, "_jv_gate", return_value=["SPONSOR: answer contradicts answers.md"]) as g:
            page, notes = jv.jv_next(JOB)
        g.assert_called_once_with(JOB)
        self.click.assert_not_called()
        self.assertTrue(notes[0].startswith("REFUSED"))
        self.assertIn("FAIL SPONSOR: answer contradicts answers.md", notes)
        self.assertFalse(any("__jvPage1At" in str(c) for c in self.js.call_args_list))

    def test_force_next_never_over_an_unloaded_gate(self):
        with patch.object(jv, "jv_status", return_value=jv_state(next=True, send=False, page1At=0, page2At=0)), \
                patch.object(jv, "_jv_gate", return_value=["GATE: toolkit/gate.py is not loaded"]):
            _, notes = jv.jv_next(JOB, force=True)
        self.click.assert_not_called()
        self.assertIn("FORCE never overrides", notes[0])
        self.assertFalse(any("__jvPage1At" in str(c) for c in self.js.call_args_list))

    def test_no_resume_refuses_next_without_running_the_gate(self):
        with patch.object(jv, "jv_status", return_value=jv_state(next=True, send=False, resume=False)), \
                patch.object(jv, "_jv_gate", return_value=[]) as g:
            _, notes = jv.jv_next(JOB)
        g.assert_not_called()
        self.click.assert_not_called()
        self.assertIn("resume", notes[0])

    def test_happy_path_marks_the_pass_and_clicks_once(self):
        states = [jv_state(next=True, send=False, page1At=0, page2At=0), jv_state(page2At=0)]
        with patch.object(jv, "jv_status", side_effect=states), patch.object(jv, "_jv_gate", return_value=[]):
            page, notes = jv.jv_next(JOB)
        self.click.assert_called_once_with(3, 4)
        sets = [c.args[0] for c in self.js.call_args_list]
        self.assertIn("window.__jvPage1At=Date.now()", sets)
        self.assertLess(sets.index("window.__jvPage1At=Date.now()"), sets.index("window.__jvPage2At=Date.now()"))
        self.assertIn("page-1 gate PASS", notes)


class JobviteSubmit(_Browser, unittest.TestCase):
    def setUp(self):
        self.stub(jv)
        p = patch.object(jv._jvlog, "entries", return_value=[])
        p.start()
        self.addCleanup(p.stop)
        # the submit hold (submit_policy.guard) has its own tests (test_submit_hold.py); here it allows the click
        self.guard = Mock(return_value="approved")
        p = patch.object(jv._jvsubmit, "guard", self.guard)
        p.start()
        self.addCleanup(p.stop)

    def run_submit(self, state, logged=True, fails=(), force=False):
        with patch.object(jv, "jv_status", side_effect=[state, jv_state(url=URL + "Confirmation".replace("apply", ""),
                                                                         text="Application Sent!")]), \
                patch.object(jv, "jv_gate_ok", return_value=logged), \
                patch.object(jv, "_jv_gate", return_value=list(fails)) as g:
            return jv.jv_submit(JOB, force=force), g

    def test_live_gate_fail_refuses(self):
        out, g = self.run_submit(jv_state(), fails=["BLANK: required field k7 is empty"])
        g.assert_called_once_with(JOB)
        self.click.assert_not_called()
        self.assertIn("REFUSED: live gate FAIL 1", out)

    def test_no_logged_pass_refuses_before_the_rerun(self):
        out, g = self.run_submit(jv_state(), logged=False)
        g.assert_not_called()
        self.click.assert_not_called()
        self.assertIn("REFUSED", out)

    def test_page1_flag_missing_refuses(self):
        for state in (jv_state(page1At=0), jv_state(page1At=3000)):   # missing, or set after page 2 (not from STEP=next)
            out, g = self.run_submit(state)
            g.assert_not_called()
            self.click.assert_not_called()
            self.assertIn("page-1 gate pass", out)

    def test_unsolved_captcha_refuses(self):
        out, g = self.run_submit(jv_state(captcha=0))
        g.assert_not_called()
        self.click.assert_not_called()
        self.assertEqual(out, "REFUSED: the user solves the CAPTCHA")

    def test_happy_path_clicks_once(self):
        out, g = self.run_submit(jv_state(captcha=420))
        g.assert_called_once_with(JOB)
        self.click.assert_called_once_with(3, 4)
        self.assertTrue(out.startswith("Application Sent!"))
        self.guard.assert_called_once_with(URL, JOB, tab=mock.ANY)

    def test_submit_hold_refusal_stops_the_click(self):
        import submit_policy
        self.guard.side_effect = submit_policy.Refused("SUBMIT HOLD: no approval recorded")
        with self.assertRaises(SystemExit):
            self.run_submit(jv_state(captcha=420))
        self.click.assert_not_called()

    def test_force_sends_over_decided_fails_but_not_an_unsolved_captcha(self):
        out, g = self.run_submit(jv_state(captcha=420), logged=False, fails=["LINK: no anchor"], force=True)
        g.assert_called_once_with(JOB)
        self.click.assert_called_once_with(3, 4)
        self.click.reset_mock()
        # FORCE never overrides the page-1 flag, an unloaded gate or a RESUME FAIL
        for state, fails in ((jv_state(page1At=0, captcha=420), ["LINK: no anchor"]),
                             (jv_state(captcha=420), ["GATE: toolkit/gate.py is not loaded"]),
                             (jv_state(captcha=420), ["RESUME: no matching resume PDF attached", "LINK: no anchor"])):
            out, g = self.run_submit(state, logged=False, fails=fails, force=True)
            self.click.assert_not_called()
            self.assertIn("REFUSED", out)
        out, g = self.run_submit(jv_state(captcha=0), fails=["LINK: no anchor"], force=True)
        self.click.assert_not_called()
        self.assertIn("CAPTCHA", out)

    def test_gate_fail_lines_lose_contact_values(self):
        with patch.object(jv, "gate", create=True,
                          return_value=(["EMAIL: %s is not Gmail; call %s" % (FAKE_EMAIL, FAKE_PHONE)], [])):
            fails = jv._jv_gate(JOB)
        self.assertEqual(len(fails), 1)
        self.assertNotIn(FAKE_EMAIL, fails[0])
        self.assertNotIn(FAKE_PHONE, fails[0])
        self.assertIn("[email]", fails[0])

    def test_status_errors_are_scrubbed(self):
        self.js.return_value = jv_state(errors=["'%s' is not a valid email" % FAKE_EMAIL, "Phone (555) 010-0199 invalid"])
        errs = jv.jv_status()["errors"]
        self.assertEqual(errs, ["'[email]' is not a valid email", "Phone [phone] invalid"])


class JazzSubmit(_Browser, unittest.TestCase):
    def setUp(self):
        self.stub(jz, js_value=URL)
        self.form = dict(files=1, open=True, confirmed=False, captcha=300, error="", loaded=1000)
        self.guard = Mock(return_value="approved")   # the submit hold: test_submit_hold.py
        p = patch.object(jz._jzsubmit, "guard", self.guard)
        p.start()
        self.addCleanup(p.stop)

    def run_submit(self, state, passed=True, fails=(), force=False):
        with patch.object(jz, "jz_status", side_effect=[state, dict(state, confirmed=True)]), \
                patch.object(jz, "_jz_passed", return_value=passed), \
                patch.object(jz, "_jz_gate", return_value=list(fails)) as g:
            return jz.jz_submit(JOB, force=force), g

    def test_live_gate_fail_refuses(self):
        out, g = self.run_submit(self.form, fails=["SALARY: not USD"])
        g.assert_called_once_with(JOB)
        self.click.assert_not_called()
        self.assertIn("REFUSED: live gate FAIL 1", out)

    def test_no_logged_pass_refuses(self):
        out, g = self.run_submit(self.form, passed=False)
        g.assert_not_called()
        self.click.assert_not_called()
        self.assertIn("GATE PASS required", out)

    def test_unsolved_captcha_refuses(self):
        out, g = self.run_submit(dict(self.form, captcha=0))
        g.assert_not_called()
        self.click.assert_not_called()
        self.assertIn("CAPTCHA", out)

    def test_missing_resume_refuses(self):
        for state in (dict(self.form, files=0), dict(self.form, open=False)):
            out, g = self.run_submit(state)
            g.assert_not_called()
            self.click.assert_not_called()
            self.assertIn("STEP=resume", out)

    def test_happy_path_clicks_once(self):
        out, g = self.run_submit(self.form)
        self.click.assert_called_once_with(3, 4)
        self.assertEqual(out, "Your application has been received.")
        self.guard.assert_called_once_with(URL, JOB, tab=mock.ANY)

    def test_submit_hold_refusal_stops_the_click(self):
        import submit_policy
        self.guard.side_effect = submit_policy.Refused("SUBMIT HOLD: no approval recorded")
        with self.assertRaises(SystemExit):
            self.run_submit(self.form)
        self.click.assert_not_called()

    def test_force_sends_over_decided_fails_but_not_without_resume_or_captcha(self):
        out, g = self.run_submit(self.form, passed=False, fails=["LINK: no anchor"], force=True)
        self.click.assert_called_once_with(3, 4)
        self.assertIn("FORCE (user's call) over 1 FAIL", out)
        self.click.reset_mock()
        for state in (dict(self.form, captcha=0), dict(self.form, files=0)):
            self.run_submit(state, fails=["LINK: no anchor"], force=True)
            self.click.assert_not_called()
        # FORCE never overrides no job file or an unloaded gate
        out, _ = self.run_submit(self.form, passed=False, fails=["GATE: toolkit/gate.py is not loaded"], force=True)
        self.click.assert_not_called()
        self.assertIn("FORCE never overrides", out)
        with patch.object(jz._jzgate, "gate_job_for", return_value=None):
            with patch.object(jz, "jz_status", side_effect=[self.form]), patch.object(jz, "_jz_passed", return_value=False), \
                    patch.object(jz, "_jz_gate", return_value=["GATE: no active job file for this url"]):
                out = jz.jz_submit(None, force=True)
        self.click.assert_not_called()
        self.assertIn("FORCE never overrides", out)

    def test_status_error_is_scrubbed(self):
        self.js.return_value = dict(self.form, error="%s is already registered, call %s" % (FAKE_EMAIL, FAKE_PHONE))
        self.assertEqual(jz.jz_status()["error"], "[email] is already registered, call [phone]")


class Signatures(unittest.TestCase):
    def setUp(self):
        self.addCleanup(form_rules.JOB.update, form_rules.JOB.copy())
        self.rules = {"profile": {"full_name": "Finn Example", "first_name": "Finn", "last_name": "Example"},
                      "eeo": {}, "rules": []}
        p = patch.object(form_rules, "load_rules", return_value=self.rules)
        p.start()
        self.addCleanup(p.stop)

    def test_jobvite_signature_left_for_the_user_and_your_name_filled(self):
        import datetime
        ctx = dict(profile=self.rules["profile"], rules=self.rules, address=None, address_name="Home",
                   company="Example Co", linkedin=False, today=datetime.date(2099, 12, 24))
        fields = [dict(id="k1", type="text", label="Signature", required=True, set=False, value="", options=[]),
                  dict(id="k2", type="text", label="Electronic Signature (type your name)", required=False, set=False,
                       value="", options=[]),
                  dict(id="k3", type="text", label="Your Name", required=True, set=False, value="", options=[]),
                  dict(id="k4", type="text", label="Full Name", required=True, set=False, value="", options=[])]
        todo, left = jv.jv_plan(fields, ctx)
        self.assertEqual({f["id"]: v for f, v in todo}, {"k3": "Finn Example", "k4": "Finn Example"})
        self.assertEqual([(f["id"], why) for f, why in left],
                         [("k1", "signature: the user types it"), ("k2", "signature: the user types it")])

    def test_jazzhr_signature_never_filled(self):
        sig = dict(id="resumator-eeoc_disability_signature-value", label="Your Name", type="text", options=[],
                   required=True)
        other = dict(id="resumator-questionnaire-q9", label="Signature", type="text", options=[], required=True)
        self.assertTrue(jz.jz_signature(sig) and jz.jz_signature(other))
        self.assertIsNone(jz._jz_answer(sig, self.rules["profile"], self.rules, "Example", False))
        with patch.object(jz, "jz_fields", return_value=[sig, other]), patch.object(jz, "jz_dates", return_value=[]), \
                patch.object(jz, "_jz_put") as put, patch.object(jz._jzjobs, "read", return_value={}), \
                patch.object(jz._jzjobs, "found_on_linkedin", return_value=False), \
                patch.object(jz._jzrules, "jd_range", return_value=None):
            self.assertEqual(jz.jz_fill(JOB), ([], []))
        put.assert_not_called()


class JobviteLabels(unittest.TestCase):
    def test_apt_suite_and_address_2(self):
        for label in ("Apt/Suite", "Apt", "Suite", "Address 2", "Address2", "Address Line 2", "Apt / Suite / Unit"):
            self.assertEqual(jv.jv_kind(label + " *"), "address:address2", label)
        for label in ("Aptitude assessment score", "Are you a suitable candidate?"):
            self.assertNotEqual(jv.jv_kind(label), "address:address2", label)

    def test_email_and_phone_only_as_the_fields_own_label(self):
        for label, kind in (("Email", "profile:email"), ("E-mail Address", "profile:email"),
                            ("Phone", "profile:phone"), ("Phone Number", "profile:phone"),
                            ("Mobile Phone", "profile:phone"), ("Cell", "profile:phone")):
            self.assertEqual(jv.jv_kind(label + " *"), kind, label)
        for label in ("Email of reference", "Reference email", "Reference phone", "Phone number of your manager",
                      "Email address of a former supervisor"):
            self.assertNotIn(jv.jv_kind(label), ("profile:email", "profile:phone"), label)

    def test_citizenship_is_never_the_address_country(self):
        self.assertEqual(jv.jv_kind("Country *"), "address:country")
        for label in ("Country of citizenship", "Citizenship", "Country of Citizenship *"):
            self.assertNotEqual(jv.jv_kind(label), "address:country", label)


if __name__ == "__main__":
    unittest.main()
