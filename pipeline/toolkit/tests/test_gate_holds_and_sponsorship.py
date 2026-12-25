"""Optional address boxes stay blank on the form_rules path; the gate FAILs held forms until the user
releases them (cli/release_hold.py); 'I require employer sponsorship' FAILs for every company when the profile says
no sponsorship."""
import builtins
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from unittest import mock

from profile_fixture import profile_answers

# a name no real job file has: set_status / jobfiles.find look a basename up in jobs/ first
NAME = "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8]
TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (TK, os.path.join(TK, "cli")):
    if p not in sys.path:
        sys.path.insert(0, p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import form_rules as fr  # noqa: E402
import gate as g  # noqa: E402
import release_hold  # noqa: E402

RELOC = {"q": "relocat", "a": ["^Yes\\b"], "text": "Yes", "src": "relocate"}
# address answers come only from the profile's address block
D = {"rules": [RELOC], "profile": {}, "address": {"zip": "62701", "city": "Springfield"}}


def decide(label, required, options=()):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: D):
        fr.set_job("Springfield, IL (Hybrid)", rules=D)
        return fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select" if options else "input_text",
                          "required": required, "options": list(options)}, D["rules"], "X", False)


class OptionalAddress(unittest.TestCase):
    def test_optional_address_skipped(self):
        for lab in ("ZIP code", "Postal Code", "City", "State", "County", "Country", "Address Line 1", "Street address"):
            self.assertTrue(fr.OPTIONAL_ADDRESS_RX.search(lab), lab)
            self.assertEqual(decide(lab, False)[0], "skip", lab)

    def test_required_address_still_filled(self):
        self.assertEqual(decide("ZIP code", True)[:2], ("auto", "62701"))
        self.assertEqual(decide("City", True)[:2], ("auto", "Springfield"))

    def test_place_questions_not_address_boxes(self):
        self.assertEqual(decide("Are you willing to relocate to this city?", False, ["Yes", "No"])[:2], ("auto", "Yes"))
        for lab in ("Can you commute to the office in this city?", "Are you located in this state?", "Do you live in this city?",
                    "Are you authorized to work in this country?", "Personal website URL", "Email address"):
            self.assertFalse(fr.ADDRESS_NOT_RX.search(lab) is None, lab)

    def test_sentences_with_address_words_not_skipped(self):
        # over-match cases: only labels made of address words are address boxes
        for lab in ("If referred, please state the referrer's name", "Please state anything else you'd like us to know",
                    "How did you hear about us? (please state)", "State your pronouns", "Experience with G Suite?",
                    "Which region are you interested in?", "Time zone / region", "Preferred office location (city)"):
            self.assertFalse(fr.OPTIONAL_ADDRESS_RX.search(lab), lab)

    def test_compound_address_labels(self):
        for lab in ("City, State", "Location (City, State)", "Address Line 2", "Current city", "ZIP / Postal Code",
                    "Country of residence"):
            self.assertTrue(fr.OPTIONAL_ADDRESS_RX.search(lab), lab)

    def test_qualified_optional_labels_skipped(self):
        # "Address (Optional)" is a real-world label shape
        # one label per filler word, checked on the matcher itself: an optional box with no matching rule in this
        # test's rules file is skipped anyway, so decide() alone cannot pin a word
        for lab in ("Address (optional)", "Street Address (Optional)", "Apt, suite, etc.", "ZIP code (5 digits)",
                    "Unit (1 digit)", "Address line 2 (if applicable)", "Address line 2 (e.g. apartment)",
                    "Apartment (eg unit)"):
            self.assertTrue(fr.OPTIONAL_ADDRESS_RX.search(lab), lab)
            self.assertEqual(decide(lab, False)[0], "skip", lab)
        self.assertFalse(fr.OPTIONAL_ADDRESS_RX.search("Please state your city"))

    def test_more_address_labels(self):
        for lab in ("Apt / Suite", "Town", "Province", "Post code", "Region"):
            self.assertTrue(fr.OPTIONAL_ADDRESS_RX.search(lab), lab)
            self.assertEqual(decide(lab, False)[0], "skip", lab)


