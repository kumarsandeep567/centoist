"""jobnote.py: appending dated notes to a job file."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import tempfile
import unittest

CLI_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cli")
if CLI_DIR not in sys.path:
    sys.path.insert(0, CLI_DIR)

import jobnote


SAMPLE_JOB = """---
company: Example Corp
title: "AI Engineer"
status: ready_to_fill
score: 8
---

## Why it matched
Good Python + LLM fit.

## Gaps
Needs 3+ years experience.

## Notes
2099-12-20: Initial triage note.

## Job description
Build AI systems.
"""


class TestJobnote(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, "2099-12-24-example-corp-ai-engineer.md")
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write(SAMPLE_JOB)

    def tearDown(self):
        self.td.cleanup()

    def test_add_note_under_notes_preserves_status(self):
        rc = jobnote.main([self.path, "Checked careers page; direct hire.", "--date", "2099-12-24"])
        self.assertEqual(rc, 0)
        text = open(self.path, encoding="utf-8").read()
        self.assertIn("status: ready_to_fill", text)
        self.assertIn("2099-12-20: Initial triage note.\n2099-12-24: Checked careers page; direct hire.\n\n## Job description", text)

    def test_add_note_under_gaps(self):
        rc = jobnote.main([self.path, "Requires on-call rotation.", "--section", "Gaps", "--date", "2099-12-24"])
        self.assertEqual(rc, 0)
        text = open(self.path, encoding="utf-8").read()
        self.assertIn("Needs 3+ years experience.\n2099-12-24: Requires on-call rotation.\n\n## Notes", text)

    def test_refuses_email(self):
        rc = jobnote.main([self.path, "Contact recruiter at jane.doe@example.com for details."])
        self.assertEqual(rc, 1)
        self.assertEqual(open(self.path, encoding="utf-8").read(), SAMPLE_JOB)

    def test_refuses_phone(self):
        for bad in [
            "Call 555-123-4567 after 5pm",
            "Phone: (217) 555-1234",
            "Call 217-555-1234",
            "Call 217.555.1234",
            "Reachable at +1 217 555 1234",
            "Dial 1-217-555-1234",
            "Reachable at +1 555.123.4567",
            "LinkedIn job 217-555-1234",
        ]:
            rc = jobnote.main([self.path, bad])
            self.assertEqual(rc, 1, f"should refuse: {bad}")
        self.assertEqual(open(self.path, encoding="utf-8").read(), SAMPLE_JOB)

    def test_refuses_bare_10_digit_without_context_and_guides_user(self):
        with self.assertRaises(ValueError) as ctx:
            jobnote.add_note(self.path, "Direct line 5551234567")
        self.assertIn("LinkedIn job <id>", str(ctx.exception))
        self.assertEqual(open(self.path, encoding="utf-8").read(), SAMPLE_JOB)

    def test_allows_linkedin_job_id_and_url(self):
        for ok in [
            "LinkedIn job 4900000001 is the same role",
            "Same posting as job id 4900000001",
            "Duplicate of job 4900000001",
            "See https://www.linkedin.com/jobs/view/4900000001 for details",
            "Link: linkedin.com/jobs/view/4900000001",
        ]:
            rc = jobnote.main([self.path, ok, "--date", "2099-12-24"])
            self.assertEqual(rc, 0, f"should allow: {ok}")
        text = open(self.path, encoding="utf-8").read()
        self.assertIn("LinkedIn job 4900000001 is the same role", text)
        self.assertIn("linkedin.com/jobs/view/4900000001", text)

    def test_refuses_street_address_and_po_box(self):
        for bad in [
            "Office at 123 Main St, Springfield",
            "HQ: 4500 North Oak Ave.",
            "Meet at 742 Evergreen Dr",
            "Located on 1600 Pennsylvania Blvd",
            "Unit at 88 Maple Ln",
            "Suite at 10 Sunset Way",
            "Building at 55 Harbor Ct",
            "Campus at 200 River Rd",
            "Earlier application at 1 Infinite Loop",
            "HQ at 10 Park Pl",
            "HQ at 10 Park Place",
            "Office at 25 Beacon Ter",
            "Office at 25 Beacon Terrace",
            "Site at 500 Memorial Pkwy",
            "Site at 500 Memorial Parkway",
            "Exit at 900 State Hwy",
            "Exit at 900 State Highway",
            "Office at 12 Columbus Cir",
            "Office at 12 Columbus Circle",
            "Office at 1 Example Sq",
            "Office at 1 Example Square",
            "Office at 44 Oregon Trl",
            "Office at 44 Oregon Trail",
            "Office at 800 Lancaster Pike",
            "Office at 15 Savile Row",
            "Office at 30 Rockefeller Plaza",
            "Office at 12 main st",
            "Office at 77 ILLINOIS AVENUE",
            "Office at 5 5th Avenue",
            "Mail to PO Box 1234",
            "Mail to P.O. Box 567",
        ]:
            rc = jobnote.main([self.path, bad])
            self.assertEqual(rc, 1, f"should refuse: {bad}")
        self.assertEqual(open(self.path, encoding="utf-8").read(), SAMPLE_JOB)

    def test_allows_ordinary_note_text_with_numbers(self):
        for ok in [
            "10 days after applying",
            "3 rounds",
            "3 rounds in a row",
            "10 days on the road",
            "2 more on the way",
            "1 step in the right place",
            "Score 8 Way above",
            "Interview on 2099-12-30 at 10:00",
        ]:
            rc = jobnote.main([self.path, ok, "--date", "2099-12-24"])
            self.assertEqual(rc, 0, f"should allow: {ok}")
        text = open(self.path, encoding="utf-8").read()
        self.assertIn("10 days after applying", text)
        self.assertIn("Score 8 Way above", text)
        self.assertIn("2099-12-30 at 10:00", text)


if __name__ == "__main__":
    unittest.main()
