"""Temporary profile shared by offline tests and their CLI subprocesses."""
import json
import os
from pathlib import Path
import sys
import tempfile

_folder = tempfile.TemporaryDirectory()
ROOT = Path(_folder.name)
os.environ["CENTOIST_PROFILE"] = str(ROOT)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import profile

if profile.PROFILE != ROOT.resolve():
    raise RuntimeError("Import profile_fixture before loading the pipeline")

profile.FORM_ANSWERS.write_text(json.dumps({"profile": {}, "rules": []}), encoding="utf-8")
# The synthetic candidate's settings: a salary floor of $85,000 (the salary rule tests are written against it) and two
# resume tracks, so resumes are Resume-Backend.pdf / Resume-ML.pdf. Every optional filter stays off. Tests of the
# no-setting defaults replace settings.json with profile_file("settings.json", "{}").
SETTINGS = {"salary": {"minimum": 85000, "rule": "range"}, "tracks": ["backend", "ml"],
            "track_labels": {"backend": "Backend", "ml": "ML"}}
(profile.PROFILE / "settings.json").write_text(json.dumps(SETTINGS), encoding="utf-8")


# A synthetic candidate shared by the gate / form tests in this folder (imported as test_profile.SYNTHETIC):
# authorized to work in the US, no sponsorship, a US citizen (as in profile.example/answers.md), living in
# Springfield, IL.
AUTH_RULES = [
    {"q": r"\bwithout\b.{0,60}\bsponsor", "a": [r"^yes\b"], "avoid": r"\bnot (eligible|authori)",
     "text": "Yes", "src": "profile: authorized without sponsorship"},
    {"q": r"sponsor|immigration|visa|h-?1b", "not": r"\bwithout\b.{0,60}\bsponsor|unable to sponsor|\bnot sponsor",
     "a": [r"^no\b", r"\b(won't|will not|do not|don't) (need|require)\b", r"\bnot required\b"],
     "avoid": r"\bnot (eligible|authori)", "text": "No", "src": "profile: no sponsorship"},
    {"q": r"authori[sz]|eligib|legally|right to work",
     "not": r"(require|need)\w*\b.{0,60}\b(sponsor|visa|immigration)|\bwithout\b.{0,60}\bsponsor",
     "a": [r"^yes\b", r"\bauthorized to work\b.*\b(do not|don't) require"],
     "avoid": r"\bnot (eligible|authori)|^I require", "text": "Yes", "src": "profile: authorized"},
    {"q": r"citizen|green card|permanent resident", "not": r"authori[sz]|eligib|legally", "a": [r"^yes\b"],
     "text": "Yes", "src": "profile: US citizen"},
]
SYNTHETIC = {
    "profile": {"first_name": "Alex", "last_name": "Rivera", "email": "alex.rivera@example.com",
                "phone": "555-0100", "city": "Springfield", "state": "IL", "state_name": "Illinois",
                "country": "United States", "location": "Springfield, IL"},
    "address": {"city": "Springfield", "state": "IL", "state_name": "Illinois", "country": "United States"},
    "rules": AUTH_RULES, "eeo": {},
}


def fixture_rules(data):
    import form_rules
    original = profile.FORM_ANSWERS.read_bytes()
    try:
        profile.FORM_ANSWERS.write_text(json.dumps(data), encoding="utf-8")
        return form_rules.load_rules()
    finally:
        profile.FORM_ANSWERS.write_bytes(original)


