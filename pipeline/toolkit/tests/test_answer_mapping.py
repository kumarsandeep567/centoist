"""Tests for the plan -> form value mapping: greenhouse.gh_autofill, ashby.ashby_autofill,
oracle.o_autofill, cli/plan_answer.py, cli/form_prep.py and Workday's keep_answers. The browser is never touched:
each site module is exec'd into its own namespace (as core.load does) with js() and the click / type helpers replaced
by recorders. Made-up rules and placeholder profile only; form-answers.json is stubbed.

    ../.venv/Scripts/python.exe -I -X utf8 -m unittest discover -s toolkit/tests -v
"""
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from profile_fixture import profile
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import form_rules as fr  # noqa: E402

PROFILE = {"first_name": "Testy", "last_name": "Placeholder", "full_name": "Testy Placeholder",
           "preferred_first_name": "Testy", "email": "testy.placeholder@example.com", "phone": "5550001234",
           "phone_country": "United States", "location_typed": "Springfield", "location_option": "Springfield, ZZ",
           "location_rx": "^Springfield"}
RULES = [
    {"q": r"authori[sz]ed to work", "not": r"sponsor", "a": [r"^Yes\b"], "src": "auth"},
    {"q": r"sponsor", "a": [r"^No\b"], "avoid": r"^Yes", "text": "No", "src": "sponsorship"},
    {"q": r"how many years|years of (professional )?experience", "years": 3, "src": "years"},
    {"q": r"citizen", "a": [r"^No\b"], "kind": "confirm", "src": "citizenship"},
    {"q": r"gender", "a": [r"^Decline"], "src": "eeo"},
]

def ruleset():
    return {"profile": dict(PROFILE), "rules": list(RULES), "eeo": {},
            "employment": [], "education": [], "address": {"city": "Springfield", "state": "IL"}}


def gh_q(name, label, typ="input_text", required=True, options=()):
    return {"label": label, "required": required,
            "fields": [{"name": name, "type": typ, "values": [{"label": o, "value": i} for i, o in enumerate(options)]}]}


GH_JOB = {"title": "SWE", "questions": [
    gh_q("first_name", "First Name"), gh_q("email", "Email"),
    gh_q("question_1", "Will you require visa sponsorship?", "multi_value_single_select", options=["Yes", "No"]),
    gh_q("question_2", "How many years of professional experience do you have?"),
    gh_q("question_3", "Why Acme?", "textarea"),
    gh_q("question_4", "I acknowledge the candidate privacy notice", "multi_value_single_select", options=["I acknowledge"]),
    gh_q("question_5", "Which team excites you most?", "multi_value_single_select", options=["Infra", "ML"]),
    gh_q("question_6", "Are you a U.S. citizen?", "multi_value_single_select", options=["Yes", "No"]),
    gh_q("question_7", "Are you legally authorized to work in the US?", "multi_value_single_select", options=["Yes", "No"]),
], "compliance": [{"questions": [gh_q("gender", "Gender", "multi_value_single_select", False,
                                      ["Male", "Decline To Self Identify"])]}],
    "data_compliance": [{"requires_consent": True}]}


class RulesPatch:
    """load_rules -> made-up rules; a fake jobfiles module (job file -> location); form_rules.JOB reset after."""
    def __init__(self, rules, locations=None):
        self.rules, self.locations = rules, locations or {}

    def __enter__(self):
        fake_jf = types.ModuleType("jobfiles")
        fake_jf.find = lambda n: n
        fake_jf.read = lambda p: {"location": self.locations.get(os.path.basename(p), "")}
        self.ps = [mock.patch.object(fr, "load_rules", lambda *a, **k: self.rules),
                   mock.patch.dict(sys.modules, {"jobfiles": fake_jf, "form_rules": fr})]
        for p in self.ps:
            p.start()
        return self

    def __exit__(self, *e):
        for p in reversed(self.ps):
            p.stop()
        fr.JOB.update({"location": "", "today": None})


