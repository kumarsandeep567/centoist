"""Workday Role Descriptions from the uploaded resume's .md (the PDF parser broke every bullet at the PDF's line
wraps). Standard library only; no browser. Run from pipeline/:
    ../.venv/Scripts/python.exe -I -X utf8 -m unittest discover -s toolkit/tests -v
"""
import json
import os
import re
import unittest
from profile_fixture import profile

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MD = """# **Alex Rivera**

(555) 010-0000 • x@example.com • [alexrivera.dev](https://alexrivera.dev)

# **PROFESSIONAL EXPERIENCE**

## **Platform Software Engineer** \\- Acme Robotics\t *Jun 2099 \\- Present*

* Built a Python and TypeScript order-routing service for **12 warehouse sites** with batched writes \\(500-row cap\\)
* Cut nightly export time from 50 to 20\\-25 minutes with chunked uploads and a *warm* cache, see [notes](https://example.com)

## **Backend and Data Engineer** \\- Example Corp\t  *Jan 2094 \\- Jul 2097*

* Rewrote 12\\+ REST endpoints in Go, **cutting p95 latency from 400ms to 120ms**

## **Platform Software Engineer** \\- Acme Robotics\t *Jun 2091 \\- Aug 2093*

* Took an inventory search app to **99.9% uptime**

# **SKILLS**

**Languages:** Python, Java

# **EDUCATION**

## **State University** \\- *Master of Science in Computer Science*\t*Aug 2097 \\- May 2099*
"""


def wd_ns(panels, set_ok=True):
    with open(os.path.join(TK, "workday.py"), encoding="utf-8") as fh:
        src = fh.read()
    ns = {"__name__": "workday_test", "TOOLKIT": TK, "os": os, "json": json, "re": re}
    for n in ("wait", "click_expr", "press_key", "type_into", "click_at_xy", "open_tab", "wait_for_load"):
        ns[n] = lambda *a, **k: None
    exec(src, ns)
    sets = []
    ns["js"] = lambda expr, *a, **k: panels
    ns["wd_set_text"] = lambda i, t: sets.append((i, t)) or set_ok
    return ns, sets


class RoleDescriptionTests(unittest.TestCase):
    def test_md_roles_parse_and_plain_text(self):
        ns, _ = wd_ns([])
        roles = ns["md_role_bullets"](MD)
        self.assertEqual([(r["title"], r["company"], r["start"], r["current"], len(r["bullets"])) for r in roles],
                         [("Platform Software Engineer", "Acme Robotics", "06/2099", True, 2),
                          ("Backend and Data Engineer", "Example Corp", "01/2094", False, 1),
                          ("Platform Software Engineer", "Acme Robotics", "06/2091", False, 1)])
        b = roles[0]["bullets"]
        self.assertEqual(b[0], "Built a Python and TypeScript order-routing service for 12 warehouse sites with "
                               "batched writes (500-row cap)")
        self.assertEqual(b[1], "Cut nightly export time from 50 to 20-25 minutes with chunked uploads and a warm cache, see notes")
        self.assertEqual(roles[1]["bullets"][0], "Rewrote 12+ REST endpoints in Go, cutting p95 latency from 400ms to 120ms")

    def test_panels_match_by_current_flag_and_text_is_clean(self):
        panels = [{"id": "w-1--roleDescription", "title": "Platform Software Engineer", "company": "Acme Robotics",
                   "current": True, "sm": "", "sy": ""},
                  {"id": "w-2--roleDescription", "title": "Backend and Data Engineer", "company": "Example Corp",
                   "current": False, "sm": "", "sy": ""},
                  {"id": "w-3--roleDescription", "title": "Platform Software Engineer", "company": "Acme Robotics",
                   "current": False, "sm": "6", "sy": "2091"}]
        ns, sets = wd_ns(panels)
        p = os.path.join(os.environ.get("TEMP", "."), "rd_test_resume.md")
        open(p, "w", encoding="utf-8").write(MD)
        done, problems = ns["wd_role_descriptions"](p)
        os.remove(p)
        self.assertEqual(problems, [])
        got = dict(sets)
        self.assertTrue(got["w-1--roleDescription"].startswith("• Built a Python"))
        self.assertEqual(got["w-1--roleDescription"].count("\n"), 1)          # 2 bullets, one line each
        self.assertEqual(got["w-3--roleDescription"], "• Took an inventory search app to 99.9% uptime")
        for t in got.values():
            self.assertIsNone(re.search(r"[*#\\`]|\]\(|\[", t), t)

    def test_title_differs_from_resume_matches_by_company_and_current(self):
        """The form said 'Platform Software Engineer', the resume 'Software Engineer'."""
        md = MD.replace("**Platform Software Engineer**", "**Software Engineer**")
        panels = [{"id": "w-1--roleDescription", "title": "Platform Software Engineer", "company": "Acme Robotics",
                   "current": True, "sm": "", "sy": ""},
                  {"id": "w-3--roleDescription", "title": "Platform Software Engineer", "company": "Acme Robotics",
                   "current": False, "sm": "", "sy": ""}]
        ns, sets = wd_ns(panels)
        p = os.path.join(os.environ.get("TEMP", "."), "rd_test_resume3.md")
        open(p, "w", encoding="utf-8").write(md)
        done, problems = ns["wd_role_descriptions"](p)
        os.remove(p)
        self.assertEqual(problems, [])
        got = dict(sets)
        self.assertTrue(got["w-1--roleDescription"].startswith("• Built a Python"))
        self.assertEqual(got["w-3--roleDescription"], "• Took an inventory search app to 99.9% uptime")

    def test_no_unique_match_or_failed_set_is_a_problem(self):
        panels = [{"id": "w-9--roleDescription", "title": "Data Analyst", "company": "Acme Corp", "current": False,
                   "sm": "", "sy": ""}]
        ns, sets = wd_ns(panels)
        p = os.path.join(os.environ.get("TEMP", "."), "rd_test_resume2.md")
        open(p, "w", encoding="utf-8").write(MD)
        done, problems = ns["wd_role_descriptions"](p)
        self.assertEqual(sets, [])
        self.assertEqual(len(problems), 1)
        ns2, _ = wd_ns([{"id": "w-2--roleDescription", "title": "Backend and Data Engineer", "company": "Example Corp",
                         "current": False, "sm": "", "sy": ""}], set_ok=False)
        _, problems2 = ns2["wd_role_descriptions"](p)
        os.remove(p)
        self.assertEqual(len(problems2), 1)

    def test_base_and_tailored_resume_md_come_out_clean(self):
        ns, _ = wd_ns([])
        for folder in (profile.RESUMES / "backend", profile.TAILORED / "example"):
            folder.mkdir(parents=True, exist_ok=True)
            f = folder / profile.resume_filename("backend", "md")
            f.write_text(MD, encoding="utf-8")
            self.addCleanup(f.unlink)
            roles = ns["md_role_bullets"](f.read_text(encoding="utf-8"))
            with self.subTest(f=f):
                self.assertGreaterEqual(len(roles), 3)
                for r in roles:
                    self.assertTrue(r["title"] and r["company"] and r["start"], r)
                    for b in r["bullets"]:
                        self.assertNotIn("\n", b)
                        self.assertIsNone(ns["_RD_BAD"].search(b), b)


if __name__ == "__main__":
    unittest.main()
