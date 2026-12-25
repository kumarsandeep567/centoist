"""Scoring and resume checks (resume_eval.py, resume_pdf.py, bank evidence). Standard library only; no network,
no browser (resume_pdf.render is stubbed), no real job files, resumes or experience-bank files (the bank caches are
stubbed and every file lives in a temp dir).

    ../.venv/Scripts/python.exe -I -X utf8 -m unittest discover -s toolkit/tests -v
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TOOLKIT, "cli")
for _p in (CLI, TOOLKIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import jobfiles  # noqa: E402
import resume_archive  # noqa: E402
import resume_eval as rev  # noqa: E402
import resume_pdf  # noqa: E402


class _NoBank(unittest.TestCase):
    """Stub the experience-bank caches so no test reads ../experience/."""

    def setUp(self):
        self._bank, self._evid = rev._BANK, rev._EVID
        rev._BANK, rev._EVID = {}, []

    def tearDown(self):
        rev._BANK, rev._EVID = self._bank, self._evid


class TestScoring(_NoBank):

    def test_sections_short_skill_lines_are_not_headings(self):
        terms, years = rev.jd_terms("Requirements:\nExperience building in Ruby and React\n"
                                    "3+ years of experience with C# and Go\n")
        self.assertEqual(terms, {"Ruby/Rails": "req", "React": "req", "C#": "req", "Go": "req"})
        self.assertEqual(years, 3)
        terms, _ = rev.jd_terms("Requirements\n- Python\nKafka experience is a plus\n- 3+ years of C# in production.\n")
        self.assertEqual(terms.get("C#"), "req")         # was 'pref': the Kafka line switched the mode
        self.assertEqual(terms.get("Kafka"), "pref")     # its own line still reads as a plus
        # a "Location: ..." line is one value, not a section: the lines after it are still read
        terms, _ = rev.jd_terms("Location: Remote (US)\nWhat you'll do\n- Build services in Python and Go\n")
        self.assertEqual(terms.get("Python"), "none")    # was dropped: the Location line switched to 'other'
        self.assertEqual(terms.get("Go"), "none")
        # a pay label still ends the requirements: the EEO tail after it is not read ("Kafka" is also a lexicon word)
        terms, _ = rev.jd_terms("Requirements:\n- Python\nSalary Range: $85,000 - 95,000\n"
                                "At Kafka Kitchens, we believe inclusion and diversity are essential to our people.\n")
        self.assertEqual(terms, {"Python": "req"})
        # real headings still switch the mode
        terms, _ = rev.jd_terms("Requirements\n- Python\nNice to have\n- Kafka\nBenefits\n- Rust gym\n")
        self.assertEqual(terms, {"Python": "req", "Kafka": "pref"})

    def test_go_at_end_of_line_with_period_or_colon(self):
        go = rev.rx_of("Go")
        self.assertIsNotNone(go.search("Experience with Python or Go."))
        self.assertIsNotNone(go.search("Languages: Python, Go:"))
        self.assertIsNotNone(go.search("Go: 3+ years"))
        self.assertIsNone(go.search("Go beyond the spec"))

    def test_bank_evidence_skips_evaluated_tools_counts_used_ones(self):
        rev._EVID = [
            ("role.md", "**Decisions:** evaluated Snowflake and two other warehouses for the prototype."),
            ("notes.md", "Used Snowflake for the billing reports."),
            ("project.md", "We evaluated Kafka and RabbitMQ, then chose Redis for the job queue."),
            ("other.md", "Replaced cron scripts with Prefect flows; built the evaluation dashboards in Databricks."),
        ]
        # the used-Snowflake line counts, the evaluated one does not
        self.assertEqual([l for l, _ in rev.bank_evidence("Snowflake/BigQuery")], ["notes.md"])
        self.assertEqual(rev.bank_evidence("Kafka"), [])            # evaluated, not used
        self.assertEqual([l for l, _ in rev.bank_evidence("Redis")], ["project.md"])     # the one it chose
        self.assertEqual([l for l, _ in rev.bank_evidence("Airflow")], ["other.md"])     # the replacement is real work
        self.assertEqual([l for l, _ in rev.bank_evidence("Databricks")], ["other.md"])   # 'evaluation' the noun

    def test_skills_only_reads_raw_bullets(self):
        resume = ("Sam Example\nPROFESSIONAL EXPERIENCE\nSoftware Engineer\n"
                  "• Fine-tuned a ticket-routing model and served it behind an API\n"
                  "SKILLS\nFine-tuning, Python\nEDUCATION\nSome University\n")
        # the JD says SFT / RLHF, the bullet says "Fine-tuned": the lexicon's fine-?tun never matched the _norm()
        # text ("fine tuned"), so the bullet was not seen
        kc = rev.keyword_check("Requirements:\n- Experience with SFT and RLHF\n", resume)
        row = next(r for r in kc["rows"] if r["skill"] == "fine-tuning")
        self.assertFalse(row["skills_only"])
        kc = rev.keyword_check("Requirements:\n- Experience shipping SwiftUI apps\n",
                               resume.replace("Fine-tuned a ticket-routing model", "Built Swift apps").replace("Fine-tuning", "Swift"))
        row = next(r for r in kc["rows"] if r["skill"] == "Swift/iOS")
        self.assertFalse(row["skills_only"])
        # a skill truly on the Skills line only is still flagged
        kc = rev.keyword_check("Requirements:\n- Experience with Python\n", resume.replace("and served it behind an API", ""))
        row = next(r for r in kc["rows"] if r["skill"] == "Python")
        self.assertTrue(row["skills_only"])

    def test_literal_needs_a_word_boundary(self):
        self.assertFalse(rev._literal("Redis", rev._norm("added redirect handling")))
        self.assertFalse(rev._literal("evals", rev._norm("evaluate the models")))
        self.assertFalse(rev._literal("React", rev._norm("reactive streams")))
        self.assertTrue(rev._literal("Redis", rev._norm("Redis cache")))
        self.assertTrue(rev._literal("evals", rev._norm("LLM evals")))
        self.assertTrue(rev._literal("container", rev._norm("containerized services")))
        self.assertTrue(rev._literal("process", rev._norm("processes")))
        self.assertTrue(rev._literal("Kubernetes", rev._norm("on Kubernetes")))
        self.assertTrue(rev._literal("Postgres", rev._norm("PostgreSQL")))     # the JD's short name
        self.assertTrue(rev._literal("Mongo", rev._norm("MongoDB")))
        # a lexicon fragment of a longer JD word ('Postgres' cut from 'PostgreSQL') stays an open prefix
        resume = "Sam Example\nEXPERIENCE\n• Built APIs on PostgreSQL and Redis\n"
        kc = rev.keyword_check("Requirements:\n- PostgreSQL and Redis in production\n", resume)
        st = {r["skill"]: r["status"] for r in kc["rows"]}
        self.assertEqual((st["PostgreSQL"], st["Redis"]), ("ok", "ok"))
        kc = rev.keyword_check("Requirements:\n- Redis caching\n", "Sam Example\nEXPERIENCE\n• Added redirect handling\n")
        self.assertEqual([r["status"] for r in kc["rows"] if r["skill"] == "Redis"], ["missing"])

    def test_job_resume_pdf_reads_the_track_field(self):
        tmp = tempfile.mkdtemp()
        try:
            res = os.path.join(tmp, "resumes")
            files = {}
            for rel in ("backend/Resume-Backend.pdf", "ml/Older.pdf", "ml/Newer.pdf"):
                p = os.path.join(res, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "w").write("x")
                files[rel] = p
            os.utime(files["ml/Older.pdf"], (1_000_000, 1_000_000))
            from pathlib import Path
            with mock.patch.object(rev._profile, "RESUMES", Path(res)):
                n = lambda p: os.path.normcase(os.path.normpath(p)) if p else p
                self.assertEqual(n(rev.job_resume_pdf("backend")), n(files["backend/Resume-Backend.pdf"]))
                # a switch recorded as 'old -> new (reason)' reads the new track
                self.assertEqual(n(rev.job_resume_pdf("ml -> backend (a Java / React role)")),
                                 n(files["backend/Resume-Backend.pdf"]))
                self.assertEqual(n(rev.job_resume_pdf("backend (tailored)")), n(files["backend/Resume-Backend.pdf"]))
                # no configured filename in the folder: the newest PDF
                self.assertEqual(n(rev.job_resume_pdf("ml")), n(files["ml/Newer.pdf"]))
                # a name that is not a configured track has no PDF
                self.assertIsNone(rev.job_resume_pdf("data"))
                self.assertIsNone(rev.job_resume_pdf(""))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_pick_apply_keeps_the_default_track_unless_another_wins_by_two(self):
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, "pick")
            os.makedirs(os.path.join(out, "results"))
            for t in ("backend", "ml"):
                open(os.path.join(tmp, t + ".txt"), "w", encoding="utf-8").write(
                    "Sam Example\nEXPERIENCE\n• Built Python services on AWS\n")
            jd = "Requirements:\n- 3+ years of Python\n- AWS\n" + "Build backend services for customers. " * 10
            jobs = {}
            for jid, field in (("J01", "backend"), ("J02", "ml (triage pick)"), ("J03", "ml")):
                p = os.path.join(tmp, jid + ".md")
                open(p, "w", encoding="utf-8", newline="\n").write(
                    "---\ncompany: Example\ntitle: Software Engineer\nresume: %s\nstatus: ready_to_fill\n---\n\n"
                    "## Job description\n%s\n" % (field, jd))
                jobs[jid] = p
            key = {"labels": {"A": {"track": "backend", "sha": "1", "file": "backend.txt"},
                              "B": {"track": "ml", "sha": "2", "file": "ml.txt"}},
                   "jobs": {j: {"file": os.path.basename(p), "resume": rev.read_job(p)["resume"], "track": None,
                                "status": "ready_to_fill"} for j, p in jobs.items()}}
            json.dump(key, open(os.path.join(out, "key.json"), "w", encoding="utf-8"))
            fits = {"J01": {"A": 8, "B": 6}, "J02": {"A": 8, "B": 6}, "J03": {"A": 7, "B": 6}}
            json.dump([{"id": j, "fit": f} for j, f in fits.items()],
                      open(os.path.join(out, "results", "pick.json"), "w", encoding="utf-8"))
            find = lambda name: os.path.join(tmp, os.path.basename(name))
            a = mock.Mock(out=out, write=True)
            with mock.patch.object(rev._profile, "PROFILE", tmp), mock.patch.object(rev.jobfiles, "find", find), \
                    contextlib.redirect_stdout(io.StringIO()):
                rev.cmd_pick_apply(a)
            got = {j: jobfiles.read(p) for j, p in jobs.items()}
            self.assertEqual(got["J01"].get("resume"), "backend")
            self.assertIn("kept backend (default)", got["J01"].get("resume_check"))
            self.assertEqual(got["J02"].get("resume"), "backend")          # a 2-point lead switches
            self.assertIn("switched to backend", got["J02"].get("resume_check"))
            self.assertEqual(got["J03"].get("resume"), "ml")               # a 1-point lead with equal keywords does not
            self.assertTrue(got["J01"].get("keyword_check_sha"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bullet_floor_counts_missing_and_reworded_roles(self):
        # floors come from settings.json resume_rules.bullet_floors; these are made up for the sample candidate
        floors = [["Present", "Northwind (current)", 4], [r"Jun\.? 2097", "Contoso (2097 - 2099)", 3]]
        rules = lambda f: mock.patch.object(resume_pdf, "_settings", lambda: {"resume_rules": {"bullet_floors": f}})
        head = ("# **Alex Rivera**\n\nalex.rivera@example.com\n\n# **PROFESSIONAL EXPERIENCE**\n\n"
                "## **Software Engineer** \\- Northwind\t*Feb 2099 \\- Present*\n" + "* did a thing\n" * 4)
        contoso = "## **Software Engineer** \\- Contoso\t*Jun. 2097 \\- Jan 2099*\n" + "* did a thing\n" * 3
        skills = "# **SKILLS**\n\n**Languages**: Python\n"
        with rules(floors):
            full = head + contoso + skills
            self.assertEqual(resume_pdf.bullet_counts(full).get("Contoso (2097 - 2099)"), 3)   # "Jun. 2097" still counted
            self.assertEqual(resume_pdf.bullet_floor_misses(full), [])
            misses = resume_pdf.bullet_floor_misses(head + skills)
        self.assertEqual(len(misses), 1)
        self.assertIn("Contoso", misses[0])                                  # a dropped role is a miss
        with rules([]):
            self.assertEqual(resume_pdf.bullet_floor_misses(head + skills), [])   # no floors configured: nothing to miss
        self.assertEqual(resume_pdf.bullet_floor_misses(head + skills), [])       # the default: no resume_rules

    def test_font_floor_and_header_location_lints(self):
        tmp = tempfile.mkdtemp()
        try:
            md = os.path.join(tmp, "r.md")
            open(md, "w", encoding="utf-8").write("# **Sam Example**\n\nsam@example.com • [samexample.dev](https://samexample.dev)\n")

            class Rendered(Exception):
                pass

            def run(*argv):
                with mock.patch.object(sys, "argv", ["resume_pdf.py", md, "--out", os.path.join(tmp, "o.pdf")] + list(argv)), \
                        mock.patch.object(resume_pdf, "render", side_effect=Rendered), \
                        contextlib.redirect_stdout(io.StringIO()):
                    try:
                        resume_pdf.main()
                    except Rendered:
                        return "rendered"
                    except SystemExit as e:
                        return e.code
            self.assertEqual(run("--size", "9.5"), "rendered")                  # no font_floor_pt: any positive size
            self.assertEqual(run("--size", "0"), 2)
            floor = mock.patch.object(resume_pdf, "_settings", lambda: {"resume_rules": {"font_floor_pt": 10}})
            floor.start()
            self.addCleanup(floor.stop)
            self.assertEqual(run("--size", "9", "--below-floor"), "rendered")   # --below-floor: any positive size
            self.assertEqual(run("--size", "0", "--below-floor"), 2)            # never zero or negative
            self.assertEqual(run("--size", "9.5", "--below-floor"), "rendered")
            self.assertEqual(run("--size", "9", "--baseline-rerender"), "rendered")
            self.assertEqual(run("--size", "9.5"), 4)
            self.assertEqual(run("--size", "10"), "rendered")
            floor.stop()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        good = ("# **Sam Example**\n\n(555) 555-0100 • [sam@example.com](mailto:sam@example.com) • [samexample.dev](https://samexample.dev)\n\n"
                "# **PROFESSIONAL EXPERIENCE**\n\n## **Software Engineer** \\- Acme Robotics\t*Feb 2099 \\- Present*\n"
                "* Built a thing in Springfield for a client\n# **EDUCATION**\n\n## **State University**\t*May 2097*\n")
        bad = good.replace(" • [samexample.dev](https://samexample.dev)", "").replace(
            "Acme Robotics\t", "Acme Robotics, Springfield, IL\t").replace("State University**", "State University**, USA")
        plain = good.replace("[sam@example.com](mailto:sam@example.com)", "sam@example.com")
        # every header rule is off by default
        self.assertEqual(resume_pdf.header_lint(bad), [])
        self.assertEqual(resume_pdf.header_lint(plain), [])
        settings = mock.patch.object(resume_pdf, "_settings", lambda: {
            "required_contact_domain": "samexample.dev",
            "resume_rules": {"no_locations": True, "clickable_contact_links": True}})
        settings.start()
        self.addCleanup(settings.stop)
        self.assertEqual(resume_pdf.header_lint(good), [])
        self.assertEqual(len(resume_pdf.header_lint(plain)), 1, resume_pdf.header_lint(plain))
        out = resume_pdf.header_lint(bad)
        self.assertEqual(len(out), 3, out)
        self.assertTrue(any("samexample.dev" in o for o in out))
        # contact URLs and the email must be links (plain-text LinkedIn / GitHub URLs do not render clickable)
        linked = good.replace(
            " • [samexample.dev]", " • [linkedin.com/in/sam-example/](https://www.linkedin.com/in/sam-example/) • [samexample.dev]")
        self.assertEqual(resume_pdf.header_lint(linked), [])
        plain = linked.replace("[linkedin.com/in/sam-example/](https://www.linkedin.com/in/sam-example/)",
                               "linkedin.com/in/sam-example/ • github.com/sam-example")
        out = resume_pdf.header_lint(plain)
        self.assertEqual(sorted(o.split(": ")[1].split(" ")[0] for o in out), ["github.com/sam-example", "linkedin.com/in/sam-example/"], out)

    def test_spring_the_season_is_not_the_framework(self):
        sp = rev.rx_of("Spring")
        self.assertIsNone(sp.search("Graduating between Fall 2098 and Spring 2099"))
        self.assertIsNone(sp.search("Join the spring health fair in the lobby"))
        self.assertIsNone(sp.search("a spring semester start"))
        self.assertIsNotNone(sp.search("Java with Spring Boot"))
        self.assertIsNotNone(sp.search("Spring MVC and Hibernate"))
        terms, _ = rev.jd_terms("Requirements:\n- Graduating Spring 2099 with a CS degree\n- Python\n")
        self.assertNotIn("Spring", terms)


if __name__ == "__main__":
    unittest.main()
