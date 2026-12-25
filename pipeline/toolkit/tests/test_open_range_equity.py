import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import gate as g
import form_rules as fr


class OpenRangeEquity(unittest.TestCase):
    def test_open_band(self):
        self.assertEqual(g._ranges("Pay for this team starts at $230,000+ before equity "), [(230000, 230000)])
        self.assertEqual(g._ranges("$150K+ base"), [(150000, 150000)])

    def test_closed_band_wins_and_funding_ignored(self):
        self.assertEqual(g._ranges("$120,000 - $150,000; we raised $220M+"), [(120000, 150000)])
        self.assertEqual(g._ranges("Series C with $220M+ in funding"), [])

    def test_equity_not_salary(self):
        self.assertTrue(fr.EQUITY_RX.search("What is your expected total equity compensation for this role?"))
        self.assertFalse(fr.EQUITY_RX.search("Please share your base compensation expectations in USD:"))


if __name__ == "__main__":
    unittest.main()
