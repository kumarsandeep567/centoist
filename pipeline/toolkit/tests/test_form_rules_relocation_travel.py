"""Form rules for a relocation scope and a relocation-cost choice, travel buckets that end at 25% / Occasionally, a
certification question whose `not` keeps 'willing to obtain' wordings out, security clearance, an exemption choice
whose `avoid` drops options that give a disallowed reason, languages spoken, an employment gap answer, and "previously
applied" from the record (rule key applied_before). Every rule here is an invented fixture; ProfileFile loads them as
temporary rules."""
import os
import sys
import unittest
from profile_fixture import fixture_rules
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
import form_rules as fr  # noqa: E402
import same_company  # noqa: E402

NEW = [
    {
        "q": "relocat",
        "a": [
            "\\bcompany[- ]paid\\b"
        ],
        "src": "fixture rule: relocation cost choice (a company-paid move); test fixture"
    },
    {
        "q": "relocat",
        "a": [
            "\\bmidwest\\b"
        ],
        "src": "fixture rule: relocation scope Midwest; test fixture"
    },
    {
        "q": "(worked|been employed|employed).{0,40}\\b(or|/|and)\\b.{0,20}\\b(applied|interviewed)\\b|\\bapplied\\b.{0,40}\\b(or|/|and)\\b.{0,20}\\b(worked|been employed|employed)\\b",
        "applied_before": True,
        "src": "fixture rule: a label that joins worked-at and applied-to takes Yes from a record entry; an empty record hands it to the next rule; test fixture"
    },
    {
        "q": "travel",
        "a": [
            "\\b(0|5|10|11|15|16|20)\\s*%?\\s*(-|–|—|to)\\s*25\\s*%",
            "\\bup to 25\\s*%",
            "^occasionally\\b"
        ],
        "src": "fixture rule: travel up to 25%; Never / Occasionally / Often = Occasionally; a bucket ending at 25%, else the next rule; test fixture"
    },
    {
        "q": "forklift.{0,30}(certif|licen[cs]e)|(certif|licen[cs]e).{0,30}forklift",
        "not": "willing|obtain|plan to|able to get",
        "a": [
            "^No\\b"
        ],
        "text": "No",
        "src": "fixture rule: no forklift certification held: No; 'willing to obtain' wordings ask; test fixture"
    },
    {
        "q": "security clearance|(dod|secret|government|federal|active|current)\\b.{0,20}\\bclearance\\b|\\bclearance\\b.{0,30}\\b(dod|secret|government|federal)\\b",
        "not": "willing|background (check|investigation)|credit|medical|drug",
        "a": [
            "^No\\b"
        ],
        "text": "No",
        "src": "fixture rule: no security clearance held or obtainable: No; 'willing to' wordings ask; test fixture"
    },
    {
        "q": "parking permit",
        "a": [
            "not applicable",
            "\\bn/?a\\b",
            "exempt",
            "not required"
        ],
        "src": "fixture rule: parking permit Not applicable (an invented exemption); no N/A option, or only one that gives a student or temporary reason: ask; test fixture",
        "avoid": "^(?!.*(waiver|other reason)).*(student|temporary|visitor)"
    },
    {
        "q": "languages? (do you |you )?(speak|spoken)|(speak|fluent|fluency).{0,30}languages?|languages?.{0,20}(fluen|proficien)",
        "not": "programming|coding|\\bcode\\b|interview|software|computer",
        "text": "English, Spanish",
        "src": "fixture rule: languages spoken fluently English, Spanish; text boxes only; test fixture"
    },
    {
        "q": "gaps? (in|of|within|on) (your |my |the )?(employment|work|career|r[eé]sum[eé]|job)|(employment|work|career|r[eé]sum[eé]|job) (history )?gaps?|\\bgaps?\\b.{0,50}\\b(employment|work history|career|r[eé]sum[eé]|between (jobs|roles|positions))\\b|\\b(employment|work history|career|r[eé]sum[eé])\\b.{0,40}\\bgaps?\\b",
        "text": "GAP-TEXT",
        "src": "fixture rule: a made-up employment gap answer; text boxes only; test fixture",
        "not": "skill|test|coverage|product|roadmap|competitor|knowledge|team|market|process"
    },
    {
        "q": "(previously|ever|already|before) (applied|submitted an application)|applied (to|at|with|for) .{0,60}\\b(before|previously|in the past)\\b|have you (ever )?applied|\\bsubmitted an application\\b",
        "not": "worked|employed|employee|interned|contractor",
        "applied_before": True,
        "src": "fixture rule: earlier applications come from the job records, counted inside any window the label names; an empty record asks unless no_when_unknown is set; wordings about one opening, a parent company or its brands ask; test fixture"
    },
    {
        "q": "(\\bai\\b|artificial intelligence)[- ]?(assisted|powered|based|driven|enabled)?.{0,60}(screen|review|evaluat|match|assess)|automated (resume |application )?(screening|review|decision)|(screen|review|evaluat|assess)\\w*.{0,40}(by|using|with|through) (an? )?(\\bai\\b|artificial intelligence|automated)|application involving (\\bai\\b|artificial intelligence)",
        "not": "did you use|have you used|\\bused\\b|generat|\\bwr(i|o)te\\b|written|writing|prepar|help(ed)? you|your use of|experience|familiar|skill|\\bbuil(t|d)|years?\\b|proficien|worked (on|with)",
        "a": [
            "^yes\\b",
            "\\bi consent\\b",
            "\\bopt[ -]?in\\b",
            "\\bcontinue with\\b(?!out)"
        ],
        "avoid": "opt[ -]?out|without|\\bdo not\\b|\\bdon'?t\\b|declin|\\bno\\b",
        "over_consent": True,
        "src": "fixture rule: an invented consent to automated or AI review of the application (opt in); test fixture"
    }
]
WORKED = {"q": "worked|been employed", "a": ["^No\\b"], "text": "No", "src": "worked-before"}
D = {"rules": NEW[:3] + [WORKED] + NEW[3:], "profile": {}}
YN = ["Yes", "No"]


