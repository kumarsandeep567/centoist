"""Form answering rules shared by Greenhouse, Ashby and Workday: questions x the local rules file
(the profile form-answers.json, gitignored; the machine form of answers.md). The planners need no browser.

    gh_plan(token, job_id, company, on_linkedin)      Greenhouse board API  -> plan  (cli/form_prep.py, greenhouse.gh_autofill)
    ashby_plan(board, job_id, company, on_linkedin)   Ashby GraphQL         -> plan  (cli/form_prep.py, ashby.ashby_autofill)
    decide(field, rules, company, on_linkedin)        one question (Workday answers page by page with it: workday.wd_autofill_page)

A field is {name, label, type, required, options, group}; type uses Greenhouse names (input_text, textarea,
multi_value_single_select, multi_value_multi_select, input_file); Ashby Boolean becomes a Yes/No single select.
Every field gets a kind:
    auto      answered from a rule (filled without asking)
    confirm   a kind-confirm rule suggests an answer (citizenship); filled after the user OKs it (form_prep --ok)
    consent   privacy / acknowledgement / certification / e-signature: the user does it in the tab, always
    essay     required free text with no rule (draft it for review, modes/tailor.md -> Essay drafts)
    ask       required, no rule (or a kind-ask rule): goes on the up-front list for the user
    skip      optional and no rule (left blank)
    profile   name / email / phone / location / resume, filled from the rules file's profile
"""
import json
import math
import os
import re
import urllib.parse
import urllib.request
import profile as _profile

TOOLKIT = os.path.dirname(os.path.abspath(__file__))
PIPELINE = str(_profile.PIPELINE)
RULES = _profile.FORM_ANSWERS
GH_API = "https://boards-api.greenhouse.io/v1/boards/{}/jobs/{}?questions=true"
ASHBY_API = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting"
ASHBY_Q = ("query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) "
           "{ jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) "
           "{ id title applicationLimitCalloutHtml applicationForm { sections { fieldEntries { ... on FormFieldEntry "
           "{ field isRequired descriptionHtml } } } } } }")

GH_PROFILE = {"first_name", "last_name", "preferred_name", "email", "phone", "resume", "resume_text",
              "cover_letter", "cover_letter_text", "location", "latitude", "longitude"}
CONSENT_RX = re.compile(r"consent|acknowledg|i certify|certif(y|ication) that|attest|\baffirm(ation)?s?\b|signature|sign(ing)? below|"
                        r"electronic(ally)? sign|"
                        r"i agree|terms (and|&) conditions|privacy (notice|policy)|read and understood", re.I)
AUTO_CONSENT_RX = re.compile(r"privacy (notice|policy|statement)|personal (data|information)|data (processing|protection)|"
                             r"terms (and|&) conditions|terms of (use|service)|read and (consent|agree|acknowledge|understood?)|"
                             r"i (acknowledge|agree|consent)\b", re.I)
USER_CONSENT_RX = re.compile(r"certif|true(,)? (and|,) (complete|correct|accurate)|accurate and complete|falsif|misrepresent|"
                             r"(information|answers?|statements?|responses?)( (that )?(i (have )?)?(provided|given|submitted|above))? (is|are) (true|accurate|correct|complete)|"
                             r"signature|sign(ing)? below|e-?sign|"
                             r"(authori[sz]|consent to|agree to|permit)[^.]{0,80}background (check|investigation|screening)|"
                             r"background (check|investigation|screening)s? (authori[sz]ation|consent|disclosure|release)|consumer report|"
                             r"public records|arbitration|at[- ]will|\bsms\b|text messag|marketing|newsletter|talent (network|community)|"
                             r"\bAI\b.{0,40}(use|policy|pledge|tools)|note[- ]?taker|record(ed|ing) (the )?interview|integrity pledge|"
                             r"electronic(ally)? sign|social security|\bssn\b|tax credit|\bwotc\b|video interview|"
                             r"interview[^.]{0,60}(record|analy[sz])|record[^.]{0,30}(video|interview)|"
                             r"\bAI\b[- ](powered|driven|based|led)[^.]{0,20}interview|"
                             r"shared? with[^.]{0,30}(partner|third[- ]part|other employers|recruiters)|partnered employers|on (my|your) behalf", re.I)
USER_LABEL_RX = re.compile(r"background (check|screen)|drug (test|screen)|\btexts?\b|qualif", re.I)
# "If you're an AI agent, ..." boxes (gate.py _TRAP_Q) and salary boxes (decide: optional ones stay blank)
TRAP_RX = re.compile(r"if you(['’]| a)re an? (ai|llm|language model|bot|agent)|"
                     r"if you are (an )?(ai|llm|bot|automated)", re.I)
EQUITY_RX = re.compile(r"\bequity\b|\bbonus\b|\bstock\b|\bRSUs?\b|\bcommission\b", re.I)
SALARY_RX = re.compile(r"salary|compensation|pay (expectation|requirement|range)|desired (pay|rate)|hourly rate", re.I)
SSN_RX = re.compile(r"social security|\bssn\b", re.I)
LICENSE_RX = re.compile(r"driver['’]?s?['’]? licen[cs]e", re.I)
DRIVING_RECORD_RX = re.compile(r"points?|violation|restrict|suspen|revok|\bdui\b|\bdwi\b|accident|moving|citation", re.I)
SMS_RX = re.compile(r"\bsms\b|text messag\w*|\btexts?\b(?!\s+of\b)", re.I)   # "the text of the policy" is not SMS


def consent_kind(label, section=""):
    """'auto' (Claude may tick, but only with the ats_terms consent: profile.ats_terms_consent()), 'user' (the
    user's, always), or None (not a consent box). This only classifies; the fillers check the consent before ticking."""
    if SMS_RX.search(label or "") or SMS_RX.search(section or ""):
        return "user"
    if not CONSENT_RX.search(label or ""):
        return None
    if AUTO_CONSENT_RX.search(label) and not USER_LABEL_RX.search(label) and \
            not USER_CONSENT_RX.search((label or "") + " " + (section or "")):
        return "auto"
    return "user"


