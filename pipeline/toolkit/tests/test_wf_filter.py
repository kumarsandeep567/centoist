"""Wellfound-only filter (toolkit/cli/wf_filter.py)."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cli"))
import wf_filter as wf  # noqa: E402


def fake(boards):
    """boards: {url_substring: payload}; anything else raises like a 404."""
    def get(url):
        for k, v in boards.items():
            if re.search(re.escape(k) + r"(/|\?|$)", url):
                return v
        raise OSError("404")
    return get


class WfFilter(unittest.TestCase):
    def test_big_company_dropped(self):
        row = dict(company="Megacorp Payments", title="Backend Engineer, Checkout (US)", company_size="SIZE_5000_PLUS")
        self.assertEqual(wf.reason(row, set(), fake({})), "big")

    def test_watched_board_dropped(self):
        row = dict(company="Tradeco", title="Full Stack", company_size="SIZE_201_500")
        self.assertEqual(wf.reason(row, {wf.ckey("Tradeco")}, fake({})), "watched")

    def test_small_wellfound_only_kept(self):
        row = dict(company="Initech", title="AI Software Engineer", company_size="SIZE_1_10", ats_source="")
        self.assertEqual(wf.reason(row, set(), fake({})), "")

    def test_same_name_board_without_the_title_keeps_row(self):
        # another firm called Initech on Greenhouse, different roles: not this listing's board
        row = dict(company="Initech", title="AI Software Engineer", company_size="SIZE_1_10")
        g = fake({"greenhouse.io/v1/boards/initech": {"jobs": [{"title": "Account Executive"}]}})
        self.assertEqual(wf.reason(row, set(), g), "")

    def test_role_on_own_board_dropped_with_key(self):
        row = dict(company="Acme Labs, Inc.", title="Software Engineer", company_size="SIZE_11_50")
        g = fake({"ashbyhq.com/posting-api/job-board/acme": {"jobs": [{"title": "Software Engineer"}]}})
        self.assertEqual(wf.reason(row, set(), g), "board:ashby:acme")

    def test_imported_listing_dropped(self):
        row = dict(company="Globex", title="Software Engineer II", company_size="SIZE_201_500",
                   ats_source="AtsIntegration::Greenhouse::Listing")
        g = fake({"greenhouse.io/v1/boards/globex": {"jobs": [{"title": "Software Engineer II"}]}})
        self.assertEqual(wf.reason(row, set(), g), "imported:greenhouse:globex")
        self.assertEqual(wf.reason(row, set(), fake({})), "imported")

    def test_lever_list_payload(self):
        row = dict(company="Tiny Co", title="ML Engineer", company_size="SIZE_1_10")
        g = fake({"lever.co/v0/postings/tinyco": [{"text": "ML Engineer"}]})
        self.assertEqual(wf.reason(row, set(), g), "board:lever:tinyco")

    def test_tokens(self):
        self.assertIn("acmelabs", wf.tokens("Acme Labs, Inc."))
        self.assertIn("acme", wf.tokens("Acme Labs, Inc."))
        self.assertEqual(wf.tokens("Initech"), ["initech"])


if __name__ == "__main__":
    unittest.main()
