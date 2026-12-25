"""With no posted salary range the gate checks the salary answer against the settings minimum ($85,000 in the
fixture): a typed number must be the minimum, and a bucket list takes the bucket starting just above it. Salary buckets
picked from radio buttons or Oracle pills are checked too."""
import builtins
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import gate as g  # noqa: E402
import shutil  # noqa: E402
import tempfile  # noqa: E402
import uuid  # noqa: E402
from unittest import mock  # noqa: E402

US = {"location": "Springfield, IL"}
NO_RANGE = "We build developer tools. Competitive pay and benefits."


def run(jd, answer, k="select", rs=False, q="What are your salary expectations?", **extra):
    data = {"qa": [{"q": q, "a": answer, "k": k, "rs": rs}], "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
    data.update(extra)
    fails, warns = g.gate_check(US, jd, "", data, company="X", drafts=[])
    return [f for f in fails if f.startswith("SALARY")], [w for w in warns if w.startswith("SALARY")]


def sal(*a, **k):
    return run(*a, **k)[0]


class NoPostedRangeTyped(unittest.TestCase):
    def test_minimum_passes(self):
        for a in ("85000", "$85,000", "$85k", "85,000 USD", "$85,000 base salary"):
            self.assertEqual(sal(NO_RANGE, a, "text"), [], a)
        self.assertEqual(sal(NO_RANGE, "$85,000", "textarea"), [])

    def test_other_numbers_fail(self):
        for a in ("$300,000", "130000", "$80,000", "$120k"):
            f = sal(NO_RANGE, a, "text")
            self.assertTrue(f, a)
            self.assertIn("no-posted-range rule", f[0])
            self.assertIn("salary.minimum: $85,000", f[0])

    def test_no_number_is_not_checked(self):
        self.assertEqual(sal(NO_RANGE, "Open to discussing based on the full package", "text"), [])

    def test_hourly_answer_is_not_checked(self):
        # _money reads a bare 55 as $55,000; an hourly answer is skipped, not failed against $85,000
        for a in ("$55 per hour", "$55/hr", "55 / hour", "$55 hourly", "$55 an hour", "$60 per hr"):
            self.assertEqual(sal(NO_RANGE, a, "text"), [], a)
        self.assertTrue(sal(NO_RANGE, "$55", "text"))

    def test_open_ended_option_is_one_number(self):
        self.assertTrue(sal(NO_RANGE, "Over $150,000"))
        self.assertEqual(sal(NO_RANGE, "$85,000+"), [])

    def test_current_salary_question_is_not_checked(self):
        self.assertEqual(sal(NO_RANGE, "$300,000", "text", q="What is your current salary?"), [])

    def test_no_jd_text_is_not_checked(self):
        # no '## Job description' section: the range is unknown, not absent
        self.assertEqual(sal("", "$300,000", "text"), [])
        self.assertEqual(sal("  \n", "$300,000", "text"), [])

    def test_unreadable_band_warns(self):
        # an hourly band, and an annual 125000
        jd = "The salary range for this position is $40.50 - $60.50 (Hourly Rate)"
        f, w = run(jd, "125000", "text")
        self.assertEqual(f, [])
        self.assertTrue(any("cannot read" in x and "$40.50 - $60.50" in x for x in w), w)
        f, w = run("Pay: $45/hr - $60/hr", "$300,000", "text")
        self.assertEqual(f, [])
        self.assertTrue(w)
        f, w = run("Pay: $50 to $70 per hour", "$85,000", "radio")
        self.assertEqual(f, [])
        self.assertTrue(w)
        # no number in the answer: nothing to check, no warning
        self.assertEqual(run(jd, "Open to discussing", "text"), ([], []))

    def test_non_hourly_small_pairs_do_not_downgrade(self):
        # stipend / bonus / relocation pairs are not a pay band; the no-range FAIL stands
        for extra in ("a $500 - $1,000 learning stipend", "Signing bonus $5,000 - $10,000", "$1,500-$2,000 relocation",
                      "Equipment budget $1,000 to $2,000 per year"):
            f, w = run(NO_RANGE + " " + extra, "$300,000", "text")
            self.assertTrue(f, extra)
            self.assertFalse(any("cannot read" in x for x in w), (extra, w))
            self.assertTrue(sal(NO_RANGE + " " + extra, "$70,001 to $85,000"), extra)

    def test_hourly_marker_must_be_near_the_pair(self):
        jd = "Hourly employees are welcome. All staff get a $500 - $1,000 stipend." + " Perks." * 10
        self.assertFalse(any("cannot read" in x for x in run(jd, "$300,000", "text")[1]))
        jd = "Pay: $40.50 - $60.50 per hour"
        self.assertTrue(any("cannot read" in x for x in run(jd, "$300,000", "text")[1]))

    def test_marker_before_the_pair_and_an_hour(self):
        # the window looks 25 characters back as well as forward ("Hourly rate: $40.50 - $60.50")
        for jd in ("Hourly rate: $40.50 - $60.50", "Pay is $40 - $60 an hour"):
            f, w = run(jd, "125000", "text")
            self.assertEqual(f, [], jd)
            self.assertTrue(any("cannot read" in x for x in w), (jd, w))

    def test_hourly_answer_with_unreadable_band_gets_no_warning(self):
        self.assertEqual(run("Pay: $40.50 - $60.50 per hour", "$65 per hour", "text"), ([], []))

    def test_second_number_without_dollar_sign(self):
        f, w = run("Pay: $40.50 - 60.50 (Hourly Rate)", "125000", "text")
        self.assertEqual(f, [])
        self.assertTrue(any("cannot read" in x for x in w), w)

    def test_readable_range_never_gets_the_cannot_read_warning(self):
        # a posted annual range next to an hourly pair: the range rule decides, no hand-check WARN
        for jd in ("Pay: $120,000 - $150,000", "Pay: $120,000 - $150,000. Interns: $40 - $50 per hour"):
            for a in ("120000", "85000"):
                self.assertFalse(any("cannot read" in x for x in run(jd, a, "text")[1]), (jd, a))

    def test_per_year_suffix_range_is_read(self):
        jd = "Salary: $120,000/yr - $150,000/yr"
        self.assertEqual(g._ranges(jd), [(120000, 150000)])
        self.assertEqual(sal(jd, "120000", "text"), [])
        self.assertTrue(sal(jd, "85000", "text"))
        self.assertEqual(g._ranges("$120K / year to $150K"), [(120000, 150000)])

    def test_single_dollar_figures_are_not_a_band(self):
        jd = NO_RANGE + " $8,000 tuition reimbursement per year ($4,000 part-time). 401(k) match up to $5,000."
        self.assertTrue(sal(jd, "$300,000", "text"))
        self.assertEqual(sal(jd, "$85,000", "text"), [])

    def test_posted_range_rule_still_applies(self):
        self.assertEqual(sal("Pay: $120,000 - $150,000", "120000", "text"), [])
        self.assertTrue(sal("Pay: $120,000 - $150,000", "85000", "text"))

    def test_ashby_tiers_count_as_a_range(self):
        self.assertEqual(sal(NO_RANGE, "130000", "text", tiers=[("Tier 1", "$130,000 - $160,000")]), [])
        self.assertTrue(sal(NO_RANGE, "85000", "text", tiers=[("Tier 1", "$130,000 - $160,000")]))

    def test_unknown_ashby_tiers_warn_instead(self):
        f, w = run(NO_RANGE, "130000", "text", tiers=[], tiers_unknown=True)
        self.assertEqual(f, [])
        self.assertTrue(any("no-posted-range rule" in x for x in w), w)
        f, w = run(NO_RANGE, "130000", "text", tiers=[], tiers_unknown=False)
        self.assertTrue(f)
        self.assertFalse(w)


class GateCallSite(unittest.TestCase):
    """gate() sets data['tiers_unknown'] when the Ashby tier fetch failed, so a no-range answer only WARNs."""

    JOB = ("---\ncompany: X\ntitle: Y\nscore: 8\nstatus: ready_to_fill\nlocation: Springfield, IL\n"
           "apply_url: https://jobs.ashbyhq.com/x/00000000-0000-0000-0000-000000000000\n---\n\n## Why it matched\nx\n\n"
           "## Gaps\nnone\n\n## Notes\nn\n\n## Job description\n" + NO_RANGE + "\n")
    FORM = ('{"qa": [{"q": "What are your salary expectations?", "a": "130000", "k": "text", "rs": false}],'
            ' "files": ["Resume-Backend.pdf"], "body": "", "bn": []}')

    def _run(self, tier_error):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            open(p, "w", encoding="utf-8").write(self.JOB)

            def tiers(url, errs=None):
                if tier_error and errs is not None:
                    errs.append("HTTP 503")
                return []
            fake_log = type(sys)("answers_log")
            fake_log.record = lambda *a, **k: None
            with mock.patch.object(builtins, "js", lambda *a, **k: self.FORM), \
                 mock.patch.object(builtins, "page_info", lambda *a, **k: {"url": "https://jobs.ashbyhq.com/x/apply"}), \
                 mock.patch.object(g, "_ashby_tiers", tiers), \
                 mock.patch.object(g, "posting_locations", lambda *a, **k: ([], None)), \
                 mock.patch.object(g, "logged_form_upload", lambda *a, **k: None), \
                 mock.patch.dict(sys.modules, {"answers_log": fake_log}):
                return g.gate(p, verbose=False)
        finally:
            shutil.rmtree(d)

    def test_failed_tier_fetch_warns(self):
        fails, warns = self._run(True)
        self.assertFalse([f for f in fails if "no-posted-range" in f], fails)
        self.assertTrue([w for w in warns if "no-posted-range" in w], warns)

    def test_fetched_no_tiers_fails(self):
        fails, warns = self._run(False)
        self.assertTrue([f for f in fails if "no-posted-range" in f], fails)


class NoPostedRangeBucket(unittest.TestCase):
    def test_bucket_just_above_minimum_passes(self):
        self.assertEqual(sal(NO_RANGE, "$85,001 to $100,000"), [])
        self.assertEqual(sal(NO_RANGE, "$85,000 - $99,999"), [])
        self.assertEqual(sal(NO_RANGE, "$80,001 - $95,000"), [])           # $85,000 inside it
        self.assertEqual(sal(NO_RANGE, "$85K - $100K"), [])

    def test_bucket_ending_at_minimum_fails(self):
        f = sal(NO_RANGE, "$70,001 to $85,000")
        self.assertTrue(f)
        self.assertIn("bucket starting just above $85,000", f[0])
        self.assertTrue(sal(NO_RANGE, "$70K - $85K"))

    def test_buckets_away_from_minimum_fail(self):
        self.assertTrue(sal(NO_RANGE, "$110,001 to $130,000"))
        self.assertTrue(sal(NO_RANGE, "$86,001 to $100,000"))              # starts more than $1,000 above
        self.assertTrue(sal(NO_RANGE, "$50,000 - $70,000"))

    def test_react_select_bucket(self):
        self.assertEqual(sal(NO_RANGE, "$85,001 to $100,000", "text", rs=True), [])
        self.assertTrue(sal(NO_RANGE, "$70,001 to $85,000", "text", rs=True))

    def test_filler_pick_passes(self):
        import form_rules as fr
        lists = [["$55,001 to $70,000", "$70,001 to $85,000", "$85,001 to $105,000", "$105,001 to $130,000"],
                 ["$60,000 - $74,999", "$75,000 - $84,999", "$85,000 - $94,999", "$95,000 - $114,999", "$115,000 - $134,999"],
                 ["$60K - $70K", "$70K - $85K", "$85K - $100K", "$100K - $120K"],
                 ["$65,001 to $80,000", "$80,001 to $95,000", "$95,001 to $110,000"]]
        for opts in lists:
            fr.set_job("Springfield, IL (Hybrid)", rules={"rules": []})
            try:
                pick = fr.salary_bucket(opts)
            finally:
                fr.set_job("", rules={"rules": []})
            self.assertIsNotNone(pick, opts)
            for k, rs in (("select", False), ("radio", False), ("pill", False), ("text", True)):
                self.assertEqual(sal(NO_RANGE, pick, k, rs=rs), [], (opts, pick, k))

    def test_filler_never_falls_back_to_the_bucket_ending_at_minimum(self):
        # with no bucket starting just above the minimum the filler asks instead of taking "$70,000-$85,000"
        import form_rules as fr
        for opts in (["$70,000-$85,000", "$90,000-$100,000"], ["$55,000 - $70,000", "$70,001 - $85,000"]):
            fr.set_job("Springfield, IL (Hybrid)", rules={"rules": []})
            try:
                self.assertIsNone(fr.salary_bucket(opts), opts)
            finally:
                fr.set_job("", rules={"rules": []})
        # with a posted band the old fallback stays: an upper bound on a bucket top still picks that bucket
        fr.set_job("Springfield, IL (Hybrid)", rules={"rules": []}, salary=(65000, 84999))
        try:
            self.assertEqual(fr.salary_bucket(["$65,000 - $74,999", "$75,000 - $84,999"]), "$75,000 - $84,999")
        finally:
            fr.set_job("", rules={"rules": []})

    def test_filler_typed_number_passes(self):
        import form_rules as fr
        fr.set_job("Springfield, IL (Hybrid)", rules={"rules": []})
        try:
            typed = str(fr.salary_target())
        finally:
            fr.set_job("", rules={"rules": []})
        self.assertEqual(sal(NO_RANGE, typed, "text"), [])


class RadioAndPillSalary(unittest.TestCase):
    def test_radio_bucket_checked(self):
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$95,000-$104,999", "radio"), [])
        self.assertTrue(sal("Pay: $100,000 - $135,000", "$105,000-$114,999", "radio"))
        self.assertTrue(sal(NO_RANGE, "$70,001 to $85,000", "radio"))

    def test_pill_bucket_checked(self):
        self.assertEqual(sal("Pay: $70,000 - $120,000", "$80,001 - $95,000", "pill"), [])
        self.assertTrue(sal("Pay: $70,000 - $120,000", "$95,001 - $110,000", "pill"))
        self.assertTrue(sal(NO_RANGE, "$110,001 to $130,000", "pill"))

    def test_radio_is_a_bucket_not_a_typed_number(self):
        # a typed '$95,000-$104,999' fails for a $100K low end; as a radio option it is the right bucket
        self.assertTrue(sal("Pay: $100,000 - $135,000", "$95,000-$104,999", "text"))
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$95,000-$104,999", "radio"), [])

    def test_yes_no_radio_is_not_checked(self):
        q = "Is the salary range of $120,000 - $150,000 acceptable to you?"
        self.assertEqual(sal("Pay: $120,000 - $150,000", "Yes", "radio", q=q), [])
        self.assertEqual(sal(NO_RANGE, "No", "pill", q=q), [])

    def test_foreign_currency_on_radio(self):
        self.assertTrue(sal("Pay: $100,000 - $135,000", "CA$95,000 - CA$104,999", "radio"))

    def test_checkbox_still_unchecked(self):
        self.assertEqual(sal(NO_RANGE, "$300,000", "checkbox"), [])


if __name__ == "__main__":
    unittest.main()