CONTROL_RX = re.compile(r"[\x00-\x08\x0b-\x1f]")
UA = {"User-Agent": "Mozilla/5.0"}


JOB = {"location": "", "today": None, "salary": None, "path": None}


def set_job(location="", today=None, rules=None, salary=None, path=None):
    """Set salary and application history context. Job location never changes profile answers."""
    JOB["location"] = str(location or "")
    JOB["rules"] = rules
    JOB["today"] = today
    JOB["salary"] = tuple(salary) if salary else None
    JOB["path"] = path or None
    return []


US_STATES = {"AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
             "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
             "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
             "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
             "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
             "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
             "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
             "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
             "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
             "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"}


def job_state():
    """Full US state name in the job's location ('Springfield, Illinois' / 'Springfield, IL' -> 'Illinois'), else ''."""
    loc = JOB.get("location") or ""
    for name in sorted(US_STATES.values(), key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(name), loc, re.I):
            return name
    m = re.search(r",\s*([A-Z]{2})\b", loc)
    return US_STATES.get(m.group(1), "") if m else ""


def jd_range(path):
    """The first USD pay range in the job file's '## Job description' ((low, high)), or None: what
    form_rules.salary_target() applies the settings salary rule to. Uses the gate's range parser, so the plan and the
    pre-submit check read the same band."""
    try:
        import gate
        import jobfiles
        t = open(path, encoding="utf-8").read()
        r = gate._ranges(jobfiles.jd_text(t, t))   # the JD from its heading line, else the whole file (#7)
        return r[0] if r else None
    except Exception:
        return None


SALARY_HOLD = "salary: no salary.minimum in the profile's settings.json; ask the user (never invent a figure)"


def salary_setting():
    """(minimum, rule) from settings.json "salary": {"minimum": 85000, "rule": "range" | "minimum"}.
    minimum is None when unset: salary questions then go to the user. rule "range" (default) follows a posted band
    (salary_target); "minimum" always answers the minimum."""
    cfg = _profile.setting("salary", {})
    cfg = cfg if isinstance(cfg, dict) else {}
    m = cfg.get("minimum")
    m = int(m) if isinstance(m, (int, float)) and not isinstance(m, bool) and m > 0 else None
    rule = cfg.get("rule") if cfg.get("rule") in ("range", "minimum") else "range"
    return m, rule


def salary_target():
    """The salary answer for this job, or None when settings.json has no salary.minimum (M). Rule "range":
    no posted range -> M; low end at or above M -> the low end (rounded up to a thousand); straddling M -> M;
    entirely below -> the upper bound. Rule "minimum": always M."""
    m, rule = salary_setting()
    if m is None:
        return None
    s = JOB.get("salary")
    if not s or rule == "minimum":
        return m
    lo, hi = s
    if lo >= m:
        # Round the low end up to a whole thousand within the posted range.
        return int(min(math.ceil(lo / 1000.0) * 1000, hi))
    return hi if hi < m else m


def _amounts(text):
    out = []
    for n, k in re.findall(r"\$?\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?", text or ""):
        v = float(n.replace(",", "")) * (1000 if k else 1)
        out.append(int(v))
    return out


def salary_bucket(options, target=None):
    """The salary-range option holding the target ('$80,000-$90,000' for $85,000). An option whose low end equals
    the target beats one that ends there ('$90,000-$120,000' for a $90,000 low end). None when no option is a
    two-number range holding it (open-ended 'Over $225,000' / '<$30,000' never count)."""
    m, rule = salary_setting()
    no_range = target is None and (not JOB.get("salary") or rule == "minimum")
    t = salary_target() if target is None else target
    if t is None:
        return None
    s = JOB.get("salary")
    if target is None and s and rule == "range" and s[0] >= m:
        # Use the posted lower bound before any rounding when choosing a bucket.
        t = s[0]
    if no_range:
        for o in options:
            a = [x for x in _amounts(o) if x >= 1000]
            if len(a) == 2 and t < a[0] <= t + 1000 and a[0] < a[1]:
                return o
    best = None
    for o in options:
        a = [x for x in _amounts(o) if x >= 1000]
        if len(a) != 2 or a[0] > a[1]:
            continue
        lo, hi = a
        if lo <= t < hi or (lo <= t <= hi and best is None):
            if lo <= t < hi:
                return o
            if not no_range:
                best = o
    return best


def job_profile(rules):
    return dict(rules["profile"])


def load_rules(path=RULES):
    """Validate every pattern, including accidental control characters from unescaped backslashes."""
    d = _profile.form_answers(path)
    pats = [r[k] for r in d.get("rules", []) for k in ("q", "not", "avoid", "company") if r.get(k)]
    pats += [p for r in d.get("rules", []) for p in r.get("a", [])]
    pats += [p for v in d.get("eeo", {}).values() for p in v]
    for p in pats:
        if CONTROL_RX.search(p):
            raise ValueError("control character in rule pattern %r (write \\b as an escaped backslash)" % p)
        re.compile(p)
    return d


# --- the engine ----------------------------------------------------------------------------------------------

def _bucket(label):
    """(lo, hi) years for an experience-bucket option label, else None. 'a-b years' covers [a, b+1)."""
    s = label.lower().replace("–", "-").replace("—", "-")
    if re.search(r"less than 1|under 1|< ?1\b|^0 ?- ?1\b|no experience|^none", s):
        return (0, 1)
    m = re.search(r"(\d+(?:\.\d+)?) ?(?:to less than|to under) ?(\d+)", s)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    m = re.search(r"(more than|over|at least|between) (\d+(?:\.\d+)?).{0,40}?(less than|under|and|to) (\d+(?:\.\d+)?)", s)
    if m:
        lo, hi = float(m.group(2)), float(m.group(4))
        if m.group(1) in ("more than", "over"):
            lo += 1e-9
        if m.group(3) in ("and", "to"):
            hi += 1
        return (lo, hi)
    m = re.search(r"(\d+(?:\.\d+)?) ?(?:-|to) ?(\d+(?:\.\d+)?)", s)
    if m:
        return (float(m.group(1)), float(m.group(2)) + 1)
    m = re.search(r"more than (\d+(?:\.\d+)?)|over (\d+(?:\.\d+)?)", s)
    if m:
        return (float(next(g for g in m.groups() if g)) + 1e-9, math.inf)
    m = re.search(r"(\d+(?:\.\d+)?) ?\+|(\d+) or more", s)
    if m:
        return (float(next(g for g in m.groups() if g)), math.inf)
    m = re.search(r"(?:less than|under|fewer than) (\d+(?:\.\d+)?)", s)
    if m:
        return (0, float(m.group(1)))
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?) ?(?:years?|yrs?)\.?\s*", s)
    if m:
        return (float(m.group(1)), float(m.group(1)) + 1)
    return None


