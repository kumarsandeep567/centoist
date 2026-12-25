"""A configured essay phrase (settings.json essay_banned_phrases) with a long window between its two ends catches a
long subject, and nothing is banned when the setting is unset. The phrase is made up."""
import json
import os
import sys
import unittest

from profile_fixture import SETTINGS, profile_file  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from content_lint import essay_lint  # noqa: E402

PIVOT = {"pattern": r"\bnot only\b[^.!?\n]{0,160}\bbut also\b", "say": "'not only ... but also' pivot"}
phrases = profile_file("settings.json", json.dumps(dict(SETTINGS, essay_banned_phrases=[PIVOT])))
LONG = ("It was not only the weekly design reviews, the pairing sessions with the data team on schema changes, "
        "and the shared incident drills but also the chance to own a launch.")


class PhraseWindow(unittest.TestCase):
    @phrases
    def test_long_subject(self):
        self.assertTrue(any("pivot" in x for x in essay_lint(LONG)))

    @phrases
    def test_plain_sentence_passes(self):
        t = "Pairing with the data team on schema changes is where I expect to grow the fastest."
        self.assertFalse(any("pivot" in x for x in essay_lint(t)))

    @phrases
    def test_window_stops_at_a_sentence_end(self):
        self.assertFalse(any("pivot" in x for x in essay_lint("Not only that. The rest came but also later.")))

    def test_unset_bans_nothing(self):
        self.assertEqual(essay_lint(LONG), [])


if __name__ == "__main__":
    unittest.main()