def src_of(word):
    return next(r["src"] for r in NEW if word in r["src"])
NOUNK = {"rules": [dict(r, no_when_unknown=True) if r.get("applied_before") else r for r in D["rules"]], "profile": {}}


def run(label, opts=(), typ="input_text", company="Acme", rules=D, prior=(), src=False):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: rules), \
         mock.patch.object(same_company, "earlier", lambda c, exclude=None: list(prior)):
        fr.set_job("Springfield, IL", rules=rules)
        out = fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select" if opts else typ,
                         "required": True, "options": list(opts), "group": ""}, rules["rules"], company, False)
        return out if src else out[:2]


PRIOR = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": "2099-12-01"}]


class Relocation(unittest.TestCase):
    def test_scope_and_expense(self):
        self.assertEqual(run("Which locations are you willing to relocate to?",
                             ["Local", "Statewide", "Midwest", "Nationwide", "Not interested"]), ("auto", "Midwest"))
        exp = ["Yes, if I cover the cost", "Yes, with a company-paid move", "No"]
        self.assertEqual(run("Are you willing to relocate?", exp)[1], exp[1])
        self.assertEqual(run("Relocation preference", ["Within my state", "Anywhere in the Midwest"]),
                         ("auto", "Anywhere in the Midwest"))
        self.assertEqual(run("Are you willing to relocate?", YN)[0], "ask")      # neither option fits these two rules


class Travel(unittest.TestCase):
    def test_buckets(self):
        for opts, want in ((["0%", "Up to 25%", "Up to 50%", "75%+"], "Up to 25%"), (["0-25%", "26-50%", "51-75%"], "0-25%"),
                           (["0 - 10%", "11 \u2013 25%", "26%+"], "11 \u2013 25%"), (["5% to 25%", "Over 25%"], "5% to 25%"),
                           (["20-25%", "25-100%"], "20-25%"), (["Never", "Occasionally", "Often"], "Occasionally")):
            self.assertEqual(run("What percentage of travel are you comfortable with?", opts), ("auto", want), opts)
        for opts in (["25-50%", "50-100%"], ["0-10%", "Over 50%"], ["21-40%", "41-60%"]):
            self.assertEqual(run("What percentage of travel are you comfortable with?", opts)[0], "ask", opts)


class Certification(unittest.TestCase):
    def test_held_and_not(self):
        self.assertEqual(run("Do you hold a forklift certification?", YN), ("auto", "No"))
        self.assertEqual(run("Do you have a current forklift license?", YN), ("auto", "No"))
        self.assertEqual(run("Forklift certification (if any)", (), "input_text"), ("auto", "No"))
        # the rule's `not` sends 'willing to obtain' wordings elsewhere
        for lab in ("Are you willing to earn a forklift certification?", "Would you obtain a forklift license?",
                    "Do you plan to get a forklift license?", "Forklift certification: able to get one within 30 days?"):
            self.assertNotEqual(run(lab, YN, src=True)[2], src_of("forklift"), lab)


