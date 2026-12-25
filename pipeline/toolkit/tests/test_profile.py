"""Offline profile and harness checks in fresh interpreters, isolated from local settings."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from profile_fixture import SYNTHETIC, profile

PIPELINE = Path(__file__).resolve().parents[2]


def use_profile(case, data=None):
    """Write `data` (default SYNTHETIC) as the fixture profile's form-answers.json for one test."""
    original = profile.FORM_ANSWERS.read_bytes()
    case.addCleanup(profile.FORM_ANSWERS.write_bytes, original)
    profile.FORM_ANSWERS.write_text(json.dumps(SYNTHETIC if data is None else data), encoding="utf-8")


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "test profile"
        self.root.mkdir()
        self.env = dict(os.environ, CENTOIST_PROFILE=str(self.root))
        self.env.pop("TOOLKIT", None)

    def check(self, code):
        start = 'import sys\nsys.path[:0] = ["toolkit", "toolkit/cli"]\n'
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", start + code],
                                env=self.env, cwd=PIPELINE, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_default_paths(self):
        del self.env["CENTOIST_PROFILE"]
        self.check("""
import profile as p
assert p.PIPELINE == p.ROOT / "pipeline"
assert p.PROFILE == p.ROOT / "profile"
assert p.rel(p.ANSWERS_MD) == "../profile/answers.md"
assert p.rel(p.TAILORED) == "../profile/resumes/archive/tailored"
""")

    def test_missing_files_and_repl(self):
        (self.root / "settings.json").write_text(json.dumps({"tracks": ["backend", "ml"]}), encoding="utf-8")
        self.check("""
from pathlib import Path
ns = {"upload_file": lambda *a: None}
sys.path = sys.path[2:]
exec(Path("toolkit/run/_common.py").read_text(encoding="utf-8"), ns)
ns["load"]("gate", "jobvite", "paycom", "paylocity", "oracle", "workday")
import form_rules, profile as p
assert p.resume_filename("ml", ".pdf") == "Resume-ML.pdf"
assert p.resume_filename("backend", "md") == "Resume-BACKEND.md"
for fn, file in [(form_rules.load_rules, p.FORM_ANSWERS), (lambda: ns["track_pdf"]("backend"), p.resume_path("backend"))]:
    try:
        fn()
    except FileNotFoundError as e:
        assert str(file) in str(e) and "CENTOIST_PROFILE" in str(e)
    else:
        raise AssertionError(file)
""")

    def test_settings_archive_gate_and_briefs(self):
        (self.root / "settings.json").write_text(json.dumps({
            "resume_basename": "CV+({TRACK})", "tracks": ["backend", "ml"], "track_labels": {"ml": "Field 2"}}),
            encoding="utf-8")
        self.check("""
from pathlib import Path
import brief, form_prep, gate, profile as p, resume_archive as ra, resume_eval, resume_pdf, scrutiny
assert p.resume_filename("backend", "md") == "CV+(BACKEND).md"
assert form_prep.TRACK_PDF["ml"] == "CV+(Field 2).pdf"
assert gate._RESUME_RX.fullmatch("CV+(Field 2).pdf")
base = p.resume_path("ml")
base.parent.mkdir(parents=True)
base.write_bytes(b"base")
assert Path(resume_eval.job_resume_pdf("ml")) == base
assert Path(gate.base_pdf_for(None, base.name, {"resume": "ml"})) == base
src = p.TAILORED / "example" / base.name
src.parent.mkdir(parents=True)
src.write_bytes(b"example")
src.with_suffix(".md").write_text("* example")
base.with_suffix(".md").write_text("* base")
assert resume_pdf.tailoring_report(src.with_suffix(".md"))
url = "https://example.invalid/jobs/12345678"
row = ra.log_upload(src, url)
assert (p.PROFILE / row["file"]).read_bytes() == src.read_bytes()
assert scrutiny.track_of(row["file"]) == "ml"
assert gate.sent_resume(url, {}) == (row["sha"], p.rel(src))
assert Path(gate.resume_md_for(None, p.rel(p.PROFILE / row["file"]), row["sha"])) == src.with_suffix(".md")
for kind in ("triage-board", "tailor"):
    text = brief.build_brief(kind, "work")
    assert p.rel(p.RESUMES) + "/" in text and p.rel(p.FORM_ANSWERS) in text
    assert p.PIPELINE.as_posix() in text and "{PIPELINE}" not in text
""")

    def test_standalone_prompt(self):
        self.check("""
import profile as p
text = p.render_prompt((p.PIPELINE / "prompts" / "essay_review.md").read_text(encoding="utf-8"))
for path in (p.ANSWERS_MD, p.ANSWERS_PRIVATE, p.FORM_ANSWERS, p.EXPERIENCE, p.ESSAYS, p.REFERENCES):
    assert p.rel(path) in text
assert p.PIPELINE.as_posix() in text
""")

    def test_single_address_and_redaction(self):
        addr = {"address1": "Example Court North", "address2": "Unit Z", "zip": "00000",
                "city": "Example", "state": "VT"}
        (self.root / "form-answers.json").write_text(json.dumps({"address": addr}), encoding="utf-8")
        self.check("""
import answers_log, applicantpro, paylocity, tg_nudge, workday
assert paylocity.py_addr("anywhere") == paylocity.py_addr("home")
for value in ("Example Court North", "Unit Z", "00000"):
    assert value.lower() in answers_log._address_tokens()
    assert value in tg_nudge._address_values()
    assert value not in applicantpro._ap_mask(value)
    assert value not in workday._wd_mask_address("My Information\\n" + value)
""")
