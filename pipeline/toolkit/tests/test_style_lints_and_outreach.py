"""Resume and essay wording rules (configured in settings.json), a tailored copy's keyword coverage never below its
base's, and the outreach limits (5 a day, never twice, never an agency)."""
import builtins
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from profile_fixture import SETTINGS, linkedin_consent, profile_file
import uuid
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import content_lint as cl  # noqa: E402
import gate as g  # noqa: E402
import outreach  # noqa: E402

PY = sys.executable
# Made-up wording rules for these tests (settings.json resume_only_when_asked / wording_avoid); there are no defaults.
ONLY_WHEN_ASKED = [
    {"pattern": r"\bCOBOL\b|main[- ]?frame", "label": "COBOL"},
    {"pattern": r"\bfortran\b|\bf77\b", "label": "Fortran"},
    {"pattern": r"\bpatent\w*|\binvent\w*", "label": "patent"},
    {"pattern": r"\bHaskell\b", "label": "Haskell"},
]
WORDING_AVOID = [{"pattern": r"\bleverag(e|es|ed|ing)\b", "say": "write 'use' rather than 'leverage'"}]
wording_rules = profile_file("settings.json", json.dumps(dict(SETTINGS, resume_only_when_asked=ONLY_WHEN_ASKED,
                                                                   wording_avoid=WORDING_AVOID)))
# Made-up essay phrases (settings.json essay_banned_phrases; none by default) and the opt-in project layout checks.
ESSAY_PHRASES = [{"pattern": r"\bI am passionate about\b", "say": "'I am passionate about' (show it instead)"},
                 {"pattern": r"\bnot only\b[^.!?\n]{0,160}\bbut also\b", "say": "'not only ... but also' (say it once)"}]
essay_rules = profile_file("settings.json", json.dumps(dict(SETTINGS, resume_only_when_asked=ONLY_WHEN_ASKED,
                                                                 wording_avoid=WORDING_AVOID,
                                                                 essay_banned_phrases=ESSAY_PHRASES)))
project_rules = profile_file("settings.json", json.dumps(dict(SETTINGS, resume_only_when_asked=ONLY_WHEN_ASKED,
                                                                   wording_avoid=WORDING_AVOID, project_style_checks=True)))
GOOD_PROJECTS = ("# **PROJECTS**\n\n## **Issue Digest** \\- [View on GitHub](https://github.com/x/issue-digest)\n\n"
                 "* Built an issue summarizer (React, FastAPI, Fortran)\n* Shipped it in Docker\n")


def resume(body="", projects=""):
    return ("# **Alex Rivera**\n\n[alex.example.com](https://alex.example.com)\n\n# **EXPERIENCE**\n\n"
            "**Software Engineer**\t*Feb 2025 \\- Present*\n\n* Built LLM triage agents on AWS\n%s\n%s" % (body, projects))


