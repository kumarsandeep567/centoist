"""Tests for resume_eval.py and resume_pdf.py. Standard library only; no network, no browser (Edge is
never started: resume_pdf.render's subprocess call and main's render are stubbed), no real job files, resumes or
experience-bank files (the bank caches are stubbed, every file lives in a temp dir).

    ../.venv/Scripts/python.exe -I -X utf8 -m unittest toolkit.tests.test_resume_eval_and_pdf -v
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

TOOLKIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TOOLKIT, "cli")
for _p in (CLI, TOOLKIT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import jobfiles  # noqa: E402
import resume_archive  # noqa: E402
import resume_eval as rev  # noqa: E402
import resume_pdf  # noqa: E402

JD = ("Requirements:\n- 3+ years of Python\n- AWS and SQL\n" + "Build backend services for customers. " * 12)
RESUME_TXT = "Sam Example\nEXPERIENCE\n• Built Python services on AWS with SQL\nSKILLS\nPython, AWS, SQL\n"


class _NoBank(unittest.TestCase):
    def setUp(self):
        self._bank, self._evid = rev._BANK, rev._EVID
        rev._BANK, rev._EVID = {}, []
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        rev._BANK, rev._EVID = self._bank, self._evid
        shutil.rmtree(self.tmp, ignore_errors=True)

    def job(self, name="J01.md", resume="backend"):
        p = os.path.join(self.tmp, name)
        open(p, "w", encoding="utf-8", newline="\n").write(
            "---\ncompany: Example\ntitle: Software Engineer\nresume: %s\nresume_check: backend 8\nstatus: ready_to_fill\n"
            "---\n\n## Job description\n%s\n" % (resume, JD))
        return p

    def fake_pdf(self, name="Resume-Backend.pdf", data=b"%PDF-1.4 fake resume bytes"):
        p = os.path.join(self.tmp, name)
        open(p, "wb").write(data)
        return p


class TestKeywordCheckSha(_NoBank):
    """keyword_check names the PDF it came from (keyword_check_sha: <sha12>, the archive's hash)."""

    def test_kw_write_records_the_pdf_sha(self):
        job, pdf = self.job(), self.fake_pdf()
        a = argparse.Namespace(files=[job], resume=pdf, verbose=False, write=True)
        with mock.patch.object(rev.jobfiles, "find", lambda f: f), \
                mock.patch.object(rev, "resume_text", lambda p, layout=False: RESUME_TXT), \
                contextlib.redirect_stdout(io.StringIO()):
            rev.cmd_kw(a)
        fm = jobfiles.read(job)
        self.assertTrue(fm.get("keyword_check"))
        self.assertEqual(fm.get("keyword_check_sha"), resume_archive.sha12(pdf))
        self.assertRegex(fm["keyword_check_sha"], r"^[0-9a-f]{12}$")
        head = open(job, encoding="utf-8").read().split("\n---\n", 1)[0].splitlines()
        keys = [ln.split(":", 1)[0] for ln in head]
        self.assertEqual(keys.index("keyword_check_sha"), keys.index("keyword_check") + 1)   # next to keyword_check
        # a rerun on another PDF replaces the sha, never adds a second line
        pdf2 = self.fake_pdf("other.pdf", b"%PDF-1.4 another version")
        a.resume = pdf2
        with mock.patch.object(rev.jobfiles, "find", lambda f: f), \
                mock.patch.object(rev, "resume_text", lambda p, layout=False: RESUME_TXT), \
                contextlib.redirect_stdout(io.StringIO()):
            rev.cmd_kw(a)
        head = open(job, encoding="utf-8").read().split("\n---\n", 1)[0]
        self.assertEqual(head.count("keyword_check_sha:"), 1)
        self.assertEqual(jobfiles.read(job).get("keyword_check_sha"), resume_archive.sha12(pdf2))

    def test_pick_apply_write_records_the_pdf_sha(self):
        job = self.job()
        pdfs = {t: self.fake_pdf("%s.pdf" % t, ("%%PDF-1.4 %s" % t).encode()) for t in ("backend", "ml")}
        out = os.path.join(self.tmp, "pick")
        os.makedirs(os.path.join(out, "results"))
        key = {"labels": {"A": {"track": "backend", "sha": "1", "file": "backend.pdf"},
                          "B": {"track": "ml", "sha": "2", "file": "ml.pdf"}},
               "jobs": {"J01": {"file": os.path.basename(job), "resume": "backend", "track": "backend",
                                "status": "ready_to_fill"}}}
        json.dump(key, open(os.path.join(out, "key.json"), "w", encoding="utf-8"))
        json.dump([{"id": "J01", "fit": {"A": 8, "B": 6}}],
                  open(os.path.join(out, "results", "pick.json"), "w", encoding="utf-8"))
        find = lambda name: os.path.join(self.tmp, os.path.basename(name))
        with mock.patch.object(rev._profile, "PROFILE", self.tmp), mock.patch.object(rev.jobfiles, "find", find), \
                mock.patch.object(rev, "resume_text", lambda p, layout=False: RESUME_TXT), \
                contextlib.redirect_stdout(io.StringIO()):
            rev.cmd_pick_apply(argparse.Namespace(out=out, write=True))
        fm = jobfiles.read(job)
        self.assertTrue(fm.get("keyword_check"))
        self.assertEqual(fm.get("keyword_check_sha"), resume_archive.sha12(pdfs["backend"]))


class TestLexiconFalsePositives(_NoBank):
    """'promptly', 'the rest of', 'react quickly' are not prompt engineering / REST / React."""

    def required(self, jd):
        kc = rev.keyword_check(jd, "Skills\nPython, AWS, SQL")
        return {r["skill"] for r in kc["rows"] if r["kind"] == "req"}

    def test_prompt_is_not_promptly(self):
        jd = "Requirements\nYou respond promptly to incidents.\nShip Python services."
        self.assertNotIn("prompt engineering", self.required(jd))
        self.assertIsNone(rev.rx_of("prompt engineering").search("respond promptly"))
        for real in ("Prompt engineering for LLM apps", "prompt-engineering experience", "writing prompts",
                     "prompting techniques", "Prompt design and evaluation"):
            self.assertIsNotNone(rev.rx_of("prompt engineering").search(real), real)

    def test_rest_is_not_the_rest_of(self):
        jd = "Requirements\nWork with the rest of the team to ship Python services."
        self.assertNotIn("REST APIs", self.required(jd))
        rx = rev.rx_of("REST APIs")
        self.assertIsNone(rx.search("rest of the team"))
        self.assertIsNone(rx.search("Rest assured, we ship"))
        self.assertIsNone(rx.search("Unlimited PTO for rest, exploration, and family"))
        self.assertIsNone(rx.search("Take a quiet day to Rest, Recharge and reflect"))
        for real in ("Design REST APIs", "RESTful services", "restful services", "a rest api layer",
                     "Rest APIs and gRPC", "public APIs", "REST-based services", "Spring and Rest/SOAP based services",
                     "Python, ReactJS, Rest, Service-oriented architecture", "Django Rest Framework (DRF)"):
            self.assertIsNotNone(rx.search(real), real)

    def test_react_is_not_react_quickly(self):
        jd = "Requirements\nYou react quickly when priorities shift and react to incidents.\nShip Python services."
        self.assertNotIn("React", self.required(jd))
        rx = rev.rx_of("React")
        for fp in ("react quickly", "React quickly to change", "react fast", "react to incidents"):
            self.assertIsNone(rx.search(fp), fp)
        for real in ("Experience with React and TypeScript", "React, Vue or Angular", "Use React to build UIs",
                     "react.js front ends", "React Native"):
            self.assertIsNotNone(rx.search(real), real)


class TestMarkdownResumeRefused(_NoBank):
    """kw --resume X.md (and pick --use TRACK=X.md) refuse: the .md hides the Skills heading and Docs escapes."""

    def test_kw_refuses_a_markdown_resume(self):
        job = self.job()
        md = os.path.join(self.tmp, "Resume-Backend.md")
        open(md, "w", encoding="utf-8").write("# **SKILLS**\n\n**Languages**: Python\n")
        a = argparse.Namespace(files=[job], resume=md, verbose=False, write=True)
        before = open(job, encoding="utf-8").read()
        with mock.patch.object(rev.jobfiles, "find", lambda f: f), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                rev.cmd_kw(a)
        self.assertIn("render the PDF first", str(cm.exception.code))
        self.assertEqual(open(job, encoding="utf-8").read(), before)            # nothing written

    def test_pick_refuses_a_markdown_use(self):
        md = os.path.join(self.tmp, "Resume-Backend.md")
        open(md, "w", encoding="utf-8").write("# **SKILLS**\n")
        a = argparse.Namespace(out=os.path.join(self.tmp, "pick"), files=[], track=None, seed=1, use=["backend=" + md])
        with mock.patch.object(resume_archive, "snap", side_effect=AssertionError("archived an .md")), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as cm:
                rev.cmd_pick(a)
        self.assertIn("render the PDF first", str(cm.exception.code))


class TestDefaultFontSize(unittest.TestCase):
    """Every resume defaults to 10 pt; settings.json resume_font_size gives one track another size. With
    resume_rules.font_floor_pt set, an explicit --size under the floor needs --below-floor (a configured per-track size
    under it is the user's own exception). With no floor, any positive size renders."""

    SETTINGS = {"resume_font_size": {"ml": 9.5}, "resume_rules": {"font_floor_pt": 10}}

    def setUp(self):
        p = mock.patch.object(resume_pdf, "_settings", lambda: self.SETTINGS)
        p.start()
        self.addCleanup(p.stop)

    def run_main(self, md_name, *argv):
        tmp = tempfile.mkdtemp()
        try:
            md = os.path.join(tmp, md_name)
            open(md, "w", encoding="utf-8").write("# **Sam Example**\n")
            seen = {}

            class Rendered(Exception):
                pass

            def to_html(text, size, style="friendly"):
                seen["size"] = float(size)
                return "<html></html>"
            with mock.patch.object(sys, "argv", ["resume_pdf.py", md, "--out", os.path.join(tmp, "o.pdf")] + list(argv)), \
                    mock.patch.object(resume_pdf, "to_html", to_html), \
                    mock.patch.object(resume_pdf, "render", side_effect=Rendered), \
                    contextlib.redirect_stdout(io.StringIO()):
                try:
                    resume_pdf.main()
                except Rendered:
                    return seen.get("size")
                except SystemExit as e:
                    return ("exit", e.code)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_default_size_by_file(self):
        self.assertEqual(self.run_main("Resume-Backend.md"), 10.0)
        self.assertEqual(self.run_main("Resume-Other.md"), 10.0)
        # an explicit --size still wins, and the floor still holds for it
        self.assertEqual(self.run_main("Resume-ML.md", "--size", "10"), 10.0)
        self.assertEqual(self.run_main("Resume-ML.md", "--size", "9.5", "--below-floor"), 9.5)
        self.assertEqual(self.run_main("Resume-Backend.md", "--size", "9.5"), ("exit", 4))
        self.assertEqual(self.run_main("Resume-ML.md", "--size", "9"), ("exit", 4))
        self.assertEqual(self.run_main("Resume-Backend.md", "--size", "9", "--below-floor"), 9.0)

    # a configured per-track size under font_floor_pt renders, as --below-floor does
    def test_configured_size_under_the_floor_renders(self):
        self.assertEqual(self.run_main("Resume-ML.md"), 9.5)
        with mock.patch.object(resume_pdf, "_settings",
                               lambda: {"resume_font_size": {"backend": 8}, "resume_rules": {"font_floor_pt": 10}}):
            self.assertEqual(self.run_main("Resume-Backend.md"), 8.0)        # a configured size is the user's call

    def test_no_floor_by_default(self):
        with mock.patch.object(resume_pdf, "_settings", lambda: {"resume_font_size": {"ml": 9.5}}):
            self.assertEqual(resume_pdf.default_size("Resume-ML.md"), ("9.5", False))
            self.assertEqual(self.run_main("Resume-Backend.md", "--size", "9"), 9.0)
            self.assertEqual(self.run_main("Resume-Backend.md", "--size", "0"), ("exit", 2))

    def test_no_setting_every_track_10pt(self):
        with mock.patch.object(resume_pdf, "_settings", lambda: {}):
            for name in ("Resume-ML.md", "Resume-Backend.md", "Resume-Other.md"):
                self.assertEqual(resume_pdf.default_size(name), ("10", False), name)
                self.assertEqual(self.run_main(name), 10.0, name)

    def test_setting_above_floor_and_bad_values(self):
        floor = {"font_floor_pt": 10}
        with mock.patch.object(resume_pdf, "_settings",
                               lambda: {"resume_font_size": {"backend": 10.5, "ml": "x"}, "resume_rules": floor}):
            self.assertEqual(resume_pdf.default_size("Resume-Backend.md"), ("10.5", False))
            self.assertEqual(resume_pdf.default_size("Resume-ML.md"), ("10", False))
            self.assertEqual(resume_pdf.default_size("Resume-Other.md"), ("10", False))
        with mock.patch.object(resume_pdf, "_settings", lambda: {"resume_font_size": {"backend": 8}, "resume_rules": floor}):
            self.assertEqual(resume_pdf.default_size("Resume-Backend.md"), ("8", True))
        with mock.patch.object(resume_pdf, "_settings", lambda: {"resume_font_size": {"backend": 8}}):
            self.assertEqual(resume_pdf.default_size("Resume-Backend.md"), ("8", False))   # no floor set
        for bad in (0, -1, "nan"):
            with mock.patch.object(resume_pdf, "_settings", lambda b=bad: {"resume_font_size": {"backend": b}}):
                self.assertEqual(resume_pdf.default_size("Resume-Backend.md"), ("10", False), bad)

    def test_pages_line_prints_the_size(self):
        self.SETTINGS = {"resume_font_size": {"ml": 9.5}}
        tmp = tempfile.mkdtemp()
        try:
            md = os.path.join(tmp, "Resume-ML.md")
            open(md, "w", encoding="utf-8").write("# **Sam Example**\n")
            buf = io.StringIO()
            with mock.patch.object(sys, "argv", ["resume_pdf.py", md, "--out", os.path.join(tmp, "o.pdf")]), \
                    mock.patch.object(resume_pdf, "render", lambda doc, out: None), \
                    mock.patch.object(resume_pdf.rev, "resume_text", lambda p, layout=False: "Sam Example\n"), \
                    mock.patch.object(resume_pdf, "tailoring_report", lambda p: []), \
                    contextlib.redirect_stdout(buf):
                try:
                    resume_pdf.main()
                except SystemExit:
                    pass
            pages = [ln for ln in buf.getvalue().splitlines() if ln.startswith("pages:")]
            self.assertEqual(len(pages), 1, buf.getvalue())
            self.assertIn("size: 9.5 pt", pages[0])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestRenderCleansProfile(unittest.TestCase):
    """render() deletes its temp Edge profile folder (resume-pdf-*), on success and on failure."""

    def run_render(self, write_bytes):
        tmp = tempfile.mkdtemp()
        made = []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(*a, **k):
            d = real_mkdtemp(dir=tmp, *a, **k)
            made.append(d)
            return d

        out = os.path.join(tmp, "out.pdf")

        def fake_run(args, **kw):
            prof = next(x.split("=", 1)[1] for x in args if x.startswith("--user-data-dir="))
            os.makedirs(os.path.join(prof, "Default"), exist_ok=True)
            open(os.path.join(prof, "Default", "Preferences"), "w").write("{}")
            if write_bytes:
                open(out, "wb").write(b"%PDF" + b"x" * write_bytes)
        try:
            with mock.patch.object(resume_pdf.tempfile, "mkdtemp", mkdtemp), \
                    mock.patch.object(sys.modules["cover_letter_pdf"], "browser", lambda: "msedge-stub.exe"), \
                    mock.patch.object(resume_pdf.subprocess, "run", fake_run), \
                    mock.patch.object(resume_pdf.time, "sleep", lambda s: None):
                err = None
                try:
                    resume_pdf.render("<html></html>", out)
                except SystemExit as e:
                    err = e
            left = [d for d in made if os.path.exists(d)]   # checked before the test's own temp dir goes
            return made, left, err, os.path.exists(out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_profile_removed_after_render(self):
        made, left, err, wrote = self.run_render(5000)
        self.assertIsNone(err)
        self.assertTrue(wrote)
        self.assertEqual(len(made), 1)
        self.assertEqual(left, [], "temp Edge profile left behind")

    def test_profile_removed_when_pdf_not_written(self):
        made, left, err, _ = self.run_render(0)
        self.assertIsNotNone(err)
        self.assertEqual(len(made), 1)
        self.assertEqual(left, [], "temp Edge profile left behind")


if __name__ == "__main__":
    unittest.main()
