"""The work-authorization explanation box gets the profile's sentence, not "No"; residence questions are answered
only from the profile location; skill-specific years never fall to the total-experience rule. Fixture rules are made
up; ProfileFile uses temporary rules."""
import os
import sys
import unittest
from profile_fixture import SAMPLE, fixture_rules, settings_with
from unittest import mock

TK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TK not in sys.path:
    sys.path.insert(0, TK)
import form_rules as fr  # noqa: E402

SENTENCE = "I am authorized to work in the United States and do not require visa sponsorship."
EXPLAIN = {"q": r"(explain|describe|elaborate|details|tell us)\b.{0,60}\byour (current )?(work authori[sz]ation|employment authori[sz]ation|"
                r"work (status|permit|eligibility)|immigration|visa|sponsorship)( status)?|what (type of |kind of )?sponsorship (you|do you)"
                r"|(work authori[sz]ation|sponsorship|immigration status|visa status)\s*(details|explanation)"
                r"|(sponsor\w*|work authori[sz]ation|visa status|immigration status)\b.{0,60}\b(explain|describe|elaborate)",
           "not": r"experience (with|in|using)|project|job search|verification|e-?verify|\bi-?9\b|processing",
           "text": SENTENCE, "src": "explain"}
SPONSOR = {"q": "sponsor", "a": ["^No\\b"], "text": "No", "src": "sponsor"}
RESIDENCE = {"q": "(located|based|living|residing|live|reside) (in|within|near)",
             "a": ["^no\\b.{0,25}(but|,|;).{0,40}(willing|open) to (relocate|move)"], "onsite": "ask", "src": "residence"}
US_RESIDENCE = {"q": "reside in the (united states|u\\.?s\\.?)", "a": ["^Yes\\b"], "text": "Yes", "src": "us residence"}
GENERIC = {"q": "years of (professional |relevant |industry |work )?experience|how many years|at least \\d+\\+? years",
           "years": 4, "generic": True, "src": "generic"}
PYTHON = {"q": "python.{0,40}\\b(years?|yrs)\\b|\\b(years?|yrs)\\b.{0,60}python", "years": 7,
          "not": "professional|work(ing)? experience|\\bwork\\b|industry|production", "src": "python"}


def sk(x):
    return r"(experience (do you have )?(with|in|using) (%s))|(%s).{0,30}\b(years?|yrs)\b|\b(years?|yrs)\b.{0,50}(%s)" % (x, x, x)


# the generic rule comes FIRST, so a skill answer below proves the generic skip
RULES = [EXPLAIN, SPONSOR, RESIDENCE, US_RESIDENCE, dict(PYTHON, skill=True), GENERIC,
         {"q": sk(r"\bgcp\b|google cloud"), "years": 2, "skill": True, "src": "gcp"},
         {"q": sk(r"\breact\b(?!\s*native)"), "years_range": [1, 2], "skill": True, "src": "react"},
         {"q": sk(r"docker"), "years_since": "2098-06-01", "skill": True, "src": "docker"}]
D = {"rules": RULES, "profile": dict(SAMPLE["profile"]), "address": dict(SAMPLE["address"])}
YN = ["Yes", "No"]
REACT_SCALE = ["None", "1-2 years", "2-3 years", "3-4 years", "4+ years"]
LATER = "2100-05-01"      # 1.9 years after the docker rule's start date


def run(label, typ="input_text", opts=(), loc="Springfield, IL (Hybrid)", today="2098-12-12", rules=D):
    with mock.patch.object(fr, "load_rules", lambda *a, **k: rules):
        fr.set_job(loc, today=today, rules=rules)
        try:
            return fr.decide({"name": "q1", "label": label, "type": "multi_value_single_select" if opts else typ,
                              "required": True, "options": list(opts)}, rules["rules"], "X", False)[:2]
        finally:
            fr.set_job("", rules=rules)


