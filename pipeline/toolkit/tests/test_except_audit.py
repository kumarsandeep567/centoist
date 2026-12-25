"""Broad-except audit: failures that used to pass silently now say so."""
import builtins
import importlib.util
import io
import os
import sys
import unittest
from contextlib import redirect_stderr
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import gate as g  # noqa: E402

_spec = importlib.util.spec_from_file_location("posted", os.path.join(os.path.dirname(TK), "scripts", "posted.py"))
posted = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(posted)

ASHBY = "https://jobs.ashbyhq.com/acme/12345678-1234-1234-1234-123456789abc"


class AshbyTiersTests(unittest.TestCase):
    def test_fetch_failure_is_reported(self):
        errs = []
        with mock.patch.object(g._gurl, "urlopen", side_effect=OSError("timed out")):
            self.assertEqual(g._ashby_tiers(ASHBY, errs), [])
        self.assertEqual(len(errs), 1)
        self.assertIn("timed out", errs[0])

    def test_non_ashby_url_is_not_an_error(self):
        errs = []
        self.assertEqual(g._ashby_tiers("https://boards.greenhouse.io/x/jobs/1", errs), [])
        self.assertEqual(errs, [])

    def test_old_call_without_errs_still_works(self):
        with mock.patch.object(g._gurl, "urlopen", side_effect=OSError("down")):
            self.assertEqual(g._ashby_tiers(ASHBY), [])


class PostedLookupTests(unittest.TestCase):
    def test_ats_failure_prints_reason(self):
        buf = io.StringIO()
        with mock.patch.object(posted, "_get", side_effect=OSError("down")), redirect_stderr(buf):
            self.assertIsNone(posted.from_ats("https://boards.greenhouse.io/acme/jobs/123"))
        self.assertIn("ATS lookup failed", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
