"""Tests for gate.py, answers_log.py and form_rules.py. Standard library only; no network, browser, real job
files or private files. Run from pipeline/:
    ../.venv/Scripts/python.exe -I -X utf8 -m unittest discover -s toolkit/tests -v
GATE_JS (question finding and its other checks) runs only in a browser; its tests here check the Python safety net and
the script's structure.
"""
import builtins
import json
import os
import re
import sys
import tempfile
import unittest
from profile_fixture import NONCITIZEN_SAMPLE, profile, profile_answers
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):     # gate.py expects harness helpers
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import answers_log as al  # noqa: E402
import form_rules as fr  # noqa: E402
import gate as g  # noqa: E402

SAL = "What is your desired salary?"


def fails(qa, company="X", blank_n=()):
    data = {"qa": qa, "files": ["Resume-Backend.pdf"], "body": "", "bn": list(blank_n)}
    return g.gate_check({}, "", "", data, company=company, drafts=[])[0]


def auth(q, a, k="select", company="X"):
    return [f for f in fails([{"q": q, "a": a, "k": k}], company) if f.startswith("AUTH")]


class QuestionSafetyNet(unittest.TestCase):
    def test_fields_sharing_one_question_fail(self):
        # a form log where the salary box, the process-skill checkboxes, a later radio and the last text box were all
        # logged as "What is your desired salary?"
        qa = [{"q": SAL, "a": "x", "k": "text", "n": "salary", "s": "near"},
              {"q": SAL, "a": "Planning", "k": "checkbox", "n": "skills[]", "s": "near"},
              {"q": SAL, "a": "Testing", "k": "checkbox", "n": "skills[]", "s": "near"},
              {"q": SAL, "a": "Often", "k": "radio", "n": "q9", "s": "near"},
              {"q": SAL, "a": "y", "k": "text", "n": "q10", "s": "near"}]
        f = [x for x in fails(qa) if x.startswith("QUESTION")]
        self.assertEqual(len(f), 1, f)
        self.assertIn("desired salary", f[0])

    def test_one_group_or_own_labels_pass(self):
        qa = [{"q": "Which skills?", "a": "A", "k": "checkbox", "n": "skills[0]", "s": "near"},
              {"q": "Which skills?", "a": "B", "k": "checkbox", "n": "skills[1]", "s": "near"},
              {"q": "Sponsorship?", "a": "No", "k": "radio", "n": "sp", "s": "near"},
              # repeated work-history rows, each labelled by its own <label for>
              {"q": "Company", "a": "A", "k": "text", "n": "company_1", "s": "own"},
              {"q": "Company", "a": "B", "k": "text", "n": "company_2", "s": "own"},
              {"q": SAL, "a": "1", "k": "text"}, {"q": SAL, "a": "2", "k": "text"}]   # no names (review page)
        self.assertFalse([x for x in fails(qa) if x.startswith("QUESTION")])

    def test_blank_field_counts(self):
        qa = [{"q": SAL, "a": "x", "k": "text", "n": "salary", "s": "near"}]
        f = fails(qa, blank_n=[{"q": SAL, "n": "q7", "k": "radio", "s": "near"}])
        self.assertTrue([x for x in f if x.startswith("QUESTION")], f)

    def test_gate_js_emits_names(self):
        self.assertRegex(g.GATE_JS, r"out\.qa\.push\(\{[^}]*\bn:")
        self.assertIn("out.bn.push(", g.GATE_JS)
        # the nearest label before the control, not the first one in a wrapper spanning many questions
        self.assertIn("DOCUMENT_POSITION_FOLLOWING", g.GATE_JS)


@profile_answers(NONCITIZEN_SAMPLE)
class Citizenship(unittest.TestCase):
    """Against a non-citizen profile (NONCITIZEN_SAMPLE): status answers claiming citizenship fail."""

    def test_status_answers_fail(self):
        for a in ("U.S. Citizen", "Permanent Resident (Green Card holder)", "US citizen or national",
                  "Lawful permanent resident"):
            self.assertTrue(auth("What is your citizenship status?", a), a)

    def test_non_citizen_answers_pass(self):
        for a in ("Not a U.S. citizen or permanent resident", "Non-citizen", "Citizen of another country", "Visa holder",
                  "No", "None of the above"):
            self.assertFalse(auth("What is your citizenship status?", a), a)


