"""tg_nudge tests. Standard library only.

Never sends: `send` and `log` are stubbed, state lives in a temp dir, and the profile address is replaced with made-up
values (`_address_values` stub).
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime as dt
import json
import os
import sys
import tempfile
import time
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
import tg_nudge as tn  # noqa: E402

FAKE_ADDRESS = ["123 Oak Street", "Apt 3", "62704-1234"]


def _iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class _Base(unittest.TestCase):
    def setUp(self):
        self._saved = {k: getattr(tn, k) for k in ("_address_values", "send", "log", "in_hours", "DELAY", "STATE",
                                                    "STATE_DIR")}
        tn._address_values = lambda: list(FAKE_ADDRESS)

    def tearDown(self):
        for k, v in self._saved.items():
            setattr(tn, k, v)

    def red(self, text):
        return tn.redact(text)[0]


# --- the transcript check counts only user / assistant entries written after the stop -------------------------
class DeliverActivityTests(_Base):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        tn.STATE_DIR = d
        tn.STATE = os.path.join(d, "state.json")
        tn.DELAY = 0
        tn.in_hours = lambda utc=None: True
        self.sent, self.logs = [], []
        tn.send = lambda msg: (self.sent.append(msg), "tg: sent")[1]
        tn.log = lambda event, outcome, token=None, reason=None, **kw: self.logs.append((event, outcome, reason))
        self.stop_at = time.time() - 300           # the file written below is newer than stop_at + 20
        self.tr = os.path.join(d, "t.jsonl")

    def tearDown(self):
        super().tearDown()
        self.tmp.cleanup()

    def _run(self, after):
        base = [
            {"type": "user", "timestamp": _iso(self.stop_at - 30), "message": {"content": "do the thing"}},
            {"type": "assistant", "timestamp": _iso(self.stop_at - 1),
             "message": {"content": [{"type": "text", "text": "Done. Which role next?"}]}},
            {"type": "system", "subtype": "stop_hook_summary", "timestamp": _iso(self.stop_at + 0.03)},
            {"type": "system", "subtype": "turn_duration", "timestamp": _iso(self.stop_at + 0.04)},
        ]
        with open(self.tr, "w", encoding="utf-8") as fh:
            for e in base + after:
                fh.write(json.dumps(e) + "\n")
        with open(tn.STATE, "w", encoding="utf-8") as fh:
            json.dump({"token": "T1", "stop_at": self.stop_at, "transcript": self.tr}, fh)
        tn.deliver("T1")

    def test_away_summary_after_stop_is_not_activity(self):
        # a system away_summary entry written after Stop is not new work
        self._run([{"type": "system", "subtype": "away_summary", "timestamp": _iso(self.stop_at + 182)},
                   {"type": "last-prompt"}, {"type": "mode"}])
        self.assertEqual(len(self.sent), 1, self.logs)
        self.assertIn("Which role next?", self.sent[0])

    def test_assistant_after_stop_skips(self):
        self._run([{"type": "assistant", "timestamp": _iso(self.stop_at + 5),
                    "message": {"content": [{"type": "text", "text": "working"}]}}])
        self.assertEqual(self.sent, [])

    def test_hook_injected_user_entry_after_stop_skips(self):
        # a task notification arrives as type "user": Claude is working again
        self._run([{"type": "user", "timestamp": _iso(self.stop_at + 3), "origin": {"kind": "task-notification"},
                    "message": {"content": "<task-notification>done</task-notification>"}}])
        self.assertEqual(self.sent, [])

    def test_user_entry_without_timestamp_after_newer_entry_skips(self):
        # when unsure (no timestamp on a user / assistant entry past the stop), do not send
        self._run([{"type": "system", "subtype": "away_summary", "timestamp": _iso(self.stop_at + 182)},
                   {"type": "user", "message": {"content": "typed"}}])
        self.assertEqual(self.sent, [])


# --- verification codes --------------------------------------------------------------------------------------
class CodeTests(_Base):
    def test_code_on_line_after_keyword(self):
        out = self.red("Workday sent the code:\n\n**246810**\n\nType it in the tab.")
        self.assertNotIn("246810", out)
        self.assertIn("Type it in the tab.", out)

    def test_spaced_code(self):
        self.assertNotIn("456", self.red("Your code is 123 456"))

    def test_standalone_digits_in_a_code_turn(self):
        out = self.red("Oracle wants a verification step.\n\nThe email says 7012345, valid 10 minutes.")
        self.assertNotIn("7012345", out)


# --- ZIP codes -----------------------------------------------------------------------------------------------
class ZipTests(_Base):
    def test_zip_keyword(self):
        self.assertNotIn("62701", self.red("ZIP 62701 is in the form"))

    def test_state_comma_zip(self):
        self.assertNotIn("62701", self.red("City is Springfield IL, 62701"))

    def test_lower_case_state(self):
        self.assertNotIn("62701", self.red("springfield, il 62701"))

    def test_address_zip_plus4_prefix(self):
        self.assertNotIn("62704", self.red("The form took 62704 only"))

    def test_address_zip_plus4_whole(self):
        out = self.red("It wants 62704-1234 there")
        self.assertNotIn("1234", out)
        self.assertNotIn("62704", out)


# --- street addresses ----------------------------------------------------------------------------------------
class StreetTests(_Base):
    def test_profile_address_abbreviated(self):
        out = self.red("Address 1 is 123 Oak St. on the form")
        self.assertNotIn("Oak", out)
        self.assertNotIn("42 ", out)

    def test_two_line_address(self):
        out = self.red("Typed:\n17 Maple\nStreet\nDone.")
        self.assertNotIn("17 Maple", out)
        self.assertNotIn("Maple", out)
        self.assertIn("Done.", out)

    def test_unit_word(self):
        self.assertNotIn("4B", self.red("Address 2 should be Suite 4B"))

    def test_more_suffixes(self):
        self.assertNotIn("Oakridge", self.red("They live at 9 Oakridge Trail now"))


# --- SSN, passwords, fences ----------------------------------------------------------------------------------
class SecretTests(_Base):
    def test_ssn_without_dashes(self):
        self.assertNotIn("123456789", self.red("The SSN box wanted 123456789"))
        self.assertNotIn("6789", self.red("social security 123 45 6789"))

    def test_password_is(self):
        self.assertNotIn("hunter2", self.red("Password is hunter2"))
        self.assertNotIn("Hunter2", self.red("pw = Hunter2!"))
        self.assertNotIn("Hunter2", self.red("the password `Hunter2!` worked"))

    def test_password_ask_stays(self):
        # the Workday sign-in ask must reach the phone
        for line in ("Workday: type the password and finish account creation, then say signed in.",
                     "Pause at the password field for you."):
            self.assertEqual(tn.redact(line), (line, False))

    def test_tilde_fence(self):
        out = self.red("Here:\n~~~\nsecret resume text\n~~~\nafter")
        self.assertNotIn("secret", out)
        self.assertIn("after", out)

    def test_unterminated_fence(self):
        out = self.red("Before\n```\nsecret resume text\nmore")
        self.assertNotIn("secret", out)
        self.assertIn("Before", out)


# --- ordinary lines must stay readable ---------------------------------------------------------------------------
class OrdinaryTests(_Base):
    def test_unchanged(self):
        for line in ("Ran 68 tests in 4.2s, OK.",
                     "Submitted 3 roles on 2099-11-25; score 7 for Example Corp, 8 for Acme Labs.",
                     "Committed abcdef12 and 1234abcd.",
                     "The queue has 12 roles from 2025 and 2026.",
                     "Fixed issue #123 in the code review, 12 files changed."):
            out, cut = tn.redact(line)
            self.assertEqual(out, line)
            self.assertFalse(cut, line)

    def test_password_mention_and_neighbour_line(self):
        # "the password." names no value; the line above it is not cut because of it
        text = ("1. Example Corp (score 8): the essay waits on you.\n"
                "2. Acme Labs (score 7): Workday wants an account; you type the password.")
        self.assertEqual(tn.redact(text), (text, False))

    def test_date_after_a_code_line(self):
        text = "I changed the code in gate.py:\n- 2099-11-25 location fix, 12 tests"
        self.assertEqual(tn.redact(text), (text, False))


# --- minor: a turn that messaged through `from tg import send` or digest.py counts as messaged ---------------------
class SentTests(unittest.TestCase):
    def _turn(self, cmd):
        return [{"type": "user", "message": {"content": "go"}},
                {"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "Sent."}]}}]

    def test_from_tg_import_send(self):
        cmd = "python -I - <<'EOF'\nimport sys; sys.path.insert(0, 'toolkit/cli')\nfrom tg import send\nsend('hi')\nEOF"
        self.assertTrue(tn.last_turn(self._turn(cmd))[1])

    def test_digest(self):
        self.assertTrue(tn.last_turn(self._turn("python -I -X utf8 toolkit/cli/digest.py --submitted 2"))[1])

    def test_unrelated_command(self):
        self.assertFalse(tn.last_turn(self._turn("git status"))[1])


if __name__ == "__main__":
    unittest.main()
