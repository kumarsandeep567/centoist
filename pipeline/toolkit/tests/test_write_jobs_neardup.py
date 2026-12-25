"""write_jobs.py tests: same-batch dedup, NEAR-DUP of an applied role held as found, linkedin_id frontmatter
and DUP-POSTING matching. Runs on temp job folders with made-up companies."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.parse
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.dirname(TK)
SCRIPT = os.path.join(TK, "cli", "write_jobs.py")
SCRIPTS = os.path.join(PIPE, "scripts")
sys.path.insert(0, TK)
sys.path.insert(0, SCRIPTS)
import jobfiles  # noqa: E402
import build_db  # noqa: E402


def go(url):
    return "https://www.linkedin.com/safety/go?url=" + urllib.parse.quote(url, safe="")


def write_job_file(path, company, title, url, apply_url, status="submitted", applied="", linkedin_id=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [
        "---",
        "company: %s" % company,
        'title: "%s"' % title,
        "url: %s" % url,
        "apply_url: %s" % apply_url,
    ]
    if linkedin_id:
        lines.append("linkedin_id: %s" % linkedin_id)
    lines += [
        "ats: greenhouse",
        "score: 7",
        "resume: ml",
        "status: %s" % status,
    ]
    if applied:
        lines.append("applied: %s" % applied)
    lines += ["---", "", "## Notes", "Prior record.", ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


class WriteJobsA12Tests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.out = os.path.join(self.d, "jobs")
        self.work = os.path.join(self.d, "work")
        os.makedirs(self.out)
        os.makedirs(self.work)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_rows(self, rows, dry=False):
        """rows = [(id, company, title, apply href or None, score?)]."""
        norm_rows = [(r[0], r[1], r[2], r[3], r[4] if len(r) > 4 else 8) for r in rows]
        with open(os.path.join(self.work, "cards.json"), "w", encoding="utf-8") as f:
            json.dump({i: {"lines": ["Springfield, IL"]} for i, *_ in norm_rows}, f)
        with open(os.path.join(self.work, "jds.json"), "w", encoding="utf-8") as f:
            json.dump({i: {"jd": "Build systems.", "head": "", "ap": [{"href": h}] if h else []}
                       for i, _, _, h, _ in norm_rows}, f)
        scored = os.path.join(self.work, "scored.py")
        with open(scored, "w", encoding="utf-8") as f:
            f.write("J = %r\n" % [
                dict(id=i, company=c, title=t, ats="linkedin", score=s, resume="ml", why="good fit", gaps="none")
                for i, c, t, _, s in norm_rows
            ])
        cmd = [sys.executable, "-I", "-X", "utf8", SCRIPT, self.work, scored, "--run", "test", "--out", self.out]
        if dry:
            cmd.append("--dry")
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def written_files(self):
        return sorted(f for f in os.listdir(self.out) if f.endswith(".md"))

    def test_same_batch_duplicate_posting_and_company_title_dry_and_write(self):
        for dry in (True, False):
            # Clean out dir between sub-runs
            for name in os.listdir(self.out):
                p = os.path.join(self.out, name)
                if os.path.isdir(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
            out = self.run_rows([
                ("4200000001", "Cobalt Widgets", "Platform Engineer",
                 go("https://boards.greenhouse.io/cobaltwidgets/jobs/8800112233")),
                # same employer posting, different title and LinkedIn id
                ("4200000002", "Cobalt Widgets", "Backend Infrastructure Engineer",
                 go("https://job-boards.greenhouse.io/cobaltwidgets/jobs/8800112233?gh_src=li")),
                # same company + title, Easy Apply (no employer posting key), different LinkedIn id
                ("4200000003", "Lumen Forge", "Applied AI Engineer", None),
                ("4200000004", "Lumen Forge", "Applied AI Engineer", None),
                # same LinkedIn id repeated in one batch
                ("4200000003", "Lumen Forge", "ML Systems Engineer", None),
            ], dry=dry)
            self.assertIn("DUP-POSTING Cobalt Widgets | Backend Infrastructure Engineer", out)
            self.assertIn("DUP Lumen Forge | Applied AI Engineer", out)
            self.assertIn("DUP-POSTING Lumen Forge | ML Systems Engineer", out)
            self.assertEqual(out.count("ready_to_fill 8"), 2, out)
            if not dry:
                self.assertEqual(len(self.written_files()), 2)

    def test_neardup_of_applied_file_held_as_found_with_note(self):
        prior = "2099-10-05-northstar-solutions-engineer-entry-level-team-alpha.md"
        write_job_file(
            os.path.join(self.out, "closed", "applied", prior),
            "Northstar",
            "Solutions Engineer - Entry Level - TEAM ALPHA",
            "https://job-boards.greenhouse.io/northstar/jobs/4700000006",
            "https://job-boards.greenhouse.io/northstar/jobs/4700000006",
            status="submitted",
            applied="2099-10-06",
        )
        out = self.run_rows([(
            "4900000099",
            "Northstar",
            "Solutions Engineer - Entry Level",
            go("https://careers.northstar.example/job/-/-/40004/100000000004"),
            8,
        )], dry=False)
        self.assertIn("NEAR-DUP? Northstar | Solutions Engineer - Entry Level -> " + prior, out)
        self.assertIn("HELD-NEAR-DUP Northstar | Solutions Engineer - Entry Level -> " + prior, out)
        self.assertIn("found 8 ", out)
        self.assertNotIn("ready_to_fill", out)

        files = self.written_files()
        self.assertEqual(len(files), 1)
        with open(os.path.join(self.out, files[0]), encoding="utf-8") as f:
            text = f.read()
        fm = jobfiles.frontmatter(text)
        self.assertEqual(fm["status"], "found")
        self.assertEqual(fm["linkedin_id"], "4900000099")
        expected_note = (
            "Possible duplicate of %s (applied 2099-10-06): check the requisition before filling; "
            "set ready_to_fill only if it is a different role." % prior
        )
        self.assertIn(expected_note, text)

    def test_neardup_of_applied_file_does_not_unskip_low_score(self):
        prior = "2099-10-05-northstar-solutions-engineer-entry-level-team-alpha.md"
        write_job_file(
            os.path.join(self.out, "closed", "applied", prior),
            "Northstar",
            "Solutions Engineer - Entry Level - TEAM ALPHA",
            "https://job-boards.greenhouse.io/northstar/jobs/4700000006",
            "https://job-boards.greenhouse.io/northstar/jobs/4700000006",
            status="submitted",
            applied="2099-10-06",
        )
        out = self.run_rows([(
            "4900000098",
            "Northstar",
            "Solutions Engineer - Entry Level",
            go("https://careers.northstar.example/job/999"),
            1,
        )], dry=True)
        self.assertIn("skipped 1 ", out)
        self.assertNotIn("HELD-NEAR-DUP", out)

    def test_neardup_of_interviewing_and_rejected_also_held(self):
        for st, co, lid in (("interviewing", "Redwood Labs", "4900000201"), ("rejected", "Birch AI", "4900000202")):
            prior = "2099-10-04-%s-solutions-engineer-entry-level-team-beta.md" % co.lower().replace(" ", "-")
            write_job_file(
                os.path.join(self.out, "closed", "applied", prior),
                co,
                "Solutions Engineer - Entry Level - Team Beta",
                "https://boards.greenhouse.io/%s/jobs/9001" % co.lower().replace(" ", ""),
                "https://boards.greenhouse.io/%s/jobs/9001" % co.lower().replace(" ", ""),
                status=st,
                applied="2099-10-09",
            )
            out = self.run_rows([(
                lid,
                co,
                "Solutions Engineer - Entry Level",
                go("https://careers.%s.example/job/999" % co.lower().replace(" ", "")),
                7,
            )], dry=True)
            self.assertIn("HELD-NEAR-DUP %s | Solutions Engineer - Entry Level -> %s" % (co, prior), out)
            self.assertIn("found 7 ", out)

    def test_neardup_of_found_file_keeps_existing_behaviour(self):
        prior = "2099-12-01-kestrel-solutions-engineer-entry-level-team-beta.md"
        write_job_file(
            os.path.join(self.out, "parked", prior),
            "Kestrel",
            "Solutions Engineer - Entry Level - Team Beta",
            "https://job-boards.greenhouse.io/kestrel/jobs/5500001",
            "https://job-boards.greenhouse.io/kestrel/jobs/5500001",
            status="found",
        )
        out = self.run_rows([(
            "4900000210",
            "Kestrel",
            "Solutions Engineer - Entry Level",
            go("https://careers.kestrel.example/job/9990001"),
            8,
        )], dry=False)
        self.assertIn("NEAR-DUP? Kestrel | Solutions Engineer - Entry Level -> " + prior, out)
        self.assertNotIn("HELD-NEAR-DUP", out)
        self.assertIn("ready_to_fill 8 ", out)

        files = self.written_files()
        self.assertEqual(len(files), 1)
        with open(os.path.join(self.out, files[0]), encoding="utf-8") as f:
            text = f.read()
        fm = jobfiles.frontmatter(text)
        self.assertEqual(fm["status"], "ready_to_fill")
        self.assertIn("Possible duplicate (title differs by one word): " + prior, text)

    def test_linkedin_id_field_and_url_match_as_dup_posting(self):
        # Match against explicit linkedin_id frontmatter even when url is non-LinkedIn and title differs
        write_job_file(
            os.path.join(self.out, "2099-12-10-orion-backend.md"),
            "Orion Systems",
            "Backend Software Engineer",
            "https://boards.greenhouse.io/orion/jobs/1111111",
            "https://boards.greenhouse.io/orion/jobs/1111111",
            status="ready_to_fill",
            linkedin_id="4501112222",
        )
        # Match against existing LinkedIn url: (without linkedin_id: key) even when title differs
        write_job_file(
            os.path.join(self.out, "2099-12-10-vega-swe.md"),
            "Vega Corp",
            "Software Engineer",
            "https://www.linkedin.com/jobs/view/4503334444/",
            "https://www.linkedin.com/jobs/view/4503334444/",
            status="found",
        )
        out = self.run_rows([
            ("4501112222", "Orion Systems", "Distributed Systems Engineer", None, 7),
            ("4503334444", "Vega Corp", "Machine Learning Engineer", None, 7),
            # Different LinkedIn id at Vega with different title: still written
            ("4505556666", "Vega Corp", "Data Platform Engineer", None, 7),
        ], dry=False)
        self.assertIn("DUP-POSTING Orion Systems | Distributed Systems Engineer -> 2099-12-10-orion-backend.md", out)
        self.assertIn("DUP-POSTING Vega Corp | Machine Learning Engineer -> 2099-12-10-vega-swe.md", out)
        self.assertIn("ready_to_fill 7 ", out)
        new_files = [f for f in self.written_files() if "data-platform-engineer" in f]
        self.assertEqual(len(new_files), 1)
        with open(os.path.join(self.out, new_files[0]), encoding="utf-8") as f:
            fm = jobfiles.frontmatter(f.read())
        self.assertEqual(fm["linkedin_id"], "4505556666")

    def test_unknown_linkedin_id_key_accepted_by_build_index_and_build_db(self):
        # Write a real file via write_jobs (so it carries linkedin_id:) and run build_index + build_db on temp root
        self.run_rows([("4507778888", "Solstice AI", "Systems Engineer", None, 7)], dry=False)
        r = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", os.path.join(SCRIPTS, "build_index.py"), self.d],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.d, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("Solstice AI", readme)

        tmp_db = os.path.join(self.d, "jobs.db")
        with mock.patch.object(build_db, "DB", tmp_db), \
             mock.patch.object(build_db, "PIPELINE", self.d), \
             mock.patch.object(jobfiles, "JOBS", self.out), \
             mock.patch.object(jobfiles, "CLOSED", os.path.join(self.out, "closed")):
            build_db.main()
        con = sqlite3.connect(tmp_db)
        try:
            rows = con.execute("select company, title, status from jobs").fetchall()
        finally:
            con.close()
        self.assertEqual(rows, [("Solstice AI", "Systems Engineer", "ready_to_fill")])


if __name__ == "__main__":
    unittest.main()