def site_ns(fname, **over):
    """A toolkit site module exec'd with harness helpers stubbed; `over` replaces names after the exec."""
    with open(os.path.join(TK, fname), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "site_test", "TOOLKIT": TK, "os": os, "json": json, "re": re,
          "resume_pdf": lambda track: "C:/r/%s.pdf" % track}
    for n in ("js", "wait", "press_key", "type_text", "type_into", "click_expr", "click_at_xy", "open_tab",
              "stub_dialogs", "upload", "submit_button", "hit_test", "center_of", "js_file", "page_info"):
        ns[n] = lambda *a, **k: None
    exec(src, ns)
    ns.update(over)
    return ns


def present_js(ids):
    """js() that answers only '!!document.getElementById(<id>)' existence checks, True for ids on the 'page'."""
    def js(expr, *a, **k):
        m = re.match(r"""!!document\.getElementById\((['"])([^'"]+)\1\)$""", expr.strip())
        return (m.group(2) in ids) if m else None
    return js


# --- Greenhouse --------------------------------------------------------------------------------------------------
class TestGreenhouseAutofill(unittest.TestCase):

    def run_gh(self, entry_extra=None, rules=None, ids=(), locations=None, resume_path=None):
        rules = rules or ruleset()
        with RulesPatch(rules, locations):
            with mock.patch.object(fr, "gh_fetch", lambda t, j: GH_JOB):
                entry = fr.gh_plan("acme", "1", "Acme", False, rules=rules)
            entry.update(dict({"track": "backend"}, **(entry_extra or {})))
            rec = []
            ns = site_ns("greenhouse.py")
            ns.update(js=present_js(set(ids)),
                      txt=lambda i, v: rec.append(("txt", i, v)) or v,
                      gcombo=lambda i, typed, want, exact=True: rec.append(("combo", i, want, typed)) or want,
                      _gh_checkbox_group=lambda i, labs: rec.append(("checks", i, tuple(labs))) or 1,
                      gh_resume=lambda path=None, field="resume": rec.append(("resume", path)) or "ok",
                      gh_unset=lambda t, j: [])
            out = ns["gh_autofill"](entry, resume_path=resume_path)
        return entry, rec, out

    def test_only_auto_answers_are_typed(self):
        entry, rec, out = self.run_gh(ids={"question_1", "question_2", "question_3", "question_4", "question_5",
                                           "question_6", "question_7", "gender"})
        answered = {r[1]: r[2] for r in rec if r[0] in ("txt", "combo") and r[1].startswith("question_")}
        self.assertEqual(answered, {"question_1": "No", "question_2": "3", "question_7": "Yes"})
        # essay / consent / unknown / unconfirmed citizenship are left for the user, never typed
        kinds = {k for k, _ in out["left"]}
        self.assertEqual(kinds, {"essay", "consent", "ask", "confirm"})
        self.assertFalse([r for r in rec if r[1] == "gender"], "EEOC is filled only by _gh_eeo from rules['eeo']")
        self.assertIn(("txt", "first_name", "Testy"), rec)
        self.assertIn(("txt", "email", "testy.placeholder@example.com"), rec)

    def test_confirm_answer_is_typed_only_after_ok(self):
        rules = ruleset()
        with RulesPatch(rules):
            with mock.patch.object(fr, "gh_fetch", lambda t, j: GH_JOB):
                entry = fr.gh_plan("acme", "1", "Acme", False, rules=rules, ok_confirm=True)
        self.assertEqual([(f["kind"], f["answer"]) for f in entry["fields"] if f["name"] == "question_6"], [("auto", "No")])

    def test_answer_for_a_field_missing_from_the_page_is_an_error_not_a_guess(self):
        _, rec, out = self.run_gh(ids={"question_2"})
        self.assertFalse([r for r in rec if r[1] == "question_1"])
        self.assertTrue(any(e.startswith("question_1: not on the page") for e in out["errors"]), out["errors"])

    def test_track_resume_and_override(self):
        _, rec, _ = self.run_gh()
        self.assertIn(("resume", "C:/r/backend.pdf"), rec)
        _, rec, _ = self.run_gh(entry_extra={"track": "ml"})
        self.assertIn(("resume", "C:/r/ml.pdf"), rec)
        _, rec, _ = self.run_gh(resume_path="C:/tailored/x.pdf")
        self.assertEqual([r for r in rec if r[0] == "resume"], [("resume", "C:/tailored/x.pdf")])


