"""`setup` support: the profile.example/ guard, setup readiness and sign-off (cli/setup_check.py), and what the
experience bank counts as evidence (resume_eval.bank_text / _evidence_chunks). Standard library only; temp profiles
only, no browser, no network."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLKIT = Path(__file__).resolve().parents[1]
PIPELINE = TOOLKIT.parent
for _p in (str(TOOLKIT / "cli"), str(TOOLKIT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import profile as _profile  # noqa: E402
import resume_eval as rev  # noqa: E402

ANSWERS = {
    "profile": {"first_name": "Sam", "last_name": "Example", "email": "sam@example.org", "city": "Dayton",
                "state": "OH", "state_name": "Ohio", "country": "United States"},
    "address": {"address1": "", "address2": "", "city": "Dayton", "county": "", "state": "OH", "state_name": "Ohio",
                "zip": "", "country": "United States"},
    "rules": [{"q": r"sponsor", "text": "No", "a": [r"^no\b"]},
              {"q": r"\bcitizen", "text": "Yes", "a": [r"^yes\b"]}],
    "eeo": {},
}


def run(env, *args, code=None):
    cmd = [sys.executable, "-I", "-X", "utf8"] + (["-c", code] if code else [str(TOOLKIT / "cli" / "setup_check.py")])
    return subprocess.run(cmd + list(args), env=env, cwd=PIPELINE, capture_output=True, text=True, encoding="utf-8")


class ExampleProfileGuard(unittest.TestCase):
    def env(self, path):
        env = dict(os.environ, CENTOIST_PROFILE=str(path))
        env.pop("TOOLKIT", None)
        return env

    def test_example_profile_and_subfolders_refused(self):
        for path in (_profile.EXAMPLE_PROFILE, _profile.EXAMPLE_PROFILE / "experience", _profile.EXAMPLE_PROFILE / "x"):
            r = run(self.env(path), code="import sys; sys.path.insert(0, 'toolkit'); import profile")
            self.assertNotEqual(r.returncode, 0, path)
            self.assertIn("profile.example", r.stderr)
            self.assertIn("ProfilePathError", r.stderr)
            with self.assertRaises(_profile.ProfilePathError):
                _profile.check_profile_path(path)

    def test_other_paths_allowed(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for path in (Path(tmp.name), _profile.ROOT / "profile.example2", _profile.DEFAULT_PROFILE):
            self.assertEqual(_profile.check_profile_path(path), Path(path).resolve())


class SetupReadiness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "my profile"
        self.root.mkdir()
        self.env = dict(os.environ, CENTOIST_PROFILE=str(self.root))
        self.env.pop("TOOLKIT", None)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def complete(self, confirmed="experience/acme-engineer.md"):
        self.write("answers.md", "# Answers\n\n- Full name: Sam Example\n")
        self.write("form-answers.json", json.dumps(ANSWERS))
        self.write("settings.json", json.dumps({"tracks": ["backend"], "track_labels": {"backend": "Backend"}}))
        self.write("resumes/backend/Resume-Backend.md", "# **Sam Example**\n")
        self.write("resumes/backend/Resume-Backend.pdf", "%PDF-1.4 stub")
        self.write(confirmed, "# Acme: Engineer (2024 - Present)\nconfirmed: user, 2099-01-02\n\n## Work\n")

    def test_empty_profile_lists_everything(self):
        r = run(self.env)
        self.assertEqual(r.returncode, 1)
        for part in ("NOT READY", "answers.md is missing", "form-answers.json is missing", "no track has its resume",
                     "confirmed: user, <date>", "no setup sign-off"):
            self.assertIn(part, r.stdout)

    def test_sign_off_then_ready(self):
        self.complete()
        r = run(self.env)
        self.assertEqual(r.returncode, 1)
        self.assertEqual([l for l in r.stdout.splitlines() if l.startswith("  - ")], ["  - no setup sign-off in setup.json"])
        r = run(self.env, "--sign-off", "   ")
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUSED", r.stdout)
        r = run(self.env, "--sign-off", "Yes, setup is done")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        record = json.loads((self.root / "setup.json").read_text(encoding="utf-8"))
        self.assertRegex(record["signed_off"], r"^user, \d{4}-\d{2}-\d{2}$")
        self.assertEqual(record["user_words"], "Yes, setup is done")
        self.assertNotIn("Sam", r.stdout)                     # file names and keys only, never profile values
        r = run(self.env)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(r.stdout.startswith("READY"))

    def test_sign_off_refused_until_the_rest_is_ready(self):
        self.complete()
        (self.root / "resumes/backend/Resume-Backend.pdf").unlink()
        r = run(self.env, "--sign-off", "setup is done")
        self.assertEqual(r.returncode, 1)
        self.assertIn("REFUSED", r.stdout)
        self.assertFalse((self.root / "setup.json").exists())

    def test_a_session_that_stopped_early_is_not_ready(self):
        self.complete()
        for bad in ({"signed_off": "user, 2099-01-02"}, {"signed_off": "2099-01-02", "user_words": "ok"},
                    {"signed_off": "user, someday", "user_words": "ok"}, []):
            self.write("setup.json", json.dumps(bad))
            self.assertEqual(run(self.env).returncode, 1, bad)

    def test_sample_values_and_missing_address_block(self):
        self.complete()
        self.write("answers.md", "- Full name: Alex Rivera\n")
        data = json.loads(json.dumps(ANSWERS))
        data["address"] = {"address1": "", "city": "Dayton"}
        self.write("form-answers.json", json.dumps(data))
        r = run(self.env, "--sign-off", "done")
        self.assertEqual(r.returncode, 1)
        self.assertIn("answers.md still holds the Alex Rivera sample", r.stdout)
        self.assertIn("address lacks state, state_name, country", r.stdout)

    def test_bad_rule_pattern_found_at_setup(self):
        self.complete()
        data = json.loads(json.dumps(ANSWERS))
        data["rules"].append({"q": "years (of", "text": "3"})
        self.write("form-answers.json", json.dumps(data))
        r = run(self.env, "--sign-off", "done")
        self.assertEqual(r.returncode, 1)
        self.assertIn("pattern fails to load", r.stdout)
        self.assertNotIn("Traceback", r.stderr)

    def test_unparseable_form_answers(self):
        self.complete()
        self.write("form-answers.json", "{not json")
        r = run(self.env)
        self.assertIn("form-answers.json does not parse", r.stdout)

    def test_citizenship_and_sponsorship_warnings(self):
        self.complete()
        data = json.loads(json.dumps(ANSWERS))
        data["rules"] = []
        self.write("form-answers.json", json.dumps(data))
        r = run(self.env)
        self.assertIn("WARN no U.S. citizenship answer", r.stdout)
        self.assertIn("WARN no sponsorship answer", r.stdout)

    def test_new_grad_confirms_education_or_a_project(self):
        for confirmed in ("experience/education.md", "experience/projects/thesis-tool.md"):
            with self.subTest(confirmed=confirmed):
                for p in (self.root / "experience").rglob("*.md"):
                    p.unlink()
                self.complete(confirmed=confirmed)
                r = run(self.env, "--sign-off", "setup is done")
                self.assertEqual(r.returncode, 0, r.stdout)
                (self.root / "setup.json").unlink()

    def test_confirmed_line_in_meta_files_does_not_count(self):
        self.complete(confirmed="experience/skills.md")
        r = run(self.env, "--sign-off", "done")
        self.assertIn("confirmed: user, <date>", r.stdout)


class BankEvidence(unittest.TestCase):
    """Only real work counts as bank evidence ("BANK HAS IT" and the gate's bank_skip check)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ex = Path(tmp.name) / "experience"
        (self.ex / "projects").mkdir(parents=True)
        saved = (_profile.EXPERIENCE, rev._EVID, rev.OWN_WRITEUPS)
        _profile.EXPERIENCE, rev._EVID, rev.OWN_WRITEUPS = self.ex, None, {}

        def restore():
            _profile.EXPERIENCE, rev._EVID, rev.OWN_WRITEUPS = saved
        self.addCleanup(restore)

    def write(self, name, text):
        (self.ex / name).write_text(text, encoding="utf-8")
        rev._EVID = None

    def labels(self, skill):
        return [label for label, _ in rev.bank_evidence(skill, limit=10)]

    def test_open_questions_team_items_and_source_lines_are_not_evidence(self):
        self.write("acme-engineer.md", (
            "# Acme: Engineer (2024 - Present)\nconfirmed: user, 2099-01-02\n\n"
            "## Billing service\n\n**Stack:** Python, PostgreSQL.\n**Sources:** inbox/kafka-notes.md; resume 2024.\n"
            "Ran the nightly reports in Airflow (source: user, 2099-01-02 via Rust notes).\n\n"
            "### Open questions\n\n- Did the queue run on Kafka?\n\n"
            "## Team items\n\nSee team-items.md: item 2 (Kubernetes migration, undecided).\n\n"
            "## Open questions\n\n- Terraform or CloudFormation for the stack?\n"))
        self.assertEqual(self.labels("Python"), ["acme-engineer.md"])
        self.assertEqual(self.labels("Airflow"), ["acme-engineer.md"])
        for skill in ("Kafka", "Kubernetes", "Terraform/IaC", "Rust"):
            self.assertEqual(self.labels(skill), [], skill)

    def test_section_after_a_skipped_one_counts_again(self):
        self.write("acme-engineer.md", "# Acme\n\n## Open questions\n\n- Kafka?\n\n## Deploys\n\nShipped Docker images.\n")
        self.assertEqual(self.labels("Docker"), ["acme-engineer.md"])
        self.assertEqual(self.labels("Kafka"), [])

    def test_team_items_count_only_the_approved_wording_of_cleared_items(self):
        self.write("team-items.md", (
            "# Team items\n\n"
            "## 1. Permissions model (Acme, 2025)\n\nstatus: cleared\n"
            "What happened: the lead wrote the Rust policy engine; Sam implemented the checks.\n"
            "Approved wording: \"Co-designed a permissions model and implemented its policy checks in\n"
            "Python\"\n\n"
            "## 2. Worker migration (Acme, 2025)\n\nstatus: undecided\nWhat happened: Sam wrote a Helm chart.\n"
            "Approved wording: \"Migrated the worker to Kubernetes\"\n\n"
            "## 3. Data platform (Acme, 2024)\n\nstatus: declined\nApproved wording: \"Built Snowflake pipelines\"\n\n"
            "## 4. Queue (Acme, 2024)\n\nstatus: cleared\nWhat happened: the team ran Kafka.\n\n"
            "## Decisions log\n\n- 2099-01-02, item 1: cleared.\n"))
        self.assertEqual(self.labels("Python"), ["team item 1 (cleared)"])   # the wrapped wording stays one wording
        for skill in ("Rust", "Kubernetes", "Snowflake/BigQuery", "Kafka"):
            self.assertEqual(self.labels(skill), [], skill)

    def test_education_and_projects_still_count(self):
        self.write("education.md", "# Education\n\n## State University: MS CS (2021 - 2023)\n\n"
                                   "- Course project: a search service in Go with Redis caching\n")
        (self.ex / "projects" / "digest.md").write_text("# Digest\n\nBuilt with Python and Docker.\n", encoding="utf-8")
        rev._EVID = None
        self.assertEqual(self.labels("Redis"), ["education.md"])
        self.assertEqual(self.labels("Docker"), [os.path.join("projects", "digest.md")])

    def test_bank_text_keeps_work_lines(self):
        text = "# R\n**Sources:** x\nconfirmed: user, 2099-01-01\n- Source: resume\n**Results:** cut p95 (source: user)\n"
        self.assertEqual(rev.bank_text(text), "# R\n**Results:** cut p95 ")


if __name__ == "__main__":
    unittest.main()
