"""location_hint: an advisory when a posting's location differs from the profile; it never suggests an answer.
Standard library only; the profile is passed in, so no file is read."""
import copy
import os
import sys
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import location_hint as lh  # noqa: E402

D = SYNTHETIC      # lives in Springfield, IL, United States


class MatchesTests(unittest.TestCase):
    def test_profile_places_match(self):
        for place in ("Springfield", "Springfield, IL", "Springfield, Illinois", "IL", "Illinois",
                      "United States", "USA", "Illinois, United States"):
            self.assertTrue(lh.matches(place, D), place)

    def test_other_places_do_not_match(self):
        for place in ("Chicago", "Springfield, MO", "Texas", "", "Canada"):
            self.assertFalse(lh.matches(place, D), place)


class HintTests(unittest.TestCase):
    def test_residence_restrictions(self):
        h = lh.hint("Hires must reside in Texas, Florida or Georgia for tax reasons.")
        self.assertEqual(sorted(h["states"]), ["FL", "GA", "TX"])
        self.assertEqual(lh.hint("You must be located in Portland, OR.")["cities"], ["Portland, OR"])
        self.assertEqual([r for r, _ in lh.hint("Must be based in the Bay Area.")["regions"]], ["Bay Area"])

    def test_office_lists_are_not_restrictions(self):
        self.assertEqual(lh.hint("Remote. Offices in Springfield, IL and Denver, CO."),
                         {"regions": [], "states": [], "cities": []})


class ConflictTests(unittest.TestCase):
    def C(self, *a, **k):
        return lh.conflict(*a, data=D, **k)

    def test_city_outside_the_profile_is_an_advisory(self):
        why = self.C("Fresno, CA (On-site)", "Solutions Engineer")
        self.assertIn("differs from your profile", why)

    def test_profile_city_and_country_are_fine(self):
        self.assertEqual(self.C("Springfield, IL (Hybrid)", "SWE"), "")
        self.assertEqual(self.C("United States", "Backend Engineer", "Fully remote across the US."), "")
        self.assertEqual(self.C("Remote", "SWE", "Remote role."), "")

    def test_state_list_without_the_profile_state(self):
        self.assertTrue(self.C("US", "SWE", "Hires must reside in Texas or Florida for tax reasons."))
        self.assertEqual(self.C("US", "SWE", "Must reside in the following states: Illinois, New York."), "")

    def test_page_text_never_counts(self):
        # a form page lists office dropdowns and the applicant's own address: never a restriction
        self.assertEqual(self.C("United States", "SWE", "Remote role.", page="Springfield, IL | Denver, CO"), "")

    def test_no_profile_location_gives_nothing(self):
        bare = copy.deepcopy(D)
        bare["address"], bare["profile"] = {}, {"email": "alex.rivera@example.com"}
        self.assertEqual(lh.conflict("Fresno, CA", "SWE", data=bare), "")

    def test_advisory_never_names_an_answer(self):
        why = self.C("US", "SWE", "Must be based in the Bay Area.")
        self.assertNotIn("Springfield", why)
        self.assertNotIn("experiment", why)


if __name__ == "__main__":
    unittest.main()
