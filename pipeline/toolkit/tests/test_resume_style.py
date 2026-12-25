"""resume_pdf.style_lint: the opening-verb limit (resume_rules.max_same_opener, off by default). No PDF rendering."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
import resume_pdf  # noqa: E402
from unittest import mock  # noqa: E402

ROLE = "## **Software Engineer, AI Platform** \\- Northwind Analytics\t *Feb 2099 \\- Present*\n\n"


def resume(*verbs):
    return ROLE + "".join(f"* {v} a service on AWS, cutting latency **by 20%**\n" for v in verbs)


class OpenerTests(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(resume_pdf, "_settings", lambda: {"resume_rules": {"max_same_opener": 2}})
        p.start()
        self.addCleanup(p.stop)

    def opener_lines(self, md):
        return [w for w in resume_pdf.style_lint(md) if " opens " in w]

    def test_two_of_a_verb_pass(self):
        self.assertEqual(self.opener_lines(resume("Built", "Built", "Designed", "Engineered")), [])

    def test_three_of_a_verb_flagged(self):
        lines = self.opener_lines(resume("Built", "Built", "Built", "Designed"))
        self.assertEqual(len(lines), 1)
        self.assertIn("'Built' opens 3 bullets", lines[0])

    def test_case_insensitive_and_bold_ignored(self):
        md = ROLE + "* **Built** a thing\n* built another\n* Built a third\n"
        self.assertEqual(len(self.opener_lines(md)), 1)

    def test_off_by_default(self):
        with mock.patch.object(resume_pdf, "_settings", lambda: {}):
            self.assertEqual(self.opener_lines(resume("Built", "Built", "Built", "Built")), [])

    def test_skills_lines_not_counted(self):
        md = resume("Built", "Built") + "\n**Languages:** Python, TypeScript\n**Built-ins:** x\n"
        self.assertEqual(self.opener_lines(md), [])


if __name__ == "__main__":
    unittest.main()