# A synthetic candidate for tests that need real profile answers (work authorization, location, contact).
SAMPLE = {
    "profile": {"first_name": "Alex", "last_name": "Rivera", "full_name": "Alex Rivera", "preferred_first_name": "Alex",
                "email": "alex.rivera@example.com", "phone": "555-0100", "city": "Springfield", "state": "IL",
                "state_name": "Illinois", "country": "United States", "location": "Springfield, IL",
                "location_typed": "Springfield", "location_option": "Springfield, Illinois, United States"},
    "address": {"city": "Springfield", "state": "IL", "state_name": "Illinois", "zip": "62701",
                "country": "United States"},
    "rules": [
        {"q": r"without (\S+ ){0,6}sponsorship|without requiring", "src": "authorized without sponsorship", "text": "Yes",
         "a": [r"^yes\b"]},
        {"q": r"sponsor|visa (status|support)|h-?1b", "not": r"\bcitizen|without", "src": "sponsorship", "text": "No",
         "a": [r"^no\b", r"\b(do not|don'?t|not|no)\b.{0,30}\b(require|need)", r"\bno\b.{0,12}sponsorship",
               r"^not now,? (or|nor) in the future"],
         "avoid": r"^yes\b|^sponsorship|\bi (will |would )?(require|need)\b|\bbut (in the future|later)|^in the future"
                  r"|\bmay (require|need)"},
        {"q": r"authori[sz]|eligible|legally|right to work|permitted to work", "not": r"sponsor|citizen",
         "src": "work authorization", "text": "Yes", "a": [r"^yes\b", r"authori[sz]ed"],
         "avoid": r"^no\b|not authori[sz]ed|^sponsorship|\bi (will |would )?(require|need)\b.{0,30}sponsor"},
        {"q": r"\bcitizen|green card|permanent resident", "src": "citizenship", "text": "Yes",
         "a": [r"^yes\b", r"^(i am )?(a )?u\.?s\.? citizen\b", r"^citizen\b(?! of another)"]},
    ],
    "eeo": {},
    "employment": [],
    "education": [],
}


# A non-citizen variant of SAMPLE, for tests of the citizenship check itself (an answer that claims citizenship or
# permanent residence must fail when the profile says No). The sample candidate is a citizen; only those tests use this.
NONCITIZEN_SAMPLE = json.loads(json.dumps(SAMPLE))
NONCITIZEN_SAMPLE["rules"][3] = {
    "q": r"\bcitizen|green card|permanent resident", "src": "citizenship", "text": "No",
    "a": [r"^no\b", r"^non-?citizen", r"^not (a )?(u\.?s\.? )?citizen", r"^citizen of another country",
          r"^none of the above", r"\bvisa holder\b"]}

def settings_with(**extra):
    """settings.json = SETTINGS plus `extra` for the duration (a profile_file)."""
    return profile_file("settings.json", json.dumps(dict(SETTINGS, **extra)))


class profile_file:
    """Write `text` to PROFILE/<name> for the duration; restore (or remove) it after.
    Usable as a context manager or as a TestCase class / method decorator."""

    def __init__(self, name, text):
        self.path, self.text = profile.PROFILE / name, text

    def __enter__(self):
        self._saved = self.path.read_bytes() if self.path.exists() else None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.text, encoding="utf-8")
        return self

    def __exit__(self, *exc):
        if self._saved is None:
            self.path.unlink(missing_ok=True)
        else:
            self.path.write_bytes(self._saved)

    def __call__(self, target):
        import functools
        import unittest
        if isinstance(target, type) and issubclass(target, unittest.TestCase):
            setup = target.setUp
            ctx = self

            def setUp(tc):
                ctx.__enter__()
                tc.addCleanup(ctx.__exit__, None, None, None)
                setup(tc)
            target.setUp = setUp
            return target

        @functools.wraps(target)
        def wrapper(*a, **k):
            with self:
                return target(*a, **k)
        return wrapper


class profile_answers(profile_file):
    """form-answers.json = `data` (default SAMPLE) for the duration."""

    def __init__(self, data=None):
        super().__init__("form-answers.json", json.dumps(SAMPLE if data is None else data))


def linkedin_consent():
    """consents.json with an explicit LinkedIn opt-in, for tests of LinkedIn-only helpers."""
    return profile_file("consents.json", json.dumps(
        {"linkedin": {"granted": True, "date": "2099-01-01", "words": "test fixture consent"}}))


def consents(**granted):
    """consents.json with the named consents granted (ats_terms=True, gmail=True, linkedin=True); others absent."""
    return profile_file("consents.json", json.dumps(
        {k: {"granted": True, "date": "2099-01-01", "words": "test fixture consent"} for k, v in granted.items() if v}))
