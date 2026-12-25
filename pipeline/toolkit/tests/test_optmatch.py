"""Unit tests for toolkit/optmatch.py. Made-up answer patterns only."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLKIT not in sys.path:
    sys.path.insert(0, TOOLKIT)

from optmatch import norm_label, pick_option, pick_option_why  # noqa: E402

GENDER = [" Male", "Female ", "  Non-binary\n", "I don't wish to answer"]


class PickOption(unittest.TestCase):
    def test_anchored_regex_against_padded_label(self):
        self.assertEqual(pick_option(GENDER, ["^Male$"]), 0)
        self.assertEqual(pick_option(GENDER, ["^Female$"]), 1)
        self.assertEqual(pick_option(GENDER, [r"^Non-binary$"]), 2)

    def test_case_insensitive(self):
        self.assertEqual(pick_option(GENDER, ["^FEMALE$"]), 1)

    def test_inner_whitespace_collapsed(self):
        opts = ["Not a protected veteran", "I am a  protected\tveteran"]
        self.assertEqual(pick_option(opts, ["^I am a protected veteran$"]), 1)

    def test_order_first_alternative_wins(self):
        opts = ["Yes", "No", "Prefer not to say"]
        self.assertEqual(pick_option(opts, ["^No$", "prefer not"]), 1)
        self.assertEqual(pick_option(opts, ["prefer not", "^No$"]), 2)

    def test_several_hits_skip_to_next_alternative(self):
        opts = ["Asian (Not Hispanic or Latino)", "White (Not Hispanic or Latino)", "Hispanic or Latino"]
        # 'hispanic' hits all three: inconclusive, the next alternative decides
        self.assertEqual(pick_option(opts, ["hispanic", "^White"]), 1)
        idx, why = pick_option_why(opts, ["not hispanic"])
        self.assertIsNone(idx)
        self.assertIn("2 hits", why)

    def test_no_hit(self):
        idx, why = pick_option_why(GENDER, ["^Robot$", "^Alien$"])
        self.assertIsNone(idx)
        self.assertIn("'^Robot$': no hit", why)
        self.assertIn("'^Alien$': no hit", why)
        self.assertIn("Male", why)

    def test_plain_string_answer(self):
        # one string, not a list; 'Male' as a regex also hits 'Female', the exact label breaks the tie
        self.assertEqual(pick_option(GENDER, "Male"), 0)
        self.assertEqual(pick_option(GENDER, "female"), 1)
        # parentheses read as a regex group would miss the literal label
        opts = [" White (Not Hispanic or Latino)", "Two or more races"]
        self.assertEqual(pick_option(opts, "White (Not Hispanic or Latino)"), 0)

    def test_bad_regex_falls_back_to_exact_label(self):
        opts = ["C++ (3+ years)", "Python"]
        self.assertEqual(pick_option(opts, ["C++ (3+ years)"]), 0)
        idx, why = pick_option_why(opts, ["C++ ("])
        self.assertIsNone(idx)
        self.assertIn("bad regex", why)

    def test_empty_inputs(self):
        self.assertEqual(pick_option_why([], ["x"]), (None, "no options"))
        self.assertEqual(pick_option_why(["x"], []), (None, "no alternatives"))
        self.assertIsNone(pick_option(["x"], None))
        self.assertEqual(pick_option([None, " x "], ["^x$"]), 1)

    def test_why_on_hit_names_alternative(self):
        idx, why = pick_option_why(GENDER, ["^Robot$", "^Non-binary$"])
        self.assertEqual(idx, 2)
        self.assertIn("^Non-binary$", why)

    def test_tie_break_single_full_match(self):
        # several hits, exactly one matched in full by the regex wins
        opts = ["Yes", "No", "No, but I am willing to relocate"]
        idx, why = pick_option_why(opts, [r"^No\b"])
        self.assertEqual(idx, 1)
        self.assertIn("in full", why)
        self.assertEqual(pick_option(["Yes", " No ", "No - I am a U.S. citizen"], [r"^No\b"]), 1)
        self.assertEqual(pick_option(["3.6", "3.6-4.0"], [r"^\s*3\.6(?![\d])"]), 0)
        # full match is case-insensitive and on the collapsed label
        self.assertEqual(pick_option(["no", "No  thanks"], [r"^NO\b"]), 0)

    def test_tie_break_same_label_takes_first(self):
        idx, why = pick_option_why(["Yes", " no", "No "], [r"^No"])
        # both 'no' and 'No' match '^No' in full, so rule 1 is inconclusive; one label (case-insensitive) -> first
        self.assertEqual(idx, 1)
        self.assertIn("all labelled", why)
        self.assertEqual(pick_option(["Male", " Male", "Female"], [r"^male$"]), 0)
        # rule 2 needs every hit to share the label: "male" also hits Female, so two Male entries stay ambiguous
        self.assertIsNone(pick_option(["Male", "Male", "Female"], [r"male"]))

    def test_tie_break_inconclusive_falls_through(self):
        # two full matches with different labels: inconclusive -> exact label, then the next alternative
        opts = ["Decline to self-identify", "Decline To Self Identify", "Male"]
        idx, why = pick_option_why(opts, [r"^Decline"])
        self.assertIsNone(idx)
        self.assertIn("2 hits", why)
        self.assertEqual(pick_option(["Yes", "Yes!"], [r"^yes.*", r"!$"]), 1)
        # no full match, distinct labels: next alternative decides, as before
        opts = ["I am not a protected veteran", "I am a protected veteran"]
        self.assertEqual(pick_option(opts, [r"protected veteran", r"^I am a\b"]), 1)
        # exact-label fallback still applies after an inconclusive tie-break
        self.assertEqual(pick_option(["Woman", "Man", "Manager"], ["Man"]), 1)

    def test_norm_label(self):
        self.assertEqual(norm_label("  a \n b "), "a b")
        self.assertEqual(norm_label(None), "")


if __name__ == "__main__":
    unittest.main()