# --- Ashby -------------------------------------------------------------------------------------------------------
def ashby_jp(name_title="Name"):
    fe = lambda path, title, typ, req=True, opts=None: {
        "field": {"path": path, "title": title, "type": typ,
                  "selectableValues": [{"label": o} for o in (opts or [])]}, "isRequired": req}
    return {"title": "MLE", "applicationForm": {"sections": [{"fieldEntries": [
        fe("_systemfield_name", name_title, "String"), fe("_systemfield_email", "Email", "Email"),
        fe("_systemfield_resume", "Resume", "File"), fe("q_phone", "Phone", "Phone"),
        fe("q_loc", "Location", "Location"),
        fe("q_spon", "Do you require visa sponsorship?", "Boolean"),
        fe("q_yrs", "Years of professional experience", "ValueSelect", opts=["0-2", "3-5"]),
        fe("q_why", "Why us?", "LongText"),
        fe("q_priv", "I agree to the privacy policy", "Boolean"),
        fe("q_team", "Preferred team", "ValueSelect", opts=["Infra", "ML"]),
    ]}]}}


class TestAshbyAutofill(unittest.TestCase):

    def run_ashby(self, name_title="Name", track="ml", page_labels=()):
        rules = ruleset()
        with RulesPatch(rules):
            fields = fr._decide_all(fr.ashby_fields(ashby_jp(name_title)), rules, "Acme", False, False)
            entry = {"url": "https://jobs.ashbyhq.com/acme/j1/application", "company": "Acme", "fields": fields,
                     "track": track}
            rec = []
            ns = site_ns("ashby.py")
            ns.update(open_app=lambda u: None, mark=lambda *a, **k: False, errors=lambda: "",
                      labels=lambda: list(page_labels),
                      ensure=lambda lab, v: rec.append(("ensure", lab, v)) or v,
                      ensure_phone=lambda lab, v: rec.append(("phone", lab, v)) or v,
                      location=lambda lab="Location", typed="", rx="": rec.append(("location", lab, typed)) or typed,
                      resume=lambda path=None, force=False: rec.append(("resume", path)) or True,
                      _fill_one=lambda lab, t, ans: rec.append(("fill", lab, t, ans)) or True)
            out = ns["ashby_autofill"](entry)
        return rec, out

    def test_name_field_first_name_only_when_the_label_says_first(self):
        for title, want in (("Name", "Testy Placeholder"), ("First Name", "Testy"),
                            ("First and Last Name", "Testy Placeholder"), ("Full name", "Testy Placeholder")):
            rec, _ = self.run_ashby(title)
            self.assertIn(("ensure", title, want), rec, title)

    def test_profile_and_auto_answers_only(self):
        rec, out = self.run_ashby(track="backend")
        self.assertIn(("ensure", "Email", "testy.placeholder@example.com"), rec)
        self.assertIn(("phone", "Phone", "5550001234"), rec)
        self.assertIn(("location", "Location", "Springfield"), rec)
        self.assertIn(("resume", "C:/r/backend.pdf"), rec)
        fills = {r[1]: (r[2], r[3]) for r in rec if r[0] == "fill"}
        self.assertEqual(fills, {"Do you require visa sponsorship?": ("Boolean", "No"),
                                 "Years of professional experience": ("ValueSelect", "3-5")})
        self.assertEqual({k for k, _ in out["left"]}, {"essay", "consent", "ask"})

    def test_unlisted_page_questions_only_eeo_is_answered(self):
        rows = ["What is your gender? * || Woman / Man / Decline to self-identify",
                "Are you a U.S. citizen? || btns: Yes / No",
                "Are you legally authorized to work in the US? || btns: Yes / No"]
        rec, _ = self.run_ashby(page_labels=rows)
        extra = [r for r in rec if r[0] == "fill" and r[1] not in ("Do you require visa sponsorship?",
                                                                     "Years of professional experience")]
        self.assertEqual(extra, [("fill", "What is your gender?", "ValueSelect", "Decline to self-identify")])


