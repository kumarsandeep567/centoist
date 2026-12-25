"""Offline Jobvite cases. Labels and options follow the shape of Jobvite applyFields / ofccpFields; every label,
answer, name, address and date is made up."""
import profile_fixture  # noqa: F401  (sets CENTOIST_PROFILE before any pipeline import)
import datetime
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import form_rules
import jobvite as jv

SPONSOR_Q = "Will you now or in the future need the Company to sponsor a U.S. work visa (for example H-1B)?"
SPONSOR_OPTS = ["Yes (currently require sponsorship or Visa)", "Yes (will likely require sponsorship or Visa in the future)",
                "No (will never require sponsorship or Visa in the future)"]
HISPANIC_Q = ("Are you Hispanic or Latino (A person of Cuban, Mexican, Chicano, Puerto Rican, South or Central American, "
              "or other Spanish culture or origin regardless of race)?")
RACE_OPTS = [
    "White - A person having origins in any of the original peoples of Europe, the Middle East, or North Africa (Not Hispanic or Latino)",
    "Black or African American - A person having origins in any of the Black racial groups of Africa (Not Hispanic or Latino)",
    "Asian - A person having origins in any of the original peoples of the Far East, Southeast Asia, or the Indian subcontinent (Not Hispanic or Latino)",
    "Two or More Races - All persons who identify with more than one of the above races (Not Hispanic or Latino)",
    "Decline to Self Identify"]
VET_OPTS = ["I IDENTIFY AS ONE OR MORE OF THE CLASSIFICATIONS OF PROTECTED VETERAN LISTED ABOVE.",
            "I AM NOT A PROTECTED VETERAN", "DECLINE SELF-IDENTIFICATION"]

_n = [0]


def f(label, kind="text", options=(), required=True, value="", radio=False):
    _n[0] += 1
    key = "k%d" % _n[0]
    opts = [(key + "-%d" % i, t) for i, t in enumerate(options)] if radio else [(t, t) for t in options]
    return dict(id=key, type="radio" if radio else kind, label=label, required=required, set=bool(value),
                value=value, options=opts)


def page1():
    return [f("Resume", "file"), f("First Name"), f("Last Name"), f("Preferred Name"), f("Email", "email"),
            f("Phone", "tel"), f("Address"), f("Address2", required=False), f("City"),
            f("State", "select", ["Not Applicable", "Alaska", "Rhode Island", "Vermont"]), f("Zip"),
            f("Country", "select", ["United States", "Canada", "United Kingdom"]),
            f("Desired Annual Base Salary"), f(SPONSOR_Q, options=SPONSOR_OPTS, radio=True),
            f("How many llamas do you own?", required=False)]


def page2():
    return [f("Gender", options=["Male", "Female", "Decline to Self Identify"], required=False, radio=True),
            f(HISPANIC_Q, options=["Yes", "No", "Decline to Self Identify"], required=False, radio=True),
            f("If no, what race do you most closely associate with?", options=RACE_OPTS, required=False, radio=True),
            f("Your Name"), f("Today's Date", "date"),
            f("Choose One", options=VET_OPTS, required=False, radio=True),
            f("Your Name"), f("Today's Date", "date")]


class JobviteBase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(form_rules.JOB.update, form_rules.JOB.copy())
        # never the real answers file: every rules read in this test gets the made-up rules below
        p = patch.object(form_rules, "load_rules", side_effect=lambda *a, **k: self.ctx["rules"])
        p.start()
        self.addCleanup(p.stop)
        self.ctx = dict(
            profile={"first_name": "Finn", "last_name": "Example", "full_name": "Finn Example",
                     "email": "finn@example.com", "phone": "555-0100"},
            rules={"eeo": {"gender": ["^Decline"], "hispanic_ethnicity": ["^No$"], "race": ["^Two or More"],
                           "veteran_status": ["NOT A PROTECTED"]},
                   "rules": [{"q": "sponsor", "a": ["^No\\b"], "text": "No"}]},
            address={"address1": "1 Sample Way", "address2": "", "city": "Testville", "state": "VT",
                     "state_name": "Vermont", "zip": "05000", "country": "United States", "filled": True},
            address_name="Home", company="Example Co", linkedin=False, today=datetime.date(2099, 12, 24))
        form_rules.set_job("Example City, VT", salary=(105000, 140000))

    def plan(self, fields):
        todo, left = jv.jv_plan(fields, self.ctx)
        return {x["label"]: v for x, v in todo}, todo, left


class JobviteKinds(JobviteBase):
    def test_labels_from_a_jobvite_page(self):
        cases = {"First Name": "profile:first_name", "Preferred Name": "preferred", "Email": "profile:email",
                 "Phone": "profile:phone", "Address": "address:address1", "Address2": "address:address2",
                 "City": "address:city", "State": "address:state", "Zip": "address:zip", "Country": "address:country",
                 "Desired Annual Base Salary": "salary", SPONSOR_Q: "auth", "Gender": "eeo:gender",
                 HISPANIC_Q: "eeo:hispanic_ethnicity", "If no, what race do you most closely associate with?": "eeo:race",
                 "Your Name": "name", "Today's Date": "date", "How many llamas do you own?": None}
        for label, kind in cases.items():
            self.assertEqual(jv.jv_kind(label + " *"), kind, label)
        self.assertEqual(jv.jv_kind("Choose One", VET_OPTS), "eeo:veteran_status")
        self.assertIsNone(jv.jv_kind("Choose One", ["Red", "Blue"]))


