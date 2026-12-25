"""Profile defaults: the ats_terms and gmail consents, the salary / font / alert-hours / Wellfound settings,
the Workday self-ID default, the cross-OS PDF browser lookup and the cover-letter contact. Standard library only; no
browser, no network, no private files (the synthetic candidate is Alex Rivera)."""
import builtins
import datetime as dt
import json
import os
import re
import sys
import unittest
from unittest import mock

from profile_fixture import SAMPLE, consents, profile, profile_answers, profile_file

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import cover_letter_pdf as clp  # noqa: E402
import form_rules as fr  # noqa: E402
import gate  # noqa: E402
import gmail  # noqa: E402
import jobvite as jv  # noqa: E402
import tg_nudge as tn  # noqa: E402

NO_SETTINGS = profile_file("settings.json", "{}")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def granted(name):
    return {name: {"granted": True, "date": "2099-12-24", "words": "yes, go ahead"}}


# --- profile.consent ------------------------------------------------------------------------------------------------
class ConsentRecord(unittest.TestCase):
    def test_missing_file_and_partial_records_are_not_consent(self):
        with profile_file("consents.json", "{}"):
            self.assertFalse(profile.consent("ats_terms"))
        for rec in ({"granted": True, "date": "", "words": "ok"}, {"granted": True, "date": "2099-12-24", "words": " "},
                    {"granted": "true", "date": "2099-12-24", "words": "ok"}, {"granted": False, "date": "x", "words": "y"}):
            with profile_file("consents.json", json.dumps({"gmail": rec})):
                self.assertFalse(profile.consent("gmail"), rec)
        with profile_file("consents.json", "not json"):
            self.assertFalse(profile.consent("gmail"))

    def test_granted_record(self):
        with profile_file("consents.json", json.dumps(granted("ats_terms"))):
            self.assertTrue(profile.consent("ats_terms"))
            self.assertTrue(profile.ats_terms_consent())
            self.assertFalse(profile.consent("gmail"))

    def test_linkedin_still_refuses_without_consent(self):
        with profile_file("consents.json", json.dumps(granted("gmail"))):
            with self.assertRaises(SystemExit):
                profile.linkedin_consent()
        with consents(linkedin=True):
            self.assertTrue(profile.linkedin_consent())

    def test_example_consents_file_grants_nothing(self):
        path = os.path.join(TK, "..", "..", "profile.example", "consents.json")
        data = json.loads(read(path))
        for name in ("linkedin", "ats_terms", "gmail"):
            self.assertIn(name, data)
            self.assertIs(data[name]["granted"], False)


# --- ats_terms: Workday and Greenhouse tick only with consent --------------------------------------------------------
def wd_ns():
    src = read(TK, "workday.py")
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = lambda *a, **k: None
    exec(src, g)
    g["wait"] = lambda *a, **k: None
    return g


class WorkdayConsentBoxes(unittest.TestCase):
    LABEL = "I have read and agree to the privacy policy"

    def run_page(self):
        g = wd_ns()
        clicks = []
        state = {"checked": False}

        def js(expr, *a, **k):
            if "slice(0,4000)" in expr:
                return [] if state["checked"] else [["cb1", self.LABEL, "Applicant privacy notice"]]
            if expr.endswith(".checked"):
                return state["checked"]
            return None

        def click(expr):
            clicks.append(expr)
            state["checked"] = True
        g.update(js=js, click_expr=click, wd_scan=lambda: [], wd_errors=lambda: [],
                 page_info=lambda: {"url": "https://acme.wd5.myworkdayjobs.com/x"})
        with mock.patch.object(fr, "load_rules", lambda *a, **k: SAMPLE), mock.patch.dict(sys.modules, {"form_rules": fr}):
            return g["wd_autofill_page"]("Acme", on_linkedin=False, passes=1), clicks

    def test_without_consent_the_box_is_left_for_the_user(self):
        with profile_file("consents.json", "{}"):
            r, clicks = self.run_page()
        self.assertEqual(clicks, [])
        self.assertTrue([x for x in r["left"] if x[0] == "consent" and "ats_terms" in x[2]], r["left"])

    def test_with_consent_the_box_is_ticked(self):
        with consents(ats_terms=True):
            r, clicks = self.run_page()
        self.assertTrue(clicks)
        self.assertTrue([d for d in r["done"] if d[0] == "consent" and "ticked" in d[2]], r)
        self.assertFalse([x for x in r["left"] if x[0] == "consent"])

    def test_user_consents_never_tick_even_with_consent(self):
        self.LABEL = "I agree to the background check authorization and electronic signature"
        with consents(ats_terms=True):
            r, clicks = self.run_page()
        self.assertEqual(clicks, [])
        self.assertTrue([x for x in r["left"] if x[0] == "consent" and x[2] == "user ticks"], r["left"])


