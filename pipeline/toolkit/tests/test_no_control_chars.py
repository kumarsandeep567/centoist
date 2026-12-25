"""No control characters in toolkit / scripts / prompts sources. A `\\b` written through a non-raw string
lands as a backspace (0x08): six lexicon regexes in resume_eval.py and the "no more tasks" check in run/wd.py held
them, matched nothing, and failed silently (a tab stayed open after a clean submit)."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import glob
import os
import unittest

JP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class NoControlChars(unittest.TestCase):
    def test_sources_have_no_control_characters(self):
        files = (glob.glob(os.path.join(JP, "toolkit", "**", "*.py"), recursive=True)
                 + glob.glob(os.path.join(JP, "scripts", "*.py"))
                 + glob.glob(os.path.join(JP, "prompts", "*.md")))
        self.assertTrue(files)
        bad = []
        for f in files:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    cs = sorted({"0x%02x" % ord(c) for c in line if ord(c) < 32 and c not in "\t\r\n"})
                    if cs:
                        bad.append("%s:%d %s" % (os.path.relpath(f, JP), n, ",".join(cs)))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
