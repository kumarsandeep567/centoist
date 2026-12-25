"""Workday field-of-study pills, education read-back, list picks, LinkedIn and Websites values.

- a probe's Enter must not leave a different option ('Computer Graphics') or lose the parsed value.
- a multiselect with two parsed pills keeps a pre-existing term pill and never types the joined 'a|b' string back.
- wd_run reads education back right before Save and Continue on My Experience.
- wd_list_pick survives a missing list container or radio, and the restore still runs.
- a carried-over non-www LinkedIn value is rewritten whatever its case / spaces.
- Websites: no all-or-nothing fallback list; the dedup norm drops 'www.' without a scheme and query strings."""
import json
import os
import sys
import tempfile
import types
import unittest
from profile_fixture import profile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_profile import SYNTHETIC, use_profile  # noqa: E402
from test_workday_field_websites import ns  # noqa: E402

TERMS = ["Computer Science", "Computer and Information Science"]
FOS = "Information Technology"
EDUCATION = [{"school": "State University", "degree": "Master of Science", "major": "Computer Science",
              "discipline": ["Computer and Information Science"]},
             {"school": "Lakeside College", "degree": "Bachelor of Science",
              "major": "Computer Science"}]


class EducationProfile(unittest.TestCase):
    def setUp(self):
        use_profile(self, dict(SYNTHETIC, education=EDUCATION))


def pill_field(g, pills, tenant_has, enter_junk=None, list_raises=False):
    """Fake one Field of Study box. A probe for a term the tenant lacks leaves `enter_junk` (single select:
    it replaces whatever was there)."""
    st = {"pills": list(pills), "removed": []}

    def pick(input_id, terms):
        t = terms[0]
        if t in tenant_has or t == FOS:
            st["pills"] = [t]
            return t
        if enter_junk:
            st["pills"] = [enter_junk]
        return None

    def lpick(input_id, wanted):
        if list_raises:
            raise RuntimeError("Cannot read properties of null (reading 'querySelectorAll')")
        return None
    g["_wd_prompt_pick"] = pick
    g["wd_list_pick"] = lpick
    g["_wd_field_pills"] = lambda input_id: list(st["pills"])

    def remove(input_id, name):
        st["pills"].remove(name); st["removed"].append(name); return True
    g["_wd_remove_pill_in"] = remove
    return st


class JunkPillTests(EducationProfile):
    def test_enter_junk_removed_and_parsed_restored(self):
        g = ns()
        st = pill_field(g, [FOS], tenant_has=set(), enter_junk="Computer Graphics")
        got = g["_wd_field_replace"]("education-1--fieldOfStudy", TERMS, FOS)
        self.assertEqual(got, FOS)
        self.assertEqual(st["pills"], [FOS])

    def test_fix_education_reports_field_with_neither(self):
        g = ns()
        state = [["education-1", "State University", "Master of Science", FOS]]
        g["js"] = lambda expr: [list(r) for r in state] if "education-" in expr and "fieldOfStudy" in expr else True
        g["_wd_field_replace"] = lambda i, t, f: "Computer Graphics"
        g["_wd_field_pills"] = lambda i: ["Computer Graphics"]
        rep = {}
        g["wd_fix_education"](report=rep)
        self.assertEqual(len(rep["problems"]), 1)
        self.assertIn("Computer Graphics", rep["problems"][0])


