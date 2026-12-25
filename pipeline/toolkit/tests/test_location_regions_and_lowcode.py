"""location_hint regions, the gate's location import, the build_db keyword_check column and lowcode_hint
prose matches. Standard library only, no network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC, use_profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE = os.path.dirname(TK)
sys.path.insert(0, TK)
import location_hint as lh  # noqa: E402
import lowcode_hint as lc  # noqa: E402

US = "United States"


def conflict(*a, **k):
    return lh.conflict(*a, data=SYNTHETIC, **k)


def _gate(toolkit):
    """gate.py exec'd the way the harness load() does it (no __file__), with TOOLKIT set as core.py sets it."""
    g = {"TOOLKIT": toolkit}
    exec(open(os.path.join(TK, "gate.py"), encoding="utf-8").read(), g)
    return g["gate_check"]


# gate.py imports other toolkit modules at exec and call time (core.py puts toolkit/ on sys.path in the harness).
# GateImport takes toolkit/ off sys.path to test the location_hint import alone, so load the rest first: this file
# may run on its own, with nothing else loaded.
import answers_log, form_rules, heads_up, jobfiles, resume_archive, same_company, sensitive_fields  # noqa: E401,E402,F401


def _data(body=""):
    return {"qa": [], "honey": [], "blank": [], "files": ["Resume-Backend.pdf"], "body": body, "tiers": []}


class BoilerplateRegions(unittest.TestCase):
    def test_boilerplate_never_counts(self):
        for jd in ("Fully remote in the US. Commuter benefits for Bay Area employees.",
                   "Remote role. Headquartered in Silicon Valley, we build tools for builders.",
                   "Our first office opened in the Bay Area back in 2099; everyone works remotely now.",
                   "Named a top workplace in the Bay Area by a regional magazine. Remote.",
                   "Pay range:\nBay Area (San Jose, San Francisco):\n$130,000 - $190,000 USD\n"
                   "Denver, CA (non-Bay Area), IL, TX:\n$110,000 - $160,000 USD"):
            self.assertEqual(conflict(US, "Software Engineer", jd), "", jd)

    def test_eastern_or_central_is_eastern(self):
        # a time-zone overlap is not a residence restriction
        jd = "Work from anywhere in the US; we keep two overlap hours each afternoon on Eastern or Central time."
        self.assertEqual(conflict(US, "Forward Deployed AI Engineer", jd), "")

    def test_required_region_outside_the_profile_is_an_advisory(self):
        self.assertTrue(conflict(US, "Software Engineer", "Hybrid schedule: every hire must live in the Bay Area."))


class StateCodeWords(unittest.TestCase):
    def test_or_and_ar_as_words(self):
        self.assertEqual(lh.hint("Experience with Linux, Windows, OR Mac OS.")["cities"], [])
        self.assertEqual(lh.hint("We apply AI, Blockchain, AR/VR, Cloud Native and Quantum.")["cities"], [])

    def test_real_cities_still_match(self):
        self.assertEqual(lh.hint("You must be located in Portland, OR.")["cities"], ["Portland, OR"])
        self.assertEqual(lh.hint("Candidates must live in Omaha, NE.")["cities"], ["Omaha, NE"])
        self.assertEqual(lh.hint("You need to be based in Columbus, OH or nearby.")["cities"], ["Columbus, OH"])


class SuggestAnchors(unittest.TestCase):
    def test_phoenix_area_is_not_san_francisco(self):
        why = conflict(US, "SWE", "This role is based in the Phoenix area, on-site.")
        self.assertNotIn("San Francisco", why)

    def test_cincinnati_tri_state_is_not_new_york(self):
        why = conflict(US, "SWE", "Hybrid role, must be located in the Cincinnati tri-state area.")
        self.assertNotIn("New York", why)