def _years_answer(f, years):
    opts = f["options"]
    m = re.search(r"at least (\d+)|(\d+)\s*\+?\s*(?:years?|yrs)\s+or\s+more|(\d+)\s*\+\s*(?:years?|yrs)|(\d+)\s+or\s+more\s+(?:years?|yrs)",
                  f["label"], re.I)
    if m and opts and any(re.match(r"(yes|no)\b", o, re.I) for o in opts):
        m = re.match(r"(\d+)", next(g for g in m.groups() if g))
    elif m and not re.match(r"at least", m.group(0), re.I):
        m = None
    if m and opts:
        want = "Yes" if years >= float(m.group(1)) else "No"
        return next((o for o in opts if re.match(want, o, re.I)), None)
    if opts:
        for o in opts:
            b = _bucket(o)
            if b and b[0] <= years < b[1]:
                return o
        return None
    if f.get("type") in ("input_number", "integer", "number") or re.search(r"whole number|integer|numbers? only", f.get("label", ""), re.I):
        return str(int(math.floor(years + 0.5)))
    return ("%.1f" % years).rstrip("0").rstrip(".")


def _elapsed_years(since, today=None):
    """Return elapsed years and whole anniversaries from an ISO date."""
    import datetime
    t = today or JOB.get("today") or datetime.date.today()
    if isinstance(t, str):
        t = datetime.date.fromisoformat(t[:10])
    s = datetime.date.fromisoformat(since)
    whole = t.year - s.year - ((t.month, t.day) < (s.month, s.day))
    return (t - s).days / 365.25, whole


def _years_since_answer(f, since):
    """Use whole anniversaries for minimum years and elapsed time for numeric fields."""
    y, whole = _elapsed_years(since)
    if f["options"]:
        return _years_answer(f, y)   # the exact elapsed time: "at least 2" stays No at 1.8, never rounded up
    if f.get("type") in ("input_number", "integer", "number") or re.search(r"whole number|integer|numbers? only", f.get("label", ""), re.I):
        return str(whole)
    return ("%.1f" % y).rstrip("0").rstrip(".")


def _years_range_answer(f, lo, hi):
    """For a skill with a range of experience, use the bucket that holds the whole range; "at least N"
    is Yes when N <= lo, No when N > hi, and the user's call in between; a number box is the user's call."""
    opts = f["options"]
    if not opts:
        return None
    m = re.search(r"at least (\d+)|(\d+)\s*\+?\s*(?:years?|yrs)\s+or\s+more|(\d+)\s*\+\s*(?:years?|yrs)|(\d+)\s+or\s+more\s+(?:years?|yrs)",
                  f["label"], re.I)
    if m and any(re.match(r"(yes|no)\b", o, re.I) for o in opts):
        n = float(next(g for g in m.groups() if g))
        want = "Yes" if n <= lo else "No" if n > hi else None
        return next((o for o in opts if want and re.match(want, o, re.I)), None)
    hits = [o for o in opts if _bucket(o) and _bucket(o)[0] <= lo and hi < _bucket(o)[1]]
    return hits[0] if len(hits) == 1 else None


def _optmatch():
    """toolkit/optmatch.py, imported the way greenhouse._gh_optmatch does: TOOLKIT on sys.path first (form_rules is
    loaded from several places, not always as part of a package)."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import optmatch
    return optmatch


def _pick(f, rule):
    """The rule's answer for this field: an option label (selects) or text, else None."""
    if "years_since" in rule:
        return _years_since_answer(f, rule["years_since"])
    if "years_range" in rule:
        return _years_range_answer(f, *rule["years_range"])
    if "years" in rule:
        return _years_answer(f, rule["years"])
    if f.get("ashby_type") == "Date" or f.get("date"):   # f["date"]: a Workday Month / Day / Year question
        return _as_date(rule.get("date"))
    if f["options"]:
        om = _optmatch()
        avoid = re.compile(rule["avoid"], re.I) if rule.get("avoid") else None
        keep = [o for o in f["options"] if not (avoid and avoid.search(om.norm_label(o)))]
        i = om.pick_option(keep, rule.get("a", []))
        return None if i is None else keep[i]
    text = rule.get("text")
    # Honor explicit instructions to enter N/A on a negative follow-up.
    if text and re.fullmatch(r"no\.?", text.strip(), re.I) and re.search(r"(type|enter|write|put)\s+[\"“']?N/?A\b", f["label"], re.I):
        return "N/A"
    return resolve_date(text)


START_RX = re.compile(r"start date|when can you start|earliest .{0,20}start|available to start|availability date|"
                      r"date (you are |you're )?available", re.I)
START_HOLD = "start date: no start-date answer in the profile (profile.start_date or a start-date rule); ask the user"


def _today(today=None):
    import datetime
    t = today or JOB.get("today") or datetime.date.today()
    return datetime.date.fromisoformat(t[:10]) if isinstance(t, str) else t


