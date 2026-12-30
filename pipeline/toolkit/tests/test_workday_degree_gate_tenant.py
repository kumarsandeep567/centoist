"""Workday regression tests (workday.py, run/wd.py, cli/wd_alive.py, cli/wd_find.py). Standard library only; no
browser, no network (js / click / wd_json stubs), temp files and the synthetic test profile only."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import re
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

from profile_fixture import profile, settings_with  # noqa: F401  (must load before the pipeline)
from test_profile import SYNTHETIC, use_profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def common_parts(*names, **namespace):
    """Named functions / constants from run/_common.py, defined in `namespace` (the rest is not run)."""
    import ast
    tree = ast.parse(open(os.path.join(TK, "run", "_common.py"), encoding="utf-8").read())
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names
            or isinstance(n, ast.Assign) and any(getattr(t, "id", "") in names for t in n.targets)]
    exec(compile(ast.Module(body=keep, type_ignores=[]), "_common.py", "exec"), namespace)
    return {k: namespace[k] for k in names}


def wd_ns(js_fn=None):
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = js_fn or (lambda *a, **k: None)
    exec(src, g)
    g["by_id"] = lambda i: "document.getElementById(%s)" % json.dumps(i)
    g["wait"] = lambda *a, **k: None
    g["js"] = js_fn or (lambda *a, **k: None)
    return g


class FakeFormRules:
    @staticmethod
    def load_rules():
        return {"skills_deny": []}


@contextlib.contextmanager
def fake_modules(**mods):
    old = {k: sys.modules.get(k) for k in mods}
    sys.modules.update(mods)
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


# ---- wd_fix_education re-picks a wrong parsed degree with _wd_pick_degree --------------------------------------
EDUCATION = [{"school": "State University", "degree": "Master of Science", "major": "Computer Science"},
             {"school": "Lakeside College", "degree": "Bachelor of Science",
              "major": "Computer Science"}]


class FixEducationDegree(unittest.TestCase):
    def setUp(self):
        use_profile(self, dict(SYNTHETIC, education=EDUCATION))

    def run_fix(self, school, deg, fos, opts):
        clicks = []
        g = wd_ns()
        state = g["WD_EDU_STATE"]

        def js(expr):
            if expr == state:
                return [["education-1", school, deg, fos]]
            if "[role=listbox] [role=option]" in expr and ".map(" in expr:
                return list(opts)
            if expr.startswith("!!"):
                return True
            return None
        g["js"] = js
        g["click_expr"] = lambda e: clicks.append(e)
        g["wd_fix_education"](report={})
        return clicks

    def picked(self, clicks, text):
        return any("[role=option]" in c and json.dumps(text) in c for c in clicks)

    def test_diploma_parsed_is_replaced_by_masters(self):
        clicks = self.run_fix("State University", "Professional Diploma (non-degree)",
                              "Computer Science",
                              ["Professional Diploma (non-degree)", "Bachelors", "Masters"])
        self.assertTrue(self.picked(clicks, "Masters"), clicks)

    def test_master_of_arts_replaced_by_science(self):
        clicks = self.run_fix("State University", "Master of Arts (M.A.)", "Computer Science",
                              ["Master of Arts (M.A.)", "Master of Science (M.S.)"])
        self.assertTrue(self.picked(clicks, "Master of Science (M.S.)"), clicks)

    def test_bachelors_wrong_degree_never_arts(self):
        clicks = self.run_fix("Lakeside College", "M.Eng.", "Computer Science",
                              ["Bachelor of Arts", "Bachelor of Science", "Master of Engineering"])
        self.assertTrue(self.picked(clicks, "Bachelor of Science"), clicks)
        self.assertFalse(any("new RegExp" in c for c in clicks))


# ---- run/wd.py STEP=submit runs the pre-submit gate --------------------------------------------------------------
class SubmitGate(unittest.TestCase):
    def run_submit(self, fails, force=None):
        calls = []
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "run"))
        open(os.path.join(d, "run", "_common.py"), "w").close()       # the stubs below stand in for _common.py
        jobp = os.path.join(d, "job.md")
        with open(jobp, "w", encoding="utf-8") as fh:
            fh.write("---\ncompany: Acme\n---\n## Job description\nNo pay posted.\n")
        envs = {"JOB": jobp, "STEP": "submit"}
        if force:
            envs["FORCE"] = force

        def env(name, default=None, required=False):
            v = envs.get(name, default)
            if required and not v:
                raise SystemExit("set %s" % name)
            return v

        def gate_stub(job_path=None, verbose=True):
            calls.append(("gate", job_path))
            return list(fails), []

        g = {"__name__": "wd_run_test", "re": re, "env": env,
             "job": lambda p: {"company": "Acme", "track": "backend", "on_linkedin": False,
                               "url": "https://acme.wd5.myworkdayjobs.com/External/job/x"},
             "job_path": lambda p: p, "sub_for": lambda u: "acme.wd5",
             "jobfiles": type("JF", (), {"read": staticmethod(lambda p: {})}),
             "attach": lambda s: None, "cdp": lambda *a, **k: None,
             "wd_submit": lambda: calls.append(("submit",)) or "Application Submitted",
             "close_work_tab": lambda: calls.append(("close",)),
             # run/_common.py: one job per run, the hard-fail rule, the submit policy
             "run_job": lambda: envs["JOB"], "submit_guard": lambda p=None: calls.append(("guard", p))}
        g.update(common_parts("gate_blocks", "HARD_FAILS", env=env))
        g["load"] = lambda *names: g.update(gate=gate_stub) if "gate" in names else None
        fr = type("FR", (), {"set_job": staticmethod(lambda *a, **k: None), "salary_target": staticmethod(lambda: None)})
        gt = type("GT", (), {"_ranges": staticmethod(lambda t: [])})
        old_tk = os.environ.get("TOOLKIT")
        os.environ["TOOLKIT"] = d
        try:
            with fake_modules(form_rules=fr, gate=gt), contextlib.redirect_stdout(io.StringIO()) as out:
                try:
                    exec(open(os.path.join(TK, "run", "wd.py"), encoding="utf-8").read(), g)
                except SystemExit:
                    pass
        finally:
            if old_tk is None:
                os.environ.pop("TOOLKIT", None)
            else:
                os.environ["TOOLKIT"] = old_tk
        return calls, out.getvalue()

    def test_gate_fail_refuses_submit(self):
        calls, out = self.run_submit(["AUTH: sponsorship Yes"])
        self.assertTrue(any(c[0] == "gate" for c in calls), calls)
        self.assertNotIn(("submit",), calls)
        self.assertIn("REFUSED", out)

    def test_gate_pass_submits(self):
        calls, _ = self.run_submit([])
        self.assertEqual([c[0] for c in calls], ["gate", "guard", "submit", "close"])
        self.assertEqual(calls[0][1], calls[1][1])          # the gate and the submit policy check one job

    def test_force_overrides(self):
        calls, _ = self.run_submit(["X"], force="1")
        self.assertIn(("submit",), calls)

    def test_force_never_overrides_hard_fails(self):
        for hard in ("GATE: employer bars AI help", "RESUME: no resume attached", "HOLD: essay drafts waiting"):
            calls, out = self.run_submit([hard], force="1")
            self.assertNotIn(("submit",), calls, hard)
            self.assertIn("REFUSED", out)


# ---- wd_audit_skills matches whole tokens -------------------------------------------------------------------------
class AuditSkillsTokens(unittest.TestCase):
    MD = ("# **Alex Rivera**\n\nalex.rivera@example.com\n\n# **EXPERIENCE**\n\n"
          "* Built agents that evaluate RAG pipelines in Python with excellent latency on Salesforce operations data\n\n"
          "# **SKILLS**\n\n**Languages:** Python, C++\n")

    def test_substrings_do_not_keep_pills(self):
        removed = []
        pills = ["R (Suggested)", "C (Suggested)", "Lua (Suggested)", "Excel (Suggested)", "Sales Operations (Suggested)",
                 "Python (Suggested)", "C++ (Suggested)", "RAG Pipeline (Suggested)"]
        g = wd_ns(lambda e: list(pills) if "formField-skills" in e and ".map(" in e else None)
        g["wd_remove_pills"] = lambda names: removed.extend(names) or list(names)
        with fake_modules(form_rules=FakeFormRules), tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "Resume-Backend.md")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(self.MD)
            g["wd_audit_skills"]("backend", p)
        self.assertEqual(sorted(removed), sorted(["R (Suggested)", "C (Suggested)", "Lua (Suggested)",
                                                  "Excel (Suggested)", "Sales Operations (Suggested)"]))


# ---- wd_alive.py ---------------------------------------------------------------------------------------------
def wd_alive_ns():
    p = os.path.join(TK, "cli", "wd_alive.py")
    src = open(p, encoding="utf-8").read().split("\nap = argparse.ArgumentParser()")[0]
    g = {"__name__": "wd_alive_test", "__file__": p}
    exec(compile(src, p, "exec"), g)
    return g


class PostingCheck(unittest.TestCase):
    url = "https://northwind.wd5.myworkdayjobs.com/en-US/External/job/Springfield/Engineer_R123"

    def test_http_verdicts(self):
        g = wd_alive_ns()
        for code, verdict in ((200, "LIVE"), (403, "?"), (404, "GONE"), (410, "GONE"), (429, "?")):
            g["get"] = mock.Mock(return_value=(code, b""))
            result = g["check"]({"url": self.url})
            self.assertEqual(result[:3], ("workday", verdict, code))
            if code == 403:
                self.assertIn("403", result[3])

    def test_both_write_commands_leave_403_alone(self):
        with mock.patch.object(sys, "path", [os.path.join(TK, "cli"), *sys.path]):
            import stale
            import wd_alive
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "northwind.md")
            with open(path, "w", encoding="utf-8") as job:
                job.write(f"---\nurl: {self.url}\nstatus: ready_to_fill\n---\n")
            for module, cmd in ((wd_alive, ["wd_alive.py"]), (stale, ["stale.py", "alive"])):
                for code, verdict in ((403, "?"), (404, "GONE")):
                    with mock.patch.object(sys, "argv", [*cmd, path, "--write"]), \
                            mock.patch.object(wd_alive, "get", return_value=(code, b"")), \
                            mock.patch.object(module.subprocess, "run") as write, \
                            contextlib.redirect_stdout(io.StringIO()) as out:
                        module.main()
                    self.assertEqual(out.getvalue().split()[:3], [verdict, "workday", str(code)])
                    if code == 403:
                        write.assert_not_called()
                    else:
                        write.assert_called_once()
                        self.assertIn("skipped", write.call_args.args[0])

    def test_posting_url_normalizes_only_scheme_and_host(self):
        posting = wd_ns()["wd_posting_url"]
        shared = "https://wd5.myworkdaysite.com/en-US/recruiting/Northwind/External/job/Engineer_R123"
        for url in (self.url, shared):
            origin, path = url.split("/en-US/")
            mixed = origin.upper() + "/en-US/" + path + "/apply/autofillWithResume?source=example#start"
            self.assertEqual(posting(mixed), url)

    def test_posting_url_rejects_non_postings_and_dot_segments(self):
        posting = wd_ns()["wd_posting_url"]
        base = self.url.split("/job/")[0] + "/job/"
        for url in (self.url.replace("https:", "http:"), "javascript:alert(1)",
                    self.url.replace("northwind", "user@northwind"),
                    self.url.replace(".com/", ".com.example/"), self.url.replace(".com/", ".com@outside.example/"),
                    self.url.replace("/External/", "/%2e/"), "https://[invalid/job/123",
                    base, base + "a b", base + "a\nb", base + "a\\b", base + "..", base + "./role",
                    base + "../../logout", base + "%2e%2E/logout", base + ".%2e/logout", base + "%2E./logout",
                    base + "%2e%2e%2flogout", base + "..%5clogout", base + "role/apply/../logout"):
            self.assertIsNone(posting(url), url)

    def test_page_signals(self):
        classify = wd_ns()["wd_posting_state"]
        missing = "The page you are looking for doesn't exist."
        for text, apply, verdict in (
                ("Northwind\nEngineer\nApply", True, "LIVE"),
                ("Northwind\n" + missing + "\nSearch jobs", False, "GONE"),
                ("The page you are looking for doesn\u2019t exist", False, "GONE"),
                ("This job posting has been removed.", False, "GONE"),
                (missing, True, "UNSURE"), ("Access denied\n" + missing, False, "UNSURE"),
                ("Apply", False, "UNSURE"), ("", False, "UNSURE"), ("Sign In", False, "UNSURE"),
                ("Too many requests", False, "UNSURE"), ("403 Forbidden\n" + missing, False, "UNSURE"),
                ("HTTP 403 Forbidden\n" + missing, False, "UNSURE"),
                ("HTTP 429 Too Many Requests\n" + missing, False, "UNSURE"),
                ("If a job doesn't exist, try another search.", False, "UNSURE")):
            result, reason = classify(text, apply)
            self.assertEqual(result, verdict, text)
            self.assertTrue(reason)

    def test_runner_uses_one_fresh_tab_and_closes_on_read_error(self):
        with open(os.path.join(TK, "run", "wd_check.py"), encoding="utf-8") as f:
            src = f.read()
        for page, verdict in (({"url": self.url, "text": "Engineer\nApply", "apply": True}, "LIVE"),
                              ({"url": self.url + "/login", "text": "Sign In", "apply": False}, "UNSURE"),
                              (RuntimeError("read failed"), "UNSURE")):
            g = wd_ns(mock.Mock(side_effect=[page]))
            opened, closed = mock.Mock(), mock.Mock()
            held, fresh = {"targetId": "held"}, {"targetId": "fresh"}
            g.update(open_tab=opened, close_work_tab=closed, load=lambda name: None,
                     tabs=mock.Mock(side_effect=[[held], [held, fresh]]),
                     tab_id=mock.Mock(side_effect=["held", "fresh"]),
                     env=lambda *a, **kw: self.url + "/apply?source=example")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                exec(src[src.index('load("workday")'):], g)
            self.assertEqual(out.getvalue().split()[0], verdict)
            opened.assert_called_once_with(self.url, new=True)
            closed.assert_called_once_with()
            self.assertEqual(g["wd_check"]("https://outside.example/job/1")[0], "UNSURE")
            self.assertEqual(opened.call_count, 1)
            opened.side_effect = RuntimeError("load failed")
            g["tabs"].side_effect = [[held], [held, fresh]]
            g["tab_id"].side_effect = ["held", "fresh"]
            self.assertEqual(g["wd_check"](self.url)[0], "UNSURE")
            self.assertEqual(closed.call_count, 2)
            # A failed open can leave a previous tab current, even one hidden by the ownership filter.
            for before, after in (("held", "held"), ("claimed", "claimed"), ("held", "transferred")):
                g["tabs"].side_effect = [[held], [held]]
                g["tab_id"].side_effect = [before, after]
                self.assertEqual(g["wd_check"](self.url)[0], "UNSURE")
                self.assertEqual(closed.call_count, 2)


class ApplyUrl(unittest.TestCase):
    def test_trailing_apply_stripped(self):
        g = wd_alive_ns()
        want = "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/job/Springfield-IL/Software-Engineer_R123"
        for u in ("https://acme.wd5.myworkdayjobs.com/en-US/External/job/Springfield-IL/Software-Engineer_R123/apply",
                  "https://acme.wd5.myworkdayjobs.com/External/job/Springfield-IL/Software-Engineer_R123/apply/autofillWithResume?source=LinkedIn"):
            self.assertEqual(g["workday_api"](u), want)


class NonPublicSite(unittest.TestCase):
    def test_myworkdaysite_reads_the_site(self):
        g = wd_alive_ns()
        flag = g["site_flag"]
        self.assertIn("Careers_Restricted", flag({"apply_url": "https://wd1.myworkdaysite.com/en-US/recruiting/acme/Careers_Restricted/job/Springfield/SWE_R1"}))
        self.assertEqual(flag({"apply_url": "https://wd1.myworkdaysite.com/recruiting/internalco/External/job/Springfield/SWE_R1"}), "")
        self.assertIn("RedeploymentAcmeCareers", flag({"url": "https://acme.wd1.myworkdayjobs.com/en-US/RedeploymentAcmeCareers/job/x_R1"}))
        self.assertEqual(flag({"url": "https://acme.wd1.myworkdayjobs.com/AcmeCareers/job/x_R1"}), "")


# ---- wd_find.py ----------------------------------------------------------------------------------------------
def wd_find_mod():
    spec = importlib.util.spec_from_file_location("wd_find_test", os.path.join(TK, "cli", "wd_find.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_find(argv, ok_site):
    m = wd_find_mod()
    urls = []

    def wd_json(url, body):
        urls.append(url)
        if url.rstrip("/").split("/")[-2] == ok_site:
            return {"total": 1, "jobPostings": [{"title": "Software Engineer", "locationsText": "Springfield",
                                                 "postedOn": "today", "externalPath": "/job/Springfield/SWE_R1"}]}
        raise urllib.error.HTTPError(url, 404, "nf", {}, None)
    m.wd_json = wd_json
    old = sys.argv
    sys.argv = ["wd_find.py"] + argv
    out, err = io.StringIO(), io.StringIO()
    code = None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                m.main()
            except SystemExit as e:
                code = e.code
            except ValueError as e:
                code = "ValueError %s" % e
    finally:
        sys.argv = old
    return urls, out.getvalue(), code


class TenantParse(unittest.TestCase):
    def test_tenant_with_site(self):
        urls, out, code = run_find(["examplecorp.wd1/EXAMPLECORP", "software engineer"], "EXAMPLECORP")
        self.assertEqual(urls[0], "https://examplecorp.wd1.myworkdayjobs.com/wday/cxs/examplecorp/EXAMPLECORP/jobs")
        self.assertIn("site EXAMPLECORP", out)

    def test_full_url(self):
        urls, out, code = run_find(["https://examplecorp.wd1.myworkdayjobs.com/en-US/EXAMPLECORP/job/Springfield/SWE_R1", "swe"], "EXAMPLECORP")
        self.assertEqual(urls[0], "https://examplecorp.wd1.myworkdayjobs.com/wday/cxs/examplecorp/EXAMPLECORP/jobs")

    def test_bad_tenant_exits_with_message(self):
        urls, out, code = run_find(["examplecorp", "swe"], "EXAMPLECORP")
        self.assertEqual(urls, [])
        self.assertIn("company.wdN", str(code))


class TenantSiteNames(unittest.TestCase):
    def test_tries_the_tenant_name(self):
        urls, out, code = run_find(["examplecorp.wd1", "software engineer"], "EXAMPLECORP")
        self.assertIsNone(code)
        self.assertIn("site EXAMPLECORP", out)
        self.assertEqual(len(urls), len(set(urls)))


# ---- wd_source never refuses "Internet" ---------------------------------------------------------------------------
class SourceInternet(unittest.TestCase):
    def test_internet_option_picked(self):
        clicks = []

        def js(expr):
            if expr.startswith("!!("):
                return True
            if expr.endswith(".tagName"):
                return "BUTTON"
            if "[role=option]" in expr and ".map(" in expr:
                return ["LinkedIn", "Indeed", "Internet"]
            return None
        g = wd_ns(js)
        g["click_expr"] = lambda e: clicks.append(e)
        g["wd_source"]()
        self.assertTrue(any(json.dumps("Internet") in c for c in clicks), clicks)

    def test_internship_still_bad(self):
        clicks = []

        def js(expr):
            if expr.startswith("!!("):
                return True
            if expr.endswith(".tagName"):
                return "BUTTON"
            if "[role=option]" in expr and ".map(" in expr:
                return ["Other - Internship Program"]
            return None
        g = wd_ns(js)
        g["click_expr"] = lambda e: clicks.append(e)
        g["wd_source"](patterns=[r"^other"])
        self.assertFalse(any("Internship" in c for c in clicks))


# ---- wd_job reads the track from the resume field, else the title rules ------------------------------------------
class WdJobTrack(unittest.TestCase):
    def job(self, front):
        g = wd_ns()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "job.md")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("---\ncompany: Acme\n%surl: https://acme.wd5.myworkdayjobs.com/x\n---\n\n## Notes\n" % front)
            return g["wd_job"](p)["track"]

    def test_resume_field_wins(self):
        with settings_with(track_title_rules={"machine learning": "ml"}):
            self.assertEqual(self.job("title: Machine Learning Engineer\nresume: backend\n"), "backend")
            self.assertEqual(self.job("title: Software Engineer\nresume: ml -> backend (a Java role)\n"), "backend")

    def test_missing_resume_uses_title_rules(self):
        self.assertIsNone(self.job("title: Machine Learning Engineer\n"))           # no rules: no preference
        with settings_with(track_title_rules={"machine learning|\\bml\\b": "ml"}):
            self.assertEqual(self.job("title: Machine Learning Engineer\n"), "ml")
            self.assertIsNone(self.job("title: Software Engineer\n"))


# ---- wd_run audits skills against the uploaded PDF's own .md -----------------------------------------------------
class AuditUploadedMd(unittest.TestCase):
    def setUp(self):
        use_profile(self, dict(SYNTHETIC, education=EDUCATION))

    def run_audit(self, resume_path=None):
        g = wd_ns()
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        pdf = os.path.join(tmp, "Resume-Backend.pdf")
        md = os.path.splitext(pdf)[0] + ".md"
        with open(md, "w", encoding="utf-8") as fh:
            fh.write("x")
        seen = []
        row = [["education-1", "State University", "Master of Science", "Computer Science"]]

        def js(expr):
            if expr == "document.body.innerText":
                return "Resume-Backend.pdf"
            if "education-" in expr and "fieldOfStudy" in expr:
                return [list(r) for r in row]
            return None
        g.update({"js": js, "resume_pdf": lambda track: pdf, "wd_step": lambda: (2, 5, "My Experience"),
                  "page_info": lambda: {"url": "https://x.wd5.myworkdayjobs.com/a"},
                  "wd_fix_experience": lambda: [], "wd_fix_education": lambda fields=None, report=None: [list(r) for r in row],
                  "wd_clear_parsed_locations": lambda: [], "wd_fill_required_locations": lambda *a, **k: [],
                  "wd_add_websites": lambda: [], "wd_social_linkedin": lambda: "",
                  "wd_audit_skills": lambda t, m: seen.append((t, m)) or [],
                  "wd_role_descriptions": lambda src: ([], []), "wd_next": lambda: []})
        g["wd_run"]("Co", "backend", on_linkedin=False, max_steps=1, resume_path=resume_path and pdf)
        return seen, md

    def test_tailored_copy_audits_its_own_md(self):
        seen, md = self.run_audit(resume_path=True)
        self.assertEqual(seen, [("backend", md)])

    def test_track_resume_audits_the_md_beside_its_pdf(self):
        seen, md = self.run_audit()
        self.assertEqual(seen, [("backend", md)])


if __name__ == "__main__":
    unittest.main()
