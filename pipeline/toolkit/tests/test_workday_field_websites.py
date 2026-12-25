"""Workday Field of Study replace and Websites fill.

- wd_fix_education kept any parsed field of study ('Computer Science for Information Systems',
  'Information Technology') because it only filled empty boxes.
- _wd_prompt_pick counted a typed-then-Enter pill as a pick on a tenant that has no such option; Workday never saved
  it and Review showed 'No Response'.
- wd_run had no Websites step (applications reached Review with 'No Response').
Standard library only; no browser: the page is a small fake driven through the js / click stubs."""
import json
import os
import re
import unittest

from profile_fixture import profile  # noqa: F401  (must load before the pipeline)

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URLS = ["https://alexrivera.dev", "https://linkedin.com/in/alex-rivera-example/", "https://github.com/alex-rivera-example"]


def ns():
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab",
              "wait_for_load", "js"):
        g[n] = lambda *a, **k: None
    exec(src, g)
    g["by_id"] = lambda i: "document.getElementById(%s)" % json.dumps(i)
    g["wait"] = lambda *a, **k: None
    return g


class FieldOkTests(unittest.TestCase):
    def test_parsed_values_that_must_be_replaced(self):
        g = ns()
        terms = ["Computer Science", "Computer and Information Science"]
        self.assertFalse(g["_wd_field_ok"]("Information Technology", terms))
        self.assertFalse(g["_wd_field_ok"]("Computer Science for Information Systems", terms))
        self.assertFalse(g["_wd_field_ok"]("", terms))

    def test_preferred_values_kept(self):
        g = ns()
        terms = ["Computer Science", "Computer and Information Science"]
        self.assertTrue(g["_wd_field_ok"]("computer science", terms))
        self.assertTrue(g["_wd_field_ok"]("Computer and Information Science", terms))


class FieldReplaceTests(unittest.TestCase):
    def setup(self, g, pills, tenant_has):
        state = {"pills": list(pills), "removed": []}

        def pick(input_id, terms):
            t = terms[0]
            if t in tenant_has:
                state["pills"].append(t)
                return t
            return None
        g["_wd_prompt_pick"] = pick
        g["wd_list_pick"] = lambda input_id, wanted: None
        g["_wd_field_pills"] = lambda input_id: list(state["pills"])

        def remove(input_id, name):
            state["pills"].remove(name); state["removed"].append(name); return True
        g["_wd_remove_pill_in"] = remove
        return state

    def test_tenant_without_terms_keeps_parsed_value(self):
        # neither Computer Science nor Computer and Information Science exists on the tenant; the parsed value must survive
        g = ns()
        st = self.setup(g, ["Information Technology"], tenant_has=set())
        got = g["_wd_field_replace"]("education-1--fieldOfStudy", ["Computer Science", "Computer and Information Science"],
                                     "Information Technology")
        self.assertEqual(got, "Information Technology")
        self.assertEqual(st["removed"], [])

    def test_confirmed_pick_replaces_parsed_pill(self):
        # plain 'Computer Science' exists; the parsed near-miss goes only after the pick landed
        g = ns()
        st = self.setup(g, ["Computer Science for Information Systems"], tenant_has={"Computer Science"})
        got = g["_wd_field_replace"]("education-1--fieldOfStudy", ["Computer Science", "Computer and Information Science"],
                                     "Computer Science for Information Systems")
        self.assertEqual(got, "Computer Science")
        self.assertEqual(st["pills"], ["Computer Science"])

    def test_preference_order_not_alphabet(self):
        g = ns()
        st = self.setup(g, [], tenant_has={"Computer Science", "Computer and Information Science"})
        got = g["_wd_field_replace"]("education-1--fieldOfStudy", ["Computer Science", "Computer and Information Science"], "")
        self.assertEqual(got, "Computer Science")


class PromptPickTests(unittest.TestCase):
    def test_enter_pill_without_a_clicked_result_is_not_a_pick(self):
        g = ns()
        pills = ["computer science"]       # what Enter left behind on a tenant without the option
        removed = []

        def js(expr):
            if "promptOption" in expr:
                return None                    # no search result matches
            if "selectedItem" in expr:
                return list(pills)
            return False
        g["js"] = js
        g["_wd_field_pills"] = lambda i: ["Computer Science"]
        g["_wd_remove_pill_in"] = lambda i, n: removed.append(n) or True
        self.assertIsNone(g["_wd_prompt_pick"]("education-1--fieldOfStudy", ["Computer Science"]))
        self.assertEqual(removed, ["Computer Science"])


class WebsitesTests(unittest.TestCase):
    def fake(self, g, boxes, has_section=True):
        page = {"boxes": [list(b) for b in boxes], "n": 100}

        def js(expr):
            if "webAddress-" in expr:
                return [list(b) for b in page["boxes"]]
            if expr.startswith("!!") and "websites" in expr:
                return has_section
            return None

        def click_expr(expr):
            if "websites" in expr:
                page["n"] += 1
                page["boxes"].append(["webAddress-%d--url" % page["n"], ""])

        def type_into(expr, v):
            i = json.loads(re.search(r"getElementById\((.*)\)", expr).group(1))
            for b in page["boxes"]:
                if b[0] == i:
                    b[1] = v
        g["js"], g["click_expr"], g["type_into"], g["press_key"] = js, click_expr, type_into, lambda *a: None
        return page

    def test_fills_empty_panel_then_adds(self):
        g = ns()
        page = self.fake(g, [["webAddress-1--url", ""]])
        self.assertEqual(g["wd_add_websites"](URLS), URLS)
        self.assertEqual([b[1] for b in page["boxes"]], URLS)

    def test_no_duplicates_on_rerun(self):
        g = ns()
        page = self.fake(g, [["webAddress-1--url", "https://alexrivera.dev/"],
                             ["webAddress-2--url", "http://www.linkedin.com/in/alex-rivera-example"]])
        self.assertEqual(g["wd_add_websites"](URLS), [URLS[2]])
        self.assertEqual(len(page["boxes"]), 3)

    def test_no_websites_section(self):
        g = ns()
        self.fake(g, [], has_section=False)
        self.assertEqual(g["wd_add_websites"](URLS), [])


if __name__ == "__main__":
    unittest.main()