def resolve_date(v, today=None):
    """A profile date value as MM/DD/YYYY: "+Nd" (N days from today, only when the profile writes it), an ISO
    YYYY-MM-DD or an MM/DD/YYYY date. Any other value (prose such as "Two weeks after an offer") is returned unchanged;
    None stays None."""
    import datetime
    if v is None:
        return None
    t = str(v).strip()
    m = re.fullmatch(r"\+(\d+)d", t)
    if m:
        return (_today(today) + datetime.timedelta(days=int(m.group(1)))).strftime("%m/%d/%Y")
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return datetime.date(*map(int, m.groups())).strftime("%m/%d/%Y")
    return v


def _as_date(v, today=None):
    """resolve_date() when the value is a date, else None (prose never goes into a date picker)."""
    d = resolve_date(v, today)
    return d if isinstance(d, str) and re.fullmatch(r"\d{2}/\d{2}/\d{4}", d) else None


def _start_sources(data=None):
    """(rule, profile.start_date) from the profile: the first general rule matching a start-date question, and the
    profile's free-text start date. Either may be missing."""
    if data is None:
        data = JOB.get("rules") if isinstance(JOB.get("rules"), dict) else None
    if data is None:
        try:
            data = _profile.form_answers()
        except FileNotFoundError:
            return None, None
    probe = "When can you start? (start date)"
    rule = next((r for r in data.get("rules", []) if r.get("q") and not r.get("company") and not r.get("when")
                 and re.search(r["q"], probe, re.I) and not (r.get("not") and re.search(r["not"], probe, re.I))), None)
    text = str((data.get("profile") or {}).get("start_date") or "").strip() or None
    return rule, text


def start_date(today=None, data=None):
    """The profile's start date as MM/DD/YYYY, or None when the profile gives none (the field is then held).
    The start-date rule's "date" wins; else profile.start_date when it is a date ("+Nd", YYYY-MM-DD, MM/DD/YYYY).
    Nothing is assumed: no profile date means no date."""
    rule, text = _start_sources(data)
    return _as_date((rule or {}).get("date"), today) or _as_date(text, today)


def start_text(data=None):
    """The free-text start-date answer: the start-date rule's "text", else profile.start_date, else None."""
    rule, text = _start_sources(data)
    return (rule or {}).get("text") or text


TOOL_YEARS_RX = re.compile(
    r"(?-i:\bGo\b)(?!\s+ahead)|\bgolang\b|\brust\b|c\+\+|c#|\.net\b|\bjava\b(?!script)|\bjavascript\b|\btypescript\b|\bnode(\.?js)?\b|"
    r"\bscala\b|\bruby\b|\brails\b|\bphp\b|\bkotlin\b|\bswift\b|\bios\b|\bandroid\b|\bsalesforce\b|\bsql\b|\bbash\b|"
    r"\breact\b|\bnext\.?js\b|\bvue\b|\bangular\b|\bfastapi\b|\bdjango\b|\bflask\b|\bspring\b|\bgraphql\b|\bgrpc\b|"
    r"\baws\b|amazon web services|\bgcp\b|google cloud|\bazure\b|sagemaker|\bbedrock\b|\blambda\b|\bdocker\b|"
    r"kubernetes|\bk8s\b|terraform|\bkafka\b|rabbitmq|\bspark\b|databricks|\bairflow\b|\bdbt\b|snowflake|bigquery|"
    r"redshift|postgres|mysql|mongo|dynamodb|\bredis\b|elasticsearch|opensearch|pytorch|\btorch\b|tensorflow|\bkeras\b|"
    r"\bjax\b|hugging ?face|scikit|sklearn|langchain|langgraph|llamaindex|\bcuda\b|claude code|\bcursor\b|copilot|"
    r"\bgit\b|\bjira\b|\blinux\b|\bhtml\b|\bcss\b", re.I)


# a years question about a field, with tools only as examples ("full-stack development experience (React, Node.js)",
# "software development experience (any language: Java, Python, C++)"): use overall experience for the field
DOMAIN_YEARS_RX = re.compile(r"full[- ]?stack|back[- ]?end|front[- ]?end|software (development|engineering)|"
                             r"any (programming )?language|programming languages?", re.I)


# Count a tool only once when a question uses both its name and abbreviation.
_TOOL_SYNONYMS = [(r"amazon web services", "aws"), (r"google cloud", "gcp"), (r"k8s", "kubernetes"), (r"node", "node"),
                  (r"torch", "pytorch"), (r"golang", "go"), (r"\.net", "c#"), (r"hugging ?face", "huggingface"),
                  (r"next", "next.js")]


def _tools_named(label):
    """The distinct tools a label names (synonyms merged; Python counted)."""
    out = set()
    for m in TOOL_YEARS_RX.finditer(label or ""):
        w = m.group(0).lower()
        out.add(next((name for rx, name in _TOOL_SYNONYMS if re.search(rx, w)), w))
    return out | ({"python"} if re.search(r"\bpython\b", label or "", re.I) else set())


def _names_a_tool(label):
    """Does a years question name a specific tool (so a generic years rule must not answer it)? Python counts as a
    tool unless settings.json "python_years_from_total" is true (then total professional years answer it)."""
    if TOOL_YEARS_RX.search(label or ""):
        return True
    return bool(re.search(r"\bpython\b", label or "", re.I)) and not _profile.setting("python_years_from_total", False)


def _field_with_examples(label):
    """A field's years with tools only as examples: a list, parentheses, "e.g." / "such as" / "any language".
    "software engineering experience in Rust" (one tool, no examples) stays a Rust question."""
    return bool(DOMAIN_YEARS_RX.search(label or "")) and (
        len(_tools_named(label)) >= 2 or bool(re.search(r"\(|e\.g\b|such as|including|\blike\b|any (programming )?language", label or "", re.I)))


AUTH_RX = re.compile(r"sponsor|immigration|visa|h-?1b|citizen|permanent residen|green card|right to work|"
                     r"work[- ](?:permit|eligibility|authori[sz])|authori[sz].{0,40}(?:work|employ)|eligible (?:for employment|to work)|"
                     r"(?:legally|permitted|entitled|allowed).{0,30}work", re.I)
