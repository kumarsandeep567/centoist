"""Real-DOM pre-submit gate benchmark tests (GATE_JS + gate_check).

Runs the static HTML forms in toolkit/tests/gate_bench/ in a separate headless Edge, Chrome, or Chromium
instance on a free localhost port (never 9222 or 9223) with a temporary --user-data-dir. Skips cleanly
when no supported browser is found.
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import re
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
TOOLKIT_DIR = TESTS_DIR.parent
CLI_DIR = TOOLKIT_DIR / "cli"
for _p in (str(CLI_DIR), str(TOOLKIT_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gate_bench  # noqa: E402

BROWSER = gate_bench.find_browser()


class GateBenchOfflineTests(unittest.TestCase):
    """Manifest integrity and runner helpers (run even without a browser)."""

    def test_manifests_and_html_exist(self):
        manifests = gate_bench.load_manifests()
        clean = [m for m in manifests if m.get("kind") == "clean"]
        seeded = [m for m in manifests if m.get("kind") == "seeded_mistake"]
        self.assertGreaterEqual(len(clean), 5)
        self.assertGreaterEqual(len(seeded), 15)
        ats_set = {m.get("ats") for m in manifests}
        for required_ats in ("greenhouse", "ashby", "lever", "workday", "generic"):
            self.assertIn(required_ats, ats_set)
        for m in manifests:
            html_path = gate_bench.BENCH_DIR / m["html"]
            self.assertTrue(html_path.is_file(), m["html"])

    def test_only_example_emails_in_fixtures(self):
        email_rx = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
        for path in sorted(gate_bench.BENCH_DIR.glob("*")):
            if path.suffix not in (".html", ".json"):
                continue
            text = path.read_text(encoding="utf-8")
            for dom in email_rx.findall(text):
                self.assertTrue(dom.endswith(("example.com", "example.org", "example.invalid")), (path.name, dom))

    def test_forbidden_ports_excluded(self):
        self.assertEqual(gate_bench.FORBIDDEN_PORTS, frozenset({9222, 9223}))
        for _ in range(10):
            port = gate_bench._pick_free_port()
            self.assertNotIn(port, gate_bench.FORBIDDEN_PORTS)

    def test_classify_outcomes(self):
        clean_m = {"expected_fails": [], "expected_warns": []}
        self.assertEqual(gate_bench.classify(clean_m, [], [])[0], "CLEAN")
        self.assertEqual(gate_bench.classify(clean_m, ["AUTH: bad"], [])[0], "FALSE BLOCK")

        seeded_m = {"expected_fails": ["AUTH"], "expected_warns": []}
        self.assertEqual(gate_bench.classify(seeded_m, ["AUTH: bad"], [])[0], "CATCH")
        self.assertEqual(gate_bench.classify(seeded_m, [], [])[0], "MISS")
        self.assertEqual(gate_bench.classify(seeded_m, ["AUTH: bad", "RESUME: none"], [])[0], "FALSE BLOCK")

        known_m = {"expected_fails": ["AUTH"], "expected_warns": [], "known_miss": True}
        self.assertEqual(gate_bench.classify(known_m, [], [])[0], "KNOWN MISS")
        self.assertEqual(gate_bench.classify(known_m, ["AUTH: bad"], [])[0], "FIXED")


@unittest.skipUnless(BROWSER, "no headless Edge, Chrome, or Chromium found (set CENTOIST_BROWSER)")
class GateBenchBrowserTests(unittest.TestCase):
    """Run GATE_JS + gate_check() across every static form in a real headless browser."""

    @classmethod
    def setUpClass(cls):
        cls.report = gate_bench.run_benchmark(browser_exe=BROWSER)

    def test_no_unexpected_misses_or_false_blocks(self):
        s = self.report["summary"]
        table = gate_bench.format_table(self.report, verbose=True)
        self.assertEqual(s["unexpected_misses"], 0, table)
        self.assertEqual(s["false_blocks"], 0, table)
        self.assertEqual(s["warn_mismatches"], 0, table)
        self.assertEqual(s["clean_pass"], s["clean_total"], table)
        self.assertTrue(s["ok"], table)

    def test_clean_controls_have_zero_fails(self):
        for r in self.report["results"]:
            if r["kind"] == "clean":
                self.assertEqual(r["fails"], [], (r["id"], r["fails"]))

    def test_runtime_under_budget(self):
        self.assertLess(self.report["elapsed_s"], 60.0)


if __name__ == "__main__":
    unittest.main()