@profile_answers()
class FutureSponsorship(unittest.TestCase):
    Q = "Will you now or in the future require sponsorship for employment visa status?"

    def test_future_only_answers_fail(self):
        for a in ("Not now, but in the future", "In the future", "No, but in the future",
                  "I may require sponsorship in the future"):
            self.assertTrue(auth(self.Q, a), a)

    def test_no_answers_pass(self):
        for a in ("No", "No, I will not now or in the future require sponsorship", "Not now or in the future",
                  "Not now, nor in the future", "I do not require sponsorship now or in the future"):
            self.assertFalse(auth(self.Q, a), a)

    def test_no_company_exception(self):
        self.assertTrue(auth(self.Q, "In the future", company="Example Corp"))


class SmsConsent(unittest.TestCase):
    def test_every_sms_wording_is_the_users(self):
        for lab in ("I agree to receive text messages about my application and other job opportunities",
                    "I agree to receive text messages about my application and new opportunities at Acme",
                    "I agree to receive text messages about my application and relevant job openings"):
            self.assertEqual(fr.consent_kind(lab), "user", lab)
        self.assertEqual(fr.consent_kind("I consent to receive text messages about my application"), "user")


class SummaryCheckboxes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old, self.old_tok = al.LOG_DIR, al._address_tokens
        al.LOG_DIR = os.path.join(self.tmp.name, ".form-log")
        al._address_tokens = lambda: set()
        self.job = os.path.join(self.tmp.name, "2099-12-11-acme-engineer.md")

    def tearDown(self):
        al.LOG_DIR, al._address_tokens = self.old, self.old_tok
        self.tmp.cleanup()

    def test_ticked_boxes_join_and_named_fields_stay_apart(self):
        al.record(self.job, "u", [{"q": "Which skills do you use?", "a": "Planning", "k": "checkbox", "n": "sk[]"},
                                  {"q": "Which skills do you use?", "a": "Testing", "k": "checkbox", "n": "sk[]"},
                                  {"q": "Which skills do you use?", "a": "Review", "k": "checkbox", "n": "sk[]"},
                                  {"q": "Pick one", "a": "A", "k": "text", "n": "f1"},
                                  {"q": "Pick one", "a": "B", "k": "text", "n": "f2"}], "PASS")
        self.assertEqual(al.summary(self.job), ["Which skills do you use? -> Planning; Testing; Review",
                                                "Pick one -> A", "Pick one -> B"])
        self.assertEqual(al.entries(self.job)[0]["qa"][0].get("n"), "sk[]")     # the name is kept in the log

    def test_run_logged_before_names_still_overwritten(self):
        al.record(self.job, "u", [{"q": "Sponsorship?", "a": "Yes", "k": "radio"}], "FAIL 1")         # no n (old log)
        al.record(self.job, "u", [{"q": "Sponsorship?", "a": "No", "k": "radio", "n": "sp"}], "PASS")
        self.assertEqual(al.summary(self.job), ["Sponsorship? -> No"])


class RedactByAnswer(unittest.TestCase):
    def test_self_id_answers_hidden(self):
        for q, a in (("Military status", "I identify as one or more of the classifications of protected veteran"),
                     ("Which of the following best describes you?", "Hispanic or Latino"),
                     (SAL, "Female"), ("Please select", "I don't wish to answer")):
            line = al.redact(q, a, "select", tokens=set())
            self.assertIn("self-ID answer", line, (q, a))
            self.assertNotIn(a, line)

    def test_ordinary_answers_shown(self):
        for q, a in (("Will you require sponsorship?", "No"), ("Where did you hear about us?", "LinkedIn"),
                     ("Are you currently located in the Springfield area?", "Yes")):
            self.assertEqual(al.redact(q, a, "select", tokens=set()), "%s -> %s" % (q, a))
        # an essay that mentions veterans stays a word count
        self.assertIn("free text", al.redact("Why us?", "I built tools for veterans with disabilities", "textarea",
                                             tokens=set()))


