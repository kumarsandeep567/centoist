"""The settings.json keys every new user starts without: search_queries (built-in defaults), python_years_from_total,
essay_banned_phrases, project_style_checks and omit_bachelor_dates (all off), plus the degree helpers (no master's
assumption). Each is checked off by default and on when set. Standard library only; no browser, no network; the
profile is the temporary test profile, and every name, school and query here is made up."""
import builtins
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(TK, "cli")
for p in (CLI, TK):
    if p not in sys.path:
        sys.path.insert(0, p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)

from profile_fixture import SETTINGS, profile, profile_file, settings_with  # noqa: E402  (must load first)
import content_lint as cl  # noqa: E402
import form_rules as fr  # noqa: E402
import linkedin  # noqa: E402

DEFAULT_QUERIES = ["software engineer", "backend engineer", "machine learning engineer"]
NO_SETTINGS = profile_file("settings.json", "{}")


def child(code):
    """Run `code` in a fresh interpreter that sees the test profile (CENTOIST_PROFILE): module-level values such as
    LI_QUERIES and the board title filter are computed at import."""
    pre = "import sys; sys.path[:0] = [%r, %r]\nimport builtins\n" % (CLI, TK) + \
          "for n in ('js', 'page_info', 'cdp', 'attach', 'wait'): setattr(builtins, n, lambda *a, **k: None)\n"
    r = subprocess.run([sys.executable, "-X", "utf8", "-c", pre + code], capture_output=True, text=True,
                       encoding="utf-8", env=dict(os.environ))
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---- search_queries --------------------------------------------------------------------------------------------
class SearchQueries(unittest.TestCase):
    def test_defaults_when_unset(self):
        for ctx in (NO_SETTINGS, settings_with()):
            with ctx:
                self.assertEqual(profile.search_queries(), DEFAULT_QUERIES)
                self.assertEqual(linkedin.li_queries(), DEFAULT_QUERIES)
        self.assertEqual(list(profile.DEFAULT_SEARCH_QUERIES), DEFAULT_QUERIES)
        for q in DEFAULT_QUERIES:
            self.assertNotIn("forward deployed", q)
            self.assertNotIn("agent", q)

    def test_empty_values_mean_the_default(self):
        for v in ([], "", None, ["", "  "]):
            with settings_with(search_queries=v):
                self.assertEqual(profile.search_queries(), DEFAULT_QUERIES, v)

    def test_set_list_is_cleaned(self):
        with settings_with(search_queries=["data engineer", "  data engineer ", "", "site reliability engineer"]):
            self.assertEqual(profile.search_queries(), ["data engineer", "site reliability engineer"])
            self.assertEqual(linkedin.li_queries(), ["data engineer", "site reliability engineer"])
        with settings_with(search_queries="data engineer"):                 # a bare string is one query
            self.assertEqual(profile.search_queries(), ["data engineer"])

    def test_legacy_lists_are_gone(self):
        for name in ("LI_QUERIES_BOOL", "LI_QUERIES_OLD"):
            self.assertFalse(hasattr(linkedin, name), name)

    def test_li_queries_constant_and_board_filter_follow_the_setting(self):
        code = ("import linkedin, boards_common as b, json\n"
                "print(json.dumps([linkedin.LI_QUERIES, b.search_queries(), b.A16Z_QUERIES,\n"
                "    [b.title_ok(t) for t in ('Site Reliability Engineer', 'Data Engineer', 'Backend Engineer')]]))")
        with settings_with():
            li, bq, a16z, ok = child(code)
        self.assertEqual(li, DEFAULT_QUERIES)
        self.assertEqual(bq, DEFAULT_QUERIES)
        self.assertEqual(a16z, ["software", "engineer", "backend", "machine", "learning"])
        self.assertEqual(ok, [False, False, True])           # outside the defaults and the generic engineering titles
        with settings_with(search_queries=["site reliability engineer", "data engineer"]):
            li, bq, a16z, ok = child(code)
        self.assertEqual(li, ["site reliability engineer", "data engineer"])
        self.assertEqual(bq, li)
        self.assertEqual(a16z, ["site", "reliability", "engineer", "data"])
        self.assertEqual(ok, [True, True, True])             # the generic titles still pass


