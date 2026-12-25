"""form_prep passes the JD's posted range to form_rules.set_job, so the salary rule sees the posted band, not the default."""
import os
import sys
import tempfile
import unittest
from profile_fixture import profile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cli"))
import form_prep  # noqa: E402
import form_rules  # noqa: E402


def _job(body):
    f = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
    f.write("---\ncompany: X\n---\n\n## Notes\nscored $70,000 - $75,000 in a note\n\n## Job description\n" + body)
    f.close()
    return f.name


class JdRange(unittest.TestCase):
    def test_band_above_minimum_gives_low_end(self):
        p = _job("Most offers for this opening land near $120,000. Posted band: $101,234 - $140,000.")
        self.assertEqual(form_rules.jd_range(p), (101234, 140000))
        form_rules.set_job("Remote", salary=form_rules.jd_range(p))
        # a non-round low end rounds UP to the next $1,000 (the salary range rule)
        self.assertEqual(form_rules.salary_target(), 102000)

    def test_only_jd_section_is_read(self):
        p = _job("No pay posted.")
        self.assertIsNone(form_rules.jd_range(p))
        form_rules.set_job("Remote", salary=form_rules.jd_range(p))
        self.assertEqual(form_rules.salary_target(), 85000)

    def test_missing_file(self):
        self.assertIsNone(form_rules.jd_range("no/such/file.md"))


if __name__ == "__main__":
    unittest.main()
