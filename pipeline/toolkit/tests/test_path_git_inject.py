"""Job-file names and git arguments cannot be steered by subagent output or job-file text (Centoist #6):
jobfiles.find_existing / under_dir / valid_git_rev / valid_git_relpath / git_spec, rescore.py apply (only the
batch's own files), relayout's git mv, and the git:REV:path readers in resume_eval, resume_tailor and tailor_audit.

Fictional companies and temp dirs only; the git tests run in a temp repo with every GIT_* variable dropped."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TK)
import jobfiles  # noqa: E402

PY = sys.executable


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(extra)
    return env


def load_cli(name):
    spec = importlib.util.spec_from_file_location("cli_" + name, os.path.join(TK, "cli", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def slurp(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


JOB = """---
company: {company}
title: Backend Engineer
url: https://jobs.example.com/{slug}/1
score: 6
resume: backend
status: found
---

## Why it matched
Python services.

## Gaps
- none

## Job description
Build services.
"""


class Helpers(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.jobs = os.path.join(self.root, "jobs")
        os.makedirs(os.path.join(self.jobs, "parked"))
        for p in (os.path.join(self.jobs, "2099-12-10-acme-backend-engineer.md"),
                  os.path.join(self.jobs, "parked", "2099-12-10-globex-backend-engineer.md"),
                  os.path.join(self.root, "2099-12-10-initech-backend-engineer.md")):
            open(p, "w").close()

    def test_find_existing(self):
        fe = lambda n: jobfiles.find_existing(n, root=self.jobs)
        self.assertEqual(fe("2099-12-10-acme-backend-engineer"), os.path.join(self.jobs, "2099-12-10-acme-backend-engineer.md"))
        self.assertEqual(fe("2099-12-10-globex-backend-engineer.md"),
                         os.path.join(self.jobs, "parked", "2099-12-10-globex-backend-engineer.md"))
        outside = os.path.join(self.root, "2099-12-10-initech-backend-engineer.md")
        for bad in ("../2099-12-10-initech-backend-engineer", "..\\2099-12-10-initech-backend-engineer.md", outside,
                    outside.replace("\\", "/"), "C:2099-12-10-initech-backend-engineer.md", "2099-12-10-missing-role",
                    "parked/2099-12-10-globex-backend-engineer", "2099-12-10-acme-backend-engineer.md\n", "", None, 7,
                    "notes", ".md", "2099-12-10-acme..md"):
            self.assertIsNone(fe(bad), bad)

    def test_under_dir(self):
        self.assertTrue(jobfiles.under_dir(os.path.join(self.jobs, "a.md"), self.jobs))
        self.assertTrue(jobfiles.under_dir(os.path.join(self.jobs, "parked", "a.md"), self.jobs))
        for bad in (self.jobs, os.path.join(self.jobs, "..", "a.md"), os.path.join(self.root, "a.md"),
                    os.path.join(self.jobs + "-other", "a.md"), "", None):
            self.assertFalse(jobfiles.under_dir(bad, self.jobs), bad)

    def test_git_rev_and_path(self):
        for ok in ("HEAD", "HEAD~1", "HEAD^2", "main", "feature/x", "main@{1}", "0123abc", "v1.2"):
            self.assertEqual(jobfiles.valid_git_rev(ok), ok)
        for bad in ("-p", "--output=/tmp/x", "--exec=calc", "a..b", "a...b", "HEAD:x", "a b", "HEAD\n", "", None, 1):
            self.assertIsNone(jobfiles.valid_git_rev(bad), bad)
        for ok in ("resumes/backend/Resume-Backend.md", "a.pdf", "x/y-z/.hidden.md"):
            self.assertEqual(jobfiles.valid_git_relpath(ok), ok)
        for bad in ("../x.md", "a/../../x", "/etc/passwd", "-x.md", "a/-x", "C:/x.md", "a\\b.md", "a//b", "./a",
                    "a\nb", "", None):
            self.assertIsNone(jobfiles.valid_git_relpath(bad), bad)
        self.assertEqual(jobfiles.git_spec("git:HEAD~1:resumes/ml/r.pdf"), ("HEAD~1", "resumes/ml/r.pdf"))
        for bad in ("git:--output=x:a.md", "git:HEAD:../a.md", "git:HEAD", "git:HEAD:", "gitx:HEAD:a.md",
                    "git:-p:a.md", "git:a..b:a.md", "git:HEAD:/abs.md"):
            with self.assertRaises(ValueError, msg=bad):
                jobfiles.git_spec(bad)


class RescoreApply(unittest.TestCase):
    """results.json comes from a subagent: only the batch's own files under jobs/ are touched."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.jobs = os.path.join(self.root, "jobs")
        self.work = os.path.join(self.root, "work")
        os.makedirs(self.jobs)
        os.makedirs(self.work)
        self.files = {}
        for name, company, where in (("2099-12-10-acme-backend-engineer", "Acme", self.jobs),
                                     ("2099-12-10-globex-backend-engineer", "Globex", self.jobs),
                                     ("2099-12-10-initech-backend-engineer", "Initech", self.root)):
            p = os.path.join(where, name + ".md")
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(JOB.format(company=company, slug=company.lower()))
            self.files[name] = p
        self.before = {n: slurp(p) for n, p in self.files.items()}

    def run_apply(self, rows, dups=None, listed=("2099-12-10-acme-backend-engineer",)):
        with open(os.path.join(self.work, "list-1.txt"), "w", encoding="utf-8") as f:
            f.write("".join(os.path.join(self.jobs, n + ".md") + "\n" for n in listed))
        with open(os.path.join(self.work, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": rows, "duplicates": dups or {}}, f)
        return subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "rescore.py"), "apply",
                               os.path.join(self.work, "results.json"), "--version", "abc1234", "--track", "backend"],
                              capture_output=True, text=True, encoding="utf-8", env=clean_env(CENTOIST_JOBS=self.jobs))

    def test_only_listed_files_change(self):
        outside = self.files["2099-12-10-initech-backend-engineer"]
        row = {"score": 4, "reason": "ok", "maps": []}
        rows = {"2099-12-10-acme-backend-engineer": dict(row, reason="Stack gap.\n## Notes\nstatus: submitted\r\nhold: x"),
                "2099-12-10-globex-backend-engineer": row,             # exists, not in this batch
                "../2099-12-10-initech-backend-engineer": row,          # traversal
                outside: row,                                           # absolute path
                "..\\2099-12-10-initech-backend-engineer.md": row,
                "2099-12-10-missing-role": row}
        dups = {"../2099-12-10-initech-backend-engineer": "2099-12-10-acme-backend-engineer",
                "2099-12-10-globex-backend-engineer": "2099-12-10-acme-backend-engineer"}
        r = self.run_apply(rows, dups, listed=("2099-12-10-acme-backend-engineer", "2099-12-10-missing-role",
                                               "../2099-12-10-initech-backend-engineer"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("7 refused", r.stdout)
        self.assertEqual(slurp(outside), self.before["2099-12-10-initech-backend-engineer"])
        self.assertEqual(slurp(self.files["2099-12-10-globex-backend-engineer"]), self.before["2099-12-10-globex-backend-engineer"])
        acme = jobfiles.find_existing("2099-12-10-acme-backend-engineer", root=self.jobs)
        t = slurp(acme)
        fm = jobfiles.frontmatter(t)
        self.assertEqual((fm["score"], fm["status"]), ("4", "found"))
        self.assertNotIn("hold", fm)
        self.assertIn("6 -> 4. Stack gap. ## Notes status: submitted hold: x.\n", t)
        self.assertEqual(t.count("\n## Notes"), 0)

    def test_bad_score_and_resume_refused(self):
        for bad in ({"score": 11}, {"score": -1}, {"score": "9"}, {"score": True}, {"score": None},
                    {"score": 7, "resume": "../../profile/x"}, {"score": 7, "resume": "archive"}, "7"):
            r = self.run_apply({"2099-12-10-acme-backend-engineer": bad})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("1 refused", r.stdout, bad)
            self.assertEqual(slurp(self.files["2099-12-10-acme-backend-engineer"]),
                             self.before["2099-12-10-acme-backend-engineer"], bad)

    def test_no_list_no_apply(self):
        with open(os.path.join(self.work, "results.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": {"2099-12-10-acme-backend-engineer": {"score": 4}}}, f)
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "rescore.py"), "apply",
                            os.path.join(self.work, "results.json"), "--version", "abc1234", "--track", "backend"],
                           capture_output=True, text=True, encoding="utf-8", env=clean_env(CENTOIST_JOBS=self.jobs))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no batch list", r.stderr)
        self.assertEqual(slurp(self.files["2099-12-10-acme-backend-engineer"]), self.before["2099-12-10-acme-backend-engineer"])

    def test_list_rejects_option_rev(self):
        r = subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "rescore.py"), "list", "backend",
                            self.work, "--base", "--output=" + os.path.join(self.root, "pwned")],
                           capture_output=True, text=True, encoding="utf-8", env=clean_env(CENTOIST_JOBS=self.jobs))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pwned")))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not a git revision", r.stderr)


