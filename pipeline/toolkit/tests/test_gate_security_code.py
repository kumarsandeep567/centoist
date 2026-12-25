"""Greenhouse security-code boxes are not 8 questions under one caption."""
import builtins
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import gate as g  # noqa: E402

CAP = "A verification code was sent to you. To submit your application,"


def qfails(qa):
    data = {"qa": qa, "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
    return [f for f in g.gate_check({}, "", "", data, company="X", drafts=[])[0] if f.startswith("QUESTION")]


class SecurityCodeTest(unittest.TestCase):
    def test_code_boxes_ignored(self):
        qa = [{"q": CAP, "a": "x", "k": "text", "n": "security-input-%d" % i, "s": "near"} for i in range(8)]
        self.assertEqual(qfails(qa), [])

    def test_verification_caption_is_never_read(self):
        # a 'verification code' caption marks a sensitive field: skipped whatever the box is named
        qa = [{"q": CAP, "a": "x", "k": "text", "n": "question_%d" % i, "s": "near"} for i in range(2)]
        self.assertEqual(qfails(qa), [])

    def test_other_shared_caption_still_fails(self):
        cap = "Tell us about your availability. To complete this section,"
        qa = [{"q": cap, "a": "x", "k": "text", "n": "question_%d" % i, "s": "near"} for i in range(2)]
        self.assertTrue(qfails(qa))


if __name__ == "__main__":
    unittest.main()
