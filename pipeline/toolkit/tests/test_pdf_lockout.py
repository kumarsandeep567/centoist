"""Headless Edge PDF renders must not trip the Windows account lockout.

Some Edge builds run a blank-password probe on every launch with a fresh --user-data-dir, logging one failed logon
(4625, 0xC000006A); repeated renders can lock the account. resume_pdf.py and cover_letter_pdf.py share
headless_pdf_args(), which adds --disable-features=AutofillAiWalletPrivatePasses and seeds Local State.
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TOOLKIT, "cli")
for _p in (CLI, TOOLKIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cover_letter_pdf as clp  # noqa: E402
import resume_pdf  # noqa: E402


class TestHeadlessArgs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def args(self):
        with mock.patch.object(clp, "browser", lambda: "msedge-stub.exe"):
            return clp.headless_pdf_args(os.path.join(self.tmp, "edge"), os.path.join(self.tmp, "o.pdf"),
                                         os.path.join(self.tmp, "p.html"))

    def test_flag_and_unchanged_flags(self):
        a = self.args()
        self.assertEqual(a[0], "msedge-stub.exe")
        self.assertIn("--disable-features=AutofillAiWalletPrivatePasses", a)
        for f in ("--headless=new", "--disable-gpu", "--no-pdf-header-footer"):
            self.assertIn(f, a)
        self.assertTrue(any(x.startswith("--print-to-pdf=") and x.endswith("o.pdf") for x in a))
        self.assertTrue(a[-1].startswith("file:///"))

    def test_local_state_seeded(self):
        self.args()
        st = json.load(open(os.path.join(self.tmp, "edge", "Local State"), encoding="utf-8"))
        pm = st["password_manager"]
        self.assertIs(pm["os_password_blank"], False)
        filetime_us_now = (time.time() + 11644473600) * 1_000_000
        self.assertLess(abs(int(pm["os_password_last_changed"]) - filetime_us_now), 120 * 1_000_000)

    def test_existing_local_state_kept(self):
        d = os.path.join(self.tmp, "edge")
        os.makedirs(d)
        open(os.path.join(d, "Local State"), "w").write('{"keep": 1}')
        self.args()
        self.assertEqual(json.load(open(os.path.join(d, "Local State"))), {"keep": 1})

    def test_resume_render_uses_helper(self):
        seen = {}
        out = os.path.join(self.tmp, "r.pdf")

        def fake_run(args, **kw):
            seen["args"] = args
            open(out, "wb").write(b"%PDF" + b"x" * 5000)
        with mock.patch.object(clp, "browser", lambda: "msedge-stub.exe"), \
                mock.patch.object(resume_pdf.subprocess, "run", fake_run), \
                mock.patch.object(resume_pdf.time, "sleep", lambda s: None):
            resume_pdf.render("<html></html>", out)
        self.assertIn("--disable-features=AutofillAiWalletPrivatePasses", seen["args"])


if __name__ == "__main__":
    unittest.main()
