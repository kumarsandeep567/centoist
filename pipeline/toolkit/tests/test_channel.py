"""channel: how an application was sent (Easy Apply rules)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import jobfiles


class ChannelTest(unittest.TestCase):
    def test_explicit_wins(self):
        self.assertEqual(jobfiles.channel({"channel": "email", "ats": "linkedin"}), "email")

    def test_easy_apply(self):
        self.assertEqual(jobfiles.channel({"ats": "linkedin"}), "easy_apply")
        self.assertEqual(jobfiles.channel({"ats": '"linkedin"'}), "easy_apply")

    def test_vendor_beats_url(self):
        self.assertEqual(jobfiles.channel({"ats": "greenhouse", "apply_url": "https://wellfound.com/x"}), "ats")

    def test_other_by_url(self):
        self.assertEqual(jobfiles.channel({"ats": "other", "apply_url": "mailto:jobs@example.com"}), "email")
        self.assertEqual(jobfiles.channel({"ats": "other", "apply_url": "https://www.indeed.com/viewjob?jk=1"}), "indeed")
        self.assertEqual(jobfiles.channel({"ats": "other", "apply_url": "https://wellfound.com/jobs/1"}), "wellfound")
        self.assertEqual(jobfiles.channel({"ats": "other", "apply_url": "https://www.workatastartup.com/jobs/1"}), "yc")
        self.assertEqual(jobfiles.channel({"ats": "other", "apply_url": "https://careers.example.com/1"}), "ats")
        self.assertEqual(jobfiles.channel({}), "ats")


if __name__ == "__main__":
    unittest.main()