class GreenhouseConsents(unittest.TestCase):
    def run_gh(self):
        g = {"TOOLKIT": TK, "json": json, "re": re, "wait": lambda *a: None}
        exec(read(TK, "greenhouse.py"), g)
        clicks = []
        g["js"] = lambda e, *a, **k: ["gdpr_processing_consent_given_1"] if "querySelectorAll" in e else True
        g["hit_test"] = lambda b: (True, {"x": 1, "y": 2})
        g["click_at_xy"] = lambda x, y: clicks.append((x, y))
        return g["gh_consents"](), clicks

    def test_denied_ticks_nothing(self):
        with profile_file("consents.json", "{}"):
            out, clicks = self.run_gh()
        self.assertEqual((out, clicks), ([], []))

    def test_granted_ticks_the_gdpr_boxes(self):
        with consents(ats_terms=True):
            out, clicks = self.run_gh()
        self.assertEqual(out, [("gdpr_processing_consent_given_1", True)])
        self.assertEqual(len(clicks), 1)


# --- gmail ---------------------------------------------------------------------------------------------------------
class GmailConsent(unittest.TestCase):
    def setUp(self):
        self.opened = []
        for name, fn in (("open_tab", lambda *a, **k: self.opened.append(a)), ("wait", lambda *a: None),
                         ("js", lambda *a, **k: [])):
            p = mock.patch.object(gmail, name, fn, create=True)
            p.start()
            self.addCleanup(p.stop)

    @profile_answers()
    def test_refused_without_consent(self):
        with profile_file("consents.json", "{}"):
            with self.assertRaises(SystemExit) as cm:
                gmail.gm_search("from:example newer_than:1h")
            self.assertIn("Ask the user for the code", str(cm.exception))
            with self.assertRaises(SystemExit):
                gmail.gm_read_first()
        self.assertEqual(self.opened, [])

    @profile_answers()
    def test_allowed_with_consent(self):
        with consents(gmail=True):
            self.assertEqual(gmail.gm_search("from:example newer_than:1h"), [])
        self.assertEqual(len(self.opened), 1)

    def test_run_script_checks_consent_before_gmail(self):
        src = read(TK, "run", "gmail.py")
        self.assertLess(src.index("_profile.gmail_consent()"), src.index("gm_search("))


# --- salary setting ------------------------------------------------------------------------------------------------
TEXT_Q = {"name": "q1", "label": "Desired salary amount", "type": "input_text", "required": True, "options": []}
BUCKET_Q = {"name": "q2", "label": "Desired salary", "type": "multi_value_single_select", "required": True,
            "options": ["$60,000-$80,000", "$80,001-$105,000", "$105,001-$130,000", "$130,001-$155,000"]}