# --- Oracle HCM --------------------------------------------------------------------------------------------------
class TestOracleAutofill(unittest.TestCase):

    def run_oracle(self, rows):
        rec = []
        with RulesPatch(ruleset()):
            ns = site_ns("oracle.py")
            ns.update(o_scan=lambda: [dict(r) for r in rows],
                      o_pill=lambda i, a: rec.append(("pill", i, a)) or True,
                      o_radio=lambda i, a: rec.append(("radio", i, a)) or True,
                      o_checks=lambda i, a: rec.append(("checks", i, a)) or True,
                      o_cx=lambda i, a: rec.append(("cx", i, a)) or a,
                      o_cx_options=lambda i: ("l", []),
                      type_into=lambda e, v: rec.append(("type", e, v)))
            out = ns["o_autofill"]("Acme", False)
        return rec, out

    def test_rows(self):
        def row(i, label, kind="pill", opts=("Yes", "No"), val="", req=True):
            return {"i": i, "label": label, "kind": kind, "opts": list(opts), "val": val, "id": "r%d" % i, "req": req}
        rows = [row(0, "First Name", "text", (), ""),
                row(1, "Will you now or in the future require sponsorship?", val="Yes"),     # old prefill: fixed
                row(2, "Are you legally authorized to work in the United States?", val="Yes"),
                row(3, "Full Name", "text", ()),                                              # e-signature
                row(4, "I agree to the terms and conditions", "check", ("I agree",)),
                row(5, "What is your favourite colour?", "text", ()),
                row(6, "How many years of experience do you have?", "radio", ("0-2 years", "3-5 years")),
                row(7, "Social Security Number", "text", (), req=False)]
        rec, out = self.run_oracle(rows)
        self.assertEqual(rec, [("pill", 1, "No"), ("radio", 6, "3-5 years")])
        left = {(x[0], x[1]) for x in out["left"]}
        self.assertEqual(left, {("user", "Full Name"), ("user", "I agree to the terms and conditions"),
                                ("ask", "What is your favourite colour?")})


