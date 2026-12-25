"""bank_hint flags banks as a heads-up (only when the profile needs sponsorship) and leaves look-alikes alone.
No network."""
import os
import sys
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import bank_hint  # noqa: E402
import profile  # noqa: E402


class BankHintTests(unittest.TestCase):
    """The profile needs sponsorship here: the flag is shown."""

    def setUp(self):
        p = mock.patch.object(profile, "needs_sponsorship", lambda: True)
        p.start()
        self.addCleanup(p.stop)

    def test_banks_by_name(self):
        for c in ("Example Bank", "JPMorganChase", "JP Morgan Chase", "First Example Bancorp", "Example Credit Union",
                  "Citi", "Goldman Sachs", "Example Savings and Loan", "American Express", "Acme Trust Company",
                  "Capital One", "Navy Federal Credit Union", "Zions Bancorporation", "Synchrony Financial"):
            self.assertTrue(bank_hint.flag(c), c)

    def test_bank_wording_in_the_jd(self):
        self.assertTrue(bank_hint.flag("Acme Holdings", "Acme Savings is a Member FDIC institution."))
        self.assertTrue(bank_hint.flag("Acme Holdings", "We are a bank holding company headquartered in Ohio."))

    def test_lookalikes_and_fintechs_are_left_alone(self):
        for c, jd in (("Synchrony Systems, Inc.", ""), ("Huntington Ingalls Industries", ""), ("Greater Springfield Food Bank", ""), ("Databank", ""),
                      ("Example Pay", "Deposits are FDIC-insured through our partner banks."), ("Acme AI", "")):
            self.assertEqual(bank_hint.flag(c, jd), "", c)

    def test_wording_is_neutral(self):
        self.assertEqual(bank_hint.flag("Example Bank"), "BANK: check the work-authorization requirements")

    def test_rows_md_passes_the_company(self):
        src = open(os.path.join(TK, "cli", "rows_md.py"), encoding="utf-8").read()
        self.assertIn("bank_hint", src)
        self.assertIn('flags(clean(r.get("jd")), r.get("company")', src)


class NoSponsorshipNoFlag(unittest.TestCase):
    def test_no_or_unknown_sponsorship_never_flags(self):
        for answer in (False, None):
            with mock.patch.object(profile, "needs_sponsorship", lambda a=answer: a):
                self.assertEqual(bank_hint.flag("Example Bank"), "", answer)
                self.assertEqual(bank_hint.flag("Acme Holdings", "Acme Savings is a Member FDIC institution."), "", answer)


if __name__ == "__main__":
    unittest.main()
