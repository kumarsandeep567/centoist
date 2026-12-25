"""Unrestricted-authorization questions: the gate accepts only the answer the profile's rules give. A plain
'authorized to work without any restrictions?' follows the general authorization rule; a visa-context or
'indefinite basis' wording gets its own profile rule (time-limited authorization answers No there)."""
import builtins
import copy
import os
import sys
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC, use_profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import gate as g  # noqa: E402

UNRESTRICTED = "Do you have the unrestricted legal authorization to work in the country for which you are applying?"
VISA = "Can you work in the U.S. without restriction, meaning your status is not dependent on a visa?"
INDEF = "Are you legally authorized to work in the United States on an indefinite basis?"
INDEF_SP = "Are you authorized to work in the US indefinitely without sponsorship?"
PLAIN = "Are you legally authorized to work in the United States without any restrictions?"

# a candidate whose authorization is time-limited: visa-context / indefinite wording answers No
LIMITED_RX = r"unrestricted|indefinite|not dependent on a visa"
TIME_LIMITED = copy.deepcopy(SYNTHETIC)
for _r in TIME_LIMITED["rules"]:       # the general rules leave these wordings to the rule below
    _r["not"] = "|".join(filter(None, (_r.get("not"), LIMITED_RX)))
TIME_LIMITED["rules"].insert(0, {"q": LIMITED_RX, "a": [r"^no\b"], "text": "No",
                                 "src": "profile: time-limited authorization"})


def auth(q, a):
    data = {"qa": [{"q": q, "a": a, "k": "select"}], "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
    return [f for f in g.gate_check({}, "", "", data, company="X", drafts=[])[0] if f.startswith("AUTH")]


class UnrestrictedAuthGate(unittest.TestCase):
    def setUp(self):
        use_profile(self, TIME_LIMITED)

    def test_visa_context_no_passes(self):
        for q in (UNRESTRICTED, VISA, INDEF, INDEF_SP):
            self.assertEqual(auth(q, "No"), [], q)

    def test_visa_context_yes_fails(self):
        for q in (UNRESTRICTED, VISA, INDEF, INDEF_SP):
            self.assertTrue(auth(q, "Yes"), q)

    def test_plain_wording_stays_yes(self):
        self.assertEqual(auth(PLAIN, "Yes"), [])
        self.assertTrue(auth(PLAIN, "No"))

    def test_plain_authorized_unchanged(self):
        self.assertEqual(auth("Are you legally authorized to work in the United States?", "Yes"), [])
        self.assertTrue(auth("Are you legally authorized to work in the United States?", "No"))

    def test_without_a_matching_rule_every_answer_is_held(self):
        use_profile(self, dict(SYNTHETIC, rules=[]))
        for a in ("Yes", "No"):
            self.assertTrue(auth(INDEF, a), a)


if __name__ == "__main__":
    unittest.main()
