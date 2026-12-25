"""Wellfound Messages pure helpers (toolkit/run/_wf_messages_lib.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run"))
import _wf_messages_lib as lib  # noqa: E402


class ParseRowsTest(unittest.TestCase):
    def test_excludes_list_and_archived_and_unrelated_links(self):
        raw = [
            {"href": "/jobs/messages", "text": "Ongoing"},
            {"href": "/jobs/messages/", "text": "Ongoing"},
            {"href": "/jobs/messages/archived", "text": "Archived"},
            {"href": "/jobs/messages/ARCHIVED/", "text": "Archived"},
            {"href": "https://wellfound.com/jobs/messages/archived?tab=1", "text": "Archived"},
            {"href": "/jobs", "text": "Jobs"},
            {"href": "https://example.com/jobs/messages/123", "text": "Other host"},
            {"href": "/jobs/messages/12345", "text": "Acme Corp - Founder pitch"},
            {"href": "https://wellfound.com/jobs/messages/abc_def-99?ref=inbox", "text": "Beta Labs"},
        ]
        rows = lib.parse_rows(raw)
        self.assertEqual([r["id"] for r in rows], ["12345", "abc_def-99"])
        self.assertEqual(rows[0]["text"], "Acme Corp - Founder pitch")
        self.assertEqual(rows[1]["href"], "https://wellfound.com/jobs/messages/abc_def-99?ref=inbox")

    def test_dedups_by_id_first_wins(self):
        raw = [
            {"href": "/jobs/messages/42", "text": "First text"},
            {"href": "/jobs/messages/42", "text": "Second text"},
            {"href": "https://wellfound.com/jobs/messages/42?x=1", "text": "Third text"},
        ]
        rows = lib.parse_rows(raw)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "First text")

    def test_collapses_whitespace_and_caps_at_300(self):
        long_text = "  Hello\n\t  world   " + ("x" * 350)
        rows = lib.parse_rows([{"href": "/jobs/messages/7", "text": long_text}])
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["text"].startswith("Hello world "))
        self.assertEqual(len(rows[0]["text"]), 300)


class DiffTest(unittest.TestCase):
    def test_new_updated_and_unchanged(self):
        state = {
            "1": {"first_seen": "2099-12-24T10:00:00+00:00", "text": "Acme - Hi"},
            "2": {"first_seen": "2099-12-24T10:00:00+00:00", "text": "Beta - Old"},
        }
        rows = [
            {"id": "1", "href": "/jobs/messages/1", "text": "Acme - Hi"},
            {"id": "2", "href": "/jobs/messages/2", "text": "Beta - New reply"},
            {"id": "3", "href": "/jobs/messages/3", "text": "Gamma - Pitch"},
        ]
        new_rows, updated_rows, new_state = lib.diff(rows, state, "2099-12-25T10:00:00+00:00")
        self.assertEqual([r["id"] for r in new_rows], ["3"])
        self.assertEqual([r["id"] for r in updated_rows], ["2"])
        self.assertEqual(new_state["1"]["first_seen"], "2099-12-24T10:00:00+00:00")
        self.assertEqual(new_state["2"]["first_seen"], "2099-12-24T10:00:00+00:00")
        self.assertEqual(new_state["2"]["text"], "Beta - New reply")
        self.assertEqual(new_state["3"], {"first_seen": "2099-12-25T10:00:00+00:00", "text": "Gamma - Pitch"})
        # original state not mutated
        self.assertEqual(state["2"]["text"], "Beta - Old")
        self.assertNotIn("3", state)


class PageStateTest(unittest.TestCase):
    def test_empty_detection(self):
        self.assertEqual(
            lib.page_state("Ongoing Archived You don't have any ongoing conversations", "https://wellfound.com/jobs/messages"),
            "empty",
        )
        self.assertEqual(
            lib.page_state("You don\u2019t have any ongoing conversations", "https://wellfound.com/jobs/messages"),
            "empty",
        )

    def test_signed_out_detection(self):
        self.assertEqual(lib.page_state("Welcome", "https://wellfound.com/login"), "signed_out")
        self.assertEqual(
            lib.page_state("Log in to Wellfound\nEmail\nPassword", "https://wellfound.com/jobs/messages"),
            "signed_out",
        )
        self.assertEqual(
            lib.page_state("Sign in to continue", "https://wellfound.com/jobs/messages"),
            "signed_out",
        )

    def test_unknown_state(self):
        self.assertEqual(lib.page_state("Loading conversations...", "https://wellfound.com/jobs/messages"), "unknown")


if __name__ == "__main__":
    unittest.main()