class Clearance(unittest.TestCase):
    def test_no_clearance(self):
        for lab in ("Which DoD security clearance level do you hold now?", "Do you hold an active Secret clearance?",
                    "Current government clearance level", "Do you have a clearance with the federal government?"):
            self.assertEqual(run(lab, YN), ("auto", "No"), lab)
        self.assertEqual(run("Security clearance (if any)", (), "input_text"), ("auto", "No"))
        for lab in ("Are you willing to obtain a security clearance?", "Security clearance: consent to a background investigation?",
                    "Would you pass a credit check for clearance?", "Active clearance for medical devices?",
                    "Do you consent to a drug screen for a federal clearance?", "Do you have a clearance?"):
            self.assertNotEqual(run(lab, YN, src=True)[2], src_of("security clearance"), lab)


PERMIT = "Do you need a staff parking permit?"


class ParkingPermit(unittest.TestCase):
    def test_options(self):
        for na in ("Not applicable", "N/A", "NA", "Exempt", "Not required for my role"):
            self.assertEqual(run(PERMIT, ["Yes", "No", na]), ("auto", na), na)
        self.assertEqual(run(PERMIT, YN)[0], "ask")
        self.assertEqual(run("Parking permit number", (), "input_text")[0], "ask")


class Languages(unittest.TestCase):
    def test_text_only(self):
        for lab in ("What languages do you speak fluently?", "Languages spoken", "Which languages do you speak?",
                    "List any languages you are fluent in", "Languages (fluency)", "Language proficiency"):
            self.assertEqual(run(lab), ("auto", "English, Spanish"), lab)
        for lab in ("Which programming languages are you fluent in?", "Coding languages you are proficient in",
                    "In which language would you like to interview?", "Software languages (fluent)",
                    "Computer languages you speak fluently", "What languages do you write code in fluently?"):
            self.assertEqual(run(lab)[0], "ask", lab)
        self.assertEqual(run("Do you speak Spanish fluently?", YN)[0], "ask")
        self.assertEqual(run("What languages do you speak fluently?", ["English", "Spanish"])[0], "ask")


class EmploymentGap(unittest.TestCase):
    def test_text(self):
        for lab in ("Please explain any gaps in your employment history.", "Gaps in work history", "Employment gaps",
                    "Account for any gaps between jobs"):
            self.assertEqual(run(lab, (), "textarea"), ("auto", "GAP-TEXT"), lab)
        self.assertEqual(run("Do you have any gaps in employment?", YN)[0], "ask")
        self.assertEqual(run("Describe any gap longer than 6 months", (), "textarea")[0], "essay")    # no employment word: an essay