JOB = """---
company: X
title: Y
score: {score}
status: ready_for_review
{extra}---

## Why it matched
x

## Gaps
{gaps}

## Essay drafts
{essays}

## Notes
n

## Job description
jd
"""


def job(score=8, extra="", gaps="none", essays=""):
    return JOB.format(score=score, extra=extra, gaps=gaps, essays=essays)


class HoldCheck(unittest.TestCase):
    def test_clean_file_passes(self):
        self.assertEqual(g.hold_check(job()), [])

    def test_each_hold_fails(self):
        self.assertTrue(g.hold_check(job(extra='hold: "essay review"\n')))
        self.assertTrue(g.hold_check(job(score=5)))
        self.assertTrue(g.hold_check(job(essays='### Prompt: "Why?"\n\nDraft (status: waiting for review):\n\nText.\n')))
        self.assertTrue(g.hold_check(job(gaps="Suspected non-employer: staffing agency")))

    def test_review_wording_variants_and_decimal_score(self):
        self.assertTrue(g.hold_check(job(essays="Draft (status: waiting for the user's review):\n\nText.\n")))
        self.assertTrue(g.hold_check(job(essays="Draft (Waiting for user review):\n\nText.\n")))
        self.assertTrue(g.hold_check(job(score="5.5")))
        self.assertEqual(g.hold_check(job(score="6.5")), [])
        self.assertTrue(g.hold_check(job(essays="Draft (awaiting review):\n\nText.\n")))
        self.assertTrue(g.hold_check(job(essays="Draft (waiting on review):\n\nText.\n")))

    def test_release_rewrites_review_variants(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            open(p, "w", encoding="utf-8").write(job(essays="A (status: waiting for the user's review)\nB (awaiting review)\n"))
            release_hold.release(p, "user: go", today="2099-12-12")
            sec = open(p, encoding="utf-8").read().split("## Essay drafts")[1].split("## Notes")[0]
            self.assertNotRegex(sec, "(?i)review")
            self.assertEqual(sec.count("approved by the user (2099-12-12)"), 2)
        finally:
            shutil.rmtree(d)

    def test_release_leaves_no_blank_line(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            open(p, "w", encoding="utf-8").write(job(extra='hold: "x"\n'))
            release_hold.release(p, "user: go", today="2099-12-12")
            self.assertNotIn("\n\n---", open(p, encoding="utf-8").read().split("## Why")[0])
        finally:
            shutil.rmtree(d)

    def test_new_hold_clears_release(self):
        import subprocess
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            jobs = os.path.join(d, "jobs")
            moved = os.path.join(jobs, NAME)
            open(p, "w", encoding="utf-8").write(job(extra='released: "user: go"\n'))
            py, cli = sys.executable, os.path.join(TK, "cli", "set_status.py")
            r = subprocess.run([py, "-I", "-X", "utf8", cli, p, "ready_for_review", "2099-12-12: held again", "--hold", "new question"],
                               capture_output=True, text=True, env={**os.environ, "CENTOIST_JOBS": jobs})
            self.assertEqual(r.returncode, 0, r.stderr)
            # set_status ends with jobfiles.place, which moves an open file into jobs/: read it there
            t = open(moved, encoding="utf-8").read()
            self.assertNotIn("released:", t.split("\n---\n")[0])
            self.assertTrue(g.hold_check(t))
        finally:
            if os.path.exists(moved):
                os.remove(moved)
            shutil.rmtree(d)

    def test_released_file_passes(self):
        self.assertEqual(g.hold_check(job(score=5, extra='hold: "x"\nreleased: "user: submit it"\n')), [])

    def test_release_writes_released_for_score5_and_non_employer(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            open(p, "w", encoding="utf-8").write(job(score=5, gaps="Suspected non-employer: staffing agency"))
            self.assertEqual(len(g.hold_check(open(p, encoding="utf-8").read())), 2)
            release_hold.release(p, "user: 'apply anyway'", today="2099-12-12")
            t = open(p, encoding="utf-8").read()
            self.assertIn("released:", t.split("\n---\n")[0])
            self.assertEqual(g.hold_check(t), [])
        finally:
            shutil.rmtree(d)

    def test_gate_runs_hold_check(self):
        # the call site in gate(): a live gate run on a held file FAILs with HOLD
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            open(p, "w", encoding="utf-8").write(job(extra='hold: "essay review"\n'))
            fake_log = type(sys)("answers_log")
            fake_log.record = lambda *a, **k: None
            with mock.patch.object(builtins, "js", lambda *a, **k: "{}"), \
                 mock.patch.object(builtins, "page_info", lambda *a, **k: {"url": "https://example.com/apply"}), \
                 mock.patch.object(g, "_ashby_tiers", lambda *a, **k: []), \
                 mock.patch.object(g, "posting_locations", lambda *a, **k: ([], None)), \
                 mock.patch.object(g, "logged_form_upload", lambda *a, **k: None), \
                 mock.patch.dict(sys.modules, {"answers_log": fake_log}):
                fails, _ = g.gate(p, verbose=False)
            self.assertTrue([f for f in fails if f.startswith("HOLD")], fails)
        finally:
            shutil.rmtree(d)

    def test_release_hold_cli(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, NAME)
            open(p, "w", encoding="utf-8").write(job(extra='hold: "essay review"\n',
                                                     essays='### Prompt: "Why?"\n\nDraft (status: waiting for review):\n\nText.\n'))
            self.assertTrue(g.hold_check(open(p, encoding="utf-8").read()))
            release_hold.release(p, "user: 'Submit it'", today="2099-12-12")
            t = open(p, encoding="utf-8").read()
            self.assertEqual(g.hold_check(t), [])
            self.assertNotIn("hold:", t.split("\n---\n")[0])
            self.assertIn("approved by the user (2099-12-12)", t)
            self.assertIn("released for submit", t)
        finally:
            shutil.rmtree(d)


def auth(q, a, company="X"):
    data = {"qa": [{"q": q, "a": a, "k": "select"}], "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
    return [f for f in g.gate_check({}, "", "", data, company=company, drafts=[])[0] if f.startswith("AUTH")]


@profile_answers()
class SponsorshipNeeded(unittest.TestCase):
    NEED = "I require employer sponsorship (e.g., H-1B visa status)"

    def test_no_company_exception(self):
        self.assertTrue(auth("Will you require sponsorship?", self.NEED, company="Example Corp"))

    def test_authorization_worded_question(self):
        self.assertTrue(auth("Which best describes your work authorization?", self.NEED))
        self.assertEqual(auth("Which best describes your work authorization?",
                              "I am authorized to work and do not require employer sponsorship"), [])

    def test_negated_needed_required_pass(self):
        for a in ("Authorized to work; no sponsorship needed", "US work authorized, no sponsorship required",
                  "Authorized to work in the US (EAD holder); no sponsorship needed"):
            self.assertEqual(auth("Which best describes your work authorization?", a), [], a)
        self.assertEqual(auth("Will you require sponsorship?", "No H-1B sponsorship needed"), [])
        self.assertEqual(auth("Will you require sponsorship?", "No H1B sponsorship needed"), [])
        self.assertTrue(auth("Which best describes your work authorization?", "Sponsorship required"))

    def test_company_sponsorship_wording(self):
        self.assertTrue(auth("Which best describes your work authorization?", "I require company sponsorship"))

    def test_need_without_sponsorship_words_passes(self):
        # an option that needs something other than sponsorship is not a sponsorship answer
        self.assertEqual(auth("Which best describes your work authorization?",
                              "Authorized to work; I would need two weeks before starting"), [])


if __name__ == "__main__":
    unittest.main()
