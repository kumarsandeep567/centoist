"""greenhouse._gh_eeo picks EEO options with optmatch.pick_option instead of its own first-hit loop.

Runs the OLD loop and the NEW pick over every EEO-shaped option list in the existing toolkit/tests fixtures and over
realistic Greenhouse EEOC lists, with made-up answer patterns shaped like real ones (lists of regexes, some anchored).
Every case where they differ is listed in DIFFS with the reason the new pick is right; a new difference fails the test.
Set GH_EEO_DIFF=1 to print the comparison table (made-up patterns only; never run this on the real answers file).
"""
import json
import os
import re
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
from optmatch import pick_option  # noqa: E402


def old_pick(opts, pats):
    """The loop _gh_eeo used before (first pattern with any hit, first option it hits)."""
    return next((o for p in pats for o in opts if re.search(p, o, re.I)), None)


def site_ns():
    """greenhouse.py exec'd the way core.load() does it (no __file__, TOOLKIT in globals), browser helpers stubbed."""
    with open(os.path.join(TK, "greenhouse.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "site_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("js", "wait", "press_key", "type_text", "type_into", "click_expr", "click_at_xy", "open_tab"):
        ns[n] = lambda *a, **k: None
    exec(src, ns)
    return ns


NEW = site_ns()["_gh_eeo_pick"]

# --- option lists ------------------------------------------------------------------------------------------------
# Greenhouse's standard EEOC selects (gender, hispanic_ethnicity, race, veteran_status, disability_status), as
# opts_visible() reads them (innerText.trim()).
GH_GENDER = ["Male", "Female", "Decline To Self Identify"]
GH_HISP = ["Yes", "No", "Decline To Self Identify"]
GH_RACE = ["American Indian or Alaskan Native", "Asian", "Black or African American", "Hispanic or Latino", "White",
           "Native Hawaiian or Other Pacific Islander", "Two or More Races", "Decline To Self Identify"]
GH_VET = ["I am a veteran", "I am not a veteran", "Decline To Self Identify"]
GH_VET2 = ["I identify as one or more of the classifications of protected veteran", "I am not a protected veteran",
           "I don't wish to answer"]
GH_DIS = ["Yes, I have a disability, or have had one in the past",
          "No, I do not have a disability and have not had one in the past", "I do not want to answer"]
# custom demographic selects some boards add next to EEOC (gender identity, race with parenthetical)
GH_GENDER_ID = ["Man", "Woman", "Non-binary", "Prefer to self-describe", "I prefer not to answer"]
GH_RACE_PAREN = ["White (Not Hispanic or Latino)", "Asian (Not Hispanic or Latino)",
                 "Black or African American (Not Hispanic or Latino)", "Hispanic or Latino",
                 "Two or More Races (Not Hispanic or Latino)", "Decline to self-identify"]
# inner whitespace as a rendered label can carry it (trim() keeps inner runs)
GH_VET_SPACED = ["I am a protected  veteran", "I am not a  protected veteran", "Decline To Self Identify"]

# from existing fixtures in toolkit/tests
FX_AM_GENDER = ["Male", "Decline To Self Identify"]                          # test_answer_mapping.py:63
FX_AM_GENDER2 = ["Woman", "Man", "Decline to self-identify"]                 # test_answer_mapping.py:230
FX_FR_GENDER = ["Decline to answer", "Woman"]                                # test_form_rules.py:610
FX_JV_GENDER = ["Male", "Female", "Decline to Self Identify"]                # test_jobvite.py:51
FX_JV_HISP = ["Yes", "No", "Decline to Self Identify"]                       # test_jobvite.py:52
FX_JV_RACE = [                                                               # test_jobvite.py:21
    "White - A person having origins in any of the original peoples of Europe, the Middle East, or North Africa (Not Hispanic or Latino)",
    "Black or African American - A person having origins in any of the Black racial groups of Africa (Not Hispanic or Latino)",
    "Asian - A person having origins in any of the original peoples of the Far East, Southeast Asia, or the Indian subcontinent (Not Hispanic or Latino)",
    "Two or More Races - All persons who identify with more than one of the above races (Not Hispanic or Latino)",
    "Decline to Self Identify"]
FX_JV_VET = ["I IDENTIFY AS ONE OR MORE OF THE CLASSIFICATIONS OF PROTECTED VETERAN LISTED ABOVE.",   # :27
             "I AM NOT A PROTECTED VETERAN", "DECLINE SELF-IDENTIFICATION"]
FX_JZ_RACE = ["Another", "Sample  Group"]                                     # test_jazzhr.py:77 (trimmed)
FX_JZ_VET = ["Other", "FICTIONAL  choice"]                                   # test_jazzhr.py:79 (trimmed)
FX_OM_GENDER = ["Male", "Female", "Non-binary", "I don't wish to answer"]    # test_optmatch.py:12 (trimmed)

# --- cases: (name, options, made-up patterns) --------------------------------------------------------------------
CASES = [
    # fixture patterns as the fixtures use them
    ("am gender ^Decline", FX_AM_GENDER, [r"^Decline"]),
    ("fr gender ^Decline", FX_FR_GENDER, [r"^Decline"]),
    ("jv gender ^Decline", FX_JV_GENDER, [r"^Decline"]),
    ("jv hisp ^No$", FX_JV_HISP, [r"^No$"]),
    ("jv race ^Two or More", FX_JV_RACE, [r"^Two or More"]),
    ("jv vet NOT A PROTECTED", FX_JV_VET, [r"NOT A PROTECTED"]),
    ("jz race ^sample group", FX_JZ_RACE, [r"^sample group"]),
    ("jz vet ^fictional choice$", FX_JZ_VET, [r"^fictional choice$"]),
    ("om gender ^Non-binary$", FX_OM_GENDER, [r"^Non-binary$"]),
    ("am2 gender ^Woman$", FX_AM_GENDER2, [r"^Woman$", r"^Female$"]),
    # gender
    ("gh gender ^Male$", GH_GENDER, [r"^Male$"]),
    ("gh gender ^Female$", GH_GENDER, [r"^Female$"]),
    ("gh gender ^Decline", GH_GENDER, [r"^Decline"]),
    ("gh gender male (unanchored)", GH_GENDER, [r"male"]),
    ("gh gender ^Woman$|^Female$ list", GH_GENDER, [r"^Woman$", r"^Female$"]),
    ("gh gender-id ^Nonbinary$ then ^Non-binary$", GH_GENDER_ID, [r"^Nonbinary$", r"^Non-binary$"]),
    ("gh gender-id binary (unanchored)", GH_GENDER_ID, [r"binary"]),
    ("fx2 gender man (unanchored, Woman listed first)", FX_AM_GENDER2, [r"man"]),
    ("gh gender-id prefer not|decline", GH_GENDER_ID, [r"prefer not|decline"]),
    ("jv gender Female (plain string list)", FX_JV_GENDER, ["Female"]),
    # hispanic
    ("gh hisp ^No$", GH_HISP, [r"^No$"]),
    ("gh hisp ^No", GH_HISP, [r"^No"]),
    ("gh hisp yes (unanchored)", GH_HISP, [r"yes"]),
    ("gh hisp ^Yes$", GH_HISP, [r"^Yes$"]),
    ("gh hisp decline", GH_HISP, [r"decline"]),
    # race
    ("gh race ^Asian$", GH_RACE, [r"^Asian$"]),
    ("gh race ^American Indian", GH_RACE, [r"^American Indian"]),
    ("gh race pacific islander (unanchored)", GH_RACE, [r"pacific islander"]),
    ("gh race ^White", GH_RACE, [r"^White"]),
    ("gh race two or more", GH_RACE, [r"two or more"]),
    ("gh race ^Black", GH_RACE, [r"^Black"]),
    ("gh race-paren ^Black", GH_RACE_PAREN, [r"^Black"]),
    ("gh race-paren black (not hispanic) literal", GH_RACE_PAREN, [r"Black or African American (Not Hispanic or Latino)"]),
    ("gh race-paren hispanic or latino", GH_RACE_PAREN, [r"Hispanic or Latino"]),
    ("gh race-paren ^Hispanic or Latino$", GH_RACE_PAREN, [r"^Hispanic or Latino$"]),
    ("jv race ^White", FX_JV_RACE, [r"^White"]),
    ("jv race not hispanic, then ^Black", FX_JV_RACE, [r"Not Hispanic", r"^Black"]),
    # veteran
    ("gh vet ^I am a veteran$", GH_VET, [r"^I am a veteran$"]),
    ("gh vet ^I am not", GH_VET, [r"^I am not"]),
    ("gh vet veteran (unanchored)", GH_VET, [r"veteran"]),
    ("gh vet2 ^I identify", GH_VET2, [r"^I identify"]),
    ("gh vet2 protected veteran", GH_VET2, [r"protected veteran"]),
    ("gh vet2 protected veteran, then wish to answer", GH_VET2, [r"protected veteran", r"wish to answer"]),
    ("gh vet-spaced ^I am a protected veteran$", GH_VET_SPACED, [r"^I am a protected veteran$"]),
    ("jv vet ^DECLINE", FX_JV_VET, [r"^DECLINE"]),
    # disability
    ("gh dis ^No", GH_DIS, [r"^No"]),
    ("gh dis ^Yes,", GH_DIS, [r"^Yes,"]),
    ("gh dis have had one in the past", GH_DIS, [r"have had one in the past"]),
    ("gh dis not (unanchored)", GH_DIS, [r"not"]),
    ("gh dis disability (unanchored)", GH_DIS, [r"disability"]),
    ("gh dis ^Yes$ fails, then ^Yes,", GH_DIS, [r"^Yes$", r"^Yes,"]),
    ("gh dis do not want", GH_DIS, [r"do not want"]),
    # misses
    ("gh gender no hit", GH_GENDER, [r"^Other$"]),
    ("gh race empty list", GH_RACE, []),
    ("no options", [], [r"^No$"]),
]

# Every case where the old loop and the new pick differ, with why the new pick is right. Values are (old, new).
DIFFS = {
    "jz race ^sample group": (None, "Sample  Group",
                              "the label has a double inner space; optmatch collapses whitespace, so the anchored "
                              "answer matches its option (the old loop left the field blank)"),
    "jz vet ^fictional choice$": (None, "FICTIONAL  choice", "same: inner double space collapsed before matching"),
    "gh vet-spaced ^I am a protected veteran$": (None, "I am a protected  veteran",
                                                 "same: inner double space collapsed before matching"),
    "fx2 gender man (unanchored, Woman listed first)": ("Woman", "Man",
                                                         "'man' hits both 'Woman' and 'Man'; the old loop took the "
                                                         "first on the page (Woman, the wrong gender). New: two hits "
                                                         "are inconclusive, then the exact label 'Man' wins"),
    "gh race-paren black (not hispanic) literal": (None, "Black or African American (Not Hispanic or Latino)",
                                                   "the parentheses are a regex group, so the pattern matches no "
                                                   "label; the exact-label fallback picks the option it spells out"),
    "gh race-paren hispanic or latino": ("White (Not Hispanic or Latino)", "Hispanic or Latino",
                                         "unanchored 'Hispanic or Latino' hits all five labels; the old loop took "
                                         "the first (White, the wrong race). New: several hits, then the exact label "
                                         "equals 'Hispanic or Latino'"),
    "jv race not hispanic, then ^Black": (FX_JV_RACE[0], FX_JV_RACE[1],
                                          "'Not Hispanic' hits four labels and the old loop took White; new skips the "
                                          "inconclusive alternative and '^Black' picks the one Black label"),
    "gh vet veteran (unanchored)": ("I am a veteran", None,
                                    "'veteran' hits both 'I am a veteran' and 'I am not a veteran'; old picked "
                                    "'I am a veteran' (a wrong veteran claim). New leaves it blank and reports it"),
    "gh vet2 protected veteran": (GH_VET2[0], None,
                                  "hits both the protected-veteran and the not-protected option; old claimed "
                                  "protected-veteran status. New: inconclusive, blank"),
    "gh vet2 protected veteran, then wish to answer": (GH_VET2[0], GH_VET2[2],
                                                       "first alternative is ambiguous (2 hits), so the second, "
                                                       "'wish to answer' (decline), decides; old stopped at the "
                                                       "ambiguous first one and claimed protected-veteran status"),
    "gh dis not (unanchored)": (GH_DIS[1], None,
                                "'not' hits the No option and 'I do not want to answer'; old was right only because "
                                "No is listed first. New: inconclusive, left blank and reported (safe side, EEO is "
                                "optional); real answers are anchored, so this shape should not occur"),
    "gh dis disability (unanchored)": (GH_DIS[0], None,
                                       "'disability' hits both Yes and No; old picked Yes (a wrong disability "
                                       "claim). New: blank"),
}


def compare():
    rows = []
    for name, opts, pats in CASES:
        rows.append((name, old_pick(opts, pats), NEW(opts, pats)))
    return rows


class OldVsNew(unittest.TestCase):
    def test_differences_are_the_known_ones(self):
        rows = compare()
        if os.environ.get("GH_EEO_DIFF"):
            for name, o, n in rows:
                print("%-48s %s  old=%r  new=%r" % (name, "DIFF" if o != n else "same", o, n))
        got = {name: (o, n) for name, o, n in rows if o != n}
        self.assertEqual(set(got), set(DIFFS), "unexplained or missing old/new differences")
        for name, (o, n) in got.items():
            self.assertEqual((o, n), DIFFS[name][:2], name)

    def test_agrees_on_every_anchored_fixture_case(self):
        for name, opts, pats in CASES:
            if pats and all(p.startswith("^") and p.endswith("$") for p in pats) and name not in DIFFS:
                self.assertEqual(old_pick(opts, pats), NEW(opts, pats), name)

    def test_returns_label_as_read(self):
        # gcombo is called with the visible label, not the normalized one
        self.assertEqual(NEW(["I am a protected  veteran", "Other"], [r"protected veteran"]), "I am a protected  veteran")


class GhEeoWiring(unittest.TestCase):
    def run_eeo(self, opts, pats):
        ns = site_ns()
        picked = []
        ns.update(js=lambda expr, *a, **k: True if expr.startswith("!!document.getElementById") else "",
                  opts_visible=lambda: list(opts),
                  gcombo=lambda id_, typed, want, exact=True: picked.append((id_, want)) or want)
        errs = []
        ns["_gh_eeo"]({"gender": pats}, errs)
        return picked, errs

    def test_uses_optmatch(self):
        picked, errs = self.run_eeo(GH_VET2, [r"protected veteran", r"wish to answer"])
        self.assertEqual(picked, [("gender", GH_VET2[2])])
        self.assertEqual(errs, [])

    def test_miss_does_not_quote_patterns(self):
        picked, errs = self.run_eeo(GH_GENDER, [r"^Secret-pattern-xyz$"])
        self.assertEqual(picked, [])
        self.assertEqual(len(errs), 1)
        self.assertNotIn("Secret-pattern-xyz", errs[0])
        self.assertIn("1 patterns", errs[0])


if __name__ == "__main__":
    unittest.main()
