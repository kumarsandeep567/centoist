"""tg.py allows one listener at a time: a second `wait` does not compete with the first for Telegram's updates
(HTTP 409). Standard library only, no network."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import os
import subprocess
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TK, "cli")
sys.path.insert(0, CLI)
import tg  # noqa: E402


class ListenerLockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (tg.INBOX, tg.LOCK)
        tg.INBOX = os.path.join(self.tmp.name, "inbox")
        tg.LOCK = os.path.join(tg.INBOX, "listener.lock")

    def tearDown(self):
        tg.INBOX, tg.LOCK = self.saved
        self.tmp.cleanup()

    def test_second_taker_is_refused_and_told_the_holder(self):
        first, holder = tg.listener_lock()
        self.assertIsNotNone(first)
        self.assertIsNone(holder)
        try:
            second, holder = tg.listener_lock()
            self.assertIsNone(second)
            self.assertIn(f"pid {os.getpid()}", holder)
        finally:
            first.close()

    def test_lock_is_free_again_once_the_holder_lets_go(self):
        first, _ = tg.listener_lock()
        first.close()                      # what the OS does when the holder exits or is killed
        again, holder = tg.listener_lock()
        self.assertIsNotNone(again)
        self.assertIsNone(holder)
        again.close()

    def test_another_process_is_refused_while_held(self):
        first, _ = tg.listener_lock()
        try:
            code = ("import sys; sys.path.insert(0, %r); import tg; tg.INBOX = %r; tg.LOCK = %r; "
                    "h, who = tg.listener_lock(); print('GOT' if h else 'REFUSED ' + who)"
                    % (CLI, tg.INBOX, tg.LOCK))
            out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True,
                                 timeout=60).stdout
            self.assertTrue(out.startswith("REFUSED"), out)
            self.assertIn(f"pid {os.getpid()}", out)
        finally:
            first.close()


if __name__ == "__main__":
    unittest.main()