@wording_rules
class ResumeLint(unittest.TestCase):
    def hits(self, body, jd=None, company=None, projects=""):
        return cl.resume_lint(resume(body, projects), jd, company)

    def test_clean(self):
        with profile_file("settings.json", json.dumps(SETTINGS)):
            self.assertEqual(self.hits("", "jd", "Acme", GOOD_PROJECTS), [])

    def test_only_when_asked_exempts_the_project_stack(self):
        self.assertEqual(self.hits("", "jd", "Acme", GOOD_PROJECTS), [])
        flag = ["Fortran appears in the application but the JD does not ask for it"]
        self.assertEqual(self.hits("* Used Fortran", "jd", "Acme", GOOD_PROJECTS), flag)
        skills = GOOD_PROJECTS + "\n# **SKILLS**\n\n* Fortran\n"
        self.assertEqual(self.hits("", "jd", "Acme", skills), flag)
        self.assertEqual(self.hits("", "We use Fortran.", "Acme", skills), [])

    def test_project_wording_still_warns(self):
        projects = GOOD_PROJECTS.replace("Built an issue summarizer", "Leveraged an issue summarizer")
        self.assertEqual(self.hits("", "jd", "Acme", projects),
                         ["WARN: write 'use' rather than 'leverage'"])

    def test_wording_avoid_warns(self):
        self.assertEqual(self.hits("* Leveraged a shared cache", "jd"),
                         ["WARN: write 'use' rather than 'leverage'"])
        self.assertEqual(self.hits("* Used a shared cache", "jd"), [])
        self.assertEqual(self.hits("* Leveraged a shared cache", None),                 # no JD: the WARN still runs
                         ["WARN: write 'use' rather than 'leverage'"])

    def test_only_when_asked(self):
        cases = [("* Wrote it in COBOL", "COBOL", "COBOL"), ("* Ran nightly mainframe batch jobs", "COBOL", "Mainframe"),
                 ("* Wrote the solver in Fortran", "Fortran", "fortran"), ("* Wrote the solver in F77", "Fortran", "Fortran"),
                 ("* Patented a caching scheme", "patent", "patented"),
                 ("# **PATENTS**\n\n* Caching scheme", "patent", "inventions")]
        for body, label, ask in cases:
            self.assertTrue([x for x in self.hits(body, "We use Python.") if label in x], body)
            self.assertEqual([x for x in self.hits(body, "We use Python and %s." % ask) if label in x], [], body)
            self.assertEqual(self.hits(body, None), [], body)                           # no JD: skipped

    @project_rules
    def test_projects_layout(self):
        def p(head, bullets=2):
            return "# **PROJECTS**\n\n%s\n\n%s" % (head, "".join("* Did thing %d\n" % i for i in range(bullets)))
        link = "[View on GitHub](https://github.com/x/y)"
        self.assertEqual(self.hits("", projects=p("## **Issue Digest** \\- " + link)), [])
        self.assertTrue([x for x in self.hits("", projects=p("## **issue digest** \\- " + link)) if "Capital Case" in x])
        self.assertTrue([x for x in self.hits("", projects=p("## **Issue Digest** \\- https://github.com/x/y")) if "anchor" in x])
        self.assertTrue([x for x in self.hits("", projects=p("## **Issue Digest**")) if "anchor" in x])
        self.assertTrue([x for x in self.hits("", projects=p("## **Issue Digest** 2023 \\- " + link)) if "year" in x])
        self.assertEqual(self.hits("", projects=p("## **Issue Digest** \\- [View on GitHub](https://github.com/x/y2023)")), [])
        self.assertTrue([x for x in self.hits("", projects=p("## **Issue Digest** \\- " + link, 1)) if "1 bullet" in x])
        self.assertTrue([x for x in self.hits("", projects=p("## **Issue Digest** \\- " + link, 5)) if "5 bullet" in x])
        self.assertEqual(self.hits("", projects=p("## **Issue Digest** \\- " + link, 4)), [])
        lone = self.hits("", projects="# **PROJECTS**\n\n* Built **x** ([repo](https://github.com/x)), a chat app\n")
        self.assertTrue([x for x in lone if x.startswith("a bullet under the Projects title")], lone)
        # a later section ends Projects
        self.assertEqual(self.hits("", projects=p("## **Issue Digest** \\- " + link) + "\n# **SKILLS**\n\n* Python\n"), [])


@linkedin_consent()
class OutreachScoreBar(unittest.TestCase):
    def test_score_bar(self):
        d = tempfile.mkdtemp()
        try:
            for sc, bad in (("6", True), ("5", True), ("7", False), ("8", False), (None, False)):
                txt = "---\ncompany: Acme\n%s---\n\n## Gaps\nnone\n" % (("score: %s\n" % sc) if sc else "")
                r = outreach.check("A B", txt, "2099-12-12", [])
                self.assertEqual(bool([x for x in r if "score" in x]), bad, sc)
        finally:
            shutil.rmtree(d)


