"""channel(): ats: linkedin with an employer apply_url is an ATS application, not Easy Apply."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import jobfiles


def ch(**fm):
    return jobfiles.channel(fm)


class LinkedInFindChannelTest(unittest.TestCase):
    def test_explicit_channel_wins(self):
        self.assertEqual(ch(channel="easy_apply", ats="linkedin", apply_url="https://jobs.jobvite.com/acme/job/x1"),
                         "easy_apply")
        self.assertEqual(ch(channel="ats", ats="linkedin", apply_url=""), "ats")

    def test_linkedin_plus_employer_url_is_ats(self):
        self.assertEqual(ch(ats="linkedin", apply_url="https://jobs.jobvite.com/acme/job/oX1?src=li"), "ats")
        self.assertEqual(ch(ats="linkedin", apply_url="https://app.jazz.co/apply/job/AbC123"), "ats")
        self.assertEqual(ch(ats='"linkedin"', apply_url='"https://careers.example.com/1"'), "ats")
        # a tracking parameter that mentions linkedin does not make it a LinkedIn url
        self.assertEqual(ch(ats="linkedin", apply_url="https://careers.example.com/1?utm_source=linkedin.com"), "ats")

    def test_linkedin_plus_linkedin_url_is_easy_apply(self):
        self.assertEqual(ch(ats="linkedin", apply_url="https://www.linkedin.com/jobs/view/1234567890/"), "easy_apply")
        self.assertEqual(ch(ats="linkedin", apply_url="https://linkedin.com/jobs/view/1"), "easy_apply")

    def test_linkedin_plus_empty_url_is_easy_apply(self):
        self.assertEqual(ch(ats="linkedin", apply_url=""), "easy_apply")
        self.assertEqual(ch(ats="linkedin"), "easy_apply")
        self.assertEqual(ch(ats="linkedin", apply_url="Easy Apply"), "easy_apply")   # not a url

    def test_linkedin_plus_other_channels(self):
        self.assertEqual(ch(ats="linkedin", apply_url="mailto:jobs@example.com"), "email")
        self.assertEqual(ch(ats="linkedin", apply_url="https://www.indeed.com/viewjob?jk=1"), "indeed")
        self.assertEqual(ch(ats="linkedin", apply_url="https://wellfound.com/jobs/1"), "wellfound")
        self.assertEqual(ch(ats="linkedin", apply_url="https://www.workatastartup.com/jobs/1"), "yc")
        self.assertEqual(ch(ats="linkedin", apply_url="https://www.ycombinator.com/companies/x/jobs/1"), "yc")

    def test_blank_ats_by_url(self):
        self.assertEqual(ch(apply_url="https://wellfound.com/jobs/1"), "wellfound")
        self.assertEqual(ch(apply_url="https://boards.greenhouse.io/acme/jobs/1"), "ats")

    def test_known_vendor_is_ats(self):
        self.assertEqual(ch(ats="greenhouse", apply_url="https://www.linkedin.com/jobs/view/1"), "ats")
        self.assertEqual(ch(ats="workday", apply_url=""), "ats")


if __name__ == "__main__":
    unittest.main()