class JobvitePage1(JobviteBase):
    def test_page1_answers_and_country_before_state(self):
        fields = page1()
        got, todo, left = self.plan(fields)
        labels = [x["label"] for x, _ in todo]
        self.assertEqual(labels[0], "Country")
        self.assertEqual(labels[-1], "State")
        self.assertEqual(got["Country"], "United States")
        self.assertEqual(got["State"], "Vermont")
        self.assertEqual(got["Address"], "1 Sample Way")
        self.assertEqual(got["Address2"], "")
        self.assertEqual(got["Preferred Name"], "Finn")
        self.assertEqual(got["Desired Annual Base Salary"], "105000")
        sponsor = next(x for x in fields if x["label"] == SPONSOR_Q)
        self.assertEqual(got[SPONSOR_Q], sponsor["options"][2][0])
        self.assertEqual(left, [])

    def test_state_by_two_letters_when_the_list_uses_codes(self):
        st = f("State", "select", ["AK", "VT"])
        self.assertEqual(self.plan([st])[0]["State"], "VT")

    def test_blank_address_entry_is_left_for_the_user_without_values(self):
        self.ctx["address"] = None
        self.ctx["address_name"] = "Home"
        got, _, left = self.plan(page1())
        for k in ("Address", "City", "State", "Zip", "Country"):
            self.assertNotIn(k, got)
        whys = " ".join(w for _, w in left)
        self.assertIn("Home", whys)
        self.assertNotIn("Finn", whys)
        self.assertEqual(got["Address2"], "")   # optional stays blank either way

    def test_no_sponsor_rule_holds_the_radio(self):
        self.ctx["rules"]["rules"] = []
        _, _, left = self.plan([f(SPONSOR_Q, options=SPONSOR_OPTS, radio=True)])
        self.assertEqual(len(left), 1)

    def test_optional_salary_blank_and_unlisted_range(self):
        self.assertEqual(self.plan([f("Desired Annual Base Salary", required=False)])[0]["Desired Annual Base Salary"], "")
        form_rules.set_job("Example City, VT", salary=None)
        self.assertEqual(self.plan([f("Desired Annual Base Salary")])[0]["Desired Annual Base Salary"], "85000")


class JobvitePage2(JobviteBase):
    def test_eeo_names_and_dates(self):
        fields = page2()
        todo, left = jv.jv_plan(fields, self.ctx)
        by_id = {x["id"]: v for x, v in todo}
        gender, hisp, race, name1, date1, vet, name2, date2 = fields
        self.assertEqual(by_id[gender["id"]], gender["options"][2][0])
        self.assertEqual(by_id[hisp["id"]], hisp["options"][1][0])
        self.assertEqual(by_id[race["id"]], race["options"][3][0])
        self.assertEqual(by_id[vet["id"]], vet["options"][1][0])
        self.assertEqual((by_id[name1["id"]], by_id[name2["id"]]), ("Finn Example", "Finn Example"))
        self.assertEqual((by_id[date1["id"]], by_id[date2["id"]]), ("2099-12-24", "2099-12-24"))
        self.assertEqual(left, [])

    def test_eeo_miss_is_left_and_why_hides_the_patterns(self):
        self.ctx["rules"]["eeo"]["gender"] = ["^Secret pattern$"]
        _, left = jv.jv_plan(page2()[:1], self.ctx)
        self.assertEqual(len(left), 1)
        self.assertNotIn("Secret", left[0][1])

    def test_date_box_that_is_not_a_date_input_is_left(self):
        _, left = jv.jv_plan([f("Today's Date", "text")], self.ctx)
        self.assertEqual(len(left), 1)


class JobviteLogAndGate(unittest.TestCase):
    def test_qa_rows_use_option_text_and_skip_files_and_blanks(self):
        r = f(SPONSOR_Q, options=SPONSOR_OPTS, radio=True)
        r.update(set=True, value=r["options"][2][0])
        rows = jv.jv_qa([f("Resume", "file", value="x"), f("City", value="Testville"), f("Zip"), r])
        self.assertEqual([(x["q"], x["a"]) for x in rows], [("City", "Testville"), (SPONSOR_Q, SPONSOR_OPTS[2])])

    def test_confirmation(self):
        self.assertTrue(jv.jv_confirmed("https://jobs.jobvite.com/x/job/abc/applyConfirmation?nl=0", ""))
        self.assertTrue(jv.jv_confirmed("https://jobs.jobvite.com/x/job/abc/apply", "Thanks\nApplication Sent!\n"))
        self.assertFalse(jv.jv_confirmed("https://jobs.jobvite.com/x/job/abc/apply", "Send Application"))

    def test_gate_pass_must_follow_page2_on_this_url(self):
        url = "https://jobs.jobvite.com/x/job/abc/apply"
        t = datetime.datetime(2099, 12, 24, 12, 0, tzinfo=datetime.timezone.utc)
        row = lambda v, when, u=url, src="gate": {"source": src, "verdict": v, "url": u, "time": when.isoformat()}
        since = t.timestamp()
        self.assertTrue(jv.jv_gate_ok([row("PASS", t)], url, since))
        self.assertFalse(jv.jv_gate_ok([row("PASS", t - datetime.timedelta(minutes=5))], url, since))
        self.assertFalse(jv.jv_gate_ok([row("FAIL", t)], url, since))
        self.assertFalse(jv.jv_gate_ok([row("PASS", t, url + "x")], url, since))
        self.assertTrue(jv.jv_gate_ok([row("PASS", t), row("", t, src="jobvite")], url, since))
        self.assertFalse(jv.jv_gate_ok([row("PASS", t), row("FAIL", t)], url, since))
        self.assertFalse(jv.jv_gate_ok([], url, since))


if __name__ == "__main__":
    unittest.main()