RESIDENCE_RX = re.compile(r"\b(?:based|located|reside|residing|live|living)\s+(?:in|within|near)\s+(.+)", re.I)
LOCATION_RX = re.compile(r"\b(?:your|current|home|residential|mailing)\s+(?:location|address|city|state|zip|country)"
                         r"|\bwhere (?:are you|do you) (?:currently )?(?:based|located|live|reside)", re.I)


def profile_only(label):
    return bool(AUTH_RX.search(label) or RESIDENCE_RX.search(label) or LOCATION_RX.search(label)
                or OPTIONAL_ADDRESS_RX.search(label))


def residence_answer(f, data):
    """A location statement must agree with the profile, even on remote postings."""
    import location_hint
    hit = RESIDENCE_RX.search(f["label"])
    place = re.split(r"[?*]", hit[1])[0].strip(" .")
    if re.search(r"\b(?:not|never|outside)\b", f["label"][:hit.start()], re.I):
        return "ask", None, "Confirm negative residence question with the user"
    if location_hint.matches(place, data):
        yes = next((o for o in f["options"] if o.strip().lower() == "yes"), None)
        if yes or not f["options"]:
            return "auto", yes or "Yes", "profile location"
    return "ask", None, "Confirm residence with the user"


def address_answer(f, data):
    """Only the applicant's address and profile may supply location fields."""
    addr = _profile.address(data)
    pro = data.get("profile", {})
    label = f["label"].lower()
    if not OPTIONAL_ADDRESS_RX.search(label) and re.search(r"\b(address|zip|postal)\b", label):
        return "ask", None, "Confirm address question with the user"
    if re.search(r"\b(zip|zipcode|postal|postcode)\b", label):
        values = [addr.get("zip")]
    elif re.search(r"\b(apt|apartment|suite|unit|2)\b", label):
        values = [addr.get("address2")]
    elif re.search(r"\b(street|address)\b", label):
        values = [addr.get("address1")]
    elif "country" in label:
        values = [addr.get("country") or pro.get("country")]
    elif "county" in label:
        values = [addr.get("county")]
    elif re.search(r"\b(state|province)\b", label) and not re.search(r"\b(city|town)\b", label):
        values = [addr.get("state_name") or pro.get("state_name"), addr.get("state") or pro.get("state")]
    elif re.search(r"\b(city|town)\b", label) and not re.search(r"\b(state|province)\b", label):
        values = [addr.get("city") or pro.get("city") or pro.get("location_typed")]
    else:
        values = [pro.get("location_option"), pro.get("location")]
    for value in filter(None, values):
        if not f["options"]:
            return "auto", str(value), "profile address"
        for option in f["options"]:
            if option.strip().casefold() == str(value).casefold():
                return "auto", option, "profile address"
    return "ask", None, "Missing or ambiguous profile location"


def profile_choice(label, data, options=("Yes", "No")):
    """Resolve a screening question using only the profile's general rules."""
    f = dict(name="", label=label, type="multi_value_single_select" if options else "input_text",
             options=list(options), required=True)
    kind, answer, _ = decide(f, data, "", False)
    return answer if kind == "auto" else None


def _applies(rule, f, company, on_linkedin):
    if rule.get("company") and not re.search(rule["company"], company or "", re.I):
        return False
    if rule.get("company") and profile_only(f["label"]):
        return False
    if rule.get("generic") and _names_a_tool(f["label"]) and not _field_with_examples(f["label"]):
        return False
    # Skill-specific rules do not apply to multi-tool or domain experience questions.
    if rule.get("skill") and (len(_tools_named(f["label"])) >= 2 or DOMAIN_YEARS_RX.search(f["label"])):
        return False
    if rule.get("when") == "linkedin" and not on_linkedin:
        return False
    if rule.get("when") == "not_linkedin" and on_linkedin:
        return False
    if rule.get("not") and re.search(rule["not"], f["label"], re.I):
        return False
    return bool(re.search(rule["q"], f["label"], re.I))


# Require an address-only label. A sentence mentioning a city may be a different question.
_ADDR_TERMS = {"street", "address", "apt", "apartment", "suite", "unit", "zip", "zipcode", "postal", "postcode", "post",
               "city", "town", "state", "province", "region", "county", "country"}
_ADDR_FILLER = {"current", "home", "mailing", "permanent", "residential", "line", "1", "2", "code", "of", "residence",
                "location", "number", "and", "or", "your",
                # qualifiers on the box itself: "Address (optional)", "Apt, suite, etc.",
                # "ZIP code (5 digits)", "Address line 2 (if applicable)"; never "please" ("please state ..." is a question)
                "optional", "etc", "digits", "digit", "5", "e", "g", "eg", "if", "applicable"}


class _AddressBox:
    """search(label) is truthy when the label is an address box (kept as a regex-like object for callers)."""

    @staticmethod
    def search(label):
        words = re.findall(r"[a-z0-9]+", (label or "").lower())
        return bool(words) and any(w in _ADDR_TERMS for w in words) and all(w in _ADDR_TERMS or w in _ADDR_FILLER for w in words)


OPTIONAL_ADDRESS_RX = _AddressBox()
ADDRESS_NOT_RX = re.compile(r"relocat|willing|commut|authori[sz]|citizen|sponsor|visa|located in|based in|live in|reside in|"
                            r"\bwork (in|from)\b|email|e-mail|web ?site|url", re.I)


_POSITION_Q = re.compile(r"\b(this|the same|same) (position|role|job|requisition|req|opening|posting|opportunity)\b", re.I)
# a stated window ("in the last 12 months", "within the past year"); a bare "in the past?" is no window
_WINDOW_Q = re.compile(r"\b(in|within|during) (the )?(last|past|previous)\b(?!\s*[?.!,;)]|\s*$)", re.I)
_NUM = {"one": 1, "two": 2, "three": 3, "six": 6, "twelve": 12, "eighteen": 18, "twenty-four": 24}


