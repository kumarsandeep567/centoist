"""Workday pill handling. No browser: js / click stubs.

- wd_remove_pills(['Computer Science']) must remove the skill pill, not the bachelor's row's Field of Study pill with the same
  name (the first match on the page).
- wd_list_pick must not return the label after clicking its radio when no pill landed in the field.
"""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import json
import os
import re
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ns(js_fn):
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    g = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "type_text", "click_at_xy", "open_tab", "wait_for_load"):
        g[n] = lambda *a, **k: None
    g["js"] = js_fn
    exec(src, g)
    g["by_id"] = lambda i: "document.getElementById(%s)" % json.dumps(i)
    g["wait"] = lambda *a, **k: None
    g["js"] = js_fn
    return g


class RemovePillsScope(unittest.TestCase):
    def test_query_excludes_education_fields(self):
        seen = []

        def js(expr):
            seen.append(expr)
            return False
        g = ns(js)
        g["wd_remove_pills"](["Computer Science"])
        q = next(e for e in seen if "selectedItem" in e)
        self.assertIn("fieldOfStudy", q)
        self.assertIn("education-", q)


class ListPickVerifies(unittest.TestCase):
    def run_pick(self, pills_after):
        def js(expr):
            if ".map(m=>" in expr and "menuItem" in expr:
                return ["Computer Science", "Computer Graphics"]
            if expr.startswith("!!("):
                return True
            return None
        g = ns(js)
        g["_wd_field_pills"] = lambda input_id: pills_after
        return g["wd_list_pick"]("education-797--fieldOfStudy", ["Computer Science"])

    def test_no_pill_means_no_pick(self):
        self.assertIsNone(self.run_pick([]))

    def test_other_pill_means_no_pick(self):
        self.assertIsNone(self.run_pick(["Computer Graphics"]))

    def test_landed_pill_is_the_pick(self):
        self.assertEqual(self.run_pick(["Computer Science"]), "Computer Science")


if __name__ == "__main__":
    unittest.main()
