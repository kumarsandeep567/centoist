"""Keep room for both instruction files under Codex's 32 KiB default."""

import unittest
from pathlib import Path


PIPELINE = Path(__file__).resolve().parents[2]


class ManualSizeTests(unittest.TestCase):
    def test_pipeline_core(self):
        self.assertLessEqual((PIPELINE / "AGENTS.md").stat().st_size, 18_000)

    def test_combined_instructions(self):
        total = 0
        for folder in (PIPELINE.parent, PIPELINE):
            path = folder / "AGENTS.md"
            contents = path.read_bytes()
            self.assertTrue(contents.strip(), f"{path} is empty")
            total += len(contents)
        self.assertLessEqual(total, 30_000)
