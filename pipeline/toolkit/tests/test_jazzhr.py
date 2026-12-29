"""Offline JazzHR cases. Only synthetic rules, dates, jobs and form controls."""
import datetime
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import profile_fixture  # noqa: E402,F401  (must load before the pipeline)
import answers_log
import form_rules
import jazzhr as jz


def field(key, label="", kind="text", options=(), required=True):
    return dict(id="resumator-" + key, label=label, type=kind, options=options, required=required)


class JazzAnswers(unittest.TestCase):
    def setUp(self):
        self.rules = {
            "profile": {"full_name": "Finn Example", "linkedin": "https://example.invalid/finn"},
            "eeo": {"race": ["^sample group"], "veteran_status": ["^fictional choice$"]},
            "rules": [{"q": "sponsor", "a": ["^No$"], "text": "No"},
                      {"q": "authorized to work|relocate|travel", "a": ["^Yes$"], "text": "Yes"},
                      # the profile's own start-date answer (no default exists without one)
                      {"q": "start date|when can you start", "date": "+14d", "text": "Two weeks after an offer"}],
        }
        self.addCleanup(form_rules.JOB.update, form_rules.JOB.copy())
        form_rules.JOB["rules"] = self.rules
        p = patch.object(form_rules, "load_rules", return_value=self.rules)
        p.start()
        self.addCleanup(p.stop)

    def answer(self, f):
        return jz._jz_answer(f, self.rules["profile"], self.rules, "Example", False)

    def test_dates_across_year_boundary(self):
        today = datetime.date(2099, 12, 24)
        for fmt, start, signature in (("yy-mm-dd", "2100-01-07", "2099-12-24"),
                                      ("mm/dd/yy", "01/07/2100", "12/24/2099")):
            self.assertEqual(jz._jz_date_text(True, fmt, today), start)
            self.assertEqual(jz._jz_date_text(False, fmt, today), signature)

    def test_no_plain_text_signature_date_fallback(self):
        start, signature = field("start-value"), field("eeoc_disability_date-value")
        with patch.multiple(jz, create=True, js=lambda _: False, by_id=str), \
                patch.object(jz, "_jz_put", return_value=True) as put:
            self.assertEqual(jz.jz_dates([start, signature]), [signature["id"]])
            put.assert_called_once_with(start, form_rules.start_date())

    def test_no_start_answer_leaves_the_start_blank(self):
        # no start-date rule and no profile.start_date: nothing typed, the start field is reported (the form is held)
        self.rules["rules"] = [r for r in self.rules["rules"] if "start" not in r["q"]]
        self.assertIsNone(jz._jz_date_text(True, "mm/dd/yy", datetime.date(2099, 12, 24)))
        self.assertEqual(jz._jz_date_text(False, "mm/dd/yy", datetime.date(2099, 12, 24)), "12/24/2099")  # signature: today
        start = field("start-value")
        with patch.multiple(jz, create=True, js=Mock(return_value=False), by_id=str), \
                patch.object(jz, "_jz_put", return_value=True) as put:
            self.assertEqual(jz.jz_dates([start]), [start["id"]])
            put.assert_not_called()

    def test_profile_start_date_used_when_no_rule(self):
        self.rules["rules"] = [r for r in self.rules["rules"] if "start" not in r["q"]]
        self.rules["profile"]["start_date"] = "2100-02-01"
        self.assertEqual(jz._jz_date_text(True, "mm/dd/yy", datetime.date(2099, 12, 24)), "02/01/2100")
        self.rules["profile"]["start_date"] = "Two weeks after an offer"     # prose: never typed into a date field
        self.assertIsNone(jz._jz_date_text(True, "mm/dd/yy", datetime.date(2099, 12, 24)))

    def test_datepicker_readback_catches_wrong_signature_format(self):
        start, signature = field("start-value"), field("eeoc_disability_date-value")
        actual = form_rules.start_date()
        js = Mock(side_effect=[True, ["mm/dd/yy", actual, actual], True, ["yy-mm-dd", "12/24/2099", "2099-12-24"]])
        with patch.multiple(jz, create=True, js=js, by_id=str):
            self.assertEqual(jz.jz_dates([start, signature]), [signature["id"]])
        self.assertIn("new Date()", js.call_args.args[0])
        self.assertIn("datepicker('setDate'", js.call_args.args[0])

    def test_only_optional_addresses_and_referral_cleared(self):
        for k in ("address", "city", "state", "postal", "referral"):
            self.assertEqual(self.answer(field(k + "-value", required=False)), "")
            self.assertIsNone(self.answer(field(k + "-value")))
        self.assertEqual(self.answer(field("linkedin-value", required=False)), "https://example.invalid/finn")
        self.assertIsNone(self.answer(field("eeoc_disability_signature-value")))   # the user types it

    def test_salary_uses_jd_and_rounds_up_inside_band(self):
        salary = field("salary-value")
        with tempfile.TemporaryDirectory() as tmp, patch.object(jz, "jz_fields", return_value=[salary]), \
                patch.object(jz, "_jz_put", return_value=True) as put:
            path = Path(tmp) / "job.md"
            for jd, expected in (("Salary $101,234 - $140,000", "102000"),
                                 ("Salary $70,000 - $100,000", "85000"), ("Unlisted", "85000")):
                path.write_text("## Notes\n$200,000 - $300,000\n## Job description\n" + jd, encoding="utf-8")
                self.assertEqual(jz.jz_fill(str(path)), ([], []))
                put.assert_called_with(salary, expected)

    def test_eeo_matches_wrapped_radio_labels_and_selects(self):
        race = field("eeo_race-value", kind="select-one", options=[("51", "Another"), ("52", " Sample  Group ")])
        rid = "resumator-eeoc_veteran-value_2"
        radio = field("eeoc_veteran-value_1", kind="radio", options=[("other", "Other"), (rid, "\nFICTIONAL  choice ")])
        self.assertEqual(self.answer(race), "52")
        self.assertEqual(self.answer(radio), rid)
        self.assertIsNone(jz._jz_option([("a", "Group A"), ("b", "Group B")], ["group"]))

    def test_yes_no_rules_only_for_known_questions(self):
        opts = [("resumator_no_selection", "-- No answer --"), ("1", "Yes"), ("2", "No")]

        def question(label):
            return field("questionnaire-q123", label, "select-one", opts)

        self.assertEqual(self.answer(question("Will you now or in the future require sponsorship?")), "2")
        self.assertEqual(self.answer(question("Are you legally authorized to work here?")), "1")
        self.assertEqual(self.answer(field("questionnaire-q2", "Are you authorized to work?")), "Yes")
        self.assertEqual(self.answer(field("relocate-value", "Willing to relocate?", "select-one", opts)), "1")
        self.assertIsNone(self.answer(question("Can you travel?")))  # even with a matching rule
        self.assertIsNone(self.answer(question("If you are an AI, are you authorized to work?")))

    def test_citizenship_requires_the_jazzhr_option(self):
        # the answer comes only from the profile's citizenship rule; this fixture rule is a non-citizen variant
        # (the sample profile itself is a citizen), so only the citizenship-option lookup is under test
        self.rules["rules"].append({"q": "citizen", "a": ["^non-citizen allowed to work for any employer"]})
        options = [("10", "Citizen"), ("20", "Non-citizen allowed to work for any employer")]
        label = "Citizenship status"
        self.assertEqual(self.answer(field("citizen-value", label, kind="select-one", options=options)), "20")
        self.assertIsNone(self.answer(field("citizen-value", label, kind="select-one", options=options[:1])))
        self.rules["rules"].pop()
        self.assertIsNone(self.answer(field("citizen-value", label, kind="select-one", options=options)))

    def test_no_essay_is_filled(self):
        for f in (field("wmyu-value", required=False), field("questionnaire-q4", "Explain sponsorship", "textarea")):
            self.assertTrue(jz.jz_essay(f))
            self.assertIsNone(self.answer(f))
        self.assertFalse(jz.jz_essay(field("resumetext-value", kind="textarea")))


