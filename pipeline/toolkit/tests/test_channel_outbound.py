"""Centoist #10, outbound half of test_channel_guards: secrets are cut from Telegram text, and tg.py send redacts
every part of a message. Every value is fictional.
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TK = Path(__file__).resolve().parents[1]
for _p in (TK / "cli", TK):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import tg  # noqa: E402
import tg_nudge as tn  # noqa: E402

# Fake tokens are assembled here and below so the repo's secret scan never sees a token shape.
SECRETS = [
    "123456789:AA" + "x" * 33,
    "sk-abcdefgh",
    "ghp_" + "a1" * 18,
    "github_pat_" + "a1_" * 10,
    "xox" + "b-123456-abcdef",
    "AKIA" + "Z" * 16,
    "AIza" + "b2" * 18,
    "aB3dE5fG7hJ9kL2mN4pQ6rS8tU0vW1xY",                     # a long random run outside a url
    "f0" * 32,
    "DICE_API_KEY=abcd1234efgh5678",
    "Authorization: Bearer abc123def456ghi789",
    "https://jobs.example.com/verify?token=abc123def456ghi",
    "https://jobs.example.com/verify?code=482913",
    "https://api.telegram.org/bot123456789:AA" + "y" * 33 + "/getMe",
    "https://example.org/?k=sk-abcdefgh",
    "https://example.org/?password=hunter2x",
    "**Password:** hunter2x",
    "Your code is 482913",
    "12 Example Street, Springfield",
    "Ship to Apt 4B",
]

class Secrets(unittest.TestCase):
    def test_secrets_are_cut(self):
        for secret in SECRETS:
            with self.subTest(secret=secret):
                self.assertEqual(tn.redact("ok\n" + secret + "\nend", limit=None), ("ok\n[in terminal]\nend", True))


    def test_env_assignments_and_emphasis_forms(self):
        for secret in ("AWS_SECRET_ACCESS_KEY=abc123/def456/ghi789jkl", "PRIVATE_KEY=abc123def456ghi789",
                       "ACCESS_KEY=abc123def456ghi789", "export SESSION_TOKEN='abc123def456'",
                       "aws_secret_access_key: abc123/def456/ghi789jkl", '{"private_key": "abc123def456"}',
                       "DB_PASSWORD=hunter", "note: see DB_PASSWORD=hunter", "db_password: hunter2x", "**API_SECRET**=abc123def456",
                       "*DB_PASSWORD*: hunter2x", "*Password:* hunter2x", "__Password:__ hunter2x",
                       "_Password:_ hunter2x", "***Password:*** hunter2x", "*Password*: hunter2x",
                       "~~Password:~~ hunter2x", "`Password:` hunter2x", "||Password:|| hunter2x",
                       "Your *code* is _482913_", "_12 Example Street_"):
            with self.subTest(secret=secret):
                self.assertEqual(tn.redact("ok\n" + secret + "\nend", limit=None), ("ok\n[in terminal]\nend", True))

    def test_names_that_are_not_secrets_pass(self):
        for line in ("Set TELEGRAM_BOT_TOKEN in pipeline/.env.", "TELEGRAM_BOT_TOKEN: missing", "DB_PASSWORD: missing.",
                     "DICE_API_KEY=<your key>", "SORT_KEY=posted and MAX_RETRIES=3",
                     "dedup_key: acme-swe-2026, sort_key=posted_2026",
                     "https://jobs.example.com/o?board_key=acme2026abcd",
                     "*Type the password* and finish _account creation_.", "Run *setup*, then check status_v2.md."):
            with self.subTest(line=line):
                self.assertEqual(tn.redact(line, limit=None), (line, False))


class Send(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(mock.patch.object(tg, "config", return_value={"allow": ["1"]}))
        self.call = stack.enter_context(mock.patch.object(tg, "_call"))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))

    def file(self, name, text="x"):
        path = self.temp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_message_title_labels_and_buttons_are_redacted(self):
        url = "https://jobs.example.com/9900000001"
        tg.send("plain " * 800 + "\nsk-abcdefgh", title="ghp_abcdefgh", click="https://x.example.org/?code=482913",
                actions=[("xox" + "b-abcdefgh", url), ("leak", "https://example.org/?k=sk-abcdefgh")])
        sent = str(self.call.call_args_list)
        self.assertNotIn("abcdefgh", sent)
        self.assertNotIn("482913", sent)
        self.assertEqual("".join(c.args[2]["text"] for c in self.call.call_args_list).count("plain"), 800)
        markup = self.call.call_args_list[-1].args[2]["reply_markup"]["inline_keyboard"]
        self.assertEqual(markup, [[{"text": "[in terminal]", "url": url}]])

    def test_command_line_body(self):
        body = self.file("msg.txt", "Acme is on the review page. sk-abcdefgh")
        private = self.file("answers-private.md", "1980-01-31")
        env = dict(os.environ, TELEGRAM_BOT_TOKEN="123:fake", TELEGRAM_ALLOW_FROM="1")

        def run(path):
            return subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", str(TK / "cli" / "tg.py"), "send",
                                   "--dry", "--body", str(path)], env=env, capture_output=True, text=True,
                                  encoding="utf-8", timeout=60)

        ok = run(body)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("[in terminal]", ok.stdout)
        self.assertNotIn("abcdefgh", ok.stdout)
        for path in (private, TK / "README.md"):
            bad = run(path)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("refusing", bad.stderr)
            self.assertNotIn("1980", bad.stdout + bad.stderr)


if __name__ == "__main__":
    unittest.main()
