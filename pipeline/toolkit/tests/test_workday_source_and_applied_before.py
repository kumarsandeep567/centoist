"""Workday "How did you hear" and "applied before" answers.

1. "How Did You Hear About Us?" (wd_source, role not found on LinkedIn): when the top level has no Other and a
   "Job Sites" group holds Glassdoor / Google / Hackajob / Indeed / Other Job Site / Zip Recruiter, the filler must
   pick 'Other Job Site' (wd_source_choose), never another site, and remove a pill it did not choose.
2. "Have you ever applied for employment with this company?" must be Yes when "Vandelay Corp" has an application on
   record and the job's company is "Vandelay (VC) of Capital City", and a later wd_run must not flip a Yes to No.
Standard library only; no browser, no network, no private files (temp job files, stubbed js / clicks)."""
import builtins
import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (TK, os.path.join(TK, "cli")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import form_rules as fr  # noqa: E402
import jobfiles  # noqa: E402
import same_company as sc  # noqa: E402

TOP = ["Advertisement", "Career Fair or Hiring Event", "Contractor", "Email", "Job Sites", "Professional Organization",
       "Social Media"]
JOB_SITES = ["Glassdoor", "Google", "Hackajob", "Indeed", "Other Job Site", "Zip Recruiter"]

Q = "Have you ever applied for employment with this company?"
YES, NO = "Yes, I have applied previously", "No, I have not applied previously"
APPLIED = {"q": r"(previously|ever|already|before) (applied|submitted an application)|applied (to|at|with|for) .{0,60}\b(before|previously|in the past)\b|have you (ever )?applied|\bsubmitted an application\b",
           "not": "worked|employed|employee|interned|contractor", "applied_before": True, "no_when_unknown": True,
           "src": "applied before"}
FORMER = {"company": "Initech|Hooli ?Labs", "q": "(ever|previously|been)( been)? (worked|employed) (for|at|by|with)", "kind": "ask"}
RULES = {"rules": [FORMER, APPLIED], "profile": {}}
PRIOR = [{"file": "a.md", "title": "Software Engineer 2", "status": "submitted", "applied": "2099-12-10", "ats": "workday"}]


def wd_ns():
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = lambda *a, **k: None
    exec(src, g)
    g["by_id"] = lambda i: "document.getElementById(%s)" % json.dumps(i)
    g["wait"] = lambda *a, **k: None
    return g


# ---- 1. the source prompt ------------------------------------------------------------------------------------------
class ChooseSource(unittest.TestCase):
    def setUp(self):
        self.g = wd_ns()

    def test_other_job_site_in_the_group(self):
        self.assertEqual(self.g["wd_source_choose"](JOB_SITES), "Other Job Site")

    def test_never_the_first_entry(self):
        self.assertIsNone(self.g["wd_source_choose"](TOP))
        self.assertIsNone(self.g["wd_source_choose"](["Hackajob", "Indeed", "Glassdoor"]))

    def test_bare_other_first_and_relationship_filter(self):
        ch = self.g["wd_source_choose"]
        self.assertEqual(ch(["Other Job Board", "Other"]), "Other")
        self.assertEqual(ch(["Other - Acme System Employee", "Other Job Board"]), "Other Job Board")
        self.assertIsNone(ch(["Other - Acme System Employee"]))

    def test_fallback_only_when_asked(self):
        ch = self.g["wd_source_choose"]
        self.assertIsNone(ch(["Indeed", "Careers Site"]))
        self.assertEqual(ch(["Indeed", "Careers Site"], fallback=True), "Careers Site")
        self.assertIsNone(ch(["College Career Site"], fallback=True))

    def test_group_names(self):
        grp = self.g["WD_SOURCE_GROUP"]
        for t in ("Job Sites", "Job Board", "Job Boards", "Online Job Boards"):
            self.assertTrue(grp.match(t), t)
        for t in ("Social Media", "Advertisement", "Email"):
            self.assertFalse(grp.match(t), t)


class FakePrompt:
    """A Workday searchable source prompt: top level, one group, pills; Enter after a search term may select a
    result by itself (`auto`: term -> option)."""

    def __init__(self, groups, auto=None, extra=None, pill_group=False, pill_text=None):
        # extra: option -> a stray pill its click also adds; pill_group: a nested pill shows "Group\nOption";
        # pill_text: option -> the text its pill shows instead
        self.groups, self.auto, self.extra, self.pill_group = groups, auto or {}, extra or {}, pill_group
        self.pill_text = pill_text or {}
        self.state, self.pills, self.term, self.target = "closed", [], "", None

    def items(self):
        return [] if self.state == "closed" else TOP if self.state == "top" else self.groups[self.state]

    def js(self, e):
        if "DELETE_charm" in e and e.startswith("!!("):
            return bool(self.pills)
        if e.startswith("!!("):
            return True
        if e.endswith(".tagName"):
            return "INPUT"
        if "scrollTop" in e:
            return True
        if "selectedItem" in e and ".length" in e:
            return len(self.pills)
        if "selectedItem" in e and ".map(" in e:
            return list(self.pills)
        if "promptOption" in e and ".map(" in e:
            return list(self.items())
        if "getBoundingClientRect();return" in e:
            m = re.search(r'===("(?:[^"\\]|\\.)*")', e)
            t = json.loads(m.group(1)) if m else None
            if t in self.items():
                self.target = t
                return {"x": 1, "y": 1}
            return None
        if e.endswith(".value"):
            return ""
        return None

    def click_at_xy(self, x, y):
        self.open_or_pick(self.target)

    def open_or_pick(self, t):
        if t in self.groups:
            self.state = t
        elif t:
            self.pills.append(self.pill_text.get(t) or
                              ("%s\n%s" % (self.state, t) if self.pill_group and self.state in self.groups else t))
            if t in self.extra:
                self.pills.append(self.extra[t])

    def click_expr(self, e):
        if "DELETE_charm" in e:
            self.pills.pop(0)
        elif e.startswith("document.getElementById"):
            self.state = "top"
        else:
            m = re.search(r'===("(?:[^"\\]|\\.)*")', e)
            if m and json.loads(m.group(1)) in self.items():
                self.open_or_pick(json.loads(m.group(1)))

    def type_text(self, t):
        self.term = t

    def press_key(self, k):
        if k == "Escape":
            self.state = "closed"
        elif k == "Enter" and self.term in self.auto:
            self.pills.append(self.auto[self.term])


def run_source(groups, auto=None, **kw):
    g = wd_ns()
    p = FakePrompt(groups, auto, **kw)
    g.update(js=p.js, click_at_xy=p.click_at_xy, click_expr=p.click_expr, type_text=p.type_text, press_key=p.press_key)
    return g["wd_source"](), p


class SourceNested(unittest.TestCase):
    def test_job_sites_picks_other_job_site(self):
        got, p = run_source({"Job Sites": JOB_SITES}, auto={"Job Board": "Hackajob"})
        self.assertEqual(got, ["Other Job Site"])
        self.assertEqual(p.pills, ["Other Job Site"])

    def test_no_fit_leaves_nothing_selected(self):
        got, p = run_source({"Job Sites": ["Glassdoor", "Google", "Hackajob", "Indeed"]}, auto={"Job Board": "Hackajob"})
        self.assertIsNone(got)
        self.assertEqual(p.pills, [])

    def test_stray_pill_on_the_group_path_is_removed(self):
        got, p = run_source({"Job Sites": JOB_SITES}, extra={"Other Job Site": "Hackajob"})
        self.assertIsNone(got)
        self.assertEqual(p.pills, [])

    def test_pill_with_a_wrong_prefix_is_removed(self):
        for shown in ("Job Sites Hackajob Other Job Site", "Hackajob Other Job Site"):
            got, p = run_source({"Job Sites": JOB_SITES}, pill_text={"Other Job Site": shown})
            self.assertIsNone(got, shown)
            self.assertEqual(p.pills, [], shown)

    def test_nested_pill_shown_with_its_group_is_kept(self):
        got, p = run_source({"Job Sites": JOB_SITES}, pill_group=True)
        self.assertEqual(got, ["Job Sites\nOther Job Site"])
        self.assertEqual(p.pills, ["Job Sites\nOther Job Site"])


# ---- 2. previously applied ---------------------------------------------------------------------------------------
def jobtext(company, status, applied="", title="SWE", ats="workday"):
    return ("---\ncompany: %s\ntitle: %s\nstatus: %s\nats: %s\n%s---\n\n## Notes\nn\n" %
            (company, title, status, ats, "applied: %s\n" % applied if applied else ""))


class Folder(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.files = []
        sc._FM.clear()
        self.p1 = mock.patch.object(jobfiles, "paths", lambda *a, **k: sorted(self.files))
        self.p1.start()
        self.saved = dict(fr.JOB)

    def tearDown(self):
        self.p1.stop()
        sc._FM.clear()
        fr.JOB.clear(); fr.JOB.update(self.saved)
        shutil.rmtree(self.d)

    def add(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        self.files.append(p)
        return p


class SameCompanyEntity(Folder):
    def test_legal_entity_matches_brand(self):
        self.add("a.md", jobtext("Vandelay Corp", "submitted", "2099-12-10"))
        me = self.add("me.md", jobtext("Vandelay (VC) of Capital City", "submitted", "2099-12-14"))
        self.assertEqual([r["file"] for r in sc.earlier("Vandelay (VC) of Capital City", exclude=me)], ["a.md"])
        self.assertEqual([r["file"] for r in sc.earlier("Vandelay")], ["a.md", "me.md"])

    def test_of_without_bracket_is_one_name(self):
        self.add("a.md", jobtext("Trust", "submitted", "2099-12-10"))
        self.assertEqual(sc.earlier("Trust of Ridgeway"), [])

    def test_two_entities_with_different_places_differ(self):
        self.add("a.md", jobtext("Zeta Holdings (ZH) of Riverton", "submitted", "2099-12-10"))
        self.add("b.md", jobtext("Zeta Holdings of Riverton", "submitted", "2099-12-11"))
        self.assertEqual(sc.earlier("Zeta Holdings (ZH) of Lakeside"), [])
        self.add("c.md", jobtext("Institute (QI) of Northshire", "submitted", "2099-12-10"))
        self.assertEqual(sc.earlier("Institute (QI) of Westmarch"), [])
        # the brand alone (no place of its own) still matches either
        self.add("d.md", jobtext("Zeta Holdings", "submitted", "2099-12-12"))
        self.assertEqual([r["file"] for r in sc.earlier("Zeta Holdings (ZH) of Lakeside")], ["d.md"])


class DecideAppliedBefore(Folder):
    def decide(self, me, company="Vandelay (VC) of Capital City"):
        with mock.patch.object(fr, "load_rules", lambda *a, **k: RULES):
            fr.set_job("Remote", today="2099-12-14", rules=RULES, path=me)
            return fr.decide({"name": "q", "label": Q, "type": "multi_value_single_select", "required": True,
                              "options": [YES, NO], "group": "question"}, RULES["rules"], company, False)[:2]

    def test_earlier_application_at_the_brand_is_yes(self):
        self.add("a.md", jobtext("Vandelay Corp", "submitted", "2099-12-10", title="Software Engineer 2"))
        me = self.add("me.md", jobtext("Vandelay (VC) of Capital City", "ready_to_fill"))
        self.assertEqual(self.decide(me), ("auto", YES))
        self.assertEqual(fr.applied_before_detail("Vandelay (VC) of Capital City"),
                         "December 2099, careers site (Workday): Software Engineer 2")

    def test_this_job_itself_does_not_count(self):
        me = self.add("me.md", jobtext("Vandelay (VC) of Capital City", "submitted", "2099-12-14"))
        self.assertEqual(self.decide(me), ("auto", NO))
        self.assertEqual(fr.applied_before_detail("Vandelay (VC) of Capital City"), "")

    def test_former_employer_still_asks(self):
        me = self.add("me.md", jobtext("Initech AI", "ready_to_fill"))
        self.assertEqual(self.decide(me, company="Initech AI"), ("ask", None))


def page_ns(rows, options):
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "click_at_xy", "open_tab", "wait_for_load"):
        ns[n] = lambda *a, **k: None
    exec(src, ns)
    fills = []
    ns.update(js=lambda *a, **k: None, page_info=lambda: {"url": "https://vandelay.wd5.myworkdayjobs.com/x"},
              wd_scan=lambda: [dict(r) for r in rows], _wd_options=lambda row: list(options.get(row["label"], [])),
              wd_errors=lambda: [], _wd_fill=lambda row, ans: fills.append((row["label"], ans)) or ans)
    return ns, fills


class WorkdayPage(unittest.TestCase):
    def run_page(self, rows, prior, options=None):
        ns, fills = page_ns(rows, options or {Q: [YES, NO]})
        saved = dict(fr.JOB)
        try:
            with mock.patch.object(fr, "load_rules", lambda *a, **k: RULES), \
                 mock.patch.dict(sys.modules, {"form_rules": fr}), \
                 mock.patch.object(sc, "earlier", lambda c, exclude=None: list(prior)):
                fr.set_job("Remote", today="2099-12-14", rules=RULES)
                r = ns["wd_autofill_page"]("Vandelay (VC) of Capital City", on_linkedin=False, passes=1)
        finally:
            fr.JOB.clear(); fr.JOB.update(saved)
        return fills, r

    def test_prefilled_yes_never_flipped_to_no(self):
        # nothing on record: kept, but paused for the user (answers.md says No with no record)
        rows = [{"kind": "radio", "label": Q, "value": YES, "req": True, "name": "q1", "i": 1}]
        fills, r = self.run_page(rows, prior=[])
        self.assertEqual(fills, [], r)
        self.assertIn(("ask", Q, "prefilled Yes, nothing on record: confirm or set No"), r["left"])
        self.assertFalse(any(d[0] == "kept" for d in r["done"]), r)

    def test_prefilled_yes_with_record_kept_quietly(self):
        # a 3-month window the earlier application falls outside: the rule says No, the record still has one
        lab = "Have you applied to this company in the last 3 months?"
        rows = [{"kind": "radio", "label": lab, "value": YES, "req": True, "name": "q1", "i": 1}]
        old = [dict(PRIOR[0], applied="2099-01-10")]
        fills, r = self.run_page(rows, prior=old, options={lab: [YES, NO]})
        self.assertEqual(fills, [], r)
        kept = [d for d in r["done"] if d[0] == "kept"]
        self.assertEqual(len(kept), 1, r)
        self.assertIn("on record", kept[0][3])
        self.assertFalse(any(x[1] == lab for x in r["left"]), r)

    def test_yes_from_record_and_follow_up_pauses_with_suggestion(self):
        rows = [{"kind": "radio", "label": Q, "value": "", "req": True, "name": "q1", "i": 1},
                {"kind": "text", "label": "When and where?", "value": "", "req": True, "name": None, "i": 2}]
        fills, r = self.run_page(rows, prior=PRIOR)
        self.assertEqual(fills, [(Q, YES)], r)
        hit = [x for x in r["left"] if x[1] == "When and where?"]
        self.assertEqual(len(hit), 1, r)
        self.assertEqual(hit[0][0], "ask")
        self.assertIn("December 2099, careers site (Workday): Software Engineer 2", hit[0][2])


CURRENT_ROLE = ("Position Applied For / Date Available", "Job title applied for and date you can start",
                "What role would you like to apply for?")
UNRELATED_IF_YES = ("If yes, please list the name and position of your relative",
                    "If yes, describe the agreement and its end date", "If so, what was your job title?")


class FollowUpLabels(unittest.TestCase):
    def test_follow_ups_anywhere_on_the_page(self):
        # one label per APPLIED_FOLLOWUP_RX alternative
        for lab in ("When and where?", "Where and when?", "When did you apply?", "When did you last apply?",
                    "Which position did you apply for?", "What role did you apply to previously?",
                    "Date of previous application", "Dates of your prior application",
                    "Please provide details of your previous application",
                    "Previous application - position and date",
                    "Previous position applied for and approximate date", "Approximate date applied", "Date you applied",
                    "If yes, when did you apply and for which position?"):
            self.assertTrue(fr.applied_followup(lab), lab)

    def test_current_role_labels_need_past_context_or_row_order(self):
        for lab in CURRENT_ROLE:
            self.assertFalse(fr.applied_followup(lab), lab)
            self.assertFalse(fr.applied_followup(lab, right_after=False), lab)
            self.assertTrue(fr.applied_followup(lab, right_after=True), lab)
        # the same clauses with past-application words count anywhere
        for lab in ("Position applied for before and approximate date", "Which role did you apply for last time?",
                    "What position have you applied to us for previously?"):
            self.assertTrue(fr.applied_followup(lab), lab)
        # one label per _PAST_RX alternative, each carrying only that past word
        for lab in ("Which position did you previously apply for?", "Which role had you applied for prior?",
                    "Which role had you applied for earlier?", "Which role had you applied for last time?",
                    "Which role had you applied for in the past?", "Which role had you applied to us for?"):
            self.assertTrue(fr.applied_followup(lab, right_after=False), lab)

    def test_bare_if_yes_only_right_after(self):
        for lab in ("If you answered yes, when and for what position?", "If yes, when and for which position?",
                    "If so, what role and when?") + UNRELATED_IF_YES:
            self.assertFalse(fr.applied_followup(lab), lab)
            self.assertTrue(fr.applied_followup(lab, right_after=True), lab)
        self.assertTrue(fr.applied_followup("If yes, which application?"))     # says application: anywhere

    def test_not_follow_ups(self):
        for lab in ("Application attestation", "I certify the information in this application is true",
                    "Have you submitted an application before?", "If yes, please explain",
                    "Are you open to relocation? If yes, where?"):
            self.assertFalse(fr.applied_followup(lab), lab)
        # the ^ anchor: an "If yes" inside the label is not a row of its own
        self.assertFalse(fr.applied_followup("Are you open to relocation? If yes, where?", right_after=True))


class FollowUpRowOrder(unittest.TestCase):
    run_page = WorkdayPage.run_page

    def test_if_yes_right_after_gets_the_suggestion(self):
        rows = [{"kind": "radio", "label": Q, "value": "", "req": True, "name": "q1", "i": 1},
                {"kind": "text", "label": "If yes, when?", "value": "", "req": True, "name": None, "i": 2}]
        _, r = self.run_page(rows, prior=PRIOR)
        hit = [x for x in r["left"] if x[1] == "If yes, when?"]
        self.assertTrue(hit and "suggested from the job files" in hit[0][2], r)

    def test_current_role_field_on_the_page_gets_no_suggestion(self):
        for lab in CURRENT_ROLE:
            rows = [{"kind": "radio", "label": Q, "value": "", "req": True, "name": "q1", "i": 1},
                    {"kind": "text", "label": "Preferred name", "value": "", "req": True, "name": None, "i": 2},
                    {"kind": "text", "label": lab, "value": "", "req": True, "name": None, "i": 3}]
            _, r = self.run_page(rows, prior=PRIOR)
            hit = [x for x in r["left"] if x[1] == lab]
            self.assertEqual(len(hit), 1, (lab, r))
            self.assertNotIn("previously-applied", hit[0][2], lab)

    def test_unrelated_if_yes_further_down_does_not(self):
        rows = [{"kind": "radio", "label": Q, "value": "", "req": True, "name": "q1", "i": 1},
                {"kind": "text", "label": "Preferred name", "value": "", "req": True, "name": None, "i": 2},
                {"kind": "text", "label": UNRELATED_IF_YES[0], "value": "", "req": True, "name": None, "i": 3}]
        _, r = self.run_page(rows, prior=PRIOR)
        hit = [x for x in r["left"] if x[1] == UNRELATED_IF_YES[0]]
        self.assertEqual(len(hit), 1, r)
        self.assertNotIn("previously-applied", hit[0][2])


class SamePairs(unittest.TestCase):
    def same(self, a, b):
        return sc._same(sc._keys(a), sc._keys(b)) and sc._same(sc._keys(b), sc._keys(a))

    def test_pairs(self):
        self.assertTrue(self.same("Vandelay (VC) of Capital City", "Vandelay Corp"))
        self.assertTrue(self.same("Trust of Ridgeway (TR) of Brookfield", "Trust of Ridgeway"))
        self.assertFalse(sc._same(sc._keys("Zeta Holdings (ZH) of Lakeside"), sc._keys("Zeta Holdings (ZH) of Riverton")))
        self.assertFalse(sc._same(sc._keys("Zeta Holdings (ZH) of Riverton"), sc._keys("Zeta Holdings (ZH) of Lakeside")))
        self.assertFalse(sc._same(sc._keys("Trust of Ridgeway"), sc._keys("Trust of the North")))
        self.assertFalse(sc._same(sc._keys("Trust of the North"), sc._keys("Trust of Ridgeway")))


if __name__ == "__main__":
    unittest.main()