# ---- essay_banned_phrases --------------------------------------------------------------------------------------
class EssayBannedPhrases(unittest.TestCase):
    TEXT = "I am passionate about Acme. It was not only fast but also cheap. I used C++ (and Rust)."

    def test_off_by_default(self):
        for ctx in (NO_SETTINGS, settings_with()):
            with ctx:
                self.assertEqual(cl.essay_banned(), [])
                self.assertEqual(cl.essay_lint(self.TEXT), [])
        self.assertFalse(hasattr(cl, "ESSAY_BANNED"))

    def test_on_when_set(self):
        phrases = [{"pattern": r"\bI am passionate about\b", "say": "'I am passionate about' (show it instead)"},
                   r"\bnot only\b[^.!?\n]{0,80}\bbut also\b",
                   "C++ (",                                           # not a valid regex: matched as plain text
                   {"pattern": "", "say": "ignored"}]
        with settings_with(essay_banned_phrases=phrases):
            self.assertEqual(len(cl.essay_banned()), 3)
            got = cl.essay_lint(self.TEXT)
            self.assertIn("'I am passionate about' (show it instead)", got)
            self.assertTrue([x for x in got if "not only" in x and "essay_banned_phrases" in x], got)
            self.assertTrue([x for x in got if "C++ (" in x], got)
            self.assertEqual(cl.essay_lint("i am PASSIONATE about it"), ["'I am passionate about' (show it instead)"])
            self.assertEqual(cl.essay_lint("A plain sentence about the work."), [])


# ---- project_style_checks --------------------------------------------------------------------------------------
BAD_PROJECTS = ("# **N**\n\n# **EXPERIENCE**\n\n* Built a service\n\n# **PROJECTS**\n\n"
                "## **issue digest** 2099 \\- https://example.com/x\n\n* Did one thing\n")


class ProjectStyleChecks(unittest.TestCase):
    def test_off_by_default(self):
        for ctx in (NO_SETTINGS, settings_with()):
            with ctx:
                self.assertEqual(cl.resume_lint(BAD_PROJECTS, "jd"), [])

    def test_on_when_set(self):
        with settings_with(project_style_checks=True):
            got = cl.resume_lint(BAD_PROJECTS, "jd")
        for word in ("Capital Case", "anchor", "year", "1 bullet"):
            self.assertTrue([x for x in got if word in x], (word, got))
        with settings_with(project_style_checks=False):
            self.assertEqual(cl.resume_lint(BAD_PROJECTS, "jd"), [])

    def test_resume_pdf_prints_project_lines_only_when_set(self):
        import resume_pdf

        def run():
            tmp = tempfile.mkdtemp()
            try:
                md = os.path.join(tmp, "Resume-Backend.md")
                open(md, "w", encoding="utf-8").write(BAD_PROJECTS)
                buf = io.StringIO()
                with mock.patch.object(sys, "argv", ["resume_pdf.py", md, "--out", os.path.join(tmp, "o.pdf")]), \
                        mock.patch.object(resume_pdf, "render", lambda doc, out: None), \
                        mock.patch.object(resume_pdf.rev, "resume_text", lambda p, layout=False: "N\n"), \
                        mock.patch.object(resume_pdf, "tailoring_report", lambda p: []), \
                        contextlib.redirect_stdout(buf):
                    try:
                        resume_pdf.main()
                    except SystemExit:
                        pass
                return [ln for ln in buf.getvalue().splitlines() if ln.startswith("PROJECTS:")]
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        with settings_with():
            self.assertEqual(run(), [])
        with settings_with(project_style_checks=True):
            self.assertTrue(run())


# ---- degrees: highest_degree / degree_level / omit_bachelor_dates ---------------------------------------------
BACHELOR = {"school": "Lakeside College", "degree": "Bachelor of Science", "major": "Computer Science",
            "discipline": ["Computer Science"], "start_month": "August", "start_year": "2091", "end_month": "May",
            "end_year": "2095"}