class GateJs(unittest.TestCase):
    def test_select_option_zero_can_be_an_answer(self):
        self.assertNotIn("e.selectedIndex>0?", g.GATE_JS)
        self.assertRegex(g.GATE_JS, r"select\|choose\|--\|please")

    def test_no_page_wrapper_value(self):
        self.assertNotIn("[class*=container]:not([class*=input-container])", g.GATE_JS)

    def test_group_required_marker(self):
        self.assertRegex(g.GATE_JS, r"closest\('\[role=radiogroup\],\[role=group\],fieldset'\)")


class PostingLocation(unittest.TestCase):
    c = staticmethod(g.posting_location_conflict)

    def test_remote_markers_pass(self):
        for job, post in (("Remote (USA)", ["US Remote"]), ("Remote (USA)", ["United States - Remote"]),
                          ("Remote (USA)", ["US-Remote"]), ("New York, NY", ["Hybrid (New York)"]),
                          ("Remote (USA)", ["San Francisco, CA", "Remote"])):
            self.assertEqual(self.c(job, post), "", (job, post))
        self.assertEqual(g._loc_cities("Hybrid (New York)"), ["new york"])

    def test_real_conflicts_kept(self):
        self.assertTrue(self.c("New York, NY", ["Hybrid (San Francisco)"]))
        self.assertTrue(self.c("Remote (USA)", ["San Francisco, CA"]))
        self.assertTrue(self.c("Springfield, IL", ["San Francisco, CA", "Remote"]))   # not a remote job file


class KeywordCheckSha(unittest.TestCase):
    FM = {"keyword_check": "OK 90% literal; BANK HAS IT (0): "}

    def test_other_pdf_fails(self):
        f, w = g.keyword_sha_check(dict(self.FM, keyword_check_sha="aaaaaaaaaaaa"), "bbbbbbbbbbbb", "../x/R.pdf")
        self.assertEqual(len(f), 1)
        self.assertIn("aaaaaaaaaaaa vs bbbbbbbbbbbb", f[0])
        self.assertIn("--resume ../x/R.pdf --write", f[0])

    def test_same_pdf_passes_and_missing_sha_warns(self):
        self.assertEqual(g.keyword_sha_check(dict(self.FM, keyword_check_sha="aaaaaaaaaaaa"), "aaaaaaaaaaaa", ""),
                         ([], []))
        f, w = g.keyword_sha_check(dict(self.FM), "aaaaaaaaaaaa", "")
        self.assertEqual(f, [])
        self.assertEqual(len(w), 1)
        self.assertEqual(g.keyword_sha_check({}, "aaaaaaaaaaaa", ""), ([], []))     # no keyword_check at all

    def test_sent_resume_from_upload_log_else_resume_file(self):
        with tempfile.TemporaryDirectory() as d:
            tk = os.path.join(d, "pipeline", "toolkit")
            os.makedirs(tk)
            os.makedirs(os.path.join(d, "resumes", "archive"))
            import datetime
            now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            url = "https://jobs.ashbyhq.com/acme/11111111-2222-3333-4444-555555555555/application"
            with open(os.path.join(d, "resumes", "archive", "uploads.jsonl"), "w", encoding="utf-8") as fh:
                for sha in ("111111111111", "222222222222"):
                    fh.write(json.dumps({"sha": sha, "file": "resumes/archive/%s-Resume-Backend.pdf" % sha,
                                         "source": "resumes/archive/tailored/2099-12-11-acme/Resume-Backend.pdf",
                                         "time": now, "url": url}) + "\n")
            with mock.patch.object(profile, "UPLOADS", os.path.join(d, "resumes", "archive", "uploads.jsonl")):
                sha, pdf = g.sent_resume(url, {})
            self.assertEqual(sha, "222222222222")
            self.assertEqual(pdf, profile.rel(profile.TAILORED / "2099-12-11-acme" / "Resume-Backend.pdf"))
            sha, pdf = g.sent_resume("https://other.example/x", {"resume_file": "resumes/archive/333333333333-R.pdf"})
            self.assertEqual((sha, pdf), ("333333333333", profile.rel(profile.RESUMES_ARCHIVE / "333333333333-R.pdf")))


if __name__ == "__main__":
    unittest.main()