class EssayLint(unittest.TestCase):
    @essay_rules
    def test_banned(self):
        for t in ("I am passionate about Acme's mission.", "i am PASSIONATE about it.",
                  "It was not only fast but also cheap.",
                  "Not only did the rollout land on time for every regional team, it was but also cheap."):
            self.assertTrue(cl.essay_lint(t), t)
        self.assertEqual(cl.essay_lint("I am passionate about Acme."), ["'I am passionate about' (show it instead)"])
        self.assertEqual(cl.essay_lint("Not only. But also."), [])                    # the window stops at a sentence

    def test_no_default_wording_rules(self):
        # without settings, product names, internships and 'leverage' are the user's own words
        for t in ("During my internship at Example Corp I built X.", "I leveraged a shared cache.",
                  "I built agents with COBOL and Fortran.", "I patented a caching scheme.",
                  "I am passionate about Acme.", "It was not only fast but also cheap."):
            self.assertEqual(cl.essay_lint(t, "We use Python."), [], t)
            self.assertEqual(cl.resume_lint(resume("* " + t), "We use Python.", "Acme"), [], t)

    @wording_rules
    def test_configured_rules(self):
        self.assertEqual(cl.essay_lint("I built it with COBOL.", "We use Python."),
                         ["COBOL appears in the application but the JD does not ask for it"])
        self.assertEqual(cl.essay_lint("I built it with COBOL.", "We run mainframe jobs."), [])
        self.assertEqual(cl.essay_lint("I built it with COBOL."), [])                   # no JD: skipped
        self.assertEqual(cl.essay_lint("I leveraged a shared cache."),
                         ["WARN: write 'use' rather than 'leverage'"])

    def test_clean(self):
        for t in ("Most of my best work at Example Corp started with a support ticket.", "I reviewed code from coding assistants.",
                  "I'd love to help.", "I'd be excited to own it.", "That's why we moved to Postgres.",
                  "Inventory planning looks like the same problem with more at stake."):
            self.assertEqual(cl.essay_lint(t), [], t)


@essay_rules
class GateEssayStyle(unittest.TestCase):
    BAD = "I am passionate about Acme's mission.\n\nAt Example Corp I built a reporting pipeline for the sales team."

    def run_gate(self, box, drafts):
        data = {"qa": [{"q": "Why Acme?", "a": box, "k": "textarea"}], "files": ["Resume-Backend.pdf"], "body": "",
                "bn": []}
        return g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "", "", data, company="Acme", drafts=drafts)

    def test_unedited_draft_fails(self):
        f, w = self.run_gate(self.BAD, [("Why Acme?", self.BAD)])
        self.assertTrue([x for x in f if x.startswith("ESSAY STYLE: 'I am passionate about'")], f)

    def test_no_phrases_by_default(self):
        with profile_file("settings.json", json.dumps(SETTINGS)):
            f, w = self.run_gate(self.BAD, [("Why Acme?", self.BAD)])
        self.assertFalse([x for x in f + w if x.startswith("ESSAY STYLE")], (f, w))

    def test_user_edit_warns(self):
        edited = self.BAD + " I also led the rollout."
        f, w = self.run_gate(edited, [("Why Acme?", self.BAD)])
        self.assertFalse([x for x in f if x.startswith("ESSAY STYLE")], f)
        self.assertTrue([x for x in w if x.startswith("ESSAY STYLE: 'I am passionate about'")], w)

    def test_box_without_draft(self):
        long_bad = self.BAD + " " + "x" * 120
        f, w = self.run_gate(long_bad, [])
        self.assertTrue([x for x in w if "no draft in the job file" in x], w)
        f, w = self.run_gate("I am passionate about Acme's mission and more.", [])      # under 150 chars: a short answer
        self.assertFalse([x for x in w if x.startswith("ESSAY STYLE")], w)

    def test_clean_draft(self):
        ok = "Most of my best work started with a support ticket.\n\nI built a reporting pipeline at Example Corp for the sales team."
        f, w = self.run_gate(ok, [("Why Acme?", ok)])
        self.assertFalse([x for x in f + w if x.startswith("ESSAY STYLE")])

    def test_second_configured_phrase(self):
        bad = ("Most of my best work started with a support ticket.\n\nAt Example Corp I built a reporting pipeline that was not "
               "only fast for the sales team but also cheap.")
        f, w = self.run_gate(bad, [("Why Acme?", bad)])
        hits = [x for x in f if x.startswith("ESSAY STYLE")]
        self.assertTrue([x for x in hits if "not only" in x], f)

    @wording_rules
    def test_configured_terms_fail_and_avoided_wording_warns(self):
        box = "I shipped the billing service with COBOL and kept it green for two years of releases. " * 2
        data = {"qa": [{"q": "Tell us about a project", "a": box, "k": "textarea"}], "files": ["Resume-Backend.pdf"],
                "body": "", "bn": []}
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "We use Python.", "", data,
                            company="Acme", drafts=[])
        self.assertIn("ESSAY: COBOL appears in the application but the JD does not ask for it", f)
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "We practice COBOL.", "", data,
                            company="Acme", drafts=[])
        self.assertFalse([x for x in f if "COBOL" in x], f)
        data["qa"][0]["a"] = "I leveraged a shared cache to speed up reports for a regional retailer."
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "jd", "", data, company="Acme", drafts=[])
        self.assertIn("ESSAY STYLE: WARN: write 'use' rather than 'leverage'", w)
        self.assertFalse([x for x in f if "leverage" in x], f)

    def test_load_failure_is_reported(self):
        with mock.patch.object(g, "_load", side_effect=OSError("gone")):
            self.assertTrue(g._essay_lint("x")[0].startswith("essay style not checked"))