ASSOCIATE = {"school": "Riverton Community College", "degree": "Associate of Arts", "major": "General Studies",
             "discipline": ["General Studies"], "start_year": "2089", "end_year": "2091"}
MASTER = {"school": "State University", "degree": "Master of Science", "major": "Computer Science",
          "discipline": ["Computer Science"], "start_month": "August", "start_year": "2095",
          "end_month": "May", "end_year": "2097"}


class Degrees(unittest.TestCase):
    def test_degree_level(self):
        for name, want in (("PhD, Chemistry", 4), ("Doctor of Philosophy", 4), ("Master of Engineering", 3),
                           ("M.S. Statistics", 3), ("MBA", 3), ("Bachelor of Arts", 2), ("B.Tech", 2),
                           ("Associate of Science", 1), ("Certificate in Design", 0), ("", 0), (None, 0)):
            self.assertEqual(profile.degree_level(name)[0], want, name)
        self.assertEqual(profile.degree_level("Bachelor of Science")[1], "Bachelor")

    def test_highest_degree_without_a_masters(self):
        self.assertEqual(profile.highest_degree([ASSOCIATE, BACHELOR]), BACHELOR)
        self.assertEqual(profile.highest_degree([BACHELOR, MASTER]), MASTER)
        self.assertEqual(profile.highest_degree([ASSOCIATE]), ASSOCIATE)
        twin = dict(BACHELOR, school="Second College")
        self.assertEqual(profile.highest_degree([BACHELOR, twin]), BACHELOR)        # a tie: the first listed
        self.assertIsNone(profile.highest_degree([]))
        self.assertIsNone(profile.highest_degree([{"degree": "Master of Science"}]))   # no school: not an entry

    def test_omit_dates_off_by_default(self):
        for ctx in (NO_SETTINGS, settings_with()):
            with ctx:
                self.assertFalse(profile.omit_dates(BACHELOR))
        with settings_with(omit_bachelor_dates=True):
            self.assertTrue(profile.omit_dates(BACHELOR))
            self.assertFalse(profile.omit_dates(MASTER))          # only a Bachelor's entry
            self.assertFalse(profile.omit_dates(ASSOCIATE))
            self.assertFalse(profile.omit_dates(None))


class GreenhouseEducation(unittest.TestCase):
    """gh_autofill's one education row: the profile's highest degree, dates unless omit_bachelor_dates."""

    def run_fill(self, education):
        with open(os.path.join(TK, "greenhouse.py"), encoding="utf-8") as fh:
            src = fh.read()
        ns = {"__name__": "greenhouse_test", "json": json, "TOOLKIT": TK}
        exec(src, ns)
        typed, picked = {}, {}
        page = {"school--0", "start-year--0", "end-year--0", "start-month--0", "end-month--0"}
        rules = {"profile": {}, "rules": [], "eeo": {}, "education": education}
        fake_rules = mock.Mock(load_rules=lambda: rules, job_profile=lambda r: {
            "first_name": "Alex", "last_name": "Rivera", "preferred_first_name": "Alex", "email": "a@example.com",
            "phone_country": "United States", "phone": "5550100000", "location_typed": "Springfield",
            "location_option": "Springfield, IL"})

        def js(e):
            # issue #8: school--0 is a static JS literal; dynamic date ids must be JSON double-quoted
            if "'school--0'" in e:
                return True
            for fid in page - {"school--0"}:
                if '"%s"' % fid in e:
                    return True
            return False
        ns.update(js=js, open_tab=lambda *a, **k: None, stub_dialogs=lambda: None, wait=lambda *a: None,
                  press_key=lambda *a, **k: None, click_expr=lambda *a: None, gh_resume=lambda p: None,
                  _gh_eeo=lambda *a: None, gh_unset=lambda *a: [], _gh_rules=lambda: fake_rules,
                  txt=lambda i, v: typed.__setitem__(i, v), gcombo=lambda i, t, w, exact=True: picked.__setitem__(i, w))
        ns.pop("check_application_policy", None)
        out = ns["gh_autofill"]({"token": "acme", "job_id": "1", "fields": []}, resume_path="r.pdf")
        return typed, picked, out

    def test_highest_degree_and_dates(self):
        with settings_with():
            typed, picked, out = self.run_fill([ASSOCIATE, BACHELOR])
        self.assertEqual(out["errors"], [])
        self.assertEqual((picked["school--0"], picked["degree--0"]), (BACHELOR["school"], "Bachelor of Science"))
        self.assertEqual((typed["start-year--0"], typed["end-year--0"]), ("2091", "2095"))
        self.assertEqual((picked["start-month--0"], picked["end-month--0"]), ("August", "May"))

    def test_omit_bachelor_dates(self):
        with settings_with(omit_bachelor_dates=True):
            typed, picked, _ = self.run_fill([BACHELOR])
            self.assertEqual(picked["school--0"], BACHELOR["school"])
            for fid in ("start-year--0", "end-year--0"):
                self.assertNotIn(fid, typed)
            for fid in ("start-month--0", "end-month--0"):
                self.assertNotIn(fid, picked)
            typed, _, _ = self.run_fill([MASTER])                  # a master's keeps its dates
            self.assertEqual(typed["end-year--0"], "2097")