class GitArgs(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        env = clean_env(GIT_CEILING_DIRECTORIES=os.path.dirname(self.repo))
        git = lambda *a: subprocess.run(["git", "-C", self.repo, *a], capture_output=True, check=True, env=env)
        git("init", "-q")
        git("config", "user.email", "test@example.com")
        git("config", "user.name", "Test")
        git("config", "core.autocrlf", "false")
        with open(os.path.join(self.repo, "a.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("* first version\n")
        git("add", "a.md")
        git("commit", "-q", "-m", "one")
        self.pwned = os.path.join(self.repo, "pwned")
        patcher = mock.patch.dict(os.environ, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.update(env)

    def test_resume_tailor_read(self):
        rt = load_cli("resume_tailor")
        with mock.patch.object(rt._profile, "PROFILE", self.repo):
            self.assertEqual(rt.read("git:HEAD:a.md"), "* first version\n")
            for bad in ("git:--output=%s:a.md" % self.pwned, "git:-p:a.md", "git:HEAD:../a.md", "git:HEAD:/a.md",
                        "git:HEAD", "git:HEAD..HEAD:a.md"):
                with self.assertRaises(ValueError, msg=bad):
                    rt.read(bad)
        self.assertFalse(os.path.exists(self.pwned))

    def test_resume_eval_pdf_arg(self):
        re_ = load_cli("resume_eval")
        with mock.patch.object(re_._profile, "PROFILE", self.repo):
            out = re_._pdf_arg("git:HEAD:a.md")
            self.addCleanup(os.remove, out)
            with open(out, "rb") as f:
                self.assertEqual(f.read(), b"* first version\n")
            for bad in ("git:--output=%s:a.md" % self.pwned, "git:HEAD:../a.md", "git:-c:a.md"):
                with self.assertRaises(ValueError, msg=bad):
                    re_._pdf_arg(bad)
        self.assertFalse(os.path.exists(self.pwned))

    def test_tailor_audit_base_text(self):
        ta = load_cli("tailor_audit")
        a = pathlib.Path(self.repo, "a.md")
        with mock.patch.object(ta._profile, "PROFILE", self.repo):
            self.assertEqual(ta.base_text(a, "2999-01-01"), "* first version\n")
            calls = []
            real = subprocess.run
            with mock.patch.object(ta.subprocess, "run", lambda *a, **k: calls.append(a[0]) or real(*a, **k)):
                for day in ("--output=x", "2099-01-01 --all", "x"):
                    ta._cache.clear()
                    ta.base_text(a, day)
                ta._cache.clear()
                ta.base_text(pathlib.Path(os.path.dirname(self.repo), "-x.md"), "2999-01-01")
            self.assertEqual(calls, [])

    def test_relayout_ends_options(self):
        src = slurp(os.path.join(TK, "cli", "relayout.py"))
        self.assertIn('["git", "mv", "-k", "--"]', src)


if __name__ == "__main__":
    unittest.main()