class MultiPillTests(EducationProfile):
    def fix(self, fos):
        g = ns()
        state = [["education-1", "State University", "Master of Science", fos]]
        g["js"] = lambda expr: [list(r) for r in state] if "education-" in expr and "fieldOfStudy" in expr else True
        calls = []
        g["_wd_field_replace"] = lambda i, t, f: calls.append(f) or f
        g["_wd_field_pills"] = lambda i: fos.split("|")
        g["wd_fix_education"]()
        return calls

    def test_term_among_pills_is_ok(self):
        self.assertEqual(self.fix("Computer and Information Science|Mathematics"), [])

    def test_first_pill_passed_not_joined(self):
        self.assertEqual(self.fix(FOS + "|Mathematics"), [FOS])

    def test_prompt_pick_removes_only_new_pills(self):
        g = ns()
        page = {"pills": ["mathematics"], "typed": False}
        removed = []

        def js(expr):
            if "promptOption" in expr:
                return None
            if "selectedItem" in expr:
                return list(page["pills"])
            return False

        def type_text(t):
            page["typed"] = True
            page["pills"] = ["mathematics", "computer graphics"]      # Enter picked the highlighted option
        g["js"], g["type_text"] = js, type_text
        g["_wd_field_pills"] = lambda i: [p.title() for p in page["pills"]]
        g["_wd_remove_pill_in"] = lambda i, n: removed.append(n) or True
        self.assertIsNone(g["_wd_prompt_pick"]("education-1--fieldOfStudy", ["Computer Science"]))
        self.assertEqual(removed, ["Computer Graphics"])


class ReadBackTests(EducationProfile):
    def run_my_experience(self, now_fos):
        g = ns()
        tmp = tempfile.mkdtemp()
        pdf = os.path.join(tmp, "Resume-Backend.pdf")
        with open(os.path.splitext(pdf)[0] + ".md", "w", encoding="utf-8") as fh:
            fh.write("x")
        after = [["education-1", "State University", "Master of Science", "Computer Science"],
                 ["education-2", "Lakeside College", "Bachelor of Science", "Computer Science"]]
        now = [list(r) for r in after]
        now[0][3] = now_fos
        nexts = []

        def js(expr):
            if expr == "document.body.innerText":
                return "Resume-Backend.pdf"
            if "education-" in expr and "fieldOfStudy" in expr:
                return [list(r) for r in now]
            return None

        def fix_edu(fields=None, report=None):
            if report is not None:
                report.update({"problems": [], "parsed": {"education-1": [FOS], "education-2": ["Computer Science"]}})
            return [list(r) for r in after]
        g.update({"js": js, "wd_step": lambda: (2, 5, "My Experience"), "page_info": lambda: {"url": "https://x.wd5.myworkdayjobs.com/a"},
                  "wd_fix_experience": lambda: [], "wd_fix_education": fix_edu, "wd_clear_parsed_locations": lambda: [],
                  "wd_add_websites": lambda: [], "wd_social_linkedin": lambda: "", "wd_audit_skills": lambda t, m: [],
                  "wd_role_descriptions": lambda src: ([], []), "wd_next": lambda: nexts.append(1) or []})
        r = g["wd_run"]("Co", "backend", on_linkedin=False, resume_path=pdf, max_steps=1)
        return r, nexts

    def test_field_changed_after_fix_pauses(self):
        r, nexts = self.run_my_experience("Computer Graphics")
        self.assertEqual(nexts, [])
        self.assertTrue(any(isinstance(x, tuple) and x[0] == "error" and "Computer Graphics" in x[1] for x in r["paused_for"]))

    def test_parsed_value_does_not_pause(self):
        r, nexts = self.run_my_experience(FOS)
        self.assertEqual(nexts, [1])


class NullGuardTests(unittest.TestCase):
    def test_list_pick_raise_still_restores(self):
        g = ns()
        st = pill_field(g, [FOS], tenant_has=set(), enter_junk="Computer Graphics", list_raises=True)
        got = g["_wd_field_replace"]("education-1--fieldOfStudy", TERMS, FOS)
        self.assertEqual(got, FOS)
        self.assertEqual(st["pills"], [FOS])

    def test_list_pick_null_container_and_radio(self):
        g = ns()
        clicks = []
        g["click_expr"] = lambda e: clicks.append(e)
        g["js"] = lambda expr: None                       # list container gone
        self.assertIsNone(g["wd_list_pick"]("education-1--fieldOfStudy", ["Computer Science"]))

        def js(expr):
            if "map(m=>" in expr:
                return ["Computer Science"]
            if expr.startswith("!!") and "input[type=radio]" in expr:
                return False                              # menu item without a radio
            return None
        g["js"] = js
        self.assertIsNone(g["wd_list_pick"]("education-1--fieldOfStudy", ["Computer Science"]))
        self.assertFalse(any("input[type=radio]" in c for c in clicks))


