"""form_rules._pick chooses select options with optmatch.pick_option instead of its first-hit loop.

`avoid` still drops options first (now tested on the whitespace-collapsed label), and the label comes back exactly as
it appears in f["options"]. _pick serves every rule (EEO, work authorization, sponsorship, relocation, Ashby / Workday /
SuccessFactors questions), so this compares the OLD loop with the NEW pick over:

- EXISTING: every select-field (options, rule["a"], rule["avoid"]) _pick saw while the whole toolkit/tests suite ran
  (collected with load_rules blocked from the real answers file; made-up fixture values only);
- MADEUP: realistic made-up option lists (sponsorship, work authorization, relocation, Workday veteran / disability,
  Ashby / Greenhouse EEO, how-did-you-hear, padded and double-spaced labels, duplicates).

Every difference is in DIFFS with a verdict; a new difference fails. Prints nothing. Never reads the real answers.
"""
import os
import re
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.dirname(os.path.abspath(__file__))
if TK not in sys.path:
    sys.path.insert(0, TK)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import form_rules as fr  # noqa: E402

REAL_RULES = os.path.abspath(fr.RULES)


def old_pick(options, a, avoid):
    """The option branch of _pick before optmatch: first pattern with a hit, first option it hits that avoid spares."""
    av = re.compile(avoid, re.I) if avoid else None
    for pat in a:
        rx = re.compile(pat, re.I)
        hit = next((o for o in options if rx.search(o) and not (av and av.search(o))), None)
        if hit:
            return hit
    return None


def new_pick(options, a, avoid):
    rule = {"a": list(a)}
    if avoid:
        rule["avoid"] = avoid
    return fr._pick({"options": list(options), "label": "Made-up question?"}, rule)


