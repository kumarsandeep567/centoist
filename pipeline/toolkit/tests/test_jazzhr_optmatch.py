"""jazzhr._jz_option uses optmatch.pick_option and maps back to the option key.

Compares the old _jz_option loop (old_option) against jazzhr._jz_option across the option fixtures from
test_jazzhr.py plus realistic made-up JazzHR EEO lists (with leading and double spaces). Prints nothing.
"""
import os
import re
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import jazzhr as jz  # noqa: E402


def old_option(options, patterns):
    """The _jz_option loop used before optmatch."""
    for pattern in patterns:
        hits = [key for key, text in options if re.search(pattern, " ".join(text.split()), re.I)]
        if len(hits) == 1:
            return hits[0]


# --- option fixtures from toolkit/tests/test_jazzhr.py ------------------------------------------------------
FX_RACE = [("51", "Another"), ("52", " Sample  Group ")]
FX_VET_RADIO = [("other", "Other"), ("resumator-eeoc_veteran-value_2", "\nFICTIONAL  choice ")]
FX_AMBIG = [("a", "Group A"), ("b", "Group B")]
FX_YESNO = [("resumator_no_selection", "-- No answer --"), ("1", "Yes"), ("2", "No")]
# a non-citizen variant of the option list (the sample profile is a citizen): only the option match is under test
FX_CITIZEN = [("10", "Citizen"), ("20", "Non-citizen allowed to work for any employer")]

# --- realistic made-up JazzHR EEO lists (leading spaces, double spaces) ------------------------------------------
JZ_GENDER = [
    ("resumator_no_selection", "-- No answer --"),
    ("1", " Male"),
    ("2", " Female "),
    ("3", "Decline to  Self Identify"),
]
JZ_GENDER_ID = [
    ("g1", " Woman "),
    ("g2", " Man"),
    ("g3", "Non-binary"),
    ("g4", "Prefer not  to answer"),
]
JZ_RACE = [
    ("0", "-- No answer --"),
    ("1", " Hispanic or Latino"),
    ("2", "White (Not Hispanic or Latino)"),
    ("3", " Black or African  American (Not Hispanic or Latino) "),
    ("4", "Asian (Not Hispanic or Latino)"),
    ("5", "Two or More Races (Not Hispanic or Latino)"),
    ("6", "Decline to Self Identify"),
]
JZ_VET = [
    ("resumator-eeoc_veteran-value_1", " I identify as one or more of the classifications of protected  veteran"),
    ("resumator-eeoc_veteran-value_2", " I am not a  protected veteran "),
    ("resumator-eeoc_veteran-value_3", "I do not wish to answer"),
]
JZ_DIS = [
    ("resumator-eeoc_disability-value_1", " Yes, I have a  disability, or have had one in the past"),
    ("resumator-eeoc_disability-value_2", " No, I do not have a disability  and have not had one in the past "),
    ("resumator-eeoc_disability-value_3", " I do not want to answer"),
]
JZ_DUP_LABELS = [("k1", "Female"), ("k2", " Female "), ("k3", "Male")]

