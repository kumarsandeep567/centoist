"""li_scored.py: LinkedIn rows scored from a triage file."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cli"))
import li_scored  # noqa: E402


class TestLiScored(unittest.TestCase):
    def _write_scored(self, root, sub, rows):
        d = os.path.join(root, "LI", sub)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "scored.py"), "w", encoding="utf-8") as f:
            f.write("B = %r\n" % rows)

    def test_merge_extract_and_edge_cases(self):
        with tempfile.TemporaryDirectory() as work:
            jds = {
                "1001": {
                    "title": "Software Engineer | Acme Corp | LinkedIn",
                    "head": "Acme Corp\n\nSoftware Engineer\n\nSeattle, WA",
                },
                "1002": {
                    "title": "AI Engineer | LinkedIn",
                    "head": "\nBeta Labs\n\nAI Engineer\n\nRemote",
                },
                "1003": {
                    "title": "Backend Engineer",
                    "head": "",
                },
            }
            with open(os.path.join(work, "jds.json"), "w", encoding="utf-8") as f:
                json.dump(jds, f)

            self._write_scored(work, "A", [
                dict(i=1001, score=8, resume="backend", why="good fit", gaps="none"),
                dict(i=1002, score=7, resume="ml", why="solid", gaps="minor"),
            ])
            self._write_scored(work, "B", [
                # repeated id with different score -> keep A's score=8 and warn
                dict(i=1001, score=5, resume="backend", why="different", gaps="other"),
                # no company in title or head -> FIX COMPANY
                dict(i=1003, score=6, resume="backend", why="ok", gaps="none"),
                # missing from jds.json -> printed and skipped
                dict(i=9999, score=9, resume="ml", why="missing", gaps="none"),
            ])

            out_path = os.path.join(work, "scored_li.py")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = li_scored.main([work, out_path])
            out_text = buf.getvalue()

            self.assertEqual(rc, 0)
            self.assertIn("WARNING: repeated id 1001", out_text)
            self.assertIn("FIX COMPANY: 1003 Backend Engineer", out_text)
            self.assertIn("9999", out_text)

            ns = {}
            exec(open(out_path, encoding="utf-8").read(), ns)
            J = ns["J"]
            self.assertEqual([r["id"] for r in J], ["1001", "1002", "1003"])
            self.assertEqual(J[0]["company"], "Acme Corp")
            self.assertEqual(J[0]["title"], "Software Engineer")
            self.assertEqual(J[0]["score"], 8)
            self.assertEqual(J[0]["ats"], "linkedin")
            self.assertEqual(J[1]["company"], "Beta Labs")
            self.assertEqual(J[1]["title"], "AI Engineer")
            self.assertEqual(J[2]["company"], "")
            self.assertEqual(J[2]["title"], "Backend Engineer")

    def test_drop_flag(self):
        with tempfile.TemporaryDirectory() as work:
            with open(os.path.join(work, "jds.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "2001": {"title": "ML Engineer | Gamma | LinkedIn", "head": "Gamma\n"},
                    "2002": {"title": "Data Engineer | Delta | LinkedIn", "head": "Delta\n"},
                }, f)
            self._write_scored(work, "A", [
                dict(i=2001, score=7, resume="ml", why="w", gaps="g"),
                dict(i=2002, score=6, resume="backend", why="w", gaps="g"),
            ])
            out_path = os.path.join(work, "out.py")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = li_scored.main([work, out_path, "--drop", "2001"])
            self.assertEqual(rc, 0)
            ns = {}
            exec(open(out_path, encoding="utf-8").read(), ns)
            self.assertEqual([r["id"] for r in ns["J"]], ["2002"])


if __name__ == "__main__":
    unittest.main()
