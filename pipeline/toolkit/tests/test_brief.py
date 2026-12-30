"""Unit tests for toolkit/cli/brief.py."""
import os
import sys
import tempfile
import unittest
from unittest import mock

CLI_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "cli"))
if CLI_DIR not in sys.path:
    sys.path.insert(0, CLI_DIR)

import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import brief  # noqa: E402


class TestBriefBuilder(unittest.TestCase):
    def _assert_privacy(self, text):
        p = brief._profile
        self.assertIn(f"Do NOT open {p.rel(p.ANSWERS_MD)}", text)
        self.assertIn(p.rel(p.ANSWERS_PRIVATE), text)
        self.assertIn(p.rel(p.FORM_ANSWERS), text)
        self.assertIn(p.rel(p.REFERENCES) + "*", text)

    def test_triage_board(self):
        out = brief.build_brief(
            "triage-board",
            "C:/tmp/w9999/BD",
            notes="rows were deduped. Acme has another role queued.",
        )
        self.assertIn("C:/tmp/w9999/BD/rows.md", out)
        self.assertIn("C:/tmp/w9999/BD/scored.py", out)
        self.assertIn("Acme has another role queued.", out)
        self.assertIn("(non-employer checks are per posting)", out)
        self.assertIn("i = the row number N as an int", out)
        self.assertNotIn("{ROWS:", out)
        self.assertNotIn("{known duplicates", out)
        self._assert_privacy(out)

    def test_triage_li(self):
        out = brief.build_brief(
            "triage-li",
            "C:/tmp/w9999",
            part="A",
            notes="Easy Apply rows: note 'Easy Apply' in gaps.",
        )
        self.assertIn("C:/tmp/w9999/LI/A/rows.md", out)
        self.assertIn("C:/tmp/w9999/LI/A/scored.py", out)
        self.assertIn("i = the LinkedIn id as an int", out)
        self.assertIn("Easy Apply rows: note 'Easy Apply' in gaps.", out)
        self.assertNotIn("{ROWS:", out)
        self._assert_privacy(out)

    def test_pick(self):
        out = brief.build_brief("pick", "C:/tmp/w9999/pick")
        self.assertIn("prompts/resume_pick.md", out)
        self.assertIn("C:/tmp/w9999/pick", out)
        self.assertIn("C:/tmp/w9999/pick/results/pick.json", out)
        self.assertIn("Never open key.json", out)
        self._assert_privacy(out)

    def test_cap(self):
        out = brief.build_brief(
            "cap",
            "C:/tmp/w9999",
            companies=["Acme Corp (Greenhouse board acme, AI Engineer, remote US)"],
        )
        self.assertIn("1. Acme Corp (Greenhouse board acme, AI Engineer, remote US)", out)
        self.assertIn("C:/tmp/w9999/cap_results.md", out)
        self.assertIn("plain HTTP GETs of public ATS JSON APIs", out)
        self.assertIn("boards-api.greenhouse.io/v1/boards/<token>/jobs", out)
        self.assertIn("employer notes (incl. confirmed employer posting URL or 'not found')", out)
        self.assertIn("Never report a cap or URL from a guess.", out)
        self.assertNotIn("{COMPANIES:", out)
        self._assert_privacy(out)

    def test_group3_note_only_when_sponsorship_is_needed(self):
        for needs in (False, None):
            with mock.patch.object(brief._profile, "needs_sponsorship", return_value=needs):
                out = brief.build_brief("employer", "C:/tmp/w9999", group="Group 3, IT staffing / consulting firms",
                                        postings=["Alpha Staffing | Software Engineer"])
            self.assertNotIn(brief.EMPLOYER_GROUP3_NOTE, out)
            self.assertIn("Check each posting on its own", out)

    @mock.patch.object(brief._profile, "needs_sponsorship", return_value=True)
    def test_employer_batch_and_single(self, _needs):
        batch = brief.build_brief(
            "employer",
            "C:/tmp/w9999",
            group="Group 3, IT staffing / consulting firms",
            postings=[
                "Alpha Staffing | Software Engineer | job file `jobs/2099-12-24-alpha.md` | freehire.",
                "Beta Consulting | Python Dev | job file `jobs/2099-12-24-beta.md` | freehire.",
            ],
        )
        self.assertIn("Check these 2 postings (Group 3, IT staffing / consulting firms)", batch)
        self.assertIn("1. Alpha Staffing", batch)
        self.assertIn("2. Beta Consulting", batch)
        self.assertIn(brief.EMPLOYER_GROUP3_NOTE, batch)
        self.assertLess(batch.index("2. Beta Consulting"), batch.index(brief.EMPLOYER_GROUP3_NOTE))
        self.assertLess(batch.index(brief.EMPLOYER_GROUP3_NOTE), batch.index("Find out:"))
        self.assertIn("C:/tmp/w9999/emp_results.md", batch)
        self.assertNotIn("{COMPANY}", batch)
        self._assert_privacy(batch)

        custom = brief.build_brief(
            "employer",
            "C:/tmp/w9999",
            group="Group 3, IT staffing / consulting firms",
            postings=["Alpha Staffing | Software Engineer"],
            notes="Custom employer note here.",
        )
        self.assertIn("Custom employer note here.", custom)
        self.assertNotIn(brief.EMPLOYER_GROUP3_NOTE, custom)
        self.assertLess(custom.index("Custom employer note here."), custom.index("Find out:"))

        other_group = brief.build_brief(
            "employer",
            "C:/tmp/w9999",
            group="Group 2, agencies hiding the client",
            postings=["Delta Agency | Data Engineer"],
        )
        self.assertNotIn(brief.EMPLOYER_GROUP3_NOTE, other_group)

        single = brief.build_brief(
            "employer",
            "C:/tmp/w9999",
            company="Gamma Recruiting",
            title="ML Engineer",
            location="Remote US",
            jobfile="jobs/2099-12-24-gamma.md",
            source="freehire",
            signs="unnamed client",
        )
        self.assertIn("Posting: Gamma Recruiting | ML Engineer | Remote US | job file `jobs/2099-12-24-gamma.md`", single)
        self.assertIn("Where it was found: freehire", single)
        self.assertIn("Signs seen so far: unnamed client", single)
        self._assert_privacy(single)

    def test_tailor(self):
        out = brief.build_brief(
            "tailor",
            "C:/tmp/w9999",
            jobs=["jobs/2099-12-24-acme-ai-engineer.md"],
            notes="Today is 2099-12-24. One job, resume: ml.",
        )
        self.assertIn("`jobs/2099-12-24-acme-ai-engineer.md`", out)
        self.assertIn("C:/tmp/w9999/ab", out)
        self.assertIn("Today is 2099-12-24. One job, resume: ml.", out)
        self.assertNotIn("{FILES}", out)
        self.assertNotIn("{ABROOT}", out)
        self.assertNotIn("{NOTES}", out)
        self._assert_privacy(out)

    def test_judge(self):
        out = brief.build_brief(
            "judge",
            "C:/tmp/w9999/ab",
            folders=["C:/tmp/w9999/ab/acme-ai-engineer"],
        )
        self.assertIn("prompts/resume_pick.md", out)
        self.assertIn('follow its "Two versions" section exactly', out)
        self.assertIn("## Inputs (filled in by the parent)", out)
        self.assertIn("- Folder: C:/tmp/w9999/ab/acme-ai-engineer", out)
        self.assertIn("Never open key.json", out)
        self._assert_privacy(out)

    def test_backslashes_in_supplied_text(self):
        # re.sub must not read "\\U" in a Windows path as an escape
        win = r"C:\Users\someone\scratch\w9999"
        out = brief.build_brief("triage-li", win, part="A", notes=r"See C:\Users\x\notes.md")
        self.assertIn(r"C:\Users\x\notes.md", out)
        self.assertIn("ROW id=<LinkedIn id>", out)
        emp = brief.build_brief("employer", win, group="Group 3", postings=[r"Acme | SWE | C:\Users\a.md"],
                                notes=r"note C:\Users\b", source=r"C:\Users\src", signs=r"\U sign")
        self.assertIn(r"C:\Users\a.md", emp)
        one = brief.build_brief("employer", win, company="Acme", title="SWE", location="Remote",
                                jobfile=r"C:\Users\j.md", source=r"C:\Users\src", signs="none")
        self.assertIn(r"C:\Users\src", one)

    def test_untrusted_policy_first_and_reminder_last(self):
        # Centoist #9: the shared policy opens every brief and the task is restated after everything else
        for kind in brief.KINDS:
            out = brief.build_brief(kind, "C:/tmp/w9999", part="A")
            self.assertTrue(out.startswith("Untrusted data policy:\n"), kind)
            tail = out.rstrip("\n").splitlines()[-4:]
            self.assertTrue(tail[0].startswith("Reminder: "), kind)
            self.assertTrue(tail[1].startswith("Task: ") and tail[2].startswith("Output: "), kind)
            self.assertNotIn("<<<UNTRUSTED", "\n".join(tail))

    def test_cli_writes_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "sub", "PICK.md")
            rc = brief.main(["pick", "--work", "C:/tmp/w9999/pick", "--out", out_path])
            self.assertEqual(rc, 0)
            with open(out_path, encoding="utf-8") as fh:
                content = fh.read()
            self.assertIn("C:/tmp/w9999/pick/results/pick.json", content)
            self._assert_privacy(content)


if __name__ == "__main__":
    unittest.main()
