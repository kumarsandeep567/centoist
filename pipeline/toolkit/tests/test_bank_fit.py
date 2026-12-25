"""Bank-fit scoring in code (prompts/bank_fit.md, toolkit/cli/bank_fit.py). Standard library only."""
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TK, "cli"))
import json  # noqa: E402
from profile_fixture import profile_file  # noqa: E402  (must load before the pipeline)
import bank_fit as bf  # noqa: E402

# made-up bullet floors per role (settings.json resume_rules.bullet_floors): role1 3, role2 2, role3 2
FLOORS = profile_file("settings.json", json.dumps({"resume_rules": {"bullet_floors": [["Present", "Northwind", 3], ["2024", "Contoso", 2], ["2023", "Example Corp", 2]]}}))

SEL = {"role1": ["R1-1", "R1-3", "R1-14", "R1-18", "R1-9", "R1-4", "R1-7"], "role2": ["R2-1", "R2-2", "R2-3", "R2-4"],
       "role3": ["R3-1", "R3-2", "R3-5", "R3-6"]}


def job(reqs, gates=(), specialty=False, sel=SEL):
    return {"id": "X", "requirements": list(reqs), "gates": list(gates), "selected": sel, "skills": ["Go"],
            "specialty_gate": {"applies": specialty, "specialty": "robotics"}, "track": "backend", "holistic": 7}


def req(tag, cov, ids):
    return {"req": "r", "tag": tag, "coverage": cov, "ids": ids}


class ScoreTests(unittest.TestCase):
    def test_full_coverage_is_ten(self):
        r = bf.score(job([req("core", "strong", ["R1-3"]), req("must", "strong", ["R3-1"])]))
        self.assertEqual((r["fit"], r["bucket"], r["problems"]), (10, 3, []))

    def test_unselected_citation_drops(self):
        r = bf.score(job([req("core", "strong", ["R1-10"]), req("must", "strong", ["R1-1"])]))
        self.assertEqual(len(r["dropped"]), 1)
        self.assertLessEqual(r["fit"], 5)  # the core row lost its coverage: cap 5

    def test_skills_citation_drops_to_skills(self):
        r = bf.score(job([req("core", "strong", ["R1-3"]), req("must", "strong", ["skills"])]))
        self.assertIn("-> skills", r["dropped"][0])

    def test_specialty_gate_caps_at_four(self):
        r = bf.score(job([req("core", "strong", ["R1-3"])], specialty=True))
        self.assertEqual(r["fit"], 4)

    def test_level_unmet_caps_at_three(self):
        r = bf.score(job([req("core", "strong", ["R1-3"])], gates=[{"type": "level", "status": "unmet"}]))
        self.assertEqual((r["fit"], r["bucket"]), (3, 0))

    def test_language_dip_not_cap(self):
        g = [{"type": "language", "status": "unmet", "stressed": True}]
        r = bf.score(job([req("core", "strong", ["R1-3"])], gates=g))
        self.assertEqual(r["fit"], 8)

    @FLOORS
    def test_page_problems(self):
        sel = dict(SEL, role2=["R2-1"])
        r = bf.score(job([req("core", "strong", ["R1-3"])], sel=sel))
        self.assertTrue(any(p.startswith("role2 (Contoso): 1 bullet") and "(minimum 2)" in p for p in r["problems"]),
                        r["problems"])

    def test_no_floors_configured_no_count_problem(self):
        sel = dict(SEL, role2=["R2-1", "R2-2"])
        with profile_file("settings.json", "{}"):
            self.assertEqual(bf.score(job([req("core", "strong", ["R1-3"])], sel=sel))["problems"], [])

    def test_ids_from_another_role(self):
        sel = dict(SEL, role1=SEL["role1"] + ["R2-9"])
        with profile_file("settings.json", "{}"):
            r = bf.score(job([req("core", "strong", ["R1-3"])], sel=sel))
        self.assertEqual(r["problems"], ["role1: ids from another role ['R2-9']"])
        self.assertEqual(bf.role_of("R12-3"), "role12")
        self.assertIsNone(bf.role_of("E3"))

    def test_years_gap_graded(self):
        def yrs(need, have):
            g = [{"type": "years", "status": "unmet", "years_required": need, "years_candidate": have}]
            return bf.score(job([req("core", "strong", ["R1-3"])], gates=g))["fit"]
        self.assertEqual(yrs(3, 2.5), 10)   # within half a year: no change
        self.assertEqual(yrs(4, 2.5), 9)    # 1.5 short: dip 1
        self.assertEqual(yrs(5, 2.5), 4)    # 2.5 short: cap 4

    def test_years_without_numbers_falls_back(self):
        r = bf.score(job([req("core", "strong", ["R1-3"])], gates=[{"type": "years", "status": "unmet"}]))
        self.assertEqual(r["fit"], 4)

    def test_level_unclear_dips_two(self):
        r = bf.score(job([req("core", "strong", ["R1-3"])], gates=[{"type": "level", "status": "unclear"}]))
        self.assertEqual(r["fit"], 8)

    def test_transfer_on_required_row_dips_once(self):
        # transferable skills count, minus 1 point once when a required / core row needs one
        r = bf.score(job([req("core", "strong", ["R1-3"]), req("must", "transfer", ["R3-2"]), req("core", "transfer", ["R1-1"])]))
        self.assertEqual(r["fit"], 9)

    def test_transfer_on_nice_row_no_dip(self):
        r = bf.score(job([req("core", "strong", ["R1-3"]), req("nice", "transfer", ["R3-2"])]))
        self.assertEqual(r["fit"], 10)

    def test_one_core_none_dips_most_core_none_caps(self):
        two = [req("core", "strong", ["R1-3"]), req("core", "none", [])]
        self.assertEqual(bf.score(job(two))["fit"], 4)   # cov .5 -> 5.5, one core none -1.5 -> 4
        three = [req("core", "none", []), req("core", "none", []), req("core", "strong", ["R1-3"])]
        self.assertEqual(bf.score(job(three))["fit"], 4)

    def test_blend(self):
        r = bf.score(job([req("core", "strong", ["R1-3"])]))  # fit 10, holistic 7 -> (10 + 8) / 2
        self.assertEqual(r["blend"], 9)

    def test_buckets(self):
        self.assertEqual([bf.bucket(f) for f in (1, 3, 4, 5, 6, 7, 8, 10)], [0, 0, 1, 1, 2, 2, 3, 3])