# --- EXISTING: (options, rule['a'], rule['avoid']) seen by _pick across toolkit/tests ---
EXISTING = [
    (['Yes', 'No'], ['^No\\b'], '^Yes'),
    (['Woman', 'Man', 'Decline to self-identify'], ['^Decline'], None),
    (['Yes', 'No'], ['^No\\b'], None),
    (['Yes', 'No'], ['^Yes\\b'], None),
    (['Male', 'Decline To Self Identify'], ['^Decline'], None),
    (['No'], ['^Yes\\b'], None),
    (['Yes'], ['^No\\b'], '^Yes'),
    (['Opt Out', 'No'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Yes', 'No'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Opt In', 'Opt Out'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Opt Out', 'Opt-in'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Continue without AI', 'Continue with AI'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['No, I do not consent', 'Yes, I consent'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['I do not consent', 'I consent'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Decline', 'Yes'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (["Don't agree", 'Yes'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Yes', 'No'], [], None),
    (['English', 'Spanish'], [], None),
    (['Local', 'Statewide', 'Nationwide', 'Midwest', 'Not interested'], ['\\bcompany[- ]paid\\b'], None),
    (['Local', 'Statewide', 'Nationwide', 'Midwest', 'Not interested'], ['\\bmidwest\\b'], None),
    (['Yes, if I cover the cost', 'Yes, with a company-paid move', 'No'], ['\\bcompany[- ]paid\\b'], None),
    (['Within my state', 'Anywhere in the Midwest'], ['\\bcompany[- ]paid\\b'], None),
    (['Within my state', 'Anywhere in the Midwest'], ['\\bmidwest\\b'], None),
    (['Yes', 'No'], ['\\bcompany[- ]paid\\b'], None),
    (['Yes', 'No'], ['\\bmidwest\\b'], None),
    (['Yes, issued', 'No', 'N/A - student permit'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not required (temporary badge)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt: visitor'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A (temporary staff)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not applicable - I am a student'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A - visitor pass'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt - temporary'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A (student)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not required: temporary role'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A (student, waiver on file)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not required (waiver on file)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A - other reason'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt - other reason, temporary'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes, but opt out of AI matching', 'Yes, I consent'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Continue with review, without AI', 'Continue with AI'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Yes, do not use AI', 'Yes'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (["Yes, don't use AI", 'Yes'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Opt in to declining AI review', 'Opt In'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Yes, no AI', 'Yes'], ['^yes\\b', '\\bi consent\\b', '\\bopt[ -]?in\\b', '\\bcontinue with\\b(?!out)'], "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b"),
    (['Midwest', 'Yes, with a company-paid move'], ['\\bcompany[- ]paid\\b'], None),
    (['Yes', 'No', 'N/A - waiver, temporary'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt - waiver on file'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A - other reason, student'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not required'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A (student)'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt - temporary'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A - visitor pass'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['0-25%', '26-100%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['10-25%', '26%+'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['15-25%', '26-50%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['16-25%', 'Over 25%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['11-25%', '26%+'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['5—25%', '26%+'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['Yes', 'No', 'Not applicable'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'N/A'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'NA'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Exempt'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No', 'Not required for my role'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['Yes', 'No'], ['not applicable', '\\bn/?a\\b', 'exempt', 'not required'], '^(?!.*(waiver|other reason)).*(student|temporary|visitor)'),
    (['0%', 'Up to 25%', 'Up to 50%', '75%+'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['0-25%', '26-50%', '51-75%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['0 - 10%', '11 – 25%', '26%+'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['5% to 25%', 'Over 25%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['20-25%', '25-100%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['Never', 'Occasionally', 'Often'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['25-50%', '50-100%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['0-10%', 'Over 50%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['21-40%', '41-60%'], ['\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%', '\\bup to 25\\s*%', '^occasionally\\b'], None),
    (['Yes', 'No, but I am willing to relocate', 'No'], ['^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)'], None),
    (['Yes', 'No'], ['^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)'], None),
    (['Yes', 'No'], ['^yes\\b(?!.*(but|not))', '^yes'], None),
    (['3.6', '3.4', '3.8'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.39', '3.40', '3.41'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.39', '3.41'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.0-3.29', '3.3-4.0'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.0-3.40', '3.40-4.0'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.0-3.4', '3.4-4.0'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['3.405', '3.9'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
    (['Yes', 'No'], ['^No'], None),
    (['Yes', 'No'], ['^No\\b', 'not (now or in the future )?(require|need)', 'do not (require|need)'], '^Yes'),
    (['Decline to answer', 'Woman'], ['^Decline'], None),
    (['Yes, I need sponsorship (No current visa)', 'No'], ['No'], '^Yes'),
    (['I require sponsorship', 'No'], ['^No', 'require'], None),
    (['Yes, I will require sponsorship', 'No, I will not require sponsorship'], ['^No\\b', 'not (now or in the future )?(require|need)', 'do not (require|need)'], '^Yes'),
    (['I need a sponsor', 'I do not need a sponsor'], ['^No\\b', 'not (now or in the future )?(require|need)', 'do not (require|need)'], '^Yes'),
    (['Opt in', 'Opt out'], ['^Yes\\b'], None),
    (['Yes', 'No'], ['^Yes'], None),
    (['Maybe'], ['^Yes', '^No'], None),
    (['Yes', 'No'], ['^Nope$'], None),
    (['LinkedIn', 'Company website', 'Other'], ['LinkedIn'], None),
    (['LinkedIn', 'Company website', 'Other'], ['Company website', '^Other'], None),
    (['$70-85K', '$85-100K'], ['^\\$85'], None),
    (['Yes', 'No'], ['^No$'], None),
    (['Yes', 'No'], ['^Yes$'], None),
    (['yes!', 'no but I am willing to move (from within the US)', 'no and I am not prepared to move'], ['^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)'], 'not prepared'),
    (['Yes', 'No'], ['^yes\\b(?!.*(but|not))', '^yes'], '\\bnot\\b|relocat|willing to move'),
    (['yes!', 'no but I am willing to move (from within the US)', 'no and I am not prepared to move'], ['^yes\\b(?!.*(but|not))', '^yes'], '\\bnot\\b|relocat|willing to move'),
    (['Yes (currently require sponsorship or Visa)', 'Yes (will likely require sponsorship or Visa in the future)', 'No (will never require sponsorship or Visa in the future)'], ['^No\\b'], None),
    (['No'], ['^Yes'], None),
]

# --- MADEUP: realistic made-up option lists ---
SPONSOR_A = ["^No\\b", "not (now or in the future )?(require|need)", "do not (require|need)"]
MADEUP = [
    # sponsorship
    (["Yes", "No"], SPONSOR_A, "^Yes"),
    (["Yes, I will require sponsorship", "No, I will not require sponsorship"], SPONSOR_A, "^Yes"),
    (["Yes", "No", "Yes, I will require sponsorship", "No, I will not require sponsorship"], SPONSOR_A, "^Yes"),
    ([" Yes", " No"], SPONSOR_A, "^Yes"),
    (["  Yes ", "No,  I will not  require sponsorship"], SPONSOR_A, "^Yes"),
    (["Yes", "No", "Not now, but in the future"], SPONSOR_A, "^Yes"),
    (["Yes", "No", "No - I am a U.S. citizen or permanent resident"], SPONSOR_A, "^Yes"),
    # work authorization
    (["Yes", "No"], ["^Yes\\b"], None),
    ([" Yes", "No"], ["^Yes\\b"], None),
    (["Yes, I am authorized to work in the US", "No, I am not authorized"], ["^Yes\\b"], None),
    (["Yes", "No"], ["^Yes$"], None),
    ([" Yes ", " No "], ["^Yes$"], None),
    (["Select...", "Yes", "No"], ["^No$"], None),
    # relocation / residence
    (["Yes", "No", "No, but I am willing to relocate"], ["^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)"], None),
    (["Yes", "No", "No, but I am willing to relocate"], ["^No\\b"], None),
    (["Yes", "Yes, I am willing to relocate", "No"], ["^yes\\b(?!.*(but|not))", "^yes"], "\\bnot\\b|relocat|willing to move"),
    # Workday veteran / disability / self-ID
    (["I am not a protected veteran", "I identify as one or more of the classifications of protected veteran",
      "I do not wish to self-identify"], ["^I identify as one or more"], None),
    (["I am not a protected veteran", "I identify as one or more of the classifications of protected veteran",
      "I do not wish to self-identify"], ["^I am not"], None),
    (["I am not a protected veteran", "I identify as one or more of the classifications of protected veteran",
      "I do not wish to self-identify"], ["veteran"], None),
    (["Yes, I have a disability (or previously had a disability)",
      "No, I do not have a disability and have not had one in the past", "I do not want to answer"], ["^Yes\\b"], None),
    (["Yes, I have a disability (or previously had a disability)",
      "No, I do not have a disability and have not had one in the past", "I do not want to answer"], ["do not want", "^No\\b"], None),
    # Ashby / Greenhouse EEO
    (["Male", "Female", "Non-binary", "Decline to self-identify"], ["^Non-binary$"], None),
    ([" Male", " Female", "Decline to self-identify"], ["^Female$"], None),
    (["Male", "Female", "Decline to self-identify"], ["Male"], None),
    (["Man", "Woman", "Non-binary", "I don't wish to answer"], ["^Woman\\b", "^Female$"], None),
    (["Hispanic or Latino", "White (Not Hispanic or Latino)", "Black or African American (Not Hispanic or Latino)",
      "Asian (Not Hispanic or Latino)", "Two or More Races (Not Hispanic or Latino)", "Decline To Self Identify"],
     ["^Two or More"], None),
    (["Hispanic or Latino", "White (Not Hispanic or Latino)", "Asian (Not Hispanic or Latino)", "Decline To Self Identify"],
     ["White (Not Hispanic or Latino)"], None),
    (["Pacific Islander", "Native Hawaiian or Other Pacific Islander", "Other Pacific Islander", "Prefer not to say"],
     ["Pacific Islander"], None),
    (["Yes", "No", "Decline to self-identify"], ["^No\\b"], None),
    (["Decline to self-identify", "Decline To Self Identify"], ["^Decline"], None),
    (["I don't wish to answer", "I do not wish to answer"], ["wish to answer"], None),
    # how did you hear
    (["LinkedIn", "LinkedIn Job Posting", "Company website", "Other"], ["LinkedIn"], None),
    (["LinkedIn Ads", "LinkedIn Jobs", "Indeed"], ["LinkedIn"], None),
    (["Job board", "Company website", "Other"], ["LinkedIn", "^Other"], None),
    # double spaces / leading spaces / duplicates
    (["No  , I do not", "Yes"], ["^No ,"], None),
    (["  No", "Yes"], ["^No\\b"], "^Yes"),
    (["No", "No"], ["^No\\b"], None),
    (['3.4', '3.4-4.0'], ['^\\s*3\\.40\\b', '^\\s*3\\.4(?![\\d])'], None),
]

# name -> (old, new, verdict). Keys: ("EX"|"MU", index).
DIFFS = {
    ("MU", 3): (None, " No", "better: padded ' No' now matches '^No\\b' (old left the sponsorship select blank)"),
    ("MU", 8): (None, " Yes", "better: padded ' Yes' matches '^Yes\\b'"),
    ("MU", 11): (None, " Yes ", "better: padded ' Yes ' matches '^Yes$'"),
    ("MU", 18): ("I am not a protected veteran", None,
                 "safer: a bare 'veteran' answer hits all three veteran options; old was right only by list order "
                 "(not a realistic answer pattern)"),
    ("MU", 22): (None, " Female", "better: padded ' Female' matches '^Female$'"),
    ("MU", 26): (None, "White (Not Hispanic or Latino)",
                 "better: parentheses break the regex; the exact-label fallback picks the option it spells out"),
    ("MU", 29): ("Decline to self-identify", None,
                 "slightly worse, rare: two decline wordings in one list (labels differ by a hyphen), both right; "
                 "new leaves it to the next rule / the user"),
    ("MU", 30): ("I don't wish to answer", None,
                 "slightly worse, rare: same as above (don't / do not); both right, new leaves it blank"),
    ("MU", 32): ("LinkedIn Ads", None, "safer: 'LinkedIn' hits two LinkedIn sources; old took whichever came first"),
    ("MU", 34): (None, "No  , I do not", "better: double space collapsed before matching"),
    ("MU", 35): (None, "  No", "better: padded '  No' matches '^No\\b'; avoid ^Yes still drops Yes"),
}


class OldVsNew(unittest.TestCase):
    def setUp(self):
        # _pick never loads rules; guard anyway so nothing here can read the real answers file
        orig = fr.load_rules

        def guarded(path=fr.RULES):
            if os.path.abspath(path) == REAL_RULES:
                raise AssertionError("test tried to read the real answers file")
            return orig(path)
        fr.load_rules = guarded
        self.addCleanup(setattr, fr, "load_rules", orig)

    def test_differences_are_the_known_ones(self):
        got = {}
        for tag, cases in (("EX", EXISTING), ("MU", MADEUP)):
            for i, (opts, a, avoid) in enumerate(cases):
                o, n = old_pick(opts, a, avoid), new_pick(opts, a, avoid)
                if o != n:
                    got[(tag, i)] = (o, n)
        self.assertEqual(set(got), set(DIFFS), "unexplained or missing old/new differences")
        for k, pair in got.items():
            self.assertEqual(pair, DIFFS[k][:2], k)

    def test_existing_cases_unchanged(self):
        self.assertEqual(len(EXISTING), 104)
        self.assertFalse([k for k in DIFFS if k[0] == "EX"])

    def test_tie_break_cases(self):
        # several hits: the one full-match hit wins (an earlier version left these blank)
        self.assertEqual(new_pick(["Yes", "No", "No - I am a U.S. citizen or permanent resident"], SPONSOR_A, "^Yes"), "No")
        self.assertEqual(new_pick(["Yes", "No", "No, but I am willing to relocate"], ["^No\\b"], None), "No")
        self.assertEqual(new_pick(["3.4", "3.4-4.0"], ["^\\s*3\\.40\\b", "^\\s*3\\.4(?![\\d])"], None), "3.4")
        self.assertEqual(new_pick(["Yes", "No", "Yes, I will require sponsorship", "No, I will not require sponsorship"],
                                  SPONSOR_A, "^Yes"), "No")
        # duplicate labels: the first, as written
        self.assertEqual(new_pick(["No", " No "], ["^No\\b"], None), "No")

    def test_label_returned_as_written_and_avoid_on_normalised_label(self):
        self.assertEqual(new_pick(["  Yes ", "No,  I will not  require sponsorship"], SPONSOR_A, "^Yes"),
                         "No,  I will not  require sponsorship")
        # avoid '^Yes' now also drops a padded ' Yes' (old tested the raw label and let it through)
        self.assertIsNone(new_pick([" Yes", "Maybe"], ["yes"], "^Yes"))
        self.assertEqual(old_pick([" Yes", "Maybe"], ["yes"], "^Yes"), " Yes")

    def test_other_branches_untouched(self):
        self.assertEqual(fr._pick({"options": [], "label": "Start date?"}, {"text": "Immediately"}), "Immediately")
        self.assertEqual(fr._pick({"options": [], "label": "Sponsorship type? If no, please type N/A"}, {"text": "No"}), "N/A")
        self.assertIsNone(fr._pick({"options": ["Yes", "No"], "label": "q"}, {"a": ["^Maybe$"]}))


class ExistingFormRulesTests(unittest.TestCase):
    def test_form_rules_suite_still_passes(self):
        suite = unittest.defaultTestLoader.discover(TESTS, pattern="test_form_rules.py", top_level_dir=TESTS)
        with open(os.devnull, "w") as devnull:
            res = unittest.TextTestRunner(stream=devnull, verbosity=0, warnings="ignore").run(suite)
        self.assertGreater(res.testsRun, 0)
        self.assertTrue(res.wasSuccessful(), [t.id() for t, _ in res.failures + res.errors])


if __name__ == "__main__":
    unittest.main()