class SalarySetting(unittest.TestCase):
    def setUp(self):
        self.addCleanup(fr.JOB.update, fr.JOB.copy())

    def decide(self, field):
        return fr.decide(dict(field), [], "Acme", False)

    def test_no_setting_holds_salary_questions(self):
        with NO_SETTINGS:
            self.assertEqual(fr.salary_setting(), (None, "range"))
            for rng in (None, (120000, 150000)):
                fr.set_job(salary=rng)
                self.assertIsNone(fr.salary_target())
                self.assertIsNone(fr.salary_bucket(BUCKET_Q["options"]))
                for q in (TEXT_Q, BUCKET_Q):
                    kind, ans, why = self.decide(q)
                    self.assertEqual((kind, ans), ("ask", None), q["label"])
                    self.assertIn("salary.minimum", why)

    def test_minimum_drives_the_range_rule(self):
        with profile_file("settings.json", json.dumps({"salary": {"minimum": 90000}})):
            fr.set_job(salary=None)
            self.assertEqual(fr.salary_target(), 90000)
            fr.set_job(salary=(101234, 140000))         # a made-up odd low end: rounds up to the next $1,000
            self.assertEqual(fr.salary_target(), 102000)
            fr.set_job(salary=(70000, 85000))
            self.assertEqual(fr.salary_target(), 85000)
            fr.set_job(salary=(80000, 120000))
            self.assertEqual(fr.salary_target(), 90000)
            self.assertEqual(self.decide(TEXT_Q)[:2], ("auto", "90000"))

    def test_rule_minimum_ignores_posted_band(self):
        with profile_file("settings.json", json.dumps({"salary": {"minimum": 95000, "rule": "minimum"}})):
            fr.set_job(salary=(150000, 200000))
            self.assertEqual(fr.salary_target(), 95000)
            self.assertEqual(fr.salary_bucket(BUCKET_Q["options"]), "$80,001-$105,000")

    def test_bad_values_mean_unset(self):
        for cfg in ({"minimum": "85000"}, {"minimum": True}, {"minimum": -5}, {"minimum": 0}, "85000", []):
            with profile_file("settings.json", json.dumps({"salary": cfg})):
                self.assertIsNone(fr.salary_setting()[0], cfg)

    def test_gate_warns_instead_of_checking_without_setting(self):
        data = {"qa": [{"q": "Desired salary", "a": "$300,000", "k": "text"}], "files": [], "honey": [], "blank": []}
        with NO_SETTINGS, profile_answers():
            f, w = gate.gate_check({"location": "Springfield, IL"}, "Pay: $150,000 - $200,000", "", data)
            self.assertIsNone(gate.salary_expected(150000, 200000))
        self.assertFalse([x for x in f if x.startswith("SALARY")], f)
        self.assertTrue([x for x in w if "salary.minimum" in x], w)

    def test_gate_uses_the_configured_minimum(self):
        data = {"qa": [{"q": "Desired salary", "a": "$90,000", "k": "text"}], "files": [], "honey": [], "blank": []}
        with profile_file("settings.json", json.dumps({"salary": {"minimum": 90000}})), profile_answers():
            f, _ = gate.gate_check({"location": "Springfield, IL"}, "No pay band posted.", "", data)
            self.assertFalse([x for x in f if x.startswith("SALARY")], f)
            data["qa"][0]["a"] = "$95,000"
            f, _ = gate.gate_check({"location": "Springfield, IL"}, "No pay band posted.", "", data)
            self.assertTrue([x for x in f if "salary.minimum: $90,000" in x], f)

    def test_jobvite_holds_required_salary_without_setting(self):
        ctx = dict(profile={}, rules={"eeo": {}, "rules": []}, address={}, address_name="Home", company="Acme",
                   linkedin=False, today=dt.date(2099, 12, 24))
        field = dict(id="s1", type="text", label="Desired Annual Base Salary", required=True, set=False, value="",
                     options=[])
        with NO_SETTINGS, mock.patch.object(fr, "load_rules", lambda *a, **k: ctx["rules"]):
            fr.set_job("Springfield, IL", salary=None)
            todo, left = jv.jv_plan([field], ctx)
        self.assertEqual(todo, [])
        self.assertTrue(left)