class ExplanationBox(unittest.TestCase):
    def test_textarea_gets_sentence(self):
        for lab in ("Describe your visa situation and any sponsorship support you expect to need",
                    "Please explain your current work authorization status and any sponsorship you will need",
                    "If you will require sponsorship, please describe", "Work authorization details"):
            self.assertEqual(run(lab, "textarea"), ("auto", SENTENCE), lab)

    def test_other_status_questions_not_answered(self):
        for lab in ("Please describe the current status of your project", "Describe your current status in your job search",
                    "Tell us about your experience with visa processing systems", "Describe your work experience",
                    "Describe your experience with work authorization verification software (I-9, E-Verify)"):
            self.assertNotEqual(run(lab, "textarea")[1], SENTENCE, lab)

    def test_not_list_excludes(self):
        # matched by the question pattern, stopped only by the rule's "not" list
        for lab in ("Please describe your visa processing experience", "Describe your immigration project",
                    "Describe your work authorization verification steps"):
            self.assertTrue(__import__("re").search(EXPLAIN["q"], lab, 2), lab)
            self.assertNotEqual(run(lab, "textarea")[1], SENTENCE, lab)

    def test_more_status_wordings(self):
        for lab in ("Please describe your visa status", "Immigration status details", "Sponsorship details (if applicable)",
                    "Will you require sponsorship? If yes, please explain"):
            self.assertEqual(run(lab, "textarea"), ("auto", SENTENCE), lab)

    def test_yes_no_sponsorship_still_no(self):
        self.assertEqual(run("Will you require sponsorship? If yes, please explain", opts=YN), ("auto", "No"))
        self.assertEqual(run("Will you now or in the future require visa sponsorship?"), ("auto", "No"))


class ResidenceOnSite(unittest.TestCase):
    RES = ["Yes", "No, but I am willing to relocate", "No"]

    def test_other_city_always_asks(self):
        # the profile lives in Springfield: "located in Chicago?" is the user's call whatever the job's location
        for loc in ("San Francisco Bay Area (On-site)", "Atlanta, GA (Hybrid)", "Denver, CO (On-site)", "Atlanta, GA",
                    "Remote, US", "", "United States", "United States (Hybrid)"):
            self.assertEqual(run("Are you located in Chicago?", opts=self.RES, loc=loc)[0], "ask", loc)

    def test_profile_location_answers_yes(self):
        for loc in ("Denver, CO (On-site)", "Remote, US", ""):
            self.assertEqual(run("Are you based in Springfield?", opts=self.RES, loc=loc), ("auto", "Yes"), loc)
            self.assertEqual(run("Do you currently reside in United States?", opts=YN, loc=loc), ("auto", "Yes"), loc)

    def test_profile_country_with_article(self):
        self.assertEqual(run("Do you currently reside in the United States?", opts=YN, loc="Remote, US"), ("auto", "Yes"))


