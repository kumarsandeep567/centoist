"""jobnote phone numbers and addresses, cycle_prep row keys, Easy Apply notes, channel() by host,
li_scored titles."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLKIT)
sys.path.insert(0, os.path.join(TOOLKIT, "cli"))

import cycle_prep
import jobfiles
import jobnote
import li_scored


class TestJobnoteAndRowKeys(unittest.TestCase):
    def test_jobnote_bare_11_digit_phone_and_closed_addresses(self):
        self.assertTrue(jobnote.check_pii("call 12175550100"))
        self.assertTrue(jobnote.check_pii('Office at "123 Main St"'))
        self.assertTrue(jobnote.check_pii("Office [123 Main St]"))
        self.assertTrue(jobnote.check_pii("123 Main Street: Springfield"))
        # Allowed cases stay clean
        self.assertEqual(jobnote.check_pii("3 rounds in a row"), [])
        self.assertEqual(jobnote.check_pii("Score 8 Way above"), [])
        self.assertEqual(jobnote.check_pii("10 days on the road"), [])
        self.assertEqual(jobnote.check_pii("LinkedIn job 4491234567"), [])

    def test_cycle_prep_row_key_bare_careers_root(self):
        r1 = {"apply_url": "https://acme.com/careers", "company": "Acme", "title": "Software Engineer"}
        r2 = {"apply_url": "https://acme.com/careers", "company": "Acme", "title": "ML Engineer"}
        r1_dup = {"apply_url": "https://acme.com/careers/", "company": " Acme ", "title": "Software  Engineer"}
        self.assertNotEqual(cycle_prep.row_key(r1), cycle_prep.row_key(r2))
        self.assertEqual(cycle_prep.row_key(r1), cycle_prep.row_key(r1_dup))

    def test_note_says_easy_apply_negation_and_affirmative_forms(self):
        self.assertFalse(jobfiles.note_says_easy_apply("did not submit via Easy Apply; used Greenhouse"))
        self.assertFalse(jobfiles.note_says_easy_apply("never applied via Easy Apply"))
        self.assertTrue(jobfiles.note_says_easy_apply("SUBMITTED (Easy Apply)"))
        self.assertTrue(jobfiles.note_says_easy_apply("Easy Apply: submitted"))
        self.assertTrue(jobfiles.note_says_easy_apply("Easy Apply: sent"))
        self.assertTrue(jobfiles.note_says_easy_apply("Easy Apply: done"))

    def test_channel_linkedin_trailing_dot(self):
        fm = {"ats": "linkedin", "apply_url": "https://www.linkedin.com./jobs/view/123"}
        self.assertEqual(jobfiles.channel(fm), "easy_apply")

    def test_li_scored_extract_title_company_multi_pipe(self):
        title, company = li_scored._extract_title_company(
            {"title": "AI Engineer | LLM Team | Acme Corp | LinkedIn"}
        )
        self.assertEqual(title, "AI Engineer | LLM Team")
        self.assertEqual(company, "Acme Corp")


if __name__ == "__main__":
    unittest.main()