class PaycomEducation(unittest.TestCase):
    def run_history(self, education):
        with open(os.path.join(TK, "paycom.py"), encoding="utf-8") as fh:
            src = fh.read()
        ns = {"__name__": "paycom_test", "TOOLKIT": TK, "js": lambda e: True, "wait": lambda *a, **k: None}
        exec(src, ns)
        sets, selects = [], []
        ns.update(pc_close_start=lambda: [], pc_add=lambda s, n: True, pc_radio_after=lambda *a: [True, False],
                  pc_country=lambda *a: "ok", pc_set=lambda v: sets.append(dict(v)) or v,
                  pc_select=lambda v: selects.append(dict(v)) or v)
        ns["pc_history"]({"education": [dict(e) for e in education], "employment": []})
        return sets, selects

    def test_degree_mapping_from_the_profile(self):
        with settings_with():
            _, selects = self.run_history([ASSOCIATE, BACHELOR, MASTER, dict(BACHELOR, degree="Certificate")])
        self.assertEqual([s["education-degree-field-%d" % (i + 1)] for i, s in enumerate(selects)],
                         ["Associates", "Bachelors", "Masters", "Other"])
        self.assertEqual([s["education-institution-type-field-%d" % (i + 1)] for i, s in enumerate(selects)],
                         ["University", "University", "Graduate School", "University"])

    def test_omit_bachelor_dates(self):
        with settings_with():
            sets, _ = self.run_history([BACHELOR])
        self.assertEqual(sets[0]["education-start-date-field-1-year"], "2091")
        with settings_with(omit_bachelor_dates=True):
            sets, _ = self.run_history([BACHELOR, MASTER])
        self.assertFalse([k for k in sets[0] if "date" in k], sets[0])
        self.assertEqual(sets[1]["education-end-date-field-2-year"], "2097")


class OracleHistory(unittest.TestCase):
    ITEMS = ["Bachelor of Science / Lakeside College / From 08/2091 to 05/2095",
             "Software Engineer / Contoso Health / From 06/2097"]

    def run_history(self):
        with open(os.path.join(TK, "oracle.py"), encoding="utf-8") as fh:
            src = fh.read()
        ns = {"__name__": "oracle_test", "TOOLKIT": TK}
        for n in ("wait", "click_expr", "press_key", "type_into", "open_tab", "wait_for_load", "page_info", "js"):
            ns[n] = lambda *a, **k: None
        exec(src, ns)
        ns["timeline"] = lambda: list(self.ITEMS)
        return [k for k, _ in ns["o_history"]()["issues"]]

    def test_bachelor_dates_flagged_only_when_set(self):
        with settings_with():
            self.assertNotIn("bachelor dates", self.run_history())
        with settings_with(omit_bachelor_dates=True):
            self.assertIn("bachelor dates", self.run_history())


# ---- start date ------------------------------------------------------------------------------------------------
START_RULE = {"q": "start date|when can you start", "date": "+7d", "text": "One week after an offer", "src": "start"}


