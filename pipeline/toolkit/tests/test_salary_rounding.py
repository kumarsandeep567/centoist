"""Salary low end rounded up, the no-range bucket just above the settings minimum ($85,000 in the fixture), and the
Wellfound profile resume check (the profile must hold the configured track's base PDF)."""
import builtins
import os
import sys
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import form_rules as fr  # noqa: E402
import gate as g  # noqa: E402

D = {"rules": [], "profile": {}}


def target(rng):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: D):
        fr.set_job("Remote", salary=rng, rules=D)
        try:
            return fr.salary_target()
        finally:
            fr.set_job("", rules=D)


def bucket(opts, rng=None):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: D):
        fr.set_job("Remote", salary=rng, rules=D)
        try:
            return fr.salary_bucket(opts)
        finally:
            fr.set_job("", rules=D)


class SalaryRounding(unittest.TestCase):
    def test_fractional_low_end_rounded_up(self):
        self.assertEqual(target((94200.50, 120000)), 95000)

    def test_round_low_end_unchanged(self):
        self.assertEqual(target((140000, 160000)), 140000)

    def test_capped_at_upper_bound(self):
        self.assertEqual(target((94200, 94900)), 94900)

    def test_straddle_and_below_unchanged(self):
        self.assertEqual(target((70000, 110000)), 85000)
        self.assertEqual(target((60000, 80000)), 80000)

    def test_gate_wants_the_rounded_number(self):
        jd = "The base pay range for this role is $94,200.50 - $120,000 per year."
        def sal(a):
            data = {"qa": [{"q": "What are your salary expectations?", "a": a, "k": "text"}],
                    "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
            return [f for f in g.gate_check({"location": "Remote"}, jd, "", data, company="X", drafts=[])[0]
                    if f.startswith("SALARY")]
        self.assertEqual(sal("95000"), [])
        self.assertTrue(sal("94200"))

    def test_gate_exact_not_window(self):
        jd = "The base pay range for this role is $140,000 - $160,000 per year."
        data = lambda a: {"qa": [{"q": "What are your salary expectations?", "a": a, "k": "text"}],
                          "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
        f = lambda a: [x for x in g.gate_check({"location": "Remote"}, jd, "", data(a), company="X", drafts=[])[0]
                       if x.startswith("SALARY")]
        self.assertEqual(f("140000"), [])
        self.assertTrue(f("141234"))   # a made-up figure inside the old low .. low + 5000 window

    def test_gate_expected_capped_at_upper_bound(self):
        self.assertEqual(g.salary_expected(101234, 101500), ("low", 101500))     # made-up odd band
        self.assertEqual(g.salary_expected(94200.50, 120000), ("low", 95000))


class NoRangeBucket(unittest.TestCase):
    OPTS = ["$55,001 to $70,000", "$70,001 to $85,000", "$85,001 to $105,000", "$105,001 to $130,000"]

    def test_no_range_bucket_above_minimum(self):
        self.assertEqual(bucket(self.OPTS), "$85,001 to $105,000")

    def test_bucket_starting_at_minimum(self):
        self.assertEqual(bucket(["$70,000-$85,000", "$85,000-$100,000"]), "$85,000-$100,000")

    def test_bucket_holds_raw_low_end_not_rounded(self):
        # the bucket holding the posted low end; rounding is for typed numbers only
        self.assertEqual(bucket(["$90,000-$94,999", "$95,000-$99,999"], rng=(94200.50, 120000)), "$90,000-$94,999")
        self.assertEqual(bucket(["$75,000-$89,999", "$90,000-$104,999", "$105,000-$119,999"], rng=(95000, 120000)),
                         "$90,000-$104,999")

    def test_straddling_posted_range_keeps_holding_rule(self):
        # the no-range rule must not apply when a range is posted (70-110K straddles -> $85,000 -> the bucket holding it)
        self.assertEqual(bucket(self.OPTS, rng=(70000, 110000)), "$70,001 to $85,000")

    def test_posted_range_still_holds_target(self):
        self.assertEqual(bucket(self.OPTS, rng=(55000, 80000)), "$70,001 to $85,000")


class WellfoundFixedResume(unittest.TestCase):
    """With settings wellfound_profile_track = ml the profile must hold the base ML PDF."""

    def run_gate(self, profile, base, track="ml"):
        fails, warns = ["RESUME: no matching resume PDF attached"], []
        with mock.patch.object(g, "wellfound_profile_resume", lambda: profile), \
             mock.patch.object(g, "wellfound_track", lambda: track), \
             mock.patch.object(g, "_base_sha", lambda t: base if t == "ml" else None):
            g.wellfound_resume_check(fails, warns)
        return fails, warns

    def test_base_on_profile_passes(self):
        fails, warns = self.run_gate("resumes/ml/Resume-ML.pdf (abc123def456, 2099-01-01T10:00)", "abc123def456")
        self.assertFalse([f for f in fails if f.startswith("RESUME")])
        self.assertTrue([w for w in warns if "the base " in w and "abc123def456" in w])

    def test_no_track_setting_only_warns_naming_the_resume(self):
        on = "resumes/archive/tailored/x/Resume-Backend.pdf (999999999999, 2099-01-01T17:00)"
        fails, warns = self.run_gate(on, "abc123def456", track="")
        self.assertFalse([f for f in fails if f.startswith("RESUME")])
        self.assertTrue([w for w in warns if "999999999999" in w and "profile resume" in w], warns)
        fails, warns = self.run_gate(None, None, track="")
        self.assertEqual(fails, [])
        self.assertTrue([w for w in warns if "NONE LOGGED" in w])

    def test_track_setting_default_empty(self):
        with mock.patch.object(g._profile, "setting", lambda k, d=None: d):
            self.assertEqual(g.wellfound_track(), "")
        with mock.patch.object(g._profile, "setting", lambda k, d=None: " backend " if k == "wellfound_profile_track" else d):
            self.assertEqual(g.wellfound_track(), "backend")

    def test_nothing_logged_fails(self):
        fails, _ = self.run_gate(None, "abc123def456")
        self.assertTrue([f for f in fails if "NONE LOGGED" in f])

    def test_base_sha_unreadable_fails(self):
        fails, _ = self.run_gate("resumes/ml/Resume-ML.pdf (abc123def456, 2099-01-01T10:00)", None)
        self.assertTrue([f for f in fails if "must be the base " in f])

    def test_no_resume_fail_means_no_op(self):
        fails, warns = ["OTHER"], []
        g.wellfound_resume_check(fails, warns)
        self.assertEqual((fails, warns), (["OTHER"], []))

    def test_tailored_on_profile_fails(self):
        fails, _ = self.run_gate("resumes/archive/tailored/x/Resume-Backend.pdf (999999999999, 2099-01-01T17:00)", "abc123def456")
        self.assertTrue([f for f in fails if "must be the base " in f])


if __name__ == "__main__":
    unittest.main()