# --- alert hours ---------------------------------------------------------------------------------------------------
class AlertHours(unittest.TestCase):
    def test_defaults_are_local_8_to_22(self):
        self.assertEqual(tn.alert_hours({}), ("", 8, 22))
        with NO_SETTINGS:
            self.assertEqual(tn.alert_hours(), ("", 8, 22))

    def test_local_zone_by_default(self):
        utc = dt.datetime(2099, 7, 1, 12, 0)
        want = utc.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        self.assertEqual(tn.local_now("", utc), want)
        self.assertEqual(tn.in_hours(utc, {}), 8 <= want.hour < 22)

    def test_fixed_offset_and_iana_zone(self):
        utc = dt.datetime(2099, 1, 15, 12, 30)          # winter: Central = UTC-6
        self.assertEqual(tn.local_now("UTC-06:00", utc).hour, 6)
        self.assertEqual(tn.local_now("+5:30", utc), dt.datetime(2099, 1, 15, 18, 0))
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo("America/Chicago")
        except Exception:                               # no IANA database here (Windows without tzdata)
            self.skipTest("no IANA time zone data")
        self.assertEqual(tn.local_now("America/Chicago", utc).hour, 6)
        self.assertFalse(tn.in_hours(utc, {"timezone": "America/Chicago"}))
        self.assertTrue(tn.in_hours(utc, {"timezone": "America/Chicago", "start": 6, "end": 9}))

    def test_overnight_window_and_bad_values(self):
        utc = dt.datetime(2099, 1, 15, 23, 0)
        self.assertTrue(tn.in_hours(utc, {"timezone": "UTC+0", "start": 22, "end": 6}))
        self.assertEqual(tn.alert_hours({"start": "8", "end": 99, "timezone": 5}), ("", 8, 22))


# --- Workday self-ID -----------------------------------------------------------------------------------------------
class WorkdayDisability(unittest.TestCase):
    LABELS = ["Yes, I have a disability (or previously had a disability)",
              "No, I do not have a disability and have not had one in the past", "I do not want to answer"]

    def test_no_answer_declines(self):
        g = wd_ns()
        for eeo in (None, {}, {"disability_status": []}):
            self.assertEqual(g["wd_disability_choice"](self.LABELS, eeo), 2, eeo)

    def test_configured_answer_and_no_match(self):
        g = wd_ns()
        self.assertEqual(g["wd_disability_choice"](self.LABELS, {"disability_status": [r"^No\b"]}), 1)
        self.assertIsNone(g["wd_disability_choice"](self.LABELS, {"disability_status": ["^nothing like this"]}))

    def test_never_defaults_to_no(self):
        g = wd_ns()
        self.assertNotIn("wd_disability_no", g)
        self.assertNotEqual(g["wd_disability_choice"](self.LABELS[:2] + ["Prefer not to say"], {}), 1)


# --- PDF browser lookup --------------------------------------------------------------------------------------------
class BrowserLookup(unittest.TestCase):
    def find(self, platform, have, env=None, on_path=None):
        return clp.browser(platform, env or {}, exists=lambda p: p in have,
                           which=lambda n: (on_path or {}).get(n))

    def test_windows_edge_then_chrome(self):
        env = {"ProgramFiles(x86)": r"C:\PF86", "ProgramFiles": r"C:\PF", "LOCALAPPDATA": r"C:\Users\a\AppData\Local"}
        edge = os.path.join(r"C:\PF", "Microsoft", "Edge", "Application", "msedge.exe")
        chrome = os.path.join(r"C:\Users\a\AppData\Local", "Google", "Chrome", "Application", "chrome.exe")
        self.assertEqual(self.find("win32", {edge, chrome}, env), edge)
        self.assertEqual(self.find("win32", {chrome}, env), chrome)

    def test_macos_and_linux_paths(self):
        mac = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        self.assertEqual(self.find("darwin", {mac}, {"HOME": "/Users/alex"}), mac)
        home_edge = "/Users/alex/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"
        self.assertEqual(self.find("darwin", {home_edge, mac}, {"HOME": "/Users/alex"}), home_edge)
        self.assertEqual(self.find("linux", {"/usr/bin/chromium"}), "/usr/bin/chromium")
        self.assertEqual(self.find("linux", {"/opt/microsoft/msedge/msedge", "/usr/bin/google-chrome"}),
                         "/opt/microsoft/msedge/msedge")

    def test_path_fallback(self):
        self.assertEqual(self.find("linux", set(), on_path={"google-chrome-stable": "/home/a/bin/google-chrome-stable"}),
                         "/home/a/bin/google-chrome-stable")

    def test_env_override(self):
        self.assertEqual(self.find("linux", {"/custom/chrome", "/usr/bin/chromium"}, {"CENTOIST_BROWSER": "/custom/chrome"}),
                         "/custom/chrome")
        self.assertEqual(self.find("linux", set(), {"CENTOIST_BROWSER": "brave"}, on_path={"brave": "/usr/bin/brave"}),
                         "/usr/bin/brave")
        with self.assertRaises(SystemExit) as cm:
            self.find("linux", {"/usr/bin/chromium"}, {"CENTOIST_BROWSER": "/missing/browser"})
        self.assertIn("CENTOIST_BROWSER", str(cm.exception))

    def test_none_found_is_a_clear_error(self):
        for plat in ("win32", "darwin", "linux"):
            with self.assertRaises(SystemExit) as cm:
                self.find(plat, set())
            self.assertIn("CENTOIST_BROWSER", str(cm.exception))

    def test_resume_pdf_uses_the_shared_lookup(self):
        src = read(TK, "cli", "resume_pdf.py")
        self.assertNotIn("Program Files", src)
        self.assertNotIn("ProgramFiles", read(TK, "cli", "cover_letter_pdf.py")
                         .split("def browser_candidates")[0])