class LinkedInTests(unittest.TestCase):
    def fake(self, g, value):
        box = {"v": value, "typed": []}

        def js(expr):
            if expr.startswith("!!"):
                return True
            if expr.endswith(".value"):
                return box["v"]
            return None

        def type_into(e, v):
            box["v"] = v; box["typed"].append(v)
        g["js"], g["type_into"] = js, type_into
        return box

    def test_existing_non_www_rewritten(self):
        g = ns()
        box = self.fake(g, "linkedin.com/in/alex-rivera-example/ ")
        self.assertEqual(g["wd_social_linkedin"](), "https://www.linkedin.com/in/alex-rivera-example")

    def test_case_and_spaces(self):
        g = ns()
        box = self.fake(g, "")
        g["wd_social_linkedin"](" HTTPS://LinkedIn.com/in/alex-rivera-example/ ")
        self.assertEqual(box["typed"], ["https://www.linkedin.com/in/alex-rivera-example"])

    def test_www_value_left_alone(self):
        g = ns()
        box = self.fake(g, "https://www.linkedin.com/in/alex-rivera-example")
        self.assertEqual(g["wd_social_linkedin"](), "")
        self.assertEqual(box["typed"], [])


class WebsitesTests(unittest.TestCase):
    def fake(self, g, boxes):
        page = {"boxes": [list(b) for b in boxes], "n": 100}

        def js(expr):
            if "webAddress-" in expr:
                return [list(b) for b in page["boxes"]]
            if expr.startswith("!!") and "websites" in expr:
                return True
            return None

        def click_expr(expr):
            page["n"] += 1
            page["boxes"].append(["webAddress-%d--url" % page["n"], ""])

        def type_into(expr, v):
            i = json.loads(expr[expr.index("(") + 1:-1])
            for b in page["boxes"]:
                if b[0] == i:
                    b[1] = v
        g["js"], g["click_expr"], g["type_into"] = js, click_expr, type_into
        return page

    def test_norm_drops_www_and_query(self):
        g = ns()
        self.fake(g, [["webAddress-1--url", "www.linkedin.com/in/alex-rivera-example"],
                      ["webAddress-2--url", "https://alexrivera.dev/?utm_source=resume"]])
        urls = ["https://alexrivera.dev", "https://linkedin.com/in/alex-rivera-example/", "https://github.com/alex-rivera-example"]
        self.assertEqual(g["wd_add_websites"](urls), [urls[2]])

    def added_from_profile(self, pro):
        g = ns()
        self.fake(g, [["webAddress-1--url", ""]])
        fake_rules = types.ModuleType("form_rules")
        fake_rules.load_rules = lambda: {"profile": pro}
        old = sys.modules.get("form_rules")
        sys.modules["form_rules"] = fake_rules
        try:
            return g["wd_add_websites"]()
        finally:
            if old is None:
                sys.modules.pop("form_rules", None)
            else:
                sys.modules["form_rules"] = old

    def test_per_key_profile_urls(self):
        added = self.added_from_profile({"website": "https://alexrivera.dev", "linkedin": "https://linkedin.com/in/alex-rivera-example/",
                                         "github": "https://github.com/alex-rivera-example"})
        self.assertEqual(len(added), 3)
        self.assertTrue(any("linkedin.com/in/" in u for u in added))
        self.assertTrue(any("github.com/" in u for u in added))

    def test_only_the_profile_urls_are_added(self):
        # no built-in fallback: a profile with only a website adds only that
        self.assertEqual(self.added_from_profile({"website": "https://alexrivera.dev"}), ["https://alexrivera.dev"])



class EmptyFieldTests(unittest.TestCase):
    def test_empty_field_with_terms_is_not_ok(self):
        # a blank Field of Study when a term was wanted must pause (Review shows 'No Response')
        g = ns()
        self.assertFalse(g["_wd_fos_ok"]([], ["Computer Science", "Computer and Information Science"], []))
        self.assertTrue(g["_wd_fos_ok"](["Computer and Information Science"], ["Computer Science", "Computer and Information Science"], []))

if __name__ == "__main__":
    unittest.main()