class DegreeCoreAndDipTests(unittest.TestCase):
    """Degree lines, core rows and one language dip."""

    def lang(self, quote, stressed=True, status="unmet"):
        return {"type": "language", "quote": quote, "status": status, "stressed": stressed}

    def test_degree_row_left_out_of_coverage(self):
        rows = [req("core", "strong", ["R1-3"]), req("must", "strong", ["R3-1"]),
                {"req": "Bachelor's degree in Computer Science or related field", "tag": "must", "coverage": "none", "ids": []}]
        r = bf.score(job(rows))
        self.assertEqual(r["fit"], 10)
        self.assertTrue(any("degree row" in n for n in r["notes"]))

    def test_core_degree_wording_still_counts(self):
        # a core row is the role's main work, never a degree line: kept
        rows = [req("core", "strong", ["R1-3"]), {"req": "Master's-level ML research", "tag": "core", "coverage": "none", "ids": []}]
        self.assertLess(bf.score(job(rows))["fit"], 10)

    def test_same_gap_dips_once_stressed(self):
        rows = [req("core", "strong", ["R1-3"]), req("core", "strong", ["R1-1"]), req("must", "strong", ["R3-1"]),
                {"req": ".NET web/storefront development", "tag": "core", "coverage": "none", "ids": []}]
        gates = [self.lang("2+ years building web or storefront applications with .NET")]
        r = bf.score(job(rows, gates))
        self.assertTrue(any("already dipped" in n for n in r["notes"]))
        # two dips (-2 and -1.5): only the larger (-2) counts
        cov = r["coverage"]
        self.assertEqual(r["fit"], max(1, min(10, int(1 + 9 * cov - 2 + 0.5))))

    def test_same_gap_unstressed_takes_the_larger(self):
        rows = [req("core", "strong", ["R1-3"]), req("core", "strong", ["R1-1"]), req("must", "strong", ["R3-1"]),
                {"req": "Build services in Kotlin", "tag": "core", "coverage": "none", "ids": []}]
        r = bf.score(job(rows, [self.lang("Kotlin", stressed=False)]))
        self.assertIn("-0.5", " ".join(r["notes"]))          # 1.5 - 1 already taken

    def test_different_gap_keeps_both_dips(self):
        rows = [req("core", "strong", ["R1-3"]), req("core", "strong", ["R1-1"]), req("must", "strong", ["R3-1"]),
                {"req": "GPU cluster provisioning", "tag": "core", "coverage": "none", "ids": []}]
        r = bf.score(job(rows, [self.lang("5+ years of Rust")]))
        self.assertIn("no coverage -1.5", " ".join(r["notes"]))
        self.assertIn("language unmet -2", " ".join(r["notes"]))

    def test_degree_pattern_skips_look_alikes(self):
        for t in ("Show a high degree of care for users", "Master new tools quickly on the job"):
            self.assertIsNone(bf.DEGREE_ROW.search(t), t)
        for t in ("BS/MS degree in Computer Science", "Master's degree or PhD in CS", "A PhD in Machine Learning",
                  "Solid fundamentals backed by a CS degree", "Masters in Data Science"):
            self.assertIsNotNone(bf.DEGREE_ROW.search(t), t)


class CaveatTests(unittest.TestCase):
    """A 9-10 on a thin or generic JD carries a CAVEAT note; the score never changes."""

    def row(self, text, tag="must"):
        return {"req": text, "tag": tag, "coverage": "strong", "ids": ["R1-3"]}

    def test_thin_jd_flagged_score_kept(self):
        rows = [self.row("Build generative AI features for a help-desk product", "core"),
                self.row("create new products from scratch", "core"),
                self.row("1+ years of professional software development experience"),
                self.row("Experience coding in at least one general-purpose programming language")]
        gates = [{"type": "language", "status": "met", "quote": "Experience coding in at least one general-purpose programming language"}]
        r = bf.score(job(rows, gates))
        self.assertEqual(r["fit"], 10)
        self.assertIn("thin JD: 2 specific requirement rows (2 more only restate a gate)", r["caveat"])
        self.assertTrue(any(n.startswith("CAVEAT") for n in r["notes"]))

    def test_rich_jd_no_caveat(self):
        rows = [self.row(t) for t in ("Python and FastAPI services", "PostgreSQL schema design", "AWS Lambda and SQS",
                                      "Docker and Kubernetes deployments", "React and TypeScript front ends",
                                      "Terraform infrastructure", "RAG with vector search")]
        self.assertIsNone(bf.score(job(rows))["caveat"])

    def test_no_caveat_below_9(self):
        rows = [self.row("x", "core"), {"req": "y", "tag": "core", "coverage": "none", "ids": []}]
        r = bf.score(job(rows))
        self.assertLess(r["fit"], 9)
        self.assertIsNone(r["caveat"])


if __name__ == "__main__":
    unittest.main()
