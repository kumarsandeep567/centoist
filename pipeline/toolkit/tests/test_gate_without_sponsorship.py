"""Gate: 'authorized ... without requiring current or future employer visa sponsorship?' answered Yes is the correct
answer (sponsorship No), not 'sponsorship needed', when the profile says so. Standard library only, no network."""
import os
import unittest

from profile_fixture import profile_answers

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = {"TOOLKIT": TK}
exec(open(os.path.join(TK, "gate.py"), encoding="utf-8").read(), G)


def _run(q, a, k="text"):
    d = {"qa": [{"q": q, "a": a, "k": k}], "honey": [], "blank": [], "files": ["Resume-Backend.pdf"], "body": "",
         "tiers": [], "posting_locs": []}
    fails, _ = G["gate_check"]({"location": "Remote"}, "", "", d, company="Example Corp")
    return [f for f in fails if f.startswith("AUTH")]


@profile_answers()
class WithoutSponsorship(unittest.TestCase):
    Q = ("Are you legally authorized to work in the United States without requiring current or future employer visa "
         "sponsorship?")

    def test_yes_passes(self):
        for k in ("text", "radio", "select"):
            self.assertEqual(_run(self.Q, "Yes", k), [], k)

    def test_no_fails(self):
        self.assertTrue(_run(self.Q, "No", "radio"))

    def test_one_word_forms_still_work(self):
        for q in ("Are you authorized to work in the US without employer sponsorship?",
                  "Are you authorized to work in the US without visa sponsorship?",
                  "Can you work in the US without requiring sponsorship?"):
            self.assertEqual(_run(q, "Yes", "radio"), [], q)

    def test_plain_sponsorship_yes_still_fails(self):
        self.assertTrue(_run("Will you now or in the future require employer visa sponsorship?", "Yes", "radio"))


if __name__ == "__main__":
    unittest.main()