class AppliedBefore(unittest.TestCase):
    def test_from_the_record(self):
        for lab in ("Have you previously applied to Acme?", "Have you ever applied to Acme?", "Have you applied to Acme before?",
                    "Have you already submitted an application to Acme?", "Have you applied at Acme in the past?",
                    "Have you submitted an application to Acme?"):
            self.assertEqual(run(lab, YN)[0], "ask", lab)                     # nothing on record: the user's call
            self.assertEqual(run(lab, YN, rules=NOUNK), ("auto", "No"), lab)   # once the user says No is safe
            self.assertEqual(run(lab, YN, prior=PRIOR), ("auto", "Yes"), lab)
        self.assertEqual(run("Have you previously applied to Acme?", (), "input_text", prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(run("Have you previously applied to Acme?", (), "input_text", rules=NOUNK), ("auto", "No"))
        self.assertEqual(run("Have you previously applied?", ["Yes, within 6 months", "No, never"], rules=NOUNK), ("auto", "No, never"))
        self.assertEqual(run("Have you previously applied?", ["Yes, within 6 months", "No, never"], prior=PRIOR),
                         ("auto", "Yes, within 6 months"))

    def test_asks(self):
        for lab in ("Have you ever applied to Acme or any of its subsidiaries?", "Have you applied to any Acme affiliate before?",
                    "Previously applied to our parent company?", "Have you applied to a sister company?",
                    "Have you applied to the Acme family of companies?", "Have you applied to any of our brands before?"):
            self.assertEqual(run(lab, YN, prior=PRIOR)[0], "ask", lab)
        self.assertEqual(run("Have you previously applied to us?", YN, company="")[0], "ask")
        self.assertEqual(run("Have you previously applied?", ["Maybe", "Unsure"], prior=PRIOR)[0], "ask")

        def boom(c, exclude=None):
            raise OSError("no record")
        with mock.patch.object(fr, "load_rules", lambda *a, **k: D), mock.patch.object(same_company, "earlier", boom):
            fr.set_job("Springfield, IL", rules=D)
            f = {"name": "q", "label": "Have you previously applied?", "type": "multi_value_single_select", "required": True,
                 "options": YN, "group": ""}
            self.assertEqual(fr.decide(f, D["rules"], "Acme", False)[0], "ask")

    def test_worked_for_or_applied(self):
        self.assertEqual(run("Have you ever worked for or applied to Acme?", YN, prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(run("Have you ever worked for or applied to Acme?", YN, src=True)[1:], ("No", "worked-before"))   # falls through
        self.assertEqual(run("Have you applied or interviewed with Acme before?", YN, prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(run("Have you applied to, or been employed by, Acme?", YN, prior=PRIOR), ("auto", "Yes"))
        # a worked-only question is not the record's to answer
        self.assertEqual(run("Have you previously worked at Acme?", YN, prior=PRIOR, src=True)[2], "worked-before")
        self.assertEqual(run("Were you employed by Acme, and have you applied before?", YN, prior=PRIOR)[1], "Yes")


class AIScreening(unittest.TestCase):
    """A data-processing consent from the profile; kind consent until now. Never an 'AI used?' question."""

    def test_opt_in(self):
        cases = [("Do you consent to an AI-assisted screening of your application?", YN, "Yes"),
                 ("AI-based applicant screening notice", ["Opt In", "Opt Out"], "Opt In"),
                 ("AI-based applicant screening notice", ["Opt Out", "Opt-in"], "Opt-in"),
                 ("Optional: continue with or without my application involving artificial intelligence",
                  ["Continue without AI", "Continue with AI"], "Continue with AI"),
                 ("Please confirm whether AI tools may review and match your application",
                  ["No, I do not consent", "Yes, I consent"], "Yes, I consent"),
                 ("We use automated decision tools. Do you consent?", ["I do not consent", "I consent"], "I consent"),
                 ("Your application may be reviewed using artificial intelligence. Consent?", ["Decline", "Yes"], "Yes"),
                 ("Automated resume screening consent", ["Don't agree", "Yes"], "Yes")]
        for lab, opts, want in cases:
            self.assertEqual(run(lab, opts), ("auto", want), lab)

    def test_not_the_ai_use_question(self):
        for lab in ("Did you use AI to write or review this application?", "Have you used AI tools to prepare your resume?",
                    "Was this application generated with AI?", "Did AI help you with this assessment?",
                    "AI review of your use of AI tools", "Do you have experience with AI evaluation?",
                    "Years of experience building AI review tools?", "Are you familiar with AI evaluation?",
                    "Rate your skill with AI review tooling", "Proficiency in AI evaluation", "Have you worked on AI review systems?",
                    "Is AI screening something you built?", "AI screening: wrote any evaluators?", "AI screening: written evals?",
                    "Writing AI review rubrics?", "Preparing AI screening data?"):
            self.assertNotEqual(run(lab, YN), ("auto", "Yes"), lab)
        self.assertNotEqual(run("AI-based applicant screening notice", ["Opt Out", "No"])[0], "auto")    # no opt-in option


class OtherWordings(unittest.TestCase):
    """essay prompts about other gaps, exemption reasons the rule's avoid drops,
    position-level and time-window questions."""

    def test_gap_only_for_employment(self):
        for lab in ("Describe a time you identified gaps in test coverage and how you closed them",
                    "Explain how you would address skill gaps on your team", "Account for any gaps in our product roadmap you see",
                    "Describe the gaps you see between our product and competitors", "Explain a knowledge gap you closed at work",
                    "Describe a gap in the market for our work", "Explain process gaps in your career so far"):
            self.assertEqual(run(lab, (), "textarea")[0], "essay", lab)
        for lab in ("Please explain any gaps of more than 3 months in your work history", "If you have a gap in your résumé, please explain",
                    "If you have a gap in your resume, please explain", "Explain any gap between jobs", "Career gaps", "Job gaps",
                    "Gaps in your career?", "Explain the gap on your resume", "Describe any gap between roles",
                    "Explain gaps between positions", "Gaps of employment", "Gaps within your work history", "Gap on my resume"):
            self.assertEqual(run(lab, (), "textarea"), ("auto", "GAP-TEXT"), lab)

    def test_exemption_reasons(self):
        for opts in (["Yes, issued", "No", "N/A - student permit"], ["Yes", "No", "Not required (temporary badge)"],
                     ["Yes", "No", "Exempt: visitor"], ["Yes", "No", "N/A (temporary staff)"],
                     ["Yes", "No", "Not applicable - I am a student"]):
            self.assertEqual(run(PERMIT, opts)[0], "ask", opts)
        # the avoid's lookahead lets a waiver or another reason through
        for na in ("N/A (student, waiver on file)", "Not required (waiver on file)", "N/A - other reason",
                   "Exempt - other reason, temporary"):
            self.assertEqual(run(PERMIT, ["Yes", "No", na]), ("auto", na), na)

    def test_position_and_window(self):
        for lab in ("Have you applied for this position before?", "Have you applied for this role before?",
                    "Have you applied to this requisition previously?", "Have you applied for the same job before?",
                    "Have you previously applied to this opening?", "Have you applied for this posting before?",
                    "Have you ever applied for this opportunity?", "Have you applied for this req before?"):
            self.assertEqual(run(lab, YN, prior=PRIOR)[0], "ask", lab)
            self.assertEqual(run(lab, YN, rules=NOUNK), ("auto", "No"), lab)          # nothing at the company at all
        p = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": "2099-12-01"}]
        cases = (("Have you applied to Acme in the last 12 months?", "Yes"), ("Have you applied to Acme in the last 7 days?", "No"),
                 ("Have you applied to Acme within the past 2 weeks?", "Yes"), ("Have you applied to Acme within the past one week?", "No"),
                 ("Have you applied to Acme during the previous six months?", "Yes"), ("Have you applied to Acme in the past 1 year?", "Yes"),
                 ("Have you applied to Acme in the past twelve months?", "Yes"), ("Have you applied to Acme in the last 10 days?", "No"),
                 ("Have you applied to Acme within the past 3 months?", "Yes"))
        for lab, want in cases:
            with mock.patch.object(fr, "set_job", lambda *a, **k: fr.JOB.update(location="Springfield, IL", today="2099-12-13")):
                got = run(lab, YN, prior=p, rules=NOUNK)
            self.assertEqual(got, ("auto", want), lab)
        with mock.patch.object(fr, "set_job", lambda *a, **k: fr.JOB.update(location="Springfield, IL", today="2099-12-13")):
            self.assertEqual(run("Have you applied to Acme in the last while?", YN, prior=p)[0], "ask")
            self.assertEqual(run("Have you applied to Acme within the past year?", YN, prior=p), ("auto", "Yes"))
            self.assertEqual(run("Have you applied to Acme within the last week?", YN, prior=p)[0], "ask")   # Dec 1: none inside, unknown before
            old = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": "2099-11-01"}]
            self.assertEqual(run("Have you applied to Acme within the last month?", YN, prior=old, rules=NOUNK), ("auto", "No"))
            self.assertEqual(run("Have you applied to Acme within the last day?", YN, prior=old, rules=NOUNK), ("auto", "No"))
            self.assertEqual(run("Have you applied to Acme in the past?", YN, prior=old), ("auto", "Yes"))   # no window
            self.assertEqual(run("Have you applied to Acme in the past, ever?", YN, prior=old), ("auto", "Yes"))
            undated = [{"file": "a.md", "title": "SWE", "status": "submitted", "applied": ""}]
            self.assertEqual(run("Have you applied to Acme in the last 7 days?", YN, prior=undated), ("auto", "Yes"))


def P(date="2099-12-01", file="a.md"):
    return [{"file": file, "title": "SWE", "status": "submitted", "applied": date}]


def r(label, opts=YN, typ="input_text", company="Acme", rules=D, prior=None, today="2099-12-13", src=False, earlier=None):
    prior = P() if prior is None else prior
    with mock.patch.object(fr, "load_rules", lambda *a, **k: rules), \
         mock.patch.object(same_company, "earlier", earlier or (lambda c, exclude=None: list(prior))):
        fr.set_job("Springfield, IL", today=today, rules=rules)
        out = fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select" if opts else typ,
                         "required": True, "options": list(opts), "group": ""}, rules["rules"], company, False)
        return out if src else out[:2]


class AppliedWindows(unittest.TestCase):
    """each guard, word and number in _applied_before_answer decides alone."""

    def test_guards(self):
        self.assertEqual(r("Have you previously applied to us?", company="", prior=[], rules=NOUNK)[0], "ask")
        self.assertEqual(r("Have you previously applied to Example Corp?", company="Example Corp"), ("auto", "Yes"))
        self.assertEqual(r("Have you previously applied to any Acme brand?")[0], "ask")
        self.assertEqual(r("Have you previously applied to Acme or its Subsidiaries?")[0], "ask")

        def boom(c, exclude=None):
            raise OSError("no record")
        self.assertEqual(r("Have you previously applied?", rules=NOUNK, earlier=boom)[0], "ask")
        honour = lambda c, exclude=None: [x for x in P(file="a.md") if x["file"] != exclude]
        with mock.patch.dict(fr.JOB, {"path": "a.md"}):
            with mock.patch.object(fr, "set_job", lambda *a, **k: fr.JOB.update(location="Springfield, IL", today="2099-12-13")):
                self.assertEqual(r("Have you previously applied?", rules=NOUNK, earlier=honour), ("auto", "No"))

    def test_option_match(self):
        self.assertEqual(r("Have you previously applied?", ["Not that I recall", "No", "Yes"], prior=[], rules=NOUNK), ("auto", "No"))
        self.assertEqual(r("Have you previously applied?", ["No, but yes to future roles", "Yes"]), ("auto", "Yes"))
        self.assertEqual(r("Have you previously applied?", [" Yes", " No"]), ("auto", " Yes"))
        self.assertEqual(r("Have you previously applied?", ["yes", "no"]), ("auto", "yes"))

    def test_position(self):
        self.assertEqual(r("Have you applied for same role before?")[0], "ask")
        self.assertEqual(r("Have you applied through this jobs portal before?"), ("auto", "Yes"))
        self.assertEqual(r("Have you applied for This Position before?")[0], "ask")
        self.assertEqual(r("Have you applied for this position in the last 7 days?", rules=NOUNK), ("auto", "No"))

    def test_window_words(self):
        for lab in ("Have you applied to Acme during the past 7 days?", "Have you applied to Acme within past 7 days?",
                    "Have you applied to Acme in the previous 7 days?"):
            self.assertEqual(r(lab, rules=NOUNK), ("auto", "No"), lab)
        for lab in ("Have you applied to Acme in the past", "Have you applied to Acme in the past.",
                    "Have you applied to Acme in the past; if so, when?", "Have you applied to Acme (in the past)?"):
            self.assertEqual(r(lab), ("auto", "Yes"), lab)

    def test_window_numbers(self):
        cases = [("in the last two weeks", "2099-12-01", "Yes"), ("in the last three days", "2099-12-01", "No"),
                 ("in the last eighteen months", "2099-12-01", "Yes"), ("in the last twenty-four months", "2099-12-01", "Yes"),
                 ("in the last 1 day", "2099-12-01", "No"), ("in the past 1 month", "2099-12-01", "Yes"),
                 ("within the previous month", "2099-12-01", "Yes"), ("within the last week", "2099-12-10", "Yes"),
                 ("within the past 2 weeks", "2099-11-30", "Yes"), ("within the past 2 weeks", "2099-11-28", "No"),
                 ("within the past week", "2099-12-06", "Yes"), ("within the past week", "2099-12-05", "No"),
                 ("within the last day", "2099-12-12", "Yes"), ("within the last day", "2099-12-11", "No"),
                 ("in the last 3 months", "2099-09-14", "Yes"), ("in the last 3 months", "2099-09-09", "No"),
                 ("within the past month", "2099-11-13", "Yes"), ("within the past month", "2099-11-12", "No"),
                 ("within the past 1 year", "2098-12-16", "Yes"), ("within the past 1 year", "2098-12-10", "No"),
                 ("within the past year", "2098-12-16", "Yes"), ("within the past year", "2098-12-10", "No"),
                 ("within the past two weeks", "2099-12-03", "Yes"), ("in the past Six months", "2099-11-03", "Yes"),
                 ("in the last 12 Months", "2099-11-20", "Yes"), ("in the last 12 MONTHS", "2099-11-20", "Yes"),
                 ("in the last 12 days", "2099-12-01", "Yes")]
        for w, date, want in cases:
            lab = "Have you applied to Acme %s?" % w
            self.assertEqual(r(lab, prior=P(date), rules=NOUNK), ("auto", want), (lab, date))

    def test_window_branches(self):
        self.assertEqual(r("Have you applied to Acme in the last while?", prior=[], rules=NOUNK), ("auto", "No"))
        self.assertEqual(r("Have you applied to Acme in the last while?", rules=NOUNK)[0], "ask")
        self.assertEqual(r("Have you applied to Acme within the past 2 weeks?", rules=NOUNK, today="2099-12-30"), ("auto", "No"))


class RuleWordings(unittest.TestCase):
    """each regex alternative of the mirrored rules decides a case alone."""

    def test_combined(self):
        for lab in ("Have you worked for/applied to Acme?", "Have you worked for or interviewed with Acme?",
                    "Have you applied to/worked at Acme?", "Have you applied and worked at Acme?",
                    "Have you applied to Acme or worked there?", "Have you applied to Acme or are you employed there?"):
            self.assertEqual(r(lab), ("auto", "Yes"), lab)

    def test_travel(self):
        for opts in (["0-25%", "26-100%"], ["10-25%", "26%+"], ["15-25%", "26-50%"], ["16-25%", "Over 25%"], ["11-25%", "26%+"],
                     ["5\u201425%", "26%+"]):
            self.assertEqual(r("What percentage of travel are you comfortable with?", opts), ("auto", opts[0]), opts)

    def test_certification(self):
        for lab in ("Forklift certified?", "Forklift license on file?", "Certification: forklift?", "License type: forklift",
                    "Do you hold a forklift operator certificate?"):
            self.assertEqual(r(lab), ("auto", "No"), lab)
        for lab in ("Forklift license: willing to train?", "Certification for forklift: plan to renew?"):
            self.assertNotEqual(r(lab, src=True)[2], src_of("forklift"), lab)
        self.assertEqual(r("Forklift certification held", ()), ("auto", "No"))

    def test_clearance(self):
        for lab in ("Do you have a DoD clearance?", "Do you have a Secret clearance?", "Government clearance level?",
                    "Federal clearance held?", "Do you have an active clearance?", "Current clearance held?", "Clearance level (DoD)?",
                    "Clearance: Secret or above?", "Clearance granted by a government agency?", "Clearance granted by a federal agency?"):
            self.assertEqual(r(lab), ("auto", "No"), lab)
        for lab in ("Security clearance background investigation completed?", "Security clearance background check completed?",
                    "Security clearance credit history review: any issues?", "Security clearance drug test passed?"):
            self.assertNotEqual(r(lab, src=True)[2], src_of("security clearance"), lab)

    def test_exemption(self):
        for x in ("N/A - waiver, temporary", "Exempt - waiver on file", "N/A - other reason, student", "Not required"):
            self.assertEqual(r(PERMIT, ["Yes", "No", x]), ("auto", x), x)
        for x in ("N/A (student)", "Exempt - temporary", "N/A - visitor pass"):
            self.assertEqual(r(PERMIT, ["Yes", "No", x])[0], "ask", x)

    def test_languages(self):
        for lab in ("Languages you speak", "Fluent languages", "Do you speak other languages?", "Fluent in which languages?",
                    "Fluency in other languages"):
            self.assertEqual(r(lab, ()), ("auto", "English, Spanish"), lab)
        for lab in ("Languages you code in fluently", "Languages you speak fluently for the interview"):
            self.assertEqual(r(lab, ())[0], "ask", lab)

    def test_gap(self):
        for lab in ("Gaps in work", "Gaps of work", "Gaps within work", "Gap on the job", "Gaps in your work", "Gap in my work",
                    "Gap in the work", "Gaps in job history", "Work gaps", "Explain any gap longer than 3 months in employment",
                    "Explain any gap longer than 3 months in your career", "Explain any gap longer than 3 months on your résumé",
                    "Employment history: any gaps?", "Work history: any gaps?", "Career: any gaps?", "Résumé: any gaps?"):
            self.assertEqual(r(lab, (), "textarea"), ("auto", "GAP-TEXT"), lab)
        for w in ("skill", "test", "coverage", "product", "roadmap", "competitor", "knowledge", "team", "market", "process"):
            lab = "Describe %s gaps in your career" % w
            self.assertEqual(r(lab, (), "textarea")[0], "essay", lab)

    def test_applied_q_and_not(self):
        for lab in ("Ever applied to Acme?", "Already applied to Acme?", "Applied to Acme before?", "Applied at Acme before?",
                    "Applied with Acme previously?", "Applied for a role at Acme before?", "Applied to Acme previously?",
                    "Applied to Acme in the past?"):
            self.assertEqual(r(lab), ("auto", "Yes"), lab)
        for lab in ("Have you ever applied to Acme or were you ever previously employed there?",
                    "Have you ever applied to Acme or been an employee?", "Have you ever applied to or interned at Acme?",
                    "Have you ever applied to Acme or been a contractor there?"):
            self.assertEqual(r(lab)[0], "ask", lab)

    def test_ai_screening(self):
        for lab in ("Artificial intelligence screening notice", "AI review notice", "AI evaluation notice", "AI matching notice",
                    "AI assessment notice", "Automated application screening", "Automated review notice",
                    "Applications are screened by automated tools", "Applications are evaluated by AI", "Applications are assessed by AI",
                    "Applications are screened by AI", "Applications are screened with AI", "Applications are screened through AI",
                    "Continue with or without my application involving AI"):
            self.assertEqual(r(lab, ["Opt In", "Opt Out"]), ("auto", "Opt In"), lab)
        for lab in ("Did you use AI screening?", "AI screening: used it before?", "AI screening of generated content",
                    "AI screening: write a note?", "AI screening: did you build one?", "AI screening (years)?"):
            self.assertNotEqual(r(lab), ("auto", "Yes"), lab)
        lab = "AI-based applicant screening notice"
        for opts, want in ((["Yes, but opt out of AI matching", "Yes, I consent"], "Yes, I consent"),
                           (["Continue with review, without AI", "Continue with AI"], "Continue with AI"),
                           (["Yes, do not use AI", "Yes"], "Yes"), (["Yes, don't use AI", "Yes"], "Yes"),
                           (["Opt in to declining AI review", "Opt In"], "Opt In"), (["Yes, no AI", "Yes"], "Yes")):
            self.assertEqual(r(lab, opts), ("auto", want), opts)

    def test_rule_order(self):
        self.assertEqual(r("Have you worked in AI-assisted screening?"), ("auto", "No"))
        self.assertEqual(r("Are you willing to relocate?", ["Midwest", "Yes, with a company-paid move"]),
                         ("auto", "Yes, with a company-paid move"))
        self.assertEqual(r("Have you previously applied for a security clearance?"), ("auto", "No"))


class ProfileFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_form_rules_applied_gpa import FORMER
        extras = [FORMER, {"q": "relocation assistance|convicted", "a": ["^No"]},
                  {"q": "willing to travel", "a": ["^Yes"]}]
        cls.R = fixture_rules(dict(NOUNK, rules=extras + NOUNK["rules"]))

    def real(self, *a, **k):
        return run(*a, rules=self.R, **k)

    def test_new_rules_answer(self):
        self.assertEqual(self.real("Which locations are you willing to relocate to?", ["Local", "Midwest"]), ("auto", "Midwest"))
        exp = ["Yes, if I cover the cost", "Yes, with a company-paid move", "No"]
        self.assertEqual(self.real("Are you willing to relocate?", exp)[1], exp[1])
        self.assertEqual(self.real("Will you require relocation assistance?", YN), ("auto", "No"))      # unchanged
        self.assertEqual(self.real("What percentage of travel are you comfortable with?", ["0-25%", "26-50%"]), ("auto", "0-25%"))
        self.assertEqual(self.real("Are you willing to travel for this role?", YN), ("auto", "Yes"))    # unchanged
        self.assertEqual(self.real("Do you hold a forklift certification?", YN), ("auto", "No"))
        self.assertEqual(self.real("Do you hold an active Secret clearance?", YN), ("auto", "No"))
        self.assertEqual(self.real(PERMIT, ["Yes", "No", "Not applicable"]), ("auto", "Not applicable"))
        self.assertEqual(self.real("What languages do you speak fluently?"), ("auto", "English, Spanish"))
        k, a = self.real("Please explain any gaps in your employment history.", (), "textarea")
        self.assertEqual(k, "auto")
        self.assertEqual(a, "GAP-TEXT")
        self.assertEqual(self.real("Have you previously applied to Acme?", YN), ("auto", "No"))
        self.assertEqual(self.real("Have you previously applied to Acme?", YN, prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(self.real("Have you ever worked for or applied to Acme?", YN, prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(self.real("AI-based applicant screening notice", ["Opt In", "Opt Out"]), ("auto", "Opt In"))
        self.assertEqual(self.real("Did you use AI to write this application?", YN)[0], "ask")

    def test_existing_answers_unchanged(self):
        self.assertEqual(self.real("Have you previously applied to Example Corp?", YN, company="Example Corp", prior=PRIOR), ("auto", "Yes"))
        self.assertEqual(self.real("Have you ever worked for or applied to Globex Corp?", YN, company="Globex Corp")[0], "ask")
        self.assertEqual(self.real("Have you previously worked at Acme?", YN, prior=PRIOR), ("auto", "No"))
        self.assertEqual(self.real("Have you ever been convicted of a crime?", YN), ("auto", "No"))

    def test_mirror_matches_the_file(self):
        mine = [r for r in self.R["rules"] if "test fixture" in r.get("src", "")]
        self.assertEqual(len(mine), len(NEW))
        for a, b in zip(mine, NEW):
            # no_when_unknown and its src note are set separately (test_form_rules_applied_gpa)
            a = {k: v for k, v in a.items() if k not in ("text", "no_when_unknown")}
            a["src"] = a["src"].split("; no application on record = No")[0]
            self.assertEqual(a, {k: v for k, v in b.items() if k != "text"})


if __name__ == "__main__":
    unittest.main()
