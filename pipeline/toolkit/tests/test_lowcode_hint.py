"""Low-code shadow flag (a JD centred on low-code tools nobody on the resume uses). Standard library only."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import lowcode_hint as lc  # noqa: E402

LOW_CODE_JD = ("Automate back-office workflows with Zapier, n8n and Make.com. Comfortable with Retool, Zapier or "
               "similar tools. Some UiPath. Basic Python.")


class FlagTests(unittest.TestCase):
    def test_low_code_jd_flags(self):
        why = lc.flag(LOW_CODE_JD)
        self.assertIn("LOW-CODE STACK", why)
        self.assertIn("do NOT change the score", why)
        self.assertIn("zapier", why)

    def test_one_mention_no_flag(self):
        self.assertEqual(lc.flag("Build backend APIs in Python. Zapier experience is a plus."), "")

    def test_one_tool_repeated_no_flag(self):
        # a product team named after one tool: named often, one tool only
        jd = "Join the Power Platform team. Power Platform services. Power Platform scale. Power Platform APIs."
        self.assertEqual(lc.flag(jd), "")

    def test_code_heavy_jd_no_flag(self):
        jd = ("Zapier, n8n, Retool and Power Automate integrations. " +
              "Python TypeScript React SQL Postgres Kubernetes Docker AWS microservices backend REST GraphQL " * 1)
        self.assertEqual(lc.flag(jd), "")

    def test_empty(self):
        self.assertEqual(lc.flag(None), "")


if __name__ == "__main__":
    unittest.main()