class SkillYears(unittest.TestCase):
    def test_generic_skips_named_tools(self):
        for lab in ("Do you have at least 3 years of C# experience?", "How many years of Go experience do you have?",
                    "How many years of Rust experience?", "Years of experience in Kotlin", "How many years of Java experience?"):
            self.assertEqual(run(lab, "input_number")[0], "ask", lab)
        self.assertEqual(run("Do you have at least 3 years of C# experience?", opts=YN)[0], "ask")

    def test_generic_still_answers_general_and_domain_years(self):
        self.assertEqual(run("How many years of professional experience do you have?", "input_number"), ("auto", "4"))
        self.assertEqual(run("Do you have at least 2 years of data engineering experience?", opts=YN), ("auto", "Yes"))
        # plain Python years come from the Python rule; professional Python is a tool question like any other
        # (settings.json python_years_from_total is off by default): no rule answers it
        self.assertEqual(run("How many years of Python experience do you have?", "input_number"), ("auto", "7"))
        self.assertEqual(run("How many years of professional Python experience do you have?", "input_number"), ("ask", None))

    def test_python_years_from_total_setting(self):
        # opt-in: the total professional years answer a Python years question the Python rule does not
        with settings_with(python_years_from_total=True):
            self.assertEqual(run("How many years of professional Python experience do you have?", "input_number"),
                             ("auto", "4"))
            self.assertEqual(run("How many years of Python experience do you have?", "input_number"), ("auto", "7"))
            self.assertFalse(fr._names_a_tool("Years of Python experience"))
            self.assertTrue(fr._names_a_tool("Years of Java experience"))      # other tools stay tools
        with settings_with(python_years_from_total=False):
            self.assertTrue(fr._names_a_tool("Years of Python experience"))
        self.assertTrue(fr._names_a_tool("Years of Python experience"))          # unset: off

    def test_field_and_tool_lists_get_standing_years(self):
        self.assertEqual(run("How many years of full-stack development experience (React, Node.js)?", "input_number"), ("auto", "4"))
        self.assertEqual(run("How many years of backend experience (Node, Python, Go)?", "input_number"), ("auto", "4"))
        self.assertEqual(run("How many years of software development experience do you have (any language: Java, Python, C++)?",
                             "input_number"), ("auto", "4"))
        self.assertEqual(run("Go ahead and round up: how many years of experience do you have?", "input_number"), ("auto", "4"))
        # two tools and no field: the user's call, never the first tool's years
        self.assertEqual(run("How many years of Python and SQL experience?", "input_number")[0], "ask")
        self.assertEqual(run("How many years of Node.js and AWS experience?", "input_number")[0], "ask")
        # a field with one tool as its subject, not as an example: the tool's question
        self.assertEqual(run("Years of software engineering experience in Rust", "input_number")[0], "ask")
        self.assertEqual(run("How many years of backend experience (e.g. Rust)?", "input_number"), ("auto", "4"))
        self.assertEqual(run("Years of experience with GCP", "input_number"), ("auto", "2"))

    def test_field_with_one_tool_as_subject_asks(self):
        # a field whose subject is one tool: neither the standing years nor the tool's own years
        self.assertEqual(run("How many years of backend experience with GCP?", "input_number")[0], "ask")

    def test_field_with_two_tools_and_no_marker(self):
        self.assertEqual(run("How many years of backend experience in Node.js and Python?", "input_number"), ("auto", "4"))

    def test_each_field_word(self):
        for lab in ("How many years of front-end experience (e.g. React)?",
                    "How many years of software engineering experience (Java)?",
                    "How many years of experience in programming languages, e.g. Java?",
                    "How many years of experience writing code in any language (Java)?",
                    "How many years of full-stack experience (Java)?",
                    "How many years of back-end experience (Java)?",
                    "How many years of software development experience (Java)?"):
            self.assertEqual(run(lab, "input_number"), ("auto", "4"), lab)

    def test_each_example_marker(self):
        for lab in ("How many years of backend experience (Java)?", "How many years of backend experience, e.g. Java?",
                    "How many years of backend experience such as Java?", "How many years of backend experience including Java?",
                    "How many years of backend experience, like Java?"):
            self.assertEqual(run(lab, "input_number"), ("auto", "4"), lab)

    def test_synonyms_count_once(self):
        self.assertEqual(run("How many years of work experience do you have with Google Cloud (GCP)?", "input_number"),
                         ("auto", "2"))
        self.assertEqual(run("Years of experience with GCP (Google Cloud)", "input_number"), ("auto", "2"))
        self.assertEqual(fr._tools_named("Kubernetes (k8s) and Google Cloud (GCP)"), {"kubernetes", "gcp"})
        for lab, want in (("PyTorch (torch)", {"pytorch"}), ("Go (Golang)", {"go"}), ("C# / .NET", {"c#"}),
                          ("Hugging Face (huggingface)", {"huggingface"}), ("Next.js (nextjs)", {"next.js"}),
                          ("Node.js / Node / nodejs", {"node"}), ("AWS (Amazon Web Services)", {"aws"})):
            self.assertEqual(fr._tools_named(lab), want, lab)

    def test_aws_services_are_their_own_tools(self):
        # an AWS service is its own tool: never the AWS years
        for svc in ("Bedrock", "SageMaker", "Lambda"):
            self.assertEqual(len(fr._tools_named("AWS %s" % svc)), 2, svc)
            self.assertEqual(run("How many years of experience do you have with AWS %s?" % svc, "input_number")[0], "ask", svc)
        self.assertEqual(len(fr._tools_named("MongoDB and DynamoDB")), 2)
        # the same for a GCP service: the GCP rule matches the label but does not answer it
        self.assertEqual(len(fr._tools_named("GCP BigQuery")), 2)
        self.assertEqual(run("How many years of experience do you have with GCP BigQuery?", "input_number")[0], "ask")

    def test_any_language_marker(self):
        # one tool, no other marker: "any language" alone makes it a field question
        self.assertEqual(run("How many years of programming experience in any language, preferably Java?", "input_number"),
                         ("auto", "4"))

    def test_react_native_is_not_react(self):
        self.assertEqual(run("Years of React Native experience", opts=REACT_SCALE)[0], "ask")

    def test_skill_rule_wins_over_generic(self):
        self.assertEqual(run("How many years of GCP experience do you have?", "input_number"), ("auto", "2"))

    def test_tool_regex_edges(self):
        self.assertFalse(fr.TOOL_YEARS_RX.search("Do you go above and beyond? How many years of experience?"))
        self.assertTrue(fr.TOOL_YEARS_RX.search("Years of JavaScript experience"))
        self.assertFalse(fr.TOOL_YEARS_RX.search("Years of Python experience"))
        self.assertTrue(fr.TOOL_YEARS_RX.search("Years of Kafka experience"))

    def test_years_since_docker(self):
        self.assertEqual(run("How many years of Docker experience do you have?", "input_number", today=LATER), ("auto", "1"))
        self.assertEqual(run("Years of Docker experience", today=LATER), ("auto", "1.9"))
        self.assertEqual(run("Do you have 2+ years of Docker experience?", opts=YN, today=LATER), ("auto", "No"))
        self.assertEqual(run("Do you have at least 1 year of Docker experience?", opts=YN, today=LATER), ("auto", "Yes"))
        self.assertEqual(run("Years of Docker experience", opts=["Less than 1 year", "1-2 years", "3+ years"], today=LATER),
                         ("auto", "1-2 years"))
        self.assertEqual(run("How many years of Docker experience do you have?", "input_number",
                             today="2100-06-01"), ("auto", "2"))
        self.assertEqual(run("How many years of Docker experience do you have?", "input_number",
                             today="2100-05-30"), ("auto", "1"))
        # a text box whose label asks for a whole number gets whole years too
        self.assertEqual(run("Years of Docker experience (whole numbers only)", today=LATER), ("auto", "1"))

    def test_years_range_react(self):
        self.assertEqual(run("How many years of React experience?", opts=REACT_SCALE), ("auto", "1-2 years"))
        self.assertEqual(run("Do you have at least 1 year of React experience?", opts=YN), ("auto", "Yes"))
        self.assertEqual(run("Do you have 3+ years of React experience?", opts=YN), ("auto", "No"))
        # inside the range, a number box, or a scale with no bucket holding 1-2: the user's call
        self.assertEqual(run("Do you have at least 2 years of React experience?", opts=YN)[0], "ask")
        self.assertEqual(run("How many years of React experience?", "input_number")[0], "ask")
        self.assertEqual(run("How many years of React experience?", opts=["0-1 years", "2-3 years", "4+ years"])[0], "ask")
        # two buckets that both hold 1-2: the user's call, never the first one
        self.assertEqual(run("How many years of React experience?", opts=["0-2 years", "1-3 years", "4+ years"])[0], "ask")
        # "at least N" with bucket options (not Yes / No): the bucket rule answers
        self.assertEqual(run("Do you have at least 1 year of React experience?", opts=REACT_SCALE), ("auto", "1-2 years"))
        # the other "N or more" wordings
        self.assertEqual(run("Do you have 1 year or more of React experience?", opts=YN), ("auto", "Yes"))
        self.assertEqual(run("Do you have 3 or more years of React experience?", opts=YN), ("auto", "No"))


class ProfileFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        location = [{"q": "which state", "text": "Illinois"},
                    {"q": "based in San Francisco", "a": ["^No$"], "onsite": "ask"}]
        cls.R = fixture_rules(dict(D, rules=location + RULES))

    def real(self, *a, **k):
        return run(*a, rules=self.R, **k)

    def test_explanation_box(self):
        self.assertEqual(self.real("Describe your visa situation and any sponsorship support you expect to need", "textarea"),
                         ("auto", SENTENCE))
        self.assertEqual(self.real("Sponsorship details (if applicable)", "textarea"), ("auto", SENTENCE))
        for lab in ("Please describe the current status of your project", "Tell us about your experience with visa processing systems",
                    "Please describe your visa processing experience", "Describe your immigration project"):
            self.assertNotEqual(self.real(lab, "textarea")[1], SENTENCE, lab)
        self.assertEqual(self.real("Will you now or in the future require visa sponsorship?"), ("auto", "No"))

    def test_residence_from_profile_only(self):
        RES = ResidenceOnSite.RES
        # a residence rule in the file never answers: only the profile location does
        for loc in ("San Francisco Bay Area (On-site)", "Remote, US", "United States"):
            self.assertEqual(self.real("Are you based in SF?", opts=RES, loc=loc)[0], "ask", loc)
            self.assertEqual(self.real("Are you currently based in San Francisco?", opts=YN, loc=loc)[0], "ask", loc)
        self.assertEqual(self.real("Are you based in Atlanta?", opts=RES, loc="Atlanta, GA (Hybrid)")[0], "ask")
        self.assertEqual(self.real("Are you located in Springfield, IL?", opts=YN, loc="Atlanta, GA (Hybrid)"), ("auto", "Yes"))
        self.assertEqual(self.real("Which state do you live in?", loc="Denver, CO (Hybrid)"), ("auto", "Illinois"))

    def test_each_skill_flag(self):
        # "<tool> and Rust: years used?" reaches the tool's own rule first and no generic rule: only its skill flag
        # keeps it from answering a two-tool question with one tool's years
        cases = [("GCP", "input_number", ()), ("React", "input_text", REACT_SCALE), ("Docker", "input_number", ())]
        for tool, typ, opts in cases:
            lab = "%s and Rust: years used?" % tool
            self.assertEqual(self.real(lab, typ, opts, today=LATER)[0], "ask", lab)
            # the same label with one tool answers, so the rule does reach it
            self.assertEqual(self.real("%s: years used?" % tool, typ, opts, today=LATER)[0], "auto", tool)

    def test_skill_years(self):
        self.assertEqual(self.real("Do you have at least 3 years of C# experience?", opts=YN)[0], "ask")
        self.assertEqual(self.real("How many years of Go experience do you have?", "input_number")[0], "ask")
        self.assertEqual(self.real("How many years of GCP experience do you have?", "input_number"), ("auto", "2"))
        self.assertEqual(self.real("Years of experience with GCP", "input_number"), ("auto", "2"))
        self.assertEqual(self.real("Do you have at least 2 years of GCP experience?", opts=YN), ("auto", "Yes"))
        self.assertEqual(self.real("How many years of React experience?", opts=REACT_SCALE), ("auto", "1-2 years"))
        self.assertEqual(self.real("Years of React Native experience", opts=REACT_SCALE)[0], "ask")
        self.assertEqual(self.real("How many years of work experience do you have with Google Cloud (GCP)?", "input_number"),
                         ("auto", "2"))
        self.assertEqual(self.real("How many years of experience do you have with GCP BigQuery?", "input_number")[0], "ask")
        self.assertEqual(self.real("How many years of full-stack development experience (React, Node.js)?", "input_number"), ("auto", "4"))
        self.assertEqual(self.real("How many years of Python and SQL experience?", "input_number")[0], "ask")
        # the software-years rule is generic too: a language named in it is the user's call
        self.assertEqual(self.real("Years of software engineering experience in Rust", "input_number")[0], "ask")
        self.assertEqual(self.real("How many years of Docker experience do you have?", "input_number", today=LATER), ("auto", "1"))
        self.assertEqual(self.real("Do you have 2+ years of Docker experience?", opts=YN, today=LATER), ("auto", "No"))
        self.assertEqual(self.real("How many years of Python experience do you have?", "input_number"), ("auto", "7"))
        self.assertEqual(self.real("How many years of professional Python experience do you have?", "input_number"), ("ask", None))
        self.assertEqual(self.real("How many years of professional experience do you have?", "input_number"), ("auto", "4"))


if __name__ == "__main__":
    unittest.main()
