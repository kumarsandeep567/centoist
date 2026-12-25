"""Residence questions in the form filler: "Are you based in X?" is Yes only when X is the profile's location;
any other city is held for the user, on remote and on-site roles alike. Made-up profile; no file is read."""
import copy
import os
import sys
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import form_rules as fr  # noqa: E402

DEFAULT = {"q": "(located|based|living|residing|live|reside) (in|within|near)",
           "a": ["^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)"], "avoid": "not prepared",
           "onsite": "ask", "src": "default"}
D = dict(copy.deepcopy(SYNTHETIC), rules=[DEFAULT])
MOVE = ["yes!", "no but I am willing to move (from within the US)", "no and I am not prepared to move"]


def ans(loc, label, options, data=D):
    fr.set_job(loc, rules=data)
    try:
        return fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select", "required": True,
                          "options": list(options)}, data, "X", False)[:2]
    finally:
        fr.set_job("", rules=data)


class ResidenceTest(unittest.TestCase):
    def test_profile_city_is_yes(self):
        self.assertEqual(ans("Springfield, IL (On-site)", "Are you based in Springfield?", ["Yes", "No"]),
                         ("auto", "Yes"))
        self.assertEqual(ans("Remote", "Do you currently live in Illinois?", ["Yes", "No"]), ("auto", "Yes"))

    def test_job_city_is_never_assumed(self):
        # the job's own city is not the applicant's: held, never Yes and never the relocation fallback
        self.assertEqual(ans("Chicago, IL (Hybrid)", "Are you currently located in Chicago?", ["Yes", "No"]),
                         ("ask", None))
        self.assertEqual(ans("San Francisco, CA (On-site)", "Are you based in SF?", MOVE), ("ask", None))

    def test_different_city_than_job_asks(self):
        self.assertEqual(ans("Chicago, IL (Hybrid)", "Are you based in SF?", MOVE), ("ask", None))

    def test_remote_role_asks_too(self):
        self.assertEqual(ans("San Francisco, CA (Remote)", "Are you based in SF?", MOVE), ("ask", None))

    def test_negative_question_asks(self):
        self.assertEqual(ans("Remote", "Do you live outside of Illinois?", ["Yes", "No"])[0], "ask")

    def test_no_profile_location_asks(self):
        bare = dict(D, profile={}, address={})
        self.assertEqual(ans("Springfield, IL", "Are you based in Springfield?", ["Yes", "No"], bare), ("ask", None))


if __name__ == "__main__":
    unittest.main()
