"""Answers-sent log (toolkit/answers_log.py). No browser, no real job files: a temp log dir."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import answers_log as al

TOK = {"12 example street", "unit 9z", "62701"}


class RedactTests(unittest.TestCase):
    def test_work_auth_and_sponsorship_are_shown(self):
        self.assertEqual(al.redact("Will you now or in the future require sponsorship?", "No", "radio", TOK),
                         "Will you now or in the future require sponsorship? -> No")
        self.assertIn("-> Yes", al.redact("Are you legally authorized to work in the United States?", "Yes", "select", TOK))

    def test_contact_fields_dropped(self):
        for q in ("First Name", "Email", "Phone number", "LinkedIn Profile", "Website"):
            self.assertIsNone(al.redact(q, "x", "text", TOK), q)

    def test_address_masked(self):
        self.assertIn("profile address", al.redact("Home Address", "12 Example Street", "text", TOK))
        self.assertIn("profile address", al.redact("Line 2", "Unit 9Z", "text", TOK))
        self.assertIn("profile address", al.redact("Postal", "62701", "text", TOK))
        self.assertNotIn("Example", al.redact("Where do you live?", "12 Example Street, Springfield", "text", TOK))

    def test_self_id_masked(self):
        for q in ("Gender", "Race", "Are you a protected veteran?", "Disability status", "Sexual orientation",
                  "Hispanic or Latino?"):
            line = al.redact(q, "Something", "radio", TOK)
            self.assertIn("self-ID answer", line, q)
            self.assertNotIn("Something", line, q)

    def test_never_kept(self):
        for q in ("Password", "Date of birth", "SSN"):
            self.assertIsNone(al.redact(q, "x", "text", TOK), q)

    def test_essay_becomes_word_count(self):
        line = al.redact("Why do you want to join us?", "word " * 150, "textarea", TOK)
        self.assertIn("free text, 150 words", line)

    def test_location_question_with_name_word_kept(self):
        self.assertIsNotNone(al.redact("Are you currently located in the Springfield area?", "Yes", "radio", TOK))


class LogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = al.LOG_DIR
        al.LOG_DIR = os.path.join(self.tmp.name, ".form-log")
        self.job = os.path.join(self.tmp.name, "2099-11-30-acme-engineer.md")
        with open(self.job, "w", encoding="utf-8") as f:
            f.write("---\nstatus: submitted\n---\n\n## Notes\nx\n\n## Job description\nJD\n")
        self.old_tokens = al._address_tokens
        al._address_tokens = lambda: set(TOK)

    def tearDown(self):
        al.LOG_DIR = self.old
        al._address_tokens = self.old_tokens
        self.tmp.cleanup()

    def test_latest_answer_wins_and_block_written_once(self):
        al.record(self.job, "u", [{"q": "Sponsorship?", "a": "Yes", "k": "radio"}], "FAIL 1")
        al.record(self.job, "u", [{"q": "Sponsorship?", "a": "No", "k": "radio"},
                                  {"q": "Email", "a": "a@b.c", "k": "text"}], "PASS")
        al.record(self.job, "", [{"q": "Start date", "a": "2099-12-14", "k": "manual"}], source="manual")
        self.assertEqual(al.summary(self.job), ["Sponsorship? -> No", "Start date -> 2099-12-14"])
        al.write_block(self.job)
        al.write_block(self.job)
        t = open(self.job, encoding="utf-8").read()
        self.assertEqual(t.count("Answers sent ("), 1)
        self.assertLess(t.index("Answers sent ("), t.index("## Job description"))
        self.assertNotIn("a@b.c", t)

    def test_nothing_logged(self):
        self.assertEqual(al.write_block(self.job), "")

    def test_record_never_raises(self):
        al.LOG_DIR = os.path.join(self.job, "not-a-dir")     # a file path: makedirs fails
        self.assertIsNone(al.record(self.job, "u", [{"q": "q", "a": "a"}]))


class ContactValueTests(unittest.TestCase):
    """Contact values under labels the label check misses ('Cell', 'Email?', a bare field id)."""

    def test_contact_values_hidden_whatever_the_label(self):
        for q, a in [("Cell", "217-555-0100"), ("Email?", "someone@example.com"), ("Phone number?", "2175550100"),
                     ("fld_Xa1b2C3d4", "(217) 555-0100"), ("Contact", "+1 217 555 0100"),
                     ("Phone?", "217-555-0100 (mobile, please text or call me)")]:
            line = al.redact(q, a, tokens=[])
            self.assertTrue(line.endswith("contact field (not shown)"), line)
            self.assertNotIn("555", line)

    def test_other_numbers_still_shown(self):
        for q, a in [("Salary", "$85,000"), ("Start date", "2100-01-07"), ("Requisition", "1234567890123"), ("Years", "3")]:
            self.assertEqual(al.redact(q, a, tokens=[]), "%s -> %s" % (q, a))


if __name__ == "__main__":
    unittest.main()
