"""Pre-commit safety check. Standard library only; no git calls."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("precommit_check", os.path.join(os.path.dirname(HERE), "cli", "precommit_check.py"))
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


class PathTests(unittest.TestCase):
    def test_private_paths_refused(self):
        for p in ("profile/answers.md", "profile/resumes/base.pdf", "profile/form-answers.json", "profile/consents.json",
                  "profile/settings.json", "answers-private.md", "pipeline/.form-log/x.jsonl", "form-answers.json",
                  "form-answers.json.bak", "pipeline/form-answers.json", "docs/consents.json", "submit-approvals.json",
                  "pipeline/submit-approvals.json.lock", "pipeline/interview-prep/acme.md",
                  "references.md", "references/a.md", "pipeline/.env", ".env", "resume-evals/x.json",
                  "resumes/archive/drafts/a.pdf", "answers.md", "resumes/backend/Resume-Backend.pdf", "essays/x.md",
                  "experience/skills.md", "pipeline/jobs/2099-11-25-x.md", "pipeline/jobs/closed/applied/x.md",
                  "pipeline/jobs.db", "pipeline/README.md", "pipeline/NEEDS-YOU.md", "pipeline/reminders/d.ics",
                  "pipeline/WORK/rows.md", "pipeline/.tg-state.json", "pipeline/.watch-state.json",
                  "pipeline/.claude/settings.local.json", "pipeline/.claude/tg-nudge/log.jsonl"):
            self.assertTrue(pc.check_paths([p]), p)

    def test_normal_paths_pass(self):
        for p in ("pipeline/CLAUDE.md", "pipeline/toolkit/form_rules.py", "pipeline/prompts/answers_review.md",
                  "pipeline/scripts/build_index.py", "pipeline/.env.example", "README.md", "docs/browser-harness.md",
                  "pipeline/toolkit/tests/test_precommit.py"):
            self.assertEqual(pc.check_paths([p]), [], p)

    def test_example_profile_allowed(self):
        for p in ("profile.example/form-answers.json", "profile.example/consents.json", "profile.example/settings.json",
                  "profile.example/answers.md", "profile.example/answers-private.example.md",
                  "profile.example/experience/skills.md", "profile.example/essays/STYLE.md"):
            self.assertEqual(pc.check_paths([p]), [], p)

    def test_setup_inbox_refused_at_any_depth(self):
        for p in ("profile/inbox/resume.pdf", "my-profile/inbox/Resume.docx", "inbox/linkedin-export.zip",
                  "a/b/c/inbox/notes.md", "profile.example/inbox/resume.pdf", "profile/Inbox/resume.pdf",
                  "INBOX/export.zip"):
            out = pc.check_paths([p])
            self.assertTrue(out, p)
            self.assertIn("setup source files", out[0], p)

    def test_inbox_named_files_pass(self):
        for p in ("inbox.md", "docs/inbox.md", "pipeline/toolkit/inbox.py", "pipeline/prompts/inbox-notes.md",
                  "profile.example/inbox.md", "pipeline/toolkit/tests/test_inbox.py"):
            self.assertEqual(pc.check_paths([p]), [], p)

    def test_only_the_example_folder_is_exempt(self):
        for p in ("profile.examples/form-answers.json", "x/profile.example/form-answers.json",
                  "profile.example.bak/consents.json"):
            self.assertTrue(pc.check_paths([p]), p)


class HookEnvTests(unittest.TestCase):
    """Centoist #13: the test run must not see the git variables a hook is started with."""

    def test_run_tests_drops_git_variables(self):
        hook = {"GIT_DIR": "/nowhere/acme/.git", "GIT_INDEX_FILE": "/nowhere/acme/.git/index",
                "GIT_WORK_TREE": "/nowhere/acme", "GIT_COMMON_DIR": "/nowhere/acme/.git",
                "GIT_OBJECT_DIRECTORY": "/nowhere/acme/.git/objects", "GIT_CONFIG_PARAMETERS": "'core.bare'='true'",
                "CENTOIST_PROBE": "kept"}
        child = ("import os, unittest\n"
                 "class T(unittest.TestCase):\n"
                 "    def test_env(self):\n"
                 "        self.assertEqual([k for k in os.environ if k.upper().startswith('GIT_')], [])\n"
                 "        self.assertEqual(os.environ.get('CENTOIST_PROBE'), 'kept')\n")
        with tempfile.TemporaryDirectory() as d:
            tests = Path(d) / "toolkit" / "tests"
            tests.mkdir(parents=True)
            (tests / "test_child_env.py").write_text(child, encoding="utf-8")
            with mock.patch.object(pc, "PIPE", Path(d)), mock.patch.dict(os.environ, hook):
                ok, tail = pc.run_tests()
                self.assertEqual(os.environ["GIT_DIR"], hook["GIT_DIR"])   # the hook's own environment is untouched
        self.assertTrue(ok, tail)


class SourceTests(unittest.TestCase):
    def test_backspace_refused(self):
        bad = b'R = "' + bytes([8]) + b'word"\n'          # what "\b" in a non-raw string becomes
        out = pc.check_source("x.py", bad)
        self.assertTrue(any("control character 0x08" in o for o in out))

    def test_broken_string_refused(self):
        bad = b'h = hint("%s\n%s" % (a, b))\n'             # a "\n" written out as a real line break
        self.assertTrue(any("does not parse" in o for o in pc.check_source("x.py", bad)))

    def test_clean_source_passes(self):
        good = b'import re\nR = re.compile(r"\\bword\\b")\nS = "tab\\tok"\n'
        self.assertEqual(pc.check_source("x.py", good), [])

    def test_crlf_and_bom_pass(self):
        self.assertEqual(pc.check_source("x.py", b'\xef\xbb\xbfx = 1\r\ny = 2\r\n'), [])


if __name__ == "__main__":
    unittest.main()
