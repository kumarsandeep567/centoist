"""tg.py keeps each message it reads from Telegram until it has printed it, so a listener stopped between getUpdates
and print loses nothing. Standard library only, no network."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import io
import os
import sys
import tempfile
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
import tg  # noqa: E402

ALLOW = "111"


def update(uid, mid, text):
    return {"update_id": uid, "message": {"message_id": mid, "date": 0, "text": text,
                                          "chat": {"id": 111}, "from": {"id": 111}}}


class LogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (tg.INBOX, tg.LOG, tg.STATE, tg.config, tg._call)
        tg.INBOX = os.path.join(self.tmp.name, "inbox")
        tg.LOG = os.path.join(tg.INBOX, "messages.jsonl")
        tg.STATE = os.path.join(self.tmp.name, "state.json")
        tg.config = lambda: {"allow": [ALLOW], "TELEGRAM_BOT_TOKEN": "x"}
        self.queue = []
        tg._call = lambda cfg, method, params=None, **kw: (self.queue.pop(0) if method == "getUpdates" and self.queue
                                                           else [])

    def tearDown(self):
        tg.INBOX, tg.LOG, tg.STATE, tg.config, tg._call = self.saved
        self.tmp.cleanup()

    def test_killed_before_print_is_replayed(self):
        self.queue.append([update(10, 5, "skip the 11")])
        items = tg.poll(0)                     # read and confirmed with Telegram, then the process "dies"
        self.assertEqual(items[0]["text"], "skip the 11")
        self.assertEqual(tg._state()["offset"], 11)
        self.assertEqual([m["text"] for m in tg.unprinted()], ["skip the 11"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(tg.wait(1), 0)    # the next listener prints it before polling again
        self.assertIn("skip the 11", out.getvalue())
        self.assertEqual(tg.unprinted(), [])

    def test_printed_message_not_replayed(self):
        self.queue.append([update(20, 6, "hello")])
        with contextlib.redirect_stdout(io.StringIO()):
            tg._print(tg.poll(0))
        self.assertEqual(tg.unprinted(), [])

    def test_other_senders_not_logged(self):
        u = update(30, 7, "spam")
        u["message"]["from"]["id"] = 999
        self.queue.append([u])
        self.assertEqual(tg.poll(0), [])
        self.assertEqual(tg.unprinted(), [])


if __name__ == "__main__":
    unittest.main()
