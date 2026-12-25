"""Workday CXS calls: headers, retry on 429, and a stop for the rest of the run after retries run out (no browser
fallback, even with WD_BROWSER=1). No network."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import sys
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
import wd_http as w  # noqa: E402

API = "https://examplecorp.wd1.myworkdayjobs.com/wday/cxs/examplecorp/Example_Careers/jobs"


class HeaderTests(unittest.TestCase):
    def test_origin_and_referer_are_the_tenant_board(self):
        h = w.wd_headers(API, json_body=True)
        self.assertEqual(h["Origin"], "https://examplecorp.wd1.myworkdayjobs.com")
        self.assertEqual(h["Referer"], "https://examplecorp.wd1.myworkdayjobs.com/Example_Careers")
        self.assertEqual(h["Content-Type"], "application/json")
        self.assertIn("Edg/", h["User-Agent"])


class RequestTests(unittest.TestCase):
    def setUp(self):
        for k in w._COUNT:
            w._COUNT[k] = 0
        w._STOPPED = False
        self.env = mock.patch.dict(os.environ, {"WD_GAP": "0", "WD_RETRIES": "2"})
        self.env.start()
        self.sleep = mock.patch.object(w.time, "sleep")
        self.sleep.start()

    def tearDown(self):
        self.env.stop()
        self.sleep.stop()
        w._STOPPED = False

    def test_retries_then_succeeds(self):
        with mock.patch.object(w, "_direct", side_effect=[(429, b""), (200, b'{"total": 1}')]):
            self.assertEqual(w.wd_json(API, b"{}"), {"total": 1})
        self.assertEqual((w._COUNT["calls"], w._COUNT["refused"], w._COUNT["retried"]), (2, 1, 1))
        self.assertFalse(w.stopped())

    def test_exhausted_retries_stop_the_run(self):
        os.environ.pop("WD_BROWSER", None)
        with mock.patch.object(w, "_direct", return_value=(429, b"")) as d:
            self.assertEqual(w.wd_request(API, b"{}")[0], 429)
            self.assertEqual(d.call_count, 3)                  # the first try and two retries
            self.assertTrue(w.stopped())
            self.assertEqual(w.wd_request(API, b"{}"), (429, b""))   # later calls never reach Workday
            self.assertEqual(d.call_count, 3)
        self.assertEqual(w._COUNT["calls"], 3)

    def test_wd_browser_does_not_get_around_the_stop(self):
        os.environ["WD_BROWSER"] = "1"
        self.assertFalse(hasattr(w, "_browser"))
        with mock.patch.object(w, "_direct", return_value=(429, b"")) as d:
            with self.assertRaises(w.urllib.error.HTTPError):
                w.wd_json(API, b"{}")
            with self.assertRaises(w.urllib.error.HTTPError):
                w.wd_json(API, b"{}")
            self.assertEqual(d.call_count, 3)

    def test_non_200_raises(self):
        os.environ.pop("WD_BROWSER", None)
        with mock.patch.object(w, "_direct", return_value=(404, b"")):
            with self.assertRaises(w.urllib.error.HTTPError):
                w.wd_json(API)
        self.assertFalse(w.stopped())                          # only 429 stops the run


if __name__ == "__main__":
    unittest.main()
