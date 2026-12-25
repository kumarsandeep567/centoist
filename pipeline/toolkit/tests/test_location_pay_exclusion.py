"""A remote role's pay-tier lines and its Pacific Northwest exclusion are not a 'region' LOCATION conflict.
Standard library only, no network."""
import os
import sys
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import location_hint as lh  # noqa: E402

PAY_TIERS = """Location
Fully remote in the US, though hires cannot live in Seattle, WA, Tacoma, WA, or anywhere else in the Pacific Northwest.

Pay for remote hires in Texas, Utah, or Idaho (any city): $110,000 - $140,000
Pay for remote hires in New York or New Jersey (any city): $130,000 - $160,000
"""


class PayTierAndExclusion(unittest.TestCase):
    def test_remote_pay_tiers_pass(self):
        self.assertFalse(lh.conflict("United States (Remote)", "Machine Learning Engineer 2", PAY_TIERS, data=SYNTHETIC))

    def test_exclusion_sentence_is_not_a_region(self):
        jd = "Remote role; people living in the Pacific Northwest cannot be considered, so that region is excluded."
        self.assertEqual([r for r, _ in lh.hint(jd)["regions"]], [])

    def test_plain_region_requirement_still_counts(self):
        jd = "This role is hybrid and you must be based in the Pacific Northwest."
        self.assertIn("Pacific Northwest", [r for r, _ in lh.hint(jd)["regions"]])


if __name__ == "__main__":
    unittest.main()