CASES = [
    # existing test_jazzhr.py fixtures
    ("fx race ^sample group", FX_RACE, [r"^sample group"]),
    ("fx vet radio ^fictional choice$", FX_VET_RADIO, [r"^fictional choice$"]),
    ("fx ambiguous group", FX_AMBIG, [r"group"]),
    ("fx yesno ^Yes$", FX_YESNO, [r"^Yes$"]),
    ("fx yesno ^No$", FX_YESNO, [r"^No$"]),
    ("fx citizen non-citizen", FX_CITIZEN, [r"non-citizen"]),
    # gender
    ("jz gender ^Male$", JZ_GENDER, [r"^Male$"]),
    ("jz gender ^Female$", JZ_GENDER, [r"^Female$"]),
    ("jz gender ^Decline", JZ_GENDER, [r"^Decline"]),
    ("jz gender Male (unanchored)", JZ_GENDER, ["Male"]),
    ("jz gender Female (unanchored)", JZ_GENDER, ["Female"]),
    ("jz gender ^Woman$ then ^Female$", JZ_GENDER, [r"^Woman$", r"^Female$"]),
    ("jz gender-id ^Non-binary$", JZ_GENDER_ID, [r"^Non-binary$"]),
    ("jz gender-id Man (unanchored)", JZ_GENDER_ID, ["Man"]),
    # race
    ("jz race ^Black", JZ_RACE, [r"^Black"]),
    ("jz race Black (Not Hispanic) literal", JZ_RACE, ["Black or African American (Not Hispanic or Latino)"]),
    ("jz race Hispanic or Latino (unanchored)", JZ_RACE, ["Hispanic or Latino"]),
    ("jz race ^Hispanic or Latino$", JZ_RACE, [r"^Hispanic or Latino$"]),
    ("jz race Not Hispanic then ^White", JZ_RACE, [r"Not Hispanic", r"^White"]),
    ("jz race ^Two or More", JZ_RACE, [r"^Two or More"]),
    # veteran
    ("jz vet not a protected veteran", JZ_VET, [r"not a protected veteran"]),
    ("jz vet protected veteran (ambiguous)", JZ_VET, [r"protected veteran"]),
    ("jz vet protected veteran then ^I identify", JZ_VET, [r"protected veteran", r"^I identify"]),
    ("jz vet do not wish", JZ_VET, [r"do not wish"]),
    # disability
    ("jz dis ^No,", JZ_DIS, [r"^No,"]),
    ("jz dis ^Yes,", JZ_DIS, [r"^Yes,"]),
    ("jz dis disability (ambiguous)", JZ_DIS, [r"disability"]),
    ("jz dis do not want", JZ_DIS, [r"do not want"]),
    # edge cases
    ("dup labels ^Female$", JZ_DUP_LABELS, [r"^Female$"]),
    ("dup labels Female (unanchored)", JZ_DUP_LABELS, ["Female"]),
    ("empty patterns", JZ_GENDER, []),
    ("empty options", [], [r"^No$"]),
    ("no hit", JZ_GENDER, [r"^Other$"]),
]

# Every old-vs-new difference: name -> (old, new, verdict_and_reason)
DIFFS = {
    "jz gender Male (unanchored)": (
        None, "1",
        "better: regex hits Male and Female, exact-label fallback picks 'Male'"),
    "jz gender-id Man (unanchored)": (
        None, "g2",
        "better: regex hits Woman and Man, exact-label fallback picks 'Man'"),
    "jz race Black (Not Hispanic) literal": (
        None, "3",
        "better: literal parentheses fail regex, exact-label fallback matches the collapsed label"),
    "jz race Hispanic or Latino (unanchored)": (
        None, "1",
        "better: regex hits all five race options, exact-label fallback picks 'Hispanic or Latino'"),
}


class JazzOptmatch(unittest.TestCase):
    def test_old_vs_new_differences_match_table(self):
        got = {}
        for name, opts, pats in CASES:
            o = old_option(opts, pats)
            n = jz._jz_option(opts, pats)
            if o != n:
                got[name] = (o, n)
        self.assertEqual(set(got), set(DIFFS), "unexplained or missing old/new differences")
        for name, pair in got.items():
            self.assertEqual(pair, DIFFS[name][:2], name)

    def test_duplicate_normalised_label_returns_none(self):
        self.assertIsNone(jz._jz_option(JZ_DUP_LABELS, [r"^Female$"]))
        self.assertIsNone(jz._jz_option(JZ_DUP_LABELS, ["Female"]))

    def test_exec_mode_with_toolkit_global(self):
        with open(os.path.join(TK, "jazzhr.py"), encoding="utf-8") as fh:
            src = fh.read()
        ns = {"__name__": "site_test", "TOOLKIT": TK}
        exec(src, ns)
        self.assertEqual(ns["_jz_option"](JZ_GENDER_ID, ["Man"]), "g2")
        self.assertEqual(ns["_jz_option"](JZ_RACE, ["Black or African American (Not Hispanic or Latino)"]), "3")


if __name__ == "__main__":
    unittest.main()
