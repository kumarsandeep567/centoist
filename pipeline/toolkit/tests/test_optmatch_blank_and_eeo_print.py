"""optmatch blank alternatives, channel() by host, set_status's Easy Apply note fallback, Greenhouse
EEO values never printed, jobnote address / id / echo handling. Made-up values only."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (TK, os.path.join(TK, "cli")):
    if p not in sys.path:
        sys.path.insert(0, p)

import jobfiles  # noqa: E402
import jobnote  # noqa: E402
from optmatch import pick_option, pick_option_why  # noqa: E402


def gh_ns(**stubs):
    """greenhouse.py exec'd the way core.load() does it, browser helpers stubbed (as test_gh_eeo_optmatch)."""
    with open(os.path.join(TK, "greenhouse.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "site_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("js", "wait", "press_key", "type_text", "type_into", "click_expr", "click_at_xy", "open_tab"):
        ns[n] = lambda *a, **k: None
    exec(src, ns)
    ns.update(stubs)
    return ns


class OptmatchBlank(unittest.TestCase):
    def test_blank_string_does_not_pick_single_option(self):
        for alt in ("", "   ", "\t"):
            self.assertIsNone(pick_option(["Agree"], alt), repr(alt))
            self.assertIsNone(pick_option(["Agree"], [alt]), repr(alt))

    def test_blank_skipped_then_next_alternative_used(self):
        self.assertEqual(pick_option(["Yes", "No"], ["", " ", "^No$"]), 1)

    def test_why_says_skipped(self):
        idx, why = pick_option_why(["Agree"], ["  "])
        self.assertIsNone(idx)
        self.assertIn("blank alternative, skipped", why)


class ChannelByHost(unittest.TestCase):
    def ch(self, url, ats="lever"):
        return jobfiles.channel({"ats": ats, "apply_url": url})

    def test_query_string_mentions_do_not_count(self):
        for site in ("indeed.com", "wellfound.com", "workatastartup.com", "ycombinator.com"):
            self.assertEqual(self.ch("https://jobs.lever.co/acme/123?source=" + site, ats="other"), "ats", site)
            self.assertEqual(self.ch("https://jobs.lever.co/acme/123?ref=https://www.%s/x" % site, ats="other"), "ats")
        self.assertEqual(self.ch("https://acme.com/apply?next=mailto:hr@example.com", ats="other"), "ats")

    def test_hosts_and_subdomains(self):
        self.assertEqual(self.ch("https://www.indeed.com/viewjob?jk=1", ats="other"), "indeed")
        self.assertEqual(self.ch("https://smartapply.indeed.com/x", ats="other"), "indeed")
        self.assertEqual(self.ch("https://wellfound.com/jobs/1", ats="other"), "wellfound")
        self.assertEqual(self.ch("https://www.workatastartup.com/jobs/1", ats="other"), "yc")
        self.assertEqual(self.ch("https://www.ycombinator.com/companies/x/jobs/1", ats="other"), "yc")
        self.assertEqual(self.ch("mailto:jobs@example.com", ats="other"), "email")

    def test_lookalike_hosts_are_not_matched(self):
        self.assertEqual(self.ch("https://notindeed.com/x", ats="other"), "ats")
        self.assertEqual(self.ch("https://indeed.com.evil.example/x", ats="other"), "ats")

    def test_linkedin_branch_unchanged(self):
        self.assertEqual(jobfiles.channel({"ats": "linkedin", "apply_url": ""}), "easy_apply")
        self.assertEqual(jobfiles.channel({"ats": "linkedin", "apply_url": "https://www.indeed.com/viewjob?jk=1"}), "indeed")


class EasyApplyNote(unittest.TestCase):
    def test_affirmative(self):
        for n in ("Submitted via Easy Apply", "applied through LinkedIn Easy Apply", "sent with Easy Apply",
                  "Applied using Easy Apply", "Easy Apply submitted, checkmark seen", "applied on Easy Apply",
                  "Easy-Apply sent"):
            self.assertTrue(jobfiles.note_says_easy_apply(n), n)

    def test_negated_or_bare(self):
        for n in ("Used the employer portal instead of Easy Apply", "employer site, not Easy Apply",
                  "ATS rather than Easy Apply", "skipped Easy Apply; applied on Greenhouse", "no Easy Apply",
                  "not via Easy Apply", "Easy Apply was available", "Greenhouse confirmation seen", ""):
            self.assertFalse(jobfiles.note_says_easy_apply(n), n)

    def test_set_status_uses_it(self):
        src = open(os.path.join(TK, "cli", "set_status.py"), encoding="utf-8").read()
        self.assertIn("jobfiles.note_says_easy_apply(note)", src)
        self.assertNotIn('re.search(r"easy apply", note', src)
        # --channel still overrides everything
        self.assertIn('not opt.get("--channel") and _ch == "ats" and jobfiles.note_says_easy_apply(note)', src)


class GreenhouseEEO(unittest.TestCase):
    def test_gcombo_error_drops_label(self):
        state = {"n": 0}

        def js(expr):
            state["n"] += 1
            return True if expr.startswith("!!") else ""

        def boom(*a, **k):
            raise RuntimeError("option 'Made Up Label' not found for gender")
        ns = gh_ns(js=js, gcombo=boom, opts_visible=lambda: ["Made Up Label", "Other"])
        errs = []
        ns["_gh_eeo"]({"gender": ["^Made Up Label$"]}, errs)
        self.assertEqual(len(errs), 1)
        self.assertIn("gender", errs[0])
        self.assertIn("selection failed", errs[0])
        self.assertNotIn("Made Up", errs[0])

    def test_values_redacted(self):
        ns = gh_ns()
        out = ns["gh_values_redacted"](["first_name=Pat", "gender=Made Up", "race=", "veteran_status=  ",
                                        "hispanic_ethnicity=No", "disability_status=Prefer", "question_1=Yes",
                                        "question_2[]=a,b"])
        self.assertEqual(out, ["gender=set", "race=EMPTY", "veteran_status=EMPTY", "hispanic_ethnicity=set",
                               "disability_status=set", "question_1=Yes", "question_2[]=a,b"])

    def test_run_fill_prints_redacted(self):
        src = open(os.path.join(TK, "run", "greenhouse.py"), encoding="utf-8").read()
        self.assertIn("gh_values_redacted(gh_values())", src)
        self.assertNotIn('("gender", "race", "veteran_status"', src)


SAMPLE = """---
company: Example Corp
status: ready_to_fill
---

## Gaps
None.

## Notes
2099-12-20: Initial note.

## Job description
Text.
"""


class JobnoteEdits(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, "2099-12-24-example-corp-engineer.md")
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write(SAMPLE)

    def tearDown(self):
        self.td.cleanup()

    def run_main(self, text):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = jobnote.main([self.path, text, "--date", "2099-12-24"])
        return rc, out.getvalue()

    def test_parenthesised_address_refused(self):
        for bad in ("Office (12 Main St)", "office (1 Example Square)", "HQ (77 ILLINOIS AVENUE) floor 2",
                    "mail (PO Box 12)"):
            self.assertEqual(self.run_main(bad)[0], 1, bad)
        self.assertEqual(open(self.path, encoding="utf-8").read(), SAMPLE)

    def test_parenthesised_counts_allowed(self):
        for ok in ("Rejected (10 days after applying)", "Interviews (3 rounds in a row)", "(Score 8) fine"):
            self.assertEqual(self.run_main(ok)[0], 0, ok)

    def test_bare_number_needs_label_right_before(self):
        self.assertEqual(self.run_main("job contact 2175550100")[0], 1)
        self.assertEqual(self.run_main("LinkedIn recruiter phone 2175550100")[0], 1)
        for ok in ("LinkedIn 4900000001", "LinkedIn job 4900000001", "job id 4900000001", "job id: 4900000001",
                   "see linkedin.com/jobs/view/4900000001"):
            self.assertEqual(self.run_main(ok)[0], 0, ok)

    def test_success_prints_no_note_text(self):
        rc, out = self.run_main("Checked careers page; direct hire.")
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "added under ## Notes in 2099-12-24-example-corp-engineer.md")
        self.assertNotIn("careers page", out)


if __name__ == "__main__":
    unittest.main()