# --- cli/plan_answer.py ------------------------------------------------------------------------------------------
class TestPlanAnswer(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.plan = os.path.join(self.d, "plan.json")
        fields = [{"label": "What is  your state of residence?", "options": ["Indiana", "Illinois\xa0"],
                   "kind": "ask", "answer": None, "src": None},
                  {"label": "Gender", "options": ["Woman", "Man"], "kind": "ask", "answer": None, "src": None},
                  {"label": "Desired salary", "options": [], "kind": "ask", "answer": None, "src": None}]
        with open(self.plan, "w", encoding="utf-8") as fh:
            json.dump([{"company": "Acme", "fields": fields}, {"company": "Other Co", "fields": json.loads(json.dumps(fields))}], fh)

    def run_pa(self, *answers):
        import plan_answer
        buf = io.StringIO()
        with mock.patch.object(sys, "argv", ["plan_answer.py", self.plan] + list(answers) + ["--src", "test"]), \
                contextlib.redirect_stdout(buf):
            plan_answer.main()
        with open(self.plan, encoding="utf-8") as fh:
            return json.load(fh), buf.getvalue()

    def test_prefix_and_option_matching_per_company(self):
        d, out = self.run_pa("acme|what is your STATE|illinois", "Acme|Desired salary|85000",
                             "Acme|Gender|Nonbinary")
        acme = {f["label"]: f for f in d[0]["fields"]}
        self.assertEqual((acme["What is  your state of residence?"]["answer"],
                          acme["What is  your state of residence?"]["kind"]), ("Illinois\xa0", "auto"))
        self.assertEqual((acme["Desired salary"]["answer"], acme["Desired salary"]["src"]), ("85000", "test"))
        # no option starting with the answer: reported, field left alone (never a nearest guess)
        self.assertEqual((acme["Gender"]["kind"], acme["Gender"]["answer"]), ("ask", None))
        self.assertIn("NOT SET: Acme | Gender", out)
        # the other company's identical fields are untouched
        self.assertTrue(all(f["kind"] == "ask" and f["answer"] is None for f in d[1]["fields"]))


# --- cli/form_prep.py --------------------------------------------------------------------------------------------
class TestFormPrep(unittest.TestCase):

    def run_fp(self, jobs, gh_job):
        import form_prep
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        out_path = os.path.join(d, "plan.json")
        set_fields = []
        buf = io.StringIO()
        rules = ruleset()
        with RulesPatch(rules), \
                mock.patch.object(fr, "gh_fetch", lambda t, j: gh_job), \
                mock.patch.object(form_prep.jobfiles, "find", lambda p: p), \
                mock.patch.object(form_prep.jobfiles, "read", lambda p: jobs[p]), \
                mock.patch.object(form_prep.jobfiles, "set_fields", lambda p, f: set_fields.append((p, f))), \
                mock.patch.object(sys, "argv", ["form_prep.py"] + list(jobs) + ["--out", out_path]), \
                contextlib.redirect_stdout(buf):
            form_prep.main()
        with open(out_path, encoding="utf-8") as fh:
            return json.load(fh), buf.getvalue(), set_fields

    def test_location_knockout_flag_and_verdict(self):
        gh_job = {"title": "SWE", "questions": [
            gh_q("question_1", "Are you currently located in San Francisco?", "multi_value_single_select", options=["Yes", "No"]),
            gh_q("question_2", "Are you willing to relocate to New York?", "multi_value_single_select", options=["Yes", "No"]),
            gh_q("question_3", "Are you located in the United States?", "multi_value_single_select", options=["Yes", "No"]),
            gh_q("question_4", "Are you based in Springfield?", "multi_value_single_select", options=["Yes", "No"]),
            gh_q("question_5", "I acknowledge the candidate privacy notice", "multi_value_single_select", required=False,
                 options=["I acknowledge"])]}
        url = "https://job-boards.greenhouse.io/acme/jobs/1"
        jobs = {"jobs/a.md": {"company": "Acme", "apply_url": url, "url": url, "resume": "backend", "location": "New York, NY"}}
        plans, out, set_fields = self.run_fp(jobs, gh_job)
        self.assertEqual(plans[0]["location_knockout"], ["Are you currently located in San Francisco?"])
        self.assertIn("LOCATION KNOCKOUT?", out)
        self.assertIn("| NEEDS ", out)                         # an optional consent still counts: the user ticks it
        self.assertIn("consent", out.split("| NEEDS ")[1].splitlines()[0])
        self.assertEqual((plans[0]["file"].split("/")[-1], plans[0]["track"]), ("a.md", "backend"))

    def test_posted_pay_lists_every_tier(self):
        import form_prep
        body = {"jobs": [{"id": "j1", "compensation": {
            "compensationTierSummary": "A$150K - A$190K",
            "compensationTiers": [{"title": "Tier AU", "tierSummary": "A$150K - A$190K"},
                                  {"title": "Tier US", "tierSummary": "$160K - $200K"}]}},
            {"id": "j2", "compensation": {"compensationTierSummary": "$150K - $200K", "compensationTiers": []}}]}
        fake = lambda *a, **k: io.BytesIO(json.dumps(body).encode())
        with mock.patch("urllib.request.urlopen", fake):
            multi = form_prep.posted_pay({"ats": "ashby", "token": "acme", "job_id": "j1"})
            single = form_prep.posted_pay({"ats": "ashby", "token": "acme", "job_id": "j2"})
        self.assertTrue(multi.startswith("MULTIPLE RANGES"), multi)
        self.assertIn("Tier US: $160K - $200K", multi)
        self.assertEqual(single, "$150K - $200K")
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("no fetch for Greenhouse")):
            self.assertEqual(form_prep.posted_pay({"ats": "greenhouse", "token": "acme", "job_id": "1"}), "")