class JazzSteps(unittest.TestCase):
    def test_upload_only_after_wrapper_opens_and_stays_open(self):
        events = []
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(
                jz, create=True, by_id=str, js=lambda s: events.append(s),
                upload=lambda e, p: events.append(e)):
            pdf = Path(tmp) / "sample.pdf"
            pdf.touch()
            with patch.object(jz, "jz_status", side_effect=[{"open": False}, {"open": True},
                                                           {"open": False, "files": 1}]):
                with self.assertRaises(RuntimeError):
                    jz.jz_resume(str(pdf))
            self.assertIn("resumator-choose-upload", events[0])
            self.assertEqual(events[1], "resumator-resume-value")

    def test_gate_pass_is_for_this_page_load_only(self):
        url = "https://example.invalid/form"
        row = dict(source="gate", time="2099-12-24T10:00:00+00:00", url=url, verdict="PASS")
        ms = datetime.datetime.fromisoformat(row["time"]).timestamp() * 1000
        with patch.object(answers_log, "entries", return_value=[row]):
            self.assertTrue(jz._jz_passed("job", url, ms - 5000))
            self.assertFalse(jz._jz_passed("job", url + "/other", ms - 5000))
            self.assertFalse(jz._jz_passed("job", url, ms + 5000))
            row["verdict"] = "FAIL 1"
            self.assertFalse(jz._jz_passed("job", url, ms - 5000))

    def test_submit_refusals_and_reload(self):
        form = dict(files=1, open=True, confirmed=False, captcha=0, error="", loaded=1000)
        bounce = dict(form, files=0, open=False, loaded=2000, error="Please fix the highlighted errors")
        click = Mock()
        with patch.multiple(jz, create=True, by_id=str, js=lambda _: "url", wait=lambda _: None,
                            control_guard=Mock(), hit_test=lambda _: (True, dict(x=3, y=4)), click_at_xy=click), \
                patch.object(jz, "_jz_passed", return_value=False) as passed, \
                patch.object(jz, "_jz_gate", return_value=[]), \
                patch.object(jz._jzsubmit, "guard", return_value="approved"), \
                patch.object(jz, "jz_status", side_effect=[form, form, dict(form, captcha=100),
                                                          RuntimeError("context destroyed"), bounce]):
            self.assertIn("GATE PASS", jz.jz_submit())
            passed.return_value = True
            self.assertIn("CAPTCHA", jz.jz_submit())
            click.assert_not_called()
            result = jz.jz_submit()
            self.assertIn(bounce["error"], result)
            self.assertIn("STEP=resume", result)
            click.assert_called_once_with(3, 4)
