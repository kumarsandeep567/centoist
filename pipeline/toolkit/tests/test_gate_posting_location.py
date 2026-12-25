"""Gate checks: the posting's own ATS location vs the job file's location, and unresolved 'confirm ... at apply'
items in ## Gaps. Standard library only, no network."""
import os
import unittest

from profile_fixture import profile_answers

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _g():
    g = {"TOOLKIT": TK}
    exec(open(os.path.join(TK, "gate.py"), encoding="utf-8").read(), g)
    return g


G = _g()


def _data(posting_locs):
    return {"qa": [], "honey": [], "blank": [], "files": ["Resume-ML.pdf"], "body": "", "tiers": [],
            "posting_locs": posting_locs}


class PostingLocation(unittest.TestCase):
    c = staticmethod(G["posting_location_conflict"])

    def test_sf_posting_answered_nyc_fails(self):
        self.assertIn("San Francisco", self.c("New York, NY (Hybrid)", ["San Francisco"]))

    def test_same_city_passes(self):
        for job, post in (("New York, NY (Hybrid)", ["New York City"]), ("San Francisco, CA", ["San Francisco, CA"]),
                          ("Sunnyvale, CA (Hybrid)", ["Sunnyvale, California, United States"]),
                          ("Columbus, OH", ["Columbus, OH"]),
                          ("Springfield, IL", ["San Francisco, CA", "Springfield, IL"])):
            self.assertEqual(self.c(job, post), "", (job, post))

    def test_nyc_alias(self):
        self.assertEqual(self.c("New York, NY", ["NYC"]), "")

    def test_remote_or_region_postings_are_not_checked(self):
        for post in (["Remote"], ["United States"], ["Remote - US"], ["US (Remote)"], ["West Coast"], ["California"],
                     [""], []):
            self.assertEqual(self.c("Seattle, WA (Remote)", post), "", post)

    def test_city_posting_vs_region_job_fails(self):
        self.assertTrue(self.c("United States (Remote)", ["Los Angeles, CA (On-site)"]))

    def test_remote_prefixed_city(self):
        self.assertEqual(self.c("Springfield, IL", ["Remote - Springfield, IL"]), "")

    def test_gate_check_fails_on_another_city(self):
        fm = {"location": "New York, NY (Hybrid)", "title": "Forward Deployed Engineer"}
        fails, _ = G["gate_check"](fm, "", "", _data(["San Francisco"]), company="Example Corp")
        self.assertTrue(any(f.startswith("LOCATION (posting)") for f in fails), fails)

    def test_gate_check_passes_matching(self):
        fm = {"location": "New York, NY (Hybrid)", "title": "Forward Deployed Engineer"}
        fails, _ = G["gate_check"](fm, "", "", _data(["New York City"]), company="Example Corp")
        self.assertFalse(any(f.startswith("LOCATION (posting)") for f in fails), fails)


class GapsConfirm(unittest.TestCase):
    u = staticmethod(G["gaps_unresolved"])

    def test_confirm_at_apply_line_fails(self):
        t = ("## Gaps\n- Location: card says hybrid San Francisco, JD also says 'Hybrid from our downtown Capital City office': "
             "confirm which office at apply.\n\n## Notes\n")
        self.assertEqual(len(self.u(t)), 1)

    def test_struck_or_resolved_passes(self):
        for line in ("- ~~Location: confirm which office at apply~~",
                     "- Location: confirm which office at apply (resolved: the Capital City posting)",
                     "Resolved by the tailored copy: confirm the stack at apply"):
            self.assertEqual(self.u("## Gaps\n%s\n## Notes\n" % line), [], line)

    def test_other_sections_ignored(self):
        self.assertEqual(self.u("## Notes\nconfirm which office at apply\n"), [])
        self.assertEqual(self.u("## Gaps\n- Go not shown.\n## Notes\nconfirm which office at apply\n"), [])


@profile_answers()
class CurlyApostrophe(unittest.TestCase):
    def test_dont_require_sponsorship_curly(self):
        d = _data([])
        d["qa"] = [{"q": "Will you now or in the future require sponsorship for authorization to work in the United States?",
                    "a": "No, I don’t require sponsorship", "k": "select"}]
        fails, _ = G["gate_check"]({"location": "Remote"}, "", "", d, company="Example Corp")
        self.assertFalse(any(f.startswith("AUTH") for f in fails), fails)


if __name__ == "__main__":
    unittest.main()
