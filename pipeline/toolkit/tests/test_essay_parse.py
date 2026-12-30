"""jobfiles.essays: what gets pasted into a form box (never a reviewer note)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import jobfiles  # noqa: E402


def parse(section):
    fd, p = tempfile.mkstemp(suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("---\ncompany: X\n---\n\n## Essay drafts\n\n" + section + "\n\n## Notes\nnone\n")
    try:
        return jobfiles.essays(p)
    finally:
        os.remove(p)


class TestEssayNotes(unittest.TestCase):

    def test_trailing_word_count_line_is_dropped(self):
        # a draft note like "(249 words, 3 paragraphs, ...)" after the draft went into the form box
        got = parse("### Describe one app you built.\nFirst paragraph.\n\nSecond paragraph.\n\n"
                    "(249 words, 3 paragraphs, one per part of the prompt)\n\nResume facts used: bullet 1\nstatus: waiting for review")
        self.assertEqual(got, [("Describe one app you built.", "First paragraph.\n\nSecond paragraph.")])

    def test_leading_word_count_and_facts_lines_are_dropped(self):
        got = parse("### Why us?\n(120 words)\nBecause it fits.\n\nResume facts used: x\nstatus: waiting for review")
        self.assertEqual(got[0][1], "Because it fits.")

    def test_trailing_character_count_note_is_dropped(self):
        got = parse("### Describe it\nOne.\n\nTwo.\n\n(990 characters: the form's limit is 1,000)\n\nResume facts used: x")
        self.assertEqual(got[0][1], "One.\n\nTwo.")

    def test_a_paragraph_mentioning_words_is_kept(self):
        got = parse("### Tell us\nI wrote 200 words of docs.\n\n(Not a count) still text.")
        self.assertIn("(Not a count) still text.", got[0][1])

    def test_a_trailing_manual_citation_is_dropped(self):
        for note in ("Kept short (modes/tailor.md).", "(pipeline/ops/general.md, essays)", "Per AGENTS.md -> Hold list."):
            got = parse("### Why us?\nBecause it fits.\n\n" + note)
            self.assertEqual(got[0][1], "Because it fits.", note)

    def test_a_paragraph_naming_an_instruction_file_is_kept(self):
        got = parse("### What did you build?\nA test harness.\n\nIts rules live in one file (AGENTS.md).")
        self.assertIn("(AGENTS.md)", got[0][1])


if __name__ == "__main__":
    unittest.main()
