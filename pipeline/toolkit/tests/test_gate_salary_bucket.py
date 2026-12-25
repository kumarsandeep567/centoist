"""A salary bucket answer passes when it holds the figure the salary setting picks (minimum $85,000 in the fixture): the
posted low end (raw, not rounded) at or above the minimum, the upper bound below it, the minimum for a straddling band.
Comparing only the bucket's first number with the target would fail a correct bucket."""
import builtins
import os
import sys
import unittest

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
for _n in ("js", "page_info", "cdp", "attach", "wait"):
    if not hasattr(builtins, _n):
        setattr(builtins, _n, lambda *a, **k: None)
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import gate as g  # noqa: E402

US = {"location": "Springfield, IL"}


def sal(jd, answer, k="select", rs=False):
    data = {"qa": [{"q": "What are your salary expectations?", "a": answer, "k": k, "rs": rs}], "files": ["Resume-Backend.pdf"],
            "body": "", "bn": []}
    return [f for f in g.gate_check(US, jd, "", data, company="X", drafts=[])[0] if f.startswith("SALARY")]


class SalaryBucket(unittest.TestCase):
    def test_bucket_holding_low_end_passes(self):
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$95,000-$104,999"), [])
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$100,000 - $114,999"), [])
        # the raw low end, not the rounded one: 94,200.50 sits in $90,000-$94,999
        self.assertEqual(sal("Pay: $94,200.50 - $120,000", "$90,000 - $94,999"), [])

    def test_bucket_missing_low_end_fails(self):
        self.assertTrue(sal("Pay: $100,000 - $135,000", "$90,000-$99,999"))
        self.assertTrue(sal("Pay: $100,000 - $135,000", "$105,000-$114,999"))

    def test_straddle_bucket(self):
        self.assertEqual(sal("Pay: $70,000 - $120,000", "$80,001 - $95,000"), [])
        self.assertTrue(sal("Pay: $70,000 - $120,000", "$95,001 - $110,000"))

    def test_below_minimum_bucket(self):
        self.assertEqual(sal("Pay: $65,000 - $80,000", "$75,000 - $84,999"), [])
        self.assertTrue(sal("Pay: $65,000 - $80,000", "$55,000 - $64,999"))

    def test_k_buckets(self):
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$95K - $105K"), [])
        self.assertTrue(sal("Pay: $100,000 - $135,000", "$85K - $95K"))

    def test_typed_numbers_unchanged(self):
        self.assertEqual(sal("Pay: $94,200.50 - $120,000", "95000", "text"), [])
        self.assertTrue(sal("Pay: $94,200.50 - $120,000", "94200", "text"))
        self.assertEqual(sal("Pay: $70,000 - $100,000", "$85,000 base", "text"), [])
        self.assertEqual(sal("Pay: $60,000 - $80,000", "80000", "text"), [])
        self.assertTrue(sal("Pay: $150,000 - $250,000", "$85,000", "text"))

    def test_target_on_bucket_top(self):
        self.assertEqual(sal("Pay: $65,000 - $84,999", "$75,000 - $84,999"), [])          # high kind, hi == bucket top
        self.assertEqual(sal("Pay: $70,000 - $120,000", "$70K - $85K"), [])               # straddle, 85000 == bucket top

    def test_small_number_before_the_range(self):
        self.assertEqual(sal("Pay: $100,000 - $135,000", "Band 3: $95,000 - $104,999"), [])

    def test_wrong_bucket_for_unrounded_low_end_fails(self):
        # the bucket holding the rounded 95,000 is not the one holding the raw 94,200.50: only the typed check
        # would let it through
        self.assertTrue(sal("Pay: $94,200.50 - $120,000", "$95,000 - $99,999"))

    def test_bucket_is_the_first_two_numbers(self):
        self.assertEqual(sal("Pay: $100,000 - $135,000", "$95,000 - $104,999 (band up to $200,000)"), [])

    def test_descending_pair_is_a_single_number(self):
        self.assertEqual(sal("Pay: $120,000 - $150,000", "$120,000 (minimum $85,000)"), [])

    def test_react_select_is_a_dropdown(self):
        # Greenhouse / Ashby react-selects reach the gate as k 'text' with rs set
        self.assertEqual(sal("Pay: $100,000 - $130,000", "$95,000-$104,999", "text", rs=True), [])
        self.assertEqual(sal("Pay: $70,000 - $120,000", "$80,001 - $95,000", "text", rs=True), [])
        self.assertTrue(sal("Pay: $100,000 - $130,000", "$105,000-$114,999", "text", rs=True))
        self.assertTrue(sal("Pay: $100,000 - $130,000", "$95,000-$104,999", "text", rs=False))

    def test_gate_js_marks_react_select_values(self):
        self.assertIn("if(sv){v=T(sv);rs=true}", g.GATE_JS)
        self.assertIn("rs,n:fname(e)", g.GATE_JS)
        # declared per field: without it the push reads an undeclared name and the page script throws on every form
        self.assertIn("let v='',rs=false;", g.GATE_JS)

    def test_text_boxes_are_single_numbers(self):
        self.assertTrue(sal("Pay: $100,000 - $130,000", "$95,000 - $105,000", "text"))
        self.assertTrue(sal("Pay: $60,000 - $80,000", "$75,000 - $84,999", "text"))
        self.assertTrue(sal("Pay: $60,000 - $80,000", "$75,000 - $84,999", "textarea"))
        self.assertEqual(sal("Pay: $94,200 - $120,000", "95000; flexible up to 115000", "text"), [])

    def test_open_ended_bucket_is_not_a_range(self):
        # one number: checked as a typed amount (form_rules never picks an open-ended bucket)
        self.assertTrue(sal("Pay: $100,000 - $135,000", "Over $95,000"))


class FillerAndGateAgree(unittest.TestCase):
    """The bucket form_rules.salary_bucket picks always passes the gate (the two sides read the same salary setting)."""

    LISTS = [
        ["$60,000 - $74,999", "$75,000 - $89,999", "$90,000 - $104,999", "$105,000 - $119,999", "$120,000 - $134,999",
         "$135,000 - $149,999", "$150,000 - $189,999"],
        ["$55,001 to $80,000", "$80,001 to $105,000", "$105,001 to $130,000", "$130,001 to $155,000", "$155,001 to $180,000"],
        ["$60K - $80K", "$80K - $100K", "$100K - $120K", "$120K - $140K", "$140K - $160K"],
    ]
    BANDS = [(100000, 135000), (94200, 120000), (70000, 120000), (65000, 80000), (85000, 115000), (140000, 160000)]

    def test_pick_passes_gate(self):
        import form_rules as fr
        for lo, hi in self.BANDS:
            for opts in self.LISTS:
                fr.set_job("Springfield, IL (Hybrid)", rules={"rules": []}, salary=(lo, hi))
                try:
                    pick = fr.salary_bucket(opts)
                finally:
                    fr.set_job("", rules={"rules": []})
                if pick is None:
                    continue
                self.assertEqual(sal("Pay: $%s - $%s" % (format(lo, ","), format(hi, ",")), pick), [], (lo, hi, pick))


if __name__ == "__main__":
    unittest.main()