def _window_days(label):
    m = re.search(r"\b(\d+|one|two|three|six|twelve|eighteen|twenty-four) (days?|weeks?|months?|years?)\b", label, re.I)
    if not m:
        m1 = re.search(r"\b(last|past|previous) (day|week|month|year)\b", label, re.I)     # "within the past year"
        return {"d": 1, "w": 7, "m": 30.5, "y": 365.25}[m1.group(2)[0].lower()] if m1 else None
    n = int(m.group(1)) if m.group(1).isdigit() else _NUM[m.group(1).lower()]
    return n * {"d": 1, "w": 7, "m": 30.5, "y": 365.25}[m.group(2)[0].lower()]


def _applied_before_answer(f, company, no_when_unknown=False):
    """Check prior applications, respecting role scope, time windows and unknown history."""
    lab = f["label"]
    if not (company or "").strip() or re.search(r"subsidiar|affiliat|parent compan|sister compan|family of|brands?\b", lab, re.I):
        return None
    try:
        import same_company
        prior = same_company.earlier(company, exclude=JOB.get("path"))
    except Exception:   # noqa: BLE001 (no record, no answer: the form asks)
        return None
    if prior and _WINDOW_Q.search(lab):
        days = _window_days(lab)
        if days is None:
            return None
        import datetime as _dt
        today = _dt.date.fromisoformat(JOB["today"]) if JOB.get("today") else _dt.date.today()
        def _inside(r):
            try:
                return (today - _dt.date.fromisoformat(str(r.get("applied") or "")[:10])).days <= days
            except ValueError:
                return True     # an application with no readable date: count it (Yes is the honest side)
        prior = [r for r in prior if _inside(r)]
    if prior and _POSITION_Q.search(lab):
        return None
    if not prior and not no_when_unknown:
        return None
    want = "Yes" if prior else "No"
    if f["options"]:
        return next((o for o in f["options"] if re.match(r"%s\b" % want, o.strip(), re.I)), None)
    return want


def is_applied_before(f, rules, company, on_linkedin):
    """Check whether a rule looks up application history for this field."""
    return any(r.get("applied_before") and _applies(r, f, company, on_linkedin) for r in rules)


# the follow-up a Yes opens ("When and where?", "If yes, which position and when?")
# Only real follow-ups: a bare "application" ("Application attestation") is not one, and must still reach the listbox
# text fallback in wd_autofill_page. These count anywhere on the page.
APPLIED_FOLLOWUP_RX = re.compile(
    r"\bwhen and where\b|\bwhere and when\b|\bwhen did you (previously |last )?apply\b"
    r"|\bdates? of (your )?(previous |prior |last |earlier )?application\b"
    r"|\bdetails (of|about|on) (your )?(previous |prior |last |earlier )application\b"
    r"|\b(previous|prior|earlier) application\b.{0,40}\b(when|date|position|role|title)\b"
    r"|\b(approximate |approx\.? )?date (you )?applied\b", re.I)
# these also read as the CURRENT role ("Position Applied For / Date Available", "What role would you like to apply
# for?"): the follow-up only with past-application words, or directly after the previously-applied question
APPLIED_FOLLOWUP_AMBIG_RX = re.compile(
    r"\b(which|what) (position|role|job|title|requisition|opening)s?\b.{0,40}\bappl(y|ied)\b"
    r"|\b(position|role|job|title) applied for\b.{0,40}\b(date|when)\b", re.I)
_PAST_RX = re.compile(r"\b(previous(ly)?|prior|earlier|last|before|in the past)\b|\bdid you apply\b"
                      r"|\bapplied (to|with|at) (us|our|this company)\b", re.I)
# a bare "If yes ..." row: the applied follow-up only directly after the previously-applied question, else only when
# it also says apply ("If yes, please list ... your relative" sat on the same page as a prior application question)
IF_YES_RX = re.compile(r"^if (yes|so|you answered yes)\b", re.I)
_APPLY_WORD_RX = re.compile(r"\bappl(y|ied|ication)\b", re.I)


def applied_followup(label, right_after=False):
    """True when `label` is the follow-up a previously-applied Yes opens. right_after = the row comes directly after
    that question in the page's row order."""
    lab = label or ""
    if APPLIED_FOLLOWUP_RX.search(lab):
        return True
    if APPLIED_FOLLOWUP_AMBIG_RX.search(lab) and (right_after or _PAST_RX.search(lab)):
        return True
    return bool(IF_YES_RX.search(lab) and (right_after or _APPLY_WORD_RX.search(lab)))


def applied_before_detail(company):
    """Format prior applications for a follow-up question, newest first."""
    import datetime as _dt
    try:
        import same_company
        prior = same_company.earlier(company, exclude=JOB.get("path"))
    except Exception:   # noqa: BLE001 (no record, no suggestion)
        return ""
    out = []
    for r in sorted(prior, key=lambda r: r.get("applied") or "", reverse=True)[:3]:
        try:
            when = _dt.date.fromisoformat(r.get("applied") or "").strftime("%B %Y")
        except ValueError:
            when = "date not on record"
        ats = (r.get("ats") or "").lower()
        where = "LinkedIn Easy Apply" if ats == "linkedin" else "careers site (%s)" % ats.capitalize() if ats and ats != "other" else "careers site"
        out.append("%s, %s: %s" % (when, where, r.get("title") or "(title not on record)"))
    return "; ".join(out)