# --- Workday keep_answers ----------------------------------------------------------------------------------------
class TestWorkdayKeepAnswers(unittest.TestCase):
    AUTH = "Are you legally authorized to work in the United States?"
    SPON = "Will you now or in the future require sponsorship?"

    def run_page(self, keep):
        rows = [{"kind": "listbox", "label": self.AUTH, "value": "No", "req": True, "name": None, "i": 1},
                {"kind": "listbox", "label": self.SPON, "value": "Yes", "req": True, "name": None, "i": 2}]
        fills = []
        with RulesPatch(ruleset()):
            ns = site_ns("workday.py")
            ns.update(js=lambda *a, **k: None, page_info=lambda: {"url": "https://acme.wd5.myworkdayjobs.com/x"},
                      wd_scan=lambda: [dict(r) for r in rows], _wd_options=lambda row: ["Yes", "No"],
                      wd_errors=lambda: [], _wd_fill=lambda row, ans: fills.append((row["label"], ans)) or ans)
            r = ns["wd_autofill_page"]("Acme", on_linkedin=False, passes=1, keep=keep)
        return fills, r

    def test_keep_protects_only_the_matching_question(self):
        fills, r = self.run_page(keep="sponsor")
        self.assertEqual(fills, [(self.AUTH, "Yes")])
        self.assertTrue(any(d[0] == "kept" and d[1].startswith("Will you") for d in r["done"]), r)
        fills, _ = self.run_page(keep=None)                     # another job without keep_answers
        self.assertEqual(sorted(fills), sorted([(self.AUTH, "Yes"), (self.SPON, "No")]))




class PlanAnswerConsentTests(TestPlanAnswer):
    """A label prefix must never turn a consent tick or a held essay into an auto answer.
    Behavioural: a grep of the source passed with the line disabled."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.plan = os.path.join(self.d, "plan.json")
        fields = [{"label": "I agree to the privacy policy", "options": ["Yes"], "kind": "consent", "answer": None,
                   "src": None},
                  {"label": "Why Acme?", "options": [], "kind": "essay", "answer": None, "src": None},
                  {"label": "Desired salary", "options": [], "kind": "ask", "answer": None, "src": None}]
        with open(self.plan, "w", encoding="utf-8") as fh:
            json.dump([{"company": "Acme", "fields": fields}], fh)

    def test_prefix_and_option_matching_per_company(self):   # the parent's fixture is not set up here
        pass

    def test_plan_answer_skips_consent_and_essay_fields(self):
        d, out = self.run_pa("Acme|I agree|Yes", "Acme|Why|Because", "Acme|Desired salary|85000")
        f = {x["label"]: x for x in d[0]["fields"]}
        self.assertEqual((f["I agree to the privacy policy"]["kind"], f["I agree to the privacy policy"]["answer"]),
                         ("consent", None))
        self.assertEqual((f["Why Acme?"]["kind"], f["Why Acme?"]["answer"]), ("essay", None))
        self.assertEqual(f["Desired salary"]["answer"], "85000")     # an ordinary ask field still takes the answer
        self.assertIn("NOT SET: Acme | I agree", out)
        self.assertIn("NOT SET: Acme | Why", out)


if __name__ == "__main__":
    unittest.main()