# --- cover letter contact ------------------------------------------------------------------------------------------
class CoverLetterContact(unittest.TestCase):
    def test_reads_form_answers_profile(self):
        data = dict(SAMPLE, profile=dict(SAMPLE["profile"], linkedin="https://www.linkedin.com/in/alex-rivera-example",
                                         website="https://alexrivera.dev/"))
        name, line = clp._contact(data, override=[])
        self.assertEqual(name, "Alex Rivera")
        self.assertEqual(line, "alex.rivera@example.com &middot; 555-0100 &middot; "
                               "linkedin.com/in/alex-rivera-example &middot; alexrivera.dev")

    def test_first_last_when_no_full_name(self):
        data = {"profile": {"first_name": "Alex", "last_name": "Rivera", "email": "alex.rivera@example.com"}}
        self.assertEqual(clp._contact(data, override=[]), ("Alex Rivera", "alex.rivera@example.com"))

    def test_setting_overrides(self):
        self.assertEqual(clp._contact({"profile": {}}, override=["A. Rivera", "alex.rivera@example.com"]),
                         ("A. Rivera", "alex.rivera@example.com"))
        with profile_file("settings.json", json.dumps({"cover_letter_contact": ["A. Rivera", "x"]})):
            self.assertEqual(clp._contact({"profile": {}}), ("A. Rivera", "x"))

    def test_no_name_exits(self):
        with self.assertRaises(SystemExit):
            clp._contact({"profile": {"email": "alex.rivera@example.com"}}, override=[])


# --- settings defaults in the example profile ----------------------------------------------------------------------
class ExampleSettings(unittest.TestCase):
    def test_new_keys_documented_with_neutral_defaults(self):
        path = os.path.join(TK, "..", "..", "profile.example", "settings.json")
        data = json.loads(read(path))
        for key in ("salary", "resume_font_size", "alert_hours", "wellfound_profile_track"):
            self.assertIn(key, data["_doc"], key)
            self.assertIn(key, data, key)
        self.assertIsNone(data["salary"]["minimum"])
        self.assertEqual(data["resume_font_size"], {})
        self.assertEqual(data["alert_hours"]["timezone"], "")
        self.assertEqual(data["wellfound_profile_track"], "")

    def test_settings_helper_skips_doc_keys_and_empty_values(self):
        with profile_file("settings.json", json.dumps({"_doc": {}, "salary": {}, "x": 0})):
            self.assertNotIn("_doc", profile.settings())
            self.assertEqual(profile.setting("salary", "dflt"), "dflt")
            self.assertEqual(profile.setting("x", 5), 0)
        with profile_file("settings.json", "{}"):
            self.assertEqual(profile.settings(), {})


if __name__ == "__main__":
    unittest.main()
