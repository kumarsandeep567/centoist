"""Paycom Current Employer / Can Contact radios by id.
No browser, no network, no real job files; the profile address is stubbed."""
import json
import os
import re
import sys
import types
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
sys.path.insert(0, TK)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)


class FakePaycomPage:
    """Radio groups in page order; one tenant layout asks Can Contact before Current Employer for each employer, the other
    (current_first=True) Current Employer first."""

    def __init__(self, n_jobs, with_ids=True, current_first=False):
        self.groups = []                       # [field id, checked label]
        self.ids = set()
        for n in range(1, n_jobs + 1):
            self.ids.add("employment-employer-name-field-%d" % n)
            pair = ("employment-can-contact-field-%d" % n, "employment-current-employer-field-%d" % n)
            for g in (pair[::-1] if current_first else pair):
                self.groups.append([g, None])
                if with_ids:
                    self.ids.add(g)

    def state(self, fid):
        return next(g[1] for g in self.groups if g[0] == fid)

    def js(self, expr):
        m = re.search(r'\)\("(employment-[a-z-]+-\d+)","(Yes|No)"\)\s*$', expr)
        if m and "querySelectorAll('input[type=radio]')" in expr:          # radio by field id
            fid, lab = m.groups()
            if fid not in self.ids:
                return "NO FIELD"
            g = next(g for g in self.groups if g[0] == fid)
            g[1] = lab
            return [lab == "Yes", lab == "No"]
        if "compareDocumentPosition" in expr:                               # positional pc_radio_after
            anchor = re.search(r'getElementById\("([^"]+)"\)', expr).group(1)
            k = int(re.search(r"slice\(2\*(\d+)", expr).group(1))
            lab = re.search(r'==("Yes"|"No")', expr).group(1).strip('"')
            n = int(anchor.rsplit("-", 1)[1])
            after = [g for g in self.groups if int(g[0].rsplit("-", 1)[1]) >= n]
            after[k][1] = lab
            return [lab == "Yes", lab == "No"]
        m = re.match(r'!!document\.getElementById\("([^"]+)"\)$', expr)
        if m:
            return m.group(1) in self.ids
        if "CKEDITOR" in expr:
            return "editor1 10"
        return [] if "[role=dialog]" in expr else "ok"


def load_paycom(page):
    with open(os.path.join(TK, "paycom.py"), encoding="utf-8") as f:
        src = f.read()
    ns = {"__name__": "paycom_test", "TOOLKIT": TK, "js": page.js, "wait": lambda *a, **k: None,
          "raw_click": lambda *a, **k: None, "click_expr": lambda *a, **k: None, "type_text": lambda *a, **k: None,
          "press_key": lambda *a, **k: None, "upload": lambda *a, **k: None}
    exec(src, ns)
    return ns


FA = {"employment": [{"company": "NowCo", "title": "Engineer", "start_month": "January", "start_year": "2099",
                      "current": True},
                     {"company": "PastCo", "title": "Analyst", "start_month": "May", "start_year": "2097",
                      "end_month": "August", "end_year": "2098"}]}


class PaycomRadios(unittest.TestCase):
    def test_can_contact_first_ticks_by_id(self):
        page = FakePaycomPage(2)
        ns = load_paycom(page)
        ns["pc_history"](json.loads(json.dumps(FA)))
        self.assertEqual(page.state("employment-current-employer-field-1"), "Yes")
        self.assertEqual(page.state("employment-current-employer-field-2"), "No")
        for n in (1, 2):                                                     # Can Contact is the user's call: never ticked
            self.assertIsNone(page.state("employment-can-contact-field-%d" % n))

    def test_positional_fallback_without_ids(self):
        # a tenant with no ids in the current-first order (the layout pc_radio_after was written for):
        # the first pair after the name is Current Employer (the contact-first order would hide the bug)
        page = FakePaycomPage(1, with_ids=False, current_first=True)
        ns = load_paycom(page)
        ns["pc_history"]({"employment": FA["employment"][:1]})
        self.assertEqual(page.state("employment-current-employer-field-1"), "Yes")
        self.assertIsNone(page.state("employment-can-contact-field-1"))


if __name__ == "__main__":
    unittest.main()