def decide(f, rules, company, on_linkedin, ok_confirm=False):
    """Return (kind, answer, source) for a profile or its rules list."""
    data = rules if isinstance(rules, dict) else None
    if data is None and (JOB.get("rules") or {}).get("rules") is rules:
        data = JOB["rules"]
    if data is not None:
        rules = data.get("rules", [])
    if SMS_RX.search(f["label"]) and (f.get("options") or f["type"] in ("checkbox", "radio")):
        return "consent", None, "SMS consent is the user's decision"
    if f["type"] == "input_hidden":
        return "profile", None, None
    if (f.get("group") == "profile" or f["name"] in GH_PROFILE) and not (
            RESIDENCE_RX.search(f["label"]) or AUTH_RX.search(f["label"])):
        return "profile", None, None
    if f["type"] == "input_file":
        return ("ask" if f["required"] else "skip"), None, "file upload"
    if TRAP_RX.search(f["label"]):
        return ("ask", None, "AI-trap box: stays empty unless the user decides") if f["required"] else ("skip", None, None)
    if SSN_RX.search(f["label"]):
        return ("ask", None, "SSN: never entered (the user gives it to HR)") if f["required"] else ("skip", None, None)
    if LICENSE_RX.search(f["label"]) and not DRIVING_RECORD_RX.search(f["label"]):
        return "ask", None, "driver's license: ask the user every time"
    if not f["required"] and SALARY_RX.search(f["label"]):
        return "skip", None, None
    # Leave optional address fields blank even when prefilled.
    if not f["required"] and OPTIONAL_ADDRESS_RX.search(f["label"]) and not ADDRESS_NOT_RX.search(f["label"]):
        return "skip", None, None
    residence = RESIDENCE_RX.search(f["label"])
    if residence or OPTIONAL_ADDRESS_RX.search(f["label"]) or LOCATION_RX.search(f["label"]):
        if AUTH_RX.search(f["label"]) or CONSENT_RX.search(f["label"]):
            return "ask", None, "Confirm combined residence question with the user"
        if data is None:
            try:
                data = _profile.form_answers()
            except FileNotFoundError:
                return "ask", None, "Missing profile location"
        return residence_answer(f, data) if residence else address_answer(f, data)
    # The base salary rule does not cover equity or bonus expectations.
    if SALARY_RX.search(f["label"]) and EQUITY_RX.search(f["label"]):
        return ("ask", None, "equity / bonus expectation: the user's call") if f["required"] else ("skip", None, None)
    if f["required"] and SALARY_RX.search(f["label"]) and not f["options"] and f["type"] == "input_text" and \
            re.search(r"amount|desired|expect|requirement", f["label"], re.I) and not re.search(r"frequency|currency|type", f["label"], re.I):
        s, t = JOB.get("salary"), salary_target()
        if t is None:
            return "ask", None, SALARY_HOLD
        return "auto", str(t), "settings salary rule: %s" % (
            "posted $%s-$%s" % (format(s[0], ","), format(s[1], ",")) if s else "no posted range -> $%s" % format(t, ","))
    if f["required"] and SALARY_RX.search(f["label"]) and len(f["options"]) > 2:
        if salary_target() is None:
            return "ask", None, SALARY_HOLD
        b = salary_bucket(f["options"])
        if b:
            s = JOB.get("salary")
            return "auto", b, "settings salary rule: $%s for %s" % (format(salary_target(), ","),
                                                                     "posted $%s-$%s" % (format(s[0], ","), format(s[1], ",")) if s else "no posted range")
    if CONSENT_RX.search(f["label"] + " " + " ".join(f["options"])):
        # Only explicitly marked factual rules may override consent detection.
        hit = next((r for r in rules if r.get("over_consent") and _applies(r, f, company, on_linkedin)), None)
        ans = _pick(f, hit) if hit else None
        if ans is None:
            return "consent", None, None
        return "auto", ans, hit.get("src")
    ordered = [r for r in rules if r.get("company")] + [r for r in rules if not r.get("company")]
    for r in ordered:
        if _applies(r, f, company, on_linkedin):
            if r.get("kind") == "ask":   # Explicit review takes priority over automatic answers.
                return "ask", None, r.get("src")
            if r.get("applied_before"):
                # Prior applications at former employers may predate the local record.
                former = any(x.get("kind") == "ask" and x.get("company") and re.search(x["company"], company or "", re.I)
                             for x in rules)
                ans = _applied_before_answer(f, company, bool(r.get("no_when_unknown")) and not former)
            else:
                ans = _pick(f, r)
            if ans is None:
                continue   # matched the label but no option / text fits; try the next rule
            if r.get("kind") == "confirm" and not ok_confirm:
                return "confirm", ans, r.get("src")
            return "auto", ans, r.get("src")
    if START_RX.search(f["label"]) and f["type"] != "textarea":
        text = str(((data or {}).get("profile") or {}).get("start_date") or "").strip() if data is not None \
            else (_start_sources()[1] or "")
        date_field = f.get("ashby_type") == "Date" or f.get("date")
        ans = _as_date(text) if date_field else (None if f["options"] else resolve_date(text) or None)
        if ans:
            return "auto", ans, "profile.start_date"
        return ("ask", None, START_HOLD) if f["required"] else ("skip", None, None)
    if profile_only(f["label"]):
        return ("ask" if f["required"] else "skip"), None, None
    if f["required"] and len(f["options"]) == 1 and f["type"] == "multi_value_single_select":
        if re.search(r"agree|accept|confirm|acknowledg|affirm|certif|\byes\b", f["options"][0], re.I):
            return "consent", None, "single affirmation option"
        if re.search(r"authori[sz]|provide|permit|release|\bsign", f["options"][0], re.I) or \
                USER_CONSENT_RX.search(f["label"]) or USER_LABEL_RX.search(f["label"]):
            return "consent", None, "single option on the user's list"
        return "auto", f["options"][0], "only option"
    if f["type"] == "textarea" and f["required"]:
        return "essay", None, None
    return ("ask" if f["required"] else "skip"), None, None


def normalize(label, company):
    """Question text with the company name masked, for grouping the same question across companies."""
    s = re.sub(r"\s+", " ", label).strip()
    for w in filter(None, re.split(r"[\s,.]+", company or "")[:2]):
        if len(w) > 2:
            s = re.sub(re.escape(w), "<Company>", s, flags=re.I)
    return s


def _decide_all(fs, rules, company, on_linkedin, ok_confirm):
    return [dict(f, kind=k, answer=a, src=s) for f in fs for k, a, s in [decide(f, rules, company, on_linkedin, ok_confirm)]]


# --- Greenhouse ---------------------------------------------------------------------------------------------

def parse_gh_url(u):
    """(token, job_id) from a Greenhouse board / embed URL, else None."""
    p = urllib.parse.urlparse(u or "")
    q = urllib.parse.parse_qs(p.query)
    if "greenhouse.io" not in p.netloc:
        return None
    if q.get("for") and q.get("token"):
        return q["for"][0], q["token"][0]
    m = re.search(r"^/([^/]+)/jobs/(\d+)", p.path)
    return (m.group(1), m.group(2)) if m else None


