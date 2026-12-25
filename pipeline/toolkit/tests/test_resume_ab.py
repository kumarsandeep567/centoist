"""resume_ab.py: the blind A/B report."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import io
import json
import os
import sys
import tempfile
import types
import unittest

CLI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "cli"))
if CLI_DIR not in sys.path:
    sys.path.insert(0, CLI_DIR)

import resume_ab  # noqa: E402


def _write_ab_dir(base, name, labels, jobs, picks=None):
    d = os.path.join(base, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "key.json"), "w", encoding="utf-8") as f:
        json.dump({"labels": labels, "jobs": jobs}, f)
    if picks is not None:
        rdir = os.path.join(d, "results")
        os.makedirs(rdir, exist_ok=True)
        with open(os.path.join(rdir, "pick.json"), "w", encoding="utf-8") as f:
            json.dump(picks, f)
    return d


class ResumeAbReportTest(unittest.TestCase):
    def test_report_root_two_judged_one_unjudged(self):
        with tempfile.TemporaryDirectory() as root:
            labels = {
                "A": {"version": "old", "pdf": "/tmp/old.pdf"},
                "B": {"version": "new", "pdf": "/tmp/new.pdf"},
            }
            _write_ab_dir(
                root,
                "alpha-role",
                labels,
                {"J01": "2099-12-24-alpha.md"},
                [{"id": "J01", "fit": {"A": 6, "B": 8}, "best": "B", "why": "stronger match"}],
            )
            _write_ab_dir(
                root,
                "beta-role",
                labels,
                {"J01": "2099-12-24-beta1.md", "J02": "2099-12-24-beta2.md"},
                [
                    {"id": "J01", "fit": {"A": 7, "B": 5}, "best": "A", "why": "older fits better"},
                    {"id": "J02", "fit": {"A": 7, "B": 7}, "best": "A", "why": "even"},
                ],
            )
            _write_ab_dir(
                root,
                "gamma-pending",
                labels,
                {"J01": "2099-12-24-gamma.md"},
                picks=None,
            )
            os.makedirs(os.path.join(root, "unrelated"), exist_ok=True)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                resume_ab.report(types.SimpleNamespace(work=root))
            lines = buf.getvalue().splitlines()

            self.assertIn("alpha-role:", lines)
            self.assertIn("beta-role:", lines)
            self.assertIn("gamma-pending: no results yet", lines)
            self.assertFalse(any("unrelated" in ln for ln in lines))
            self.assertTrue(any("2099-12-24-alpha.md" in ln and "old 6 / new 8" in ln and "best new" in ln for ln in lines))
            self.assertTrue(any("2099-12-24-beta1.md" in ln and "old 7 / new 5" in ln and "best old" in ln for ln in lines))
            self.assertTrue(any("2099-12-24-beta2.md" in ln and "old 7 / new 7" in ln and "best tie" in ln for ln in lines))
            self.assertEqual(lines[-1], "wins: new 1, old 1, ties 1")

    def test_report_single_folder_unchanged(self):
        with tempfile.TemporaryDirectory() as root:
            labels = {
                "A": {"version": "new", "pdf": "/tmp/new.pdf"},
                "B": {"version": "old", "pdf": "/tmp/old.pdf"},
            }
            sub = _write_ab_dir(
                root,
                "single-role",
                labels,
                {"J01": "2099-12-24-single.md"},
                [{"id": "J01", "fit": {"A": 9, "B": 6}, "best": "A", "why": "clear win"}],
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                resume_ab.report(types.SimpleNamespace(work=sub))
            lines = buf.getvalue().splitlines()

            self.assertEqual(len(lines), 2)
            self.assertIn("2099-12-24-single.md", lines[0])
            self.assertIn("old 6 / new 9", lines[0])
            self.assertIn("best new", lines[0])
            self.assertEqual(lines[1], "wins: new 1, old 0, ties 0")


if __name__ == "__main__":
    unittest.main()