class GateImport(unittest.TestCase):
    def test_gate_exec_without_sys_path_still_checks_location(self):
        # the harness exec's gate.py; under python -I toolkit/ is not on sys.path, so a plain `import location_hint`
        # would fail silently and the check would pass
        use_profile(self)
        saved = sys.path[:]
        mod = sys.modules.pop("location_hint", None)
        try:
            sys.path[:] = [p for p in sys.path if os.path.abspath(p) != TK]
            _, w = _gate(TK)({"location": "Fresno, CA (On-site)", "title": "Solutions Engineer"},
                             "This role is on-site in Fresno, CA four days a week.", "", _data())
        finally:
            sys.path[:] = saved
            if mod is not None:
                sys.modules["location_hint"] = mod
        self.assertTrue(any(x.startswith("LOCATION") and "differs from your profile" in x for x in w), w)

    def test_missing_module_is_a_warn(self):
        with tempfile.TemporaryDirectory() as d:
            saved = sys.path[:]
            mod = sys.modules.pop("location_hint", None)
            try:
                sys.path[:] = [p for p in sys.path if os.path.abspath(p) != TK]
                _, w = _gate(d)({"location": "", "title": "SWE"}, "Remote.", "", _data())
            finally:
                sys.path[:] = saved
                if mod is not None:
                    sys.modules["location_hint"] = mod
        self.assertTrue(any("LOCATION" in x for x in w), w)

    def test_selftest_runs_location_cases(self):
        with tempfile.TemporaryDirectory() as d:
            # A conflicting caller profile must have no effect on the standalone self-test.
            with open(os.path.join(d, "form-answers.json"), "w", encoding="utf-8") as fh:
                json.dump({"profile": {"email": "other@example.com"}, "rules": []}, fh)
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(TK, "cli", "gate_selftest.py")],
                               capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, CENTOIST_PROFILE=d))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ALL OK", r.stdout, r.stdout + r.stderr)
        self.assertIn("Headquartered", r.stdout)


class KeywordCheckColumn(unittest.TestCase):
    def test_build_db_fills_keyword_check(self):
        # behavioural: build a jobs.db from one temp job file and read the column back (grepping COLS would pass
        # even if the value was never written)
        import importlib.util
        import shutil
        import sqlite3
        from unittest import mock
        spec = importlib.util.spec_from_file_location("build_db_t", os.path.join(PIPE, "scripts", "build_db.py"))
        bd = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bd)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        job = os.path.join(d, "2099-11-26-acme-swe.md")
        with open(job, "w", encoding="utf-8") as fh:
            fh.write("---\ncompany: Acme\ntitle: Software Engineer\nstatus: submitted\napplied: 2099-11-26\n"
                     "keyword_check: LOW 52% literal (missing: Kafka)\n---\n\n## Notes\nx\n\n## Job description\ny\n")
        db = os.path.join(d, "jobs.db")
        with mock.patch.object(bd, "DB", db), mock.patch.object(bd.jobfiles, "paths", lambda *a, **k: [job]), \
                mock.patch.object(bd, "PIPELINE", d), mock.patch("builtins.print"):
            bd.main()
        con = sqlite3.connect(db)
        try:
            row = con.execute("select keyword_check from apps where company = 'Acme'").fetchone()
        finally:
            con.close()
        self.assertEqual(row, ("LOW 52% literal (missing: Kafka)",))


class LowcodeProse(unittest.TestCase):
    def test_prose_words_are_not_code(self):
        self.assertEqual(lc.CODE.findall("We go fast and rest well. Teams react to change."), [])
        self.assertEqual(len(lc.CODE.findall("Golang, React, REST APIs, C++ and C# services.")), 5)

    def test_full_stack_ai_is_not_stackai(self):
        self.assertEqual(lc.LOW.findall("Full Stack AI Engineer, full-stack AI apps, our tech stack aims high"), [])
        self.assertEqual(len(lc.LOW.findall("StackAI and Stack AI agents")), 2)


if __name__ == "__main__":
    unittest.main()
