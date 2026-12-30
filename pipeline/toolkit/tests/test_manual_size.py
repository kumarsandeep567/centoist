"""Keep room for both instruction files under Codex's 32 KiB default."""

import unittest
from pathlib import Path


PIPELINE = Path(__file__).resolve().parents[2]


class ManualSizeTests(unittest.TestCase):
    def test_pipeline_core(self):
        self.assertLessEqual((PIPELINE / "AGENTS.md").stat().st_size, 18_000)

    def test_combined_instructions(self):
        total = sum((folder / "AGENTS.md").stat().st_size for folder in (PIPELINE.parent, PIPELINE))
        self.assertLessEqual(total, 30_000)