def data(rules=(), start=None):
    d = {"profile": {}, "rules": list(rules), "eeo": {}}
    if start is not None:
        d["profile"]["start_date"] = start
    return d


def F(label, **kw):
    return dict({"name": "q", "label": label, "type": "input_text", "required": True, "options": [],
                 "group": "question"}, **kw)


class StartDate(unittest.TestCase):
    TODAY = "2099-03-01"

    def setUp(self):
        saved = dict(fr.JOB)
        self.addCleanup(lambda: (fr.JOB.clear(), fr.JOB.update(saved)))

    def decide(self, f, d):
        fr.set_job("", today=self.TODAY, rules=d)
        with mock.patch.object(fr, "load_rules", lambda *a, **k: d):
            return fr.decide(f, d["rules"], "Acme", False)

    def test_rule_wins_over_profile_start_date(self):
        d = data([START_RULE], start="2099-06-01")
        self.assertEqual(fr.start_date(self.TODAY, data=d), "03/08/2099")
        self.assertEqual(fr.start_text(data=d), "One week after an offer")
        self.assertEqual(self.decide(F("Earliest start date", ashby_type="Date"), d)[:2], ("auto", "03/08/2099"))
        self.assertEqual(self.decide(F("When can you start?"), d)[:2], ("auto", "One week after an offer"))

    def test_profile_start_date_without_a_rule(self):
        for start, want in (("2099-06-01", "06/01/2099"), ("06/01/2099", "06/01/2099"), ("+10d", "03/11/2099")):
            d = data(start=start)
            self.assertEqual(fr.start_date(self.TODAY, data=d), want, start)
            self.assertEqual(self.decide(F("Earliest start date", ashby_type="Date"), d)[:2], ("auto", want), start)
        d = data(start="As soon as I accept")
        self.assertEqual(fr.start_text(data=d), "As soon as I accept")
        self.assertEqual(self.decide(F("When can you start?"), d)[:2], ("auto", "As soon as I accept"))

    def test_prose_never_goes_into_a_date_field(self):
        for d in (data(start="Two weeks after an offer"),
                  data([{"q": "start date|when can you start", "text": "Two weeks after an offer"}])):
            self.assertIsNone(fr.start_date(self.TODAY, data=d))
            for f in (F("Earliest start date", ashby_type="Date"), F("Available start date", date=True)):
                kind, ans, why = self.decide(f, d)
                self.assertEqual((kind, ans), ("ask", None), f)

    def test_blank_and_ask_when_the_profile_has_none(self):
        d = data()
        self.assertIsNone(fr.start_date(self.TODAY, data=d))
        self.assertIsNone(fr.start_text(data=d))
        for f in (F("Earliest start date", ashby_type="Date"), F("When can you start?")):
            self.assertEqual(self.decide(f, d), ("ask", None, fr.START_HOLD))
        self.assertEqual(self.decide(F("When can you start?", required=False), d)[:2], ("skip", None))
        self.assertIn("ask the user", fr.START_HOLD)

    def test_no_fourteen_day_default(self):
        with profile_file(profile.FORM_ANSWERS.name, json.dumps(data())):
            fr.JOB["rules"] = None
            self.assertIsNone(fr.start_date())
            self.assertIsNone(fr.start_date(self.TODAY))
        import ashby
        import paylocity
        with mock.patch.object(fr, "start_date", lambda *a, **k: None), \
                mock.patch.object(ashby, "mark", side_effect=AssertionError("typed")), \
                mock.patch.object(paylocity, "_pid", side_effect=AssertionError("typed"), create=True):
            self.assertIsNone(ashby.ensure_date("Earliest start date"))
            self.assertIsNone(paylocity.py_date_keys("start"))

    def test_resolve_date_forms(self):
        self.assertEqual(fr.resolve_date("2099-12-31"), "12/31/2099")
        self.assertEqual(fr.resolve_date("12/31/2099"), "12/31/2099")
        self.assertEqual(fr.resolve_date("+0d", "2099-03-01"), "03/01/2099")
        self.assertEqual(fr.resolve_date("Soon"), "Soon")
        self.assertIsNone(fr.resolve_date(None))


if __name__ == "__main__":
    unittest.main()
