"""Triage and form checks for job requirements, writing samples and work authorization. Scores stay unchanged."""
import re

_AI = r"(coding agents?|agents?|ai|claude|cursor|copilot|llms?)"
_KLINES = r"(\b\d{1,3}(,\d{3})+|\b\d+(\.\d+)?\s*[kKmM])\+?\s*(lines|loc)\b(?!\s+of\s+(?!code\b)\w)"
_CULTURE = (
    ("agent-written code boasted by volume", re.compile(
        # Require a large code volume. Exclude snippets and log counts.
        _KLINES + r"[^.]{0,100}\b" + _AI + r"\b"
        r"|\b" + _AI + r"\b[^.]{0,60}\b(wrote|written|write|writes|generated|shipped|produced)\b"
        r"[^.]{0,40}(" + _KLINES + r"|\b\d{2,3}\s*%\s*of (our|the|all) code)"
        r"|\b\d{2,3}\s*%\s*of (our|the|all) code\b[^.]{0,40}\b(written|generated|produced|shipped)\b[^.]{0,20}\b(by|with)\s+" + _AI + r"\b",
        re.I)),
    ("expects agent-first workflow", re.compile(
        r"\byou (?:(?:should|must|need to) )?already (work|operate|build|code|ship) (that|this|the same) way\b"
        r"|\bagent[- ]first (workflow|development|engineering)\b|\bmandatory use of coding agents\b", re.I)),
    ("weeks beyond 40 hours", re.compile(
        r"\b(more than|beyond|over|in excess of|exceeds?|exceeding|well past|far more than) (an? |the )?(standard |typical |"
        r"normal |regular )?40[- ]?(hours?|hrs?)\b(?:[- ](?:a |per |work ?|each )?weeks?)?"
        r"|\b([5-9]\d|1[01]\d)\+?[- ]?(hours?|hrs?)\s*(/\s*|[- ](a |per |work ?|each )?)weeks?\b"
        # long days, six- or seven-day weeks, "996"
        r"|\b1[1-6][- ]hour (work ?)?days\b|\b(6|six|7|seven) days (a|per|each) week\b|\b996\b(?=[^.]{0,30}\b(culture|schedule|work|hours)\b)"
        r"|\bwork(ing)? 996\b", re.I)),
)
# "nights and weekends" is not matched: it can mean shift coverage, side projects or market hours.
# Wage-and-hour boilerplate ("overtime for hours worked over 40 hours in a workweek") is not a culture signal
_OVERTIME = re.compile(r"overtime|non-?exempt|time and a half|\bflsa\b|fair labor", re.I)


def _ctx(text, m, n=40):
    return " ".join(text[max(0, m.start() - n):m.end() + n].split())


def _low_range(jd, m):
    r = re.search(r"(\d+)\s*(to|-|–)\s*$", jd[max(0, m.start() - 12):m.start()])
    return bool(r) and int(r.group(1)) <= 40


def culture(jd):
    jd = jd or ""
    hits = []
    for name, rx in _CULTURE:
        for m in rx.finditer(jd):
            if name == "weeks beyond 40 hours" and (_OVERTIME.search(jd[max(0, m.start() - 120):m.end() + 120])
                                                    or _low_range(jd, m)):
                # wage-and-hour boilerplate, or the top of a range starting at 40 or below ("10 to 50 hours"); a range
                # above 40 ("50-60 hours per week") still counts
                continue
            hits.append('%s: "...%s..."' % (name, _ctx(jd, m)))
            break
    if not hits:
        return ""
    return "CULTURE HEADS-UP (no score change; name it before tailoring): " + "; ".join(hits)


def company_rules(company, jd=""):
    """No built-in restrictions for particular employers."""
    return []


_WRITING_WORK = (r"(published |public |technical |recent )*(blog posts?|articles?|tutorials?|writing samples?|technical writing|"
                 r"written work|technical content you('ve| have) (written|published))")
_WRITING_JD = re.compile(
    # A link request may list multiple kinds of work. For verbs alone, require a determiner
    # to distinguish application materials from routine team duties.
    r"\b(links?|urls?) (to|of|for)\b[^.]{0,40}?\b" + _WRITING_WORK + r"\b"
    r"|\b(share|include|submit|send( us)?|attach|provide)\b\s+(us\s+)?(with\s+)?(your|\d+|one or (two|more)|two or three|a few|"
    r"some|any)\b[^.]{0,30}?\b" + _WRITING_WORK + r"\b"
    r"|\bwriting samples?\b|\bportfolio of (your )?(technical )?writing\b", re.I)