class Root(unittest.TestCase):
    """A temp repo root: resumes/<track>/, resumes/archive/tailored/<folder>/, resumes/archive/uploads.jsonl."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.tail = os.path.join(self.root, "resumes", "archive", "tailored", "2099-01-01-acme")
        os.makedirs(self.tail)
        for sub in ("backend", os.path.join("backend", "older"), "ml"):
            os.makedirs(os.path.join(self.root, "resumes", sub), exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def put(self, rel, text="x"):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p


@wording_rules
class ResumeTextCheck(Root):
    def test_md_beside_the_pdf(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf")
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Wrote the solver in Fortran"))
        f, w = g.resume_text_check({"company": "Acme"}, "jd",
                                   ("abc", "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf"), self.root)
        self.assertTrue(f and f[0].startswith("RESUME TEXT: Fortran appears") and "2099-01-01-acme" in f[0], f)
        self.assertEqual(w, [])

    def test_avoided_wording_is_a_warning(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Leveraged a shared cache"))
        f, w = g.resume_text_check({"company": "Acme"}, "jd",
                                   ("", "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf"), self.root)
        self.assertEqual(f, [])
        self.assertTrue(w and w[0].startswith("RESUME TEXT: WARN: write 'use'"), w)

    def test_md_found_through_the_upload_log(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Wrote the solver in Fortran"))
        self.put("resumes/archive/0123456789ab-Resume-Backend.pdf")
        row = {"sha": "0123456789ab", "file": "resumes/archive/0123456789ab-Resume-Backend.pdf",
               "source": "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf"}
        other = dict(row, sha="ffffffffffff", source="resumes/archive/tailored/nope/Resume-Backend.pdf")
        self.put("resumes/archive/uploads.jsonl", json.dumps(other) + "\n" + json.dumps(row) + "\n")
        f, w = g.resume_text_check({"company": "Acme"}, "jd",
                                   ("0123456789ab", "resumes/archive/0123456789ab-Resume-Backend.pdf"), self.root)
        self.assertTrue(f and "Fortran" in f[0], (f, w))

    def test_no_md_warns_and_nothing_sent_is_silent(self):
        f, w = g.resume_text_check({}, "jd", ("", "resumes/archive/x-Resume-Backend.pdf"), self.root)
        self.assertEqual(f, [])
        self.assertTrue(w and w[0].startswith("RESUME TEXT: no .md"), w)
        self.assertEqual(g.resume_text_check({}, "jd", ("", ""), self.root), ([], []))

    def test_company_and_jd_reach_the_lint(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Built the public API in Haskell"))
        sent = ("", "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf")
        self.assertTrue(g.resume_text_check({"company": "Acme"}, "jd", sent, self.root)[0])
        self.assertEqual(g.resume_text_check({"company": "Acme"}, "We expose a Haskell API.", sent, self.root)[0], [])


class FakeRev:
    """resume_eval stand-in: each 'PDF' holds its matched required skills, one per line."""

    def __init__(self, fail=False):
        self.fail = fail

    def resume_text(self, p):
        if self.fail:
            raise RuntimeError("pdftotext missing")
        return open(p, encoding="utf-8").read()

    def keyword_check(self, jd, text):
        rows = [{"skill": s, "kind": "req", "status": "ok"} for s in text.split()]
        rows.append({"skill": "Pref", "kind": "pref", "status": "ok"})
        rows.append({"skill": "Miss", "kind": "req", "status": "missing"})
        return {"rows": rows}


class KeywordFloor(Root):
    def sent(self, name="Resume-Backend.pdf", text="Python AWS"):
        self.put("resumes/archive/tailored/2099-01-01-acme/" + name, text)
        return ("", "resumes/archive/tailored/2099-01-01-acme/" + name)

    def test_below_base_fails(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python AWS SQL")
        f, w = g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev())
        self.assertTrue(f and "matches 2" in f[0] and "matched 3" in f[0] and "put back: SQL" in f[0], f)

    def test_equal_or_above_passes(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python AWS")
        self.assertEqual(g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev()), ([], []))
        self.put("resumes/backend/Resume-Backend.pdf", "Python")
        self.assertEqual(g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev()), ([], []))

    def test_preferred_and_missing_rows_do_not_count(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python AWS")
        self.assertEqual(g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev())[0], [])

    def test_base_choice(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python")
        self.put("resumes/backend/older/Resume-Backend.pdf", "Python AWS SQL")       # a subfolder is never the base
        self.put("resumes/ml/Resume-ML.pdf", "Python AWS SQL")
        rv = FakeRev()
        self.assertEqual(g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=rv)[0], [])
        f = g.keyword_floor_check({"variant": "older (hash)"}, "jd", self.sent(), self.root, rev=rv)[0]
        self.assertEqual(f, [])  # unknown metadata never changes the base
        f = g.keyword_floor_check({"resume": "ml"}, "jd", self.sent(), self.root, rev=rv)[0]
        self.assertEqual(f, [])  # the base follows the sent file's name, not the job's resume field
        f = g.keyword_floor_check({}, "jd", self.sent("Resume-ML.pdf"), self.root, rev=rv)[0]
        self.assertTrue(f and "resumes/ml/" in f[0] and "matched 3" in f[0], f)
        self.assertEqual(g.base_pdf_for(self.root, "Cover-Letter.pdf", {}), "")

    def test_archived_sha_copy_maps_to_its_track(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python AWS SQL")
        self.put("resumes/archive/0123456789ab-Resume-Backend.pdf", "Python")
        f = g.keyword_floor_check({}, "jd", ("0123456789ab", "resumes/archive/0123456789ab-Resume-Backend.pdf"),
                                  self.root, rev=FakeRev())[0]
        self.assertTrue(f, f)

    def test_skips_and_warns(self):
        self.put("resumes/backend/Resume-Backend.pdf", "Python AWS SQL")
        base = ("", "resumes/backend/Resume-Backend.pdf")          # a base sent as is
        self.assertEqual(g.keyword_floor_check({}, "jd", base, self.root, rev=FakeRev()), ([], []))
        self.assertEqual(g.keyword_floor_check({}, "  ", self.sent(), self.root, rev=FakeRev()), ([], []))
        self.assertEqual(g.keyword_floor_check({}, "jd", ("", ""), self.root, rev=FakeRev()), ([], []))
        f, w = g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev(fail=True))
        self.assertEqual(f, [])
        self.assertTrue(w and "not run" in w[0], w)
        os.remove(os.path.join(self.root, "resumes", "backend", "Resume-Backend.pdf"))
        f, w = g.keyword_floor_check({}, "jd", self.sent(), self.root, rev=FakeRev())
        self.assertTrue(w and "missing" in w[0], w)


class GateCallSite(unittest.TestCase):
    def test_resume_checks_reach_the_gate(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            with open(p, "w", encoding="utf-8") as f:
                f.write("---\ncompany: Acme\ntitle: SWE\nscore: 8\nstatus: ready_to_fill\nlocation: Springfield, IL\n---\n\n"
                        "## Notes\nn\n\n## Job description\nWe use Python.\n")
            form = '{"qa": [], "files": ["Resume-Backend.pdf"], "body": "", "bn": []}'
            fake_log = type(sys)("answers_log")
            fake_log.record = lambda *a, **k: None
            seen = {}

            def rt(fm, jd, sent, root=None):
                seen["rt"] = (sent, jd)
                return ["RESUME TEXT: x"], ["RESUME TEXT: w"]

            def kf(fm, jd, sent, root=None, rev=None):
                seen["kf"] = sent
                return ["KEYWORDS: y"], []
            with mock.patch.object(builtins, "js", lambda *a, **k: form), \
                 mock.patch.object(builtins, "page_info", lambda *a, **k: {"url": "https://boards.greenhouse.io/acme/jobs/1"}), \
                 mock.patch.object(g, "_ashby_tiers", lambda *a, **k: []), \
                 mock.patch.object(g, "posting_locations", lambda *a, **k: ([], None)), \
                 mock.patch.object(g, "logged_form_upload", lambda *a, **k: None), \
                 mock.patch.object(g, "sent_resume", lambda url, fm, job=None: ("abc", "resumes/x.pdf")), \
                 mock.patch.object(g, "resume_text_check", rt), mock.patch.object(g, "keyword_floor_check", kf), \
                 mock.patch.dict(sys.modules, {"answers_log": fake_log}):
                fails, warns = g.gate(p, verbose=False)
        finally:
            shutil.rmtree(d)
        self.assertIn("RESUME TEXT: x", fails)
        self.assertIn("KEYWORDS: y", fails)
        self.assertIn("RESUME TEXT: w", warns)
        self.assertEqual(seen["kf"], ("abc", "resumes/x.pdf"))
        self.assertIn("We use Python.", seen["rt"][1])


@linkedin_consent()
class Outreach(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.files = []

    def tearDown(self):
        shutil.rmtree(self.d)

    def job(self, outreach_line=None, gaps="none", sub=""):
        p = os.path.join(self.d, sub, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("---\ncompany: Acme\n%s---\n\n## Gaps\n%s\n\n## Notes\nn\n" %
                    (("outreach: \"%s\"\n" % outreach_line) if outreach_line else "", gaps))
        self.files.append(p)
        return p

    def test_parse(self):
        self.job("2099-10-05 Sam Lee (Engineering Manager), LinkedIn InMail, user-approved; 2099-10-06 Pat "
                 "Kim (TA), LinkedIn InMail")
        self.job("2099-10-05 Sam Lee (Engineering Manager), LinkedIn InMail", sub="closed")   # same entry twice
        self.job()
        rows = outreach.sent(self.files)
        self.assertEqual(sorted((d, n) for d, n, _ in rows),
                         [("2099-10-05", "Sam Lee"), ("2099-10-06", "Pat Kim")])

    def test_daily_max(self):
        self.job("; ".join("2099-12-12 Person%s Name (x), InMail" % c for c in "ABCD"))
        self.assertEqual(outreach.check("New Person", today="2099-12-12", paths=self.files), [])
        self.job("2099-12-12 PersonE Name (x), InMail")
        r = outreach.check("New Person", today="2099-12-12", paths=self.files)
        self.assertTrue(r and "5 messages already sent today" in r[0], r)
        self.assertEqual(outreach.check("New Person", today="2099-12-13", paths=self.files), [])

    def test_never_twice(self):
        self.job("2099-10-05 Sam Lee (Head), InMail")
        r = outreach.check("sam  lee", today="2099-12-12", paths=self.files)
        self.assertTrue(r and "already messaged on 2099-10-05" in r[0], r)
        self.assertEqual(outreach.check("Sam Leeson", today="2099-12-12", paths=self.files), [])
        self.assertEqual(outreach.check("", today="2099-12-12", paths=self.files), [])

    def test_agency(self):
        for gaps in ("Suspected non-employer: staffing site", "Recruiting agency post", "Recruitment agency", "Our client is X"):
            r = outreach.check("A B", open(self.job(gaps=gaps), encoding="utf-8").read(), "2099-12-12", self.files)
            self.assertTrue(r and "agency" in r[-1], gaps)
        r = outreach.check("A B", open(self.job(gaps="Kafka missing"), encoding="utf-8").read(), "2099-12-12", self.files)
        self.assertEqual(r, [])
        self.assertEqual(outreach.check("A B", "", "2099-12-12", self.files), [])

    def test_li_msg_refuses_before_compose_and_send(self):
        src = open(os.path.join(TK, "run", "li_msg.py"), encoding="utf-8").read()
        i, j = src.index("_out.check(name"), src.index('if step == "profile"')
        self.assertLess(i, j)
        self.assertIn('if step in ("compose", "send") and env("FORCE", "") != "1":', src)


@essay_rules
class WordingCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([PY, "-I", "-X", "utf8", os.path.join(TK, "cli", "wording_lint.py")] + list(args),
                              capture_output=True, text=True, encoding="utf-8")

    def test_resume_and_essay(self):
        d = tempfile.mkdtemp()
        try:
            md = os.path.join(d, "r.md")
            with open(md, "w", encoding="utf-8") as f:
                f.write(resume("* Built the public API in Haskell with COBOL"))
            r = self.run_cli("resume", md)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "OK"), r.stderr)
            job = os.path.join(d, "2099-01-01-zz-selftest-%s.md" % uuid.uuid4().hex[:8])
            with open(job, "w", encoding="utf-8") as f:
                f.write("---\ncompany: Acme\n---\n\n## Essay drafts\n\n### Why Acme?\n\n> I am passionate about Acme, X.\n\n"
                        "status: waiting for review\n\n## Notes\nn\n\n## Job description\nWe use Python.\n")
            r = self.run_cli("resume", md, "--job", job)
            self.assertEqual(r.returncode, 1)
            self.assertIn("Haskell", r.stdout)
            self.assertIn("COBOL", r.stdout)
            r = self.run_cli("essay", job)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("ESSAY STYLE: 'I am passionate about'", r.stdout)
        finally:
            shutil.rmtree(d)

    def test_warning_only_run_exits_zero(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        md = os.path.join(d, "r.md")
        with open(md, "w", encoding="utf-8") as f:
            f.write(resume("* Leveraged a shared cache"))
        job = os.path.join(d, "j.md")
        with open(job, "w", encoding="utf-8") as f:
            f.write("---\ncompany: Acme\n---\n\n## Job description\nWe use Python.\n")
        r = self.run_cli("resume", md, "--job", job)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RESUME TEXT: WARN: write 'use'", r.stdout)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "OK")


@wording_rules
class LintPins(unittest.TestCase):
    """Each alternative, window and guard decides a case alone."""

    def test_link_url_and_escaped_hyphen(self):
        self.assertEqual(cl.resume_lint(resume("* See [site](https://github.com/x/haskell-tools)"), "jd"), [])  # link URL only
        self.assertTrue(cl.resume_lint(resume("* Ran main\\-frame batch jobs"), "jd"))             # escaped hyphen

    def test_only_when_asked_jd_words(self):
        md = resume("* Patented a caching scheme")
        for jd in ("Share your inventions.", "A patent-heavy role."):
            self.assertEqual(cl.resume_lint(md, jd), [], jd)

    @project_rules
    def test_projects_details(self):
        link = "[View on GitHub](https://github.com/x/y)"
        both = "# **PROJECTS**\n\n## **Issue Digest** \\- %s https://github.com/x/y\n\n* a\n* b\n" % link
        self.assertTrue([x for x in cl.resume_lint(resume("", both)) if "anchor" in x])
        yr = "# **PROJECTS**\n\n## **Issue Digest** \\- [View on GitHub](https://github.com/x/2023)\n\n* a\n* b\n"
        self.assertEqual(cl.resume_lint(resume("", yr)), [])



@linkedin_consent()
class OutreachPins(unittest.TestCase):
    def files(self, *heads):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        out = []
        for i, h in enumerate(heads):
            p = os.path.join(d, "f%d.md" % i)
            with open(p, "w", encoding="utf-8") as f:
                f.write("---\ncompany: Acme\noutreach: \"%s\"\n---\n\n## Notes\nn\n" % h)
            out.append(p)
        return out

    def test_entry_forms(self):
        rows = outreach.sent(self.files("2099-10-05 Jane Doe, LinkedIn InMail", "2099-10-06 John Roe"))
        self.assertEqual(sorted((d, n) for d, n, _ in rows), [("2099-10-05", "Jane Doe"), ("2099-10-06", "John Roe")])
        self.assertEqual(len(outreach.sent(self.files("2099-10-05 Jane Doe (x)", "2099-10-05 jane doe (x)"))), 1)

    def test_agency_words_and_scope(self):
        for gaps in ("Suspected non-employer", "a staffing firm posting"):
            self.assertTrue(outreach.check("A B", "---\n---\n\n## Gaps\n%s\n\n## Notes\nn\n" % gaps, "2099-12-12", []), gaps)
        jd_only = "---\n---\n\n## Gaps\nnone\n\n## Notes\nn\n\n## Job description\nWe are a staffing company.\n"
        self.assertEqual(outreach.check("A B", jd_only, "2099-12-12", []), [])

    def test_today_default(self):
        today = datetime.date.today().isoformat()
        paths = self.files("; ".join("%s P%d Q (x)" % (today, i) for i in range(5)))
        self.assertTrue(outreach.check("New Person", "", paths=paths))


class GatePins(Root):
    @essay_rules
    def test_linted_draft_gets_no_second_warning(self):
        bad = "I am passionate about Acme's mission.\n\n" + "At Example Corp I built a reporting pipeline. " * 5
        data = {"qa": [{"q": "Why Acme?", "a": bad, "k": "textarea"}], "files": ["Resume-Backend.pdf"], "body": "", "bn": []}
        f, w = g.gate_check({"company": "Acme", "location": "Springfield, IL"}, "", "", data, company="Acme", drafts=[("Why Acme?", bad)])
        self.assertTrue([x for x in f if x.startswith("ESSAY STYLE")], f)
        self.assertFalse([x for x in w if "no draft in the job file" in x], w)

    def test_upload_log_needs_the_sha_field(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Leveraged a shared cache"))
        row = {"sha": "ffffffffffff", "note": "replaces 0123456789ab",
               "source": "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf"}
        self.put("resumes/archive/uploads.jsonl", json.dumps(row) + "\n")
        f, w = g.resume_text_check({}, "jd", ("0123456789ab", "resumes/archive/0123456789ab-Resume-Backend.pdf"), self.root)
        self.assertEqual(f, [])
        self.assertTrue(w and "no .md" in w[0], w)

    @wording_rules
    def test_jd_reaches_the_lint_and_errors_warn(self):
        self.put("resumes/archive/tailored/2099-01-01-acme/Resume-Backend.md", resume("* Wrote the solver in Fortran"))
        sent = ("", "resumes/archive/tailored/2099-01-01-acme/Resume-Backend.pdf")
        self.assertTrue(g.resume_text_check({"company": "Acme"}, "We use Python.", sent, self.root)[0])
        self.assertEqual(g.resume_text_check({"company": "Acme"}, "We use Fortran.", sent, self.root)[0], [])
        with mock.patch.object(g, "_load", side_effect=OSError("gone")):
            f, w = g.resume_text_check({"company": "Acme"}, "jd", sent, self.root)
        self.assertEqual(f, [])
        self.assertTrue(w and "not checked" in w[0], w)

    def test_base_choice_edges(self):
        hf = g.base_pdf_for(self.root, "Resume-ML.pdf", {"variant": "older"})
        self.assertEqual(hf, os.path.join(self.root, "resumes", "ml", "Resume-ML.pdf"))
        up = g.base_pdf_for(self.root, "RESUME-BACKEND.PDF", {})                  # file names compare case-insensitively
        self.assertEqual(up, os.path.join(self.root, "resumes", "backend", "Resume-Backend.pdf"))
        self.assertEqual(g.base_pdf_for(self.root, "Resume-Data.pdf", {}), "")   # not a configured track
        self.put("resumes/archive/tailored/2099-01-01-acme/Cover-Letter.pdf", "x")
        sent = ("", "resumes/archive/tailored/2099-01-01-acme/Cover-Letter.pdf")
        self.assertEqual(g.keyword_floor_check({}, "jd", sent, self.root, rev=FakeRev()), ([], []))


class LiMsgPins(unittest.TestCase):
    """Runs li_msg.py's refusal block alone, with the harness helpers faked."""

    def run_block(self, step, env, why):
        src = open(os.path.join(TK, "run", "li_msg.py"), encoding="utf-8").read()
        a = src.index('if step in ("compose", "send")')
        b = src.index("MAIN = ", a)
        seen = {}

        def check(name, jt):
            seen["args"] = (name, jt)
            return why
        envd = dict(env)
        glb = {"step": step, "name": envd.get("NAME", ""), "env": lambda k, d=None, required=False: envd.get(k, d),
               "job_path": lambda p: p}
        with mock.patch.object(outreach, "check", check):
            try:
                exec(src[a:b], glb)
                return None, seen
            except SystemExit as e:
                return str(e), seen

    def test_refuses_and_reads_the_job(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        job = os.path.join(d, "j.md")
        with open(job, "w", encoding="utf-8") as f:
            f.write("JOBTEXT")
        err, seen = self.run_block("compose", {"NAME": "A B", "JOB": job}, ["OUTREACH: no"])
        self.assertTrue(err and err.startswith("OUTREACH: no"), err)
        self.assertEqual(seen["args"], ("A B", "JOBTEXT"))
        err, seen = self.run_block("send", {"NAME": "A B"}, [])
        self.assertIsNone(err)
        self.assertEqual(seen["args"], ("A B", ""))
        err, seen = self.run_block("send", {"NAME": "A B", "FORCE": "1"}, ["OUTREACH: no"])
        self.assertIsNone(err)
        self.assertNotIn("args", seen)
        err, seen = self.run_block("profile", {"NAME": "A B"}, ["OUTREACH: no"])
        self.assertIsNone(err)


if __name__ == "__main__":
    unittest.main()