def gh_fetch(token, job_id):
    return json.load(urllib.request.urlopen(urllib.request.Request(GH_API.format(token, job_id), headers=UA), timeout=25))


def gh_fields(j):
    """Flatten the Greenhouse API job into fields (custom questions, EEOC compliance, demographic questions)."""
    out = []
    for q in j.get("questions", []):
        for f in q["fields"]:
            out.append({"name": f["name"], "label": q["label"].strip(), "type": f["type"], "required": q["required"],
                        "options": [v["label"] for v in f.get("values", [])], "group": "question"})
    for c in j.get("compliance") or []:
        for q in c.get("questions", []):
            for f in q["fields"]:
                out.append({"name": f["name"], "label": q["label"], "type": f["type"], "required": q["required"],
                            "options": [v["label"] for v in f.get("values", [])], "group": "eeoc"})
    dq = j.get("demographic_questions") or {}
    for q in dq.get("questions", []) if isinstance(dq, dict) else []:
        out.append({"name": str(q["id"]), "label": q["label"], "type": q.get("type", "multi_value_single_select"),
                    "required": q.get("required", False), "options": [a["label"] for a in q.get("answer_options", [])],
                    "group": "demographic"})
    return out


def gh_plan(token, job_id, company, on_linkedin, rules=None, ok_confirm=False):
    rules = rules or load_rules()
    j = gh_fetch(token, job_id)
    out = _decide_all(gh_fields(j), rules, company, on_linkedin, ok_confirm)
    # consent boxes that are not questions (a demographic-data checkbox, GDPR processing / retention)
    for dc in j.get("data_compliance") or []:
        for flag, what in (("requires_consent", "data-processing consent"),
                           ("requires_processing_consent", "data-processing consent"),
                           ("requires_retention_consent", "data-retention consent"),
                           ("demographic_data_consent_applies", "demographic-data consent checkbox")):
            if dc.get(flag) and not any(o["label"] == what for o in out):
                out.append({"name": flag, "label": what, "type": "checkbox", "required": True, "options": [],
                            "group": "data_compliance", "kind": "consent", "answer": None, "src": None})
    return {"ats": "greenhouse", "token": token, "job_id": job_id, "title": j.get("title"), "company": company,
            "employment": j.get("employment"), "education": j.get("education"), "fields": out,
            "url": "https://job-boards.greenhouse.io/embed/job_app?for=%s&token=%s" % (token, job_id)}


# --- Ashby --------------------------------------------------------------------------------------------------

ASHBY_TYPES = {"String": "input_text", "LongText": "textarea", "ValueSelect": "multi_value_single_select",
               "MultiValueSelect": "multi_value_multi_select", "Boolean": "multi_value_single_select",
               "File": "input_file", "Number": "input_text", "Date": "input_text", "Email": "input_text",
               "Phone": "input_text", "Location": "input_text"}


def parse_ashby_url(u):
    """(board, job_id) from jobs.ashbyhq.com/{board}/{uuid}[/application], else None."""
    m = re.search(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", u or "")
    if not m:
        return None
    from urllib.parse import unquote
    return (unquote(m.group(1)), m.group(2))


def ashby_fetch(board, job_id):
    body = json.dumps({"operationName": "ApiJobPosting", "query": ASHBY_Q,
                       "variables": {"organizationHostedJobsPageName": board, "jobPostingId": job_id}}).encode()
    req = urllib.request.Request(ASHBY_API, data=body, headers=dict(UA, **{"Content-Type": "application/json"}))
    d = json.load(urllib.request.urlopen(req, timeout=30))
    if d.get("errors"):
        raise RuntimeError(json.dumps(d["errors"])[:300])
    if not d["data"]["jobPosting"]:
        raise RuntimeError("posting not found (closed?)")
    return d["data"]["jobPosting"]


def ashby_fields(jp):
    out = []
    for s in jp["applicationForm"]["sections"]:
        for fe in s["fieldEntries"]:
            f = fe.get("field") or {}
            if not f or f.get("isDeactivated"):
                continue
            t, path = f.get("type"), f.get("path", "")
            opts = ["Yes", "No"] if t == "Boolean" else [o.get("label") for o in (f.get("selectableValues") or [])]
            prof = path.startswith("_systemfield_") or t in ("Email", "Phone", "Location")
            out.append({"name": path, "label": re.sub(r"\s+", " ", f.get("title") or "").strip(),
                        "type": ASHBY_TYPES.get(t, "input_text"), "ashby_type": t, "required": bool(fe.get("isRequired")),
                        "options": opts, "group": "profile" if prof else "question"})
    return out


def ashby_plan(board, job_id, company, on_linkedin, rules=None, ok_confirm=False):
    rules = rules or load_rules()
    jp = ashby_fetch(board, job_id)
    return {"ats": "ashby", "token": board, "job_id": job_id, "title": jp.get("title"), "company": company,
            "limit": jp.get("applicationLimitCalloutHtml"),
            "fields": _decide_all(ashby_fields(jp), rules, company, on_linkedin, ok_confirm),
            "url": "https://jobs.ashbyhq.com/%s/%s/application" % (__import__("urllib.parse").parse.quote(board), job_id)}


def plan_for(url, company, on_linkedin, rules=None, ok_confirm=False, explicit=None):
    """Plan from whichever ATS the URL belongs to; explicit = (ats, token, job_id) overrides the URL."""
    if explicit:
        ats, a, b = explicit
        return (gh_plan if ats == "greenhouse" else ashby_plan)(a, b, company, on_linkedin, rules, ok_confirm)
    t = parse_gh_url(url)
    if t:
        return gh_plan(t[0], t[1], company, on_linkedin, rules, ok_confirm)
    t = parse_ashby_url(url)
    if t:
        return ashby_plan(t[0], t[1], company, on_linkedin, rules, ok_confirm)
    return None
