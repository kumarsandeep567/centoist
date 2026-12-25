"""toolkit/gmail.py pure helpers: which code / link a verification email yields (no browser)."""
import os
import sys
import unittest

from profile_fixture import profile_answers

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gmail as gm  # noqa: E402


class TestPickCode(unittest.TestCase):

    def test_code_line_wins_over_words(self):
        # a loose "8 chars" regex grabs a word; only a code-shaped line with a digit counts
        body = "Hello Alex,\nCopy and paste this code\nVerified\nAB12CD34\nThanks,\nGreenhouse"
        self.assertEqual(gm.pick_code(body), "AB12CD34")

    def test_last_code_line_is_taken(self):
        self.assertEqual(gm.pick_code("123456\nold code above\n654321"), "654321")

    def test_words_and_empty_bodies_give_none(self):
        self.assertIsNone(gm.pick_code("Welcome\nPassword\nCareers"))
        self.assertIsNone(gm.pick_code(""))

    def test_custom_shape(self):
        # an ATS that says "you will receive a 6-digit code"
        body = "Your sign-in code\n12345678\n246810\nIt expires in 10 minutes"
        self.assertEqual(gm.pick_code(body, r"^\s*(\d{6})\s*$"), "246810")

    def test_oracle_identity_sentence(self):
        body = ("We need you to confirm your identity for the job Software Engineer - 10001.\n\n"
                "Confirm your identity using this code: 246810.\n\nThe code expires in 30 minutes.")
        self.assertEqual(gm.pick_code(body), "246810")


class TestPickLink(unittest.TestCase):

    LINKS = [("Unsubscribe", "https://jobs.example.com/unsubscribe?x=1"),
             ("Privacy Notice", "https://www.example.com/privacy"),
             ("Validate my email", "https://jobs.example.com/en_US/externaljobs/Validate?token=abc"),
             ("Help", "https://support.example.com/help")]

    def test_validation_link_by_text(self):
        self.assertEqual(gm.pick_link(self.LINKS, r"validat|verif"),
                         "https://jobs.example.com/en_US/externaljobs/Validate?token=abc")

    def test_host_filter_and_skips(self):
        self.assertIsNone(gm.pick_link(self.LINKS, r"validat", host_rx=r"workday"))
        self.assertIsNone(gm.pick_link([("Unsubscribe", "https://x.com/verify-unsubscribe")], r"verif"))
        self.assertIsNone(gm.pick_link([("verify", "mailto:a@b.c")], r"verif"))


class TestSearchUrl(unittest.TestCase):

    @profile_answers()
    def test_account_and_query_are_encoded(self):
        u = gm.search_url("from:acme newer_than:1h")
        self.assertIn("authuser=alex.rivera%40example.com", u)
        self.assertTrue(u.endswith("#search/from%3Aacme%20newer_than%3A1h"))
        self.assertIn("authuser=other%40example.com", gm.search_url("x", account="other@example.com"))

    @profile_answers({"profile": {}, "rules": []})
    def test_no_account_is_an_error(self):
        with self.assertRaises(ValueError):
            gm.search_url("from:acme")


if __name__ == "__main__":
    unittest.main()