def writing_jd(jd):
    m = _WRITING_JD.search(jd or "")
    if not m:
        return ""
    return ('PUBLIC WRITING LINKS ASKED: "...%s..."'
            % _ctx(jd, m))


_WRITING_FIELD = re.compile(
    r"\b(links?|urls?)\b[^?]{0,60}\b(blog posts?|articles?|tutorials?|writing samples?|technical writing|something you('ve| have) "
    r"written|pieces? you('ve| have) written|(your|a piece of|any) (technical )?writing)\b"
    r"|\b(blog posts?|articles?|tutorials?|writing samples?|technical writing|piece of writing)\b[^?]{0,40}\b(links?|urls?)\b"
    r"|\bwriting samples?\b"
    # "Have you written any technical blog posts? If so, share links"
    r"|\b(written|published)\b[^?]{0,40}\b(blog posts?|articles?|tutorials?)\b.{0,60}\b(links?|urls?)\b", re.I)
# a website / portfolio / GitHub box that also mentions a blog is a profile link, not a writing sample
_PROFILE_FIELD = re.compile(r"website|portfolio|github|linkedin|personal (site|page)|homepage", re.I)


def writing_link_field(label):
    lab = label or ""
    return bool(_WRITING_FIELD.search(lab)) and not _PROFILE_FIELD.search(lab)


# a period inside an abbreviation ("U.S.") does not end the sentence
_NP = r"(?:[^.]|\.(?=\S)|(?<=\b[A-Za-z])\.)"
_NO_VISA_JD = re.compile(
    r"\b(authori[sz]ed|eligible|able|permitted|legally allowed) to work\b" + _NP + r"{0,100}?\bwithout\b" + _NP + r"{0,60}?\b(sponsor\w*|visas?)\b"
    r"|\b(not|unable to|cannot|can't|won't|will not|does not|do not|doesn't|don't|isn't|is not able to|are not able to)\b"
    + _NP + r"{0,30}?\b(provid|offer|support|sponsor)\w*\b" + _NP + r"{0,30}?\b(visas?|sponsorship|immigration)\b"
    # The verb sponsor can appear without an object.
    r"|\b(does not|do not|doesn't|don't|will not|won't|cannot|can't|unable to|not able to)\s+(currently\s+)?sponsor\b"
    # Allow modifiers between without and sponsorship.
    r"|\bwithout (the need for |need of |needing |requiring |requirement of |the requirement of )?(current or future |future |any |"
    r"further )?(employer |employment |visa |company |immigration )?sponsorship\b"
    r"|\bnot eligible for (visa |immigration |employment |work )?sponsorship\b"
    r"|\bno (visa |immigration )?sponsorship\b|\bsponsorship (is |will )?not (be )?(available|provided|offered)\b"
    r"|\bsponsorship\s*[:\-]\s*(not available|none|no)\b"
    r"|\b(must|should) not (now or in the future )?require\b" + _NP + r"{0,40}?\bsponsor", re.I)


def no_visa_jd(jd):
    m = _NO_VISA_JD.search(jd or "")
    return _ctx(jd, m, 30) if m else ""


_VISA_STATUS = re.compile(
    r"\bead\b|\bh-?1b\b|\bj-?1\b|\btn visa\b"
    r"|\bvisa (status|type|category)\b|\bimmigration status\b|\bvisa (do )?you (currently )?(hold|have)\b"
    r"|\b(current|type of) (work )?(authori[sz]ation|visa)( status| type)?\b"
    r"|\bwhat (is|are) your (current )?(work )?(authori[sz]ation|visa)\b"
    # "Do you currently hold a visa?", "Are you a U.S. citizen, permanent resident, or on a visa?"
    r"|\b(do|did) you (currently )?(hold|have)\b[^?]{0,20}?\b(a |an )?(visa|ead)\b|\bon an? (work |student )?visa\b", re.I)
# the standard sponsorship question names H-1B only as an example ("require sponsorship for employment visa status
# (e.g., H-1B)?"): not a status question unless it also asks outright whether the applicant is on one
_SPONSOR_ONLY = re.compile(r"\b(requir\w*|need\w*)\b[^?]{0,60}?\bsponsor|\bsponsor\w*\b[^?]{0,40}?\b(requir|need)", re.I)
_DIRECT = re.compile(r"\bare you (currently )?(on|in|holding|a holder of|working on|employed on)\b[^?]{0,40}?"
                     r"\b(ead|h-?1b|j-?1|a visa|visa)\b", re.I)


def visa_status_question(label):
    lab = label or ""
    if _DIRECT.search(lab):
        return True
    return bool(_VISA_STATUS.search(lab)) and not _SPONSOR_ONLY.search(lab)


def portal_only(company, url):
    """No employers require a specific submission channel by default."""
    return ""
