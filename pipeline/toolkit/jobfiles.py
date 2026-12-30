"""Job files: where they live, their frontmatter, dates and events. Plain Python, imported by the CLI tools.

jobs/                                active: ready_to_fill, ready_for_review, submitted, interviewing, deferred, and
                                     found files scored 6+ (or not scored yet)
jobs/parked/                         found files scored under 6 that are not closed yet (30 days from `found`)
jobs/closed/applied/                 finished applications: rejected, submitted with outcome no_response, and any
                                     closed file with an `applied:` date
jobs/closed/never-applied/YYYY-MM/   finished, never applied: skipped, and found files scored under 6 over 30 days old;
                                     YYYY-MM is the file name's date prefix, so a file's month folder never changes

folder() is the one placement rule (front matter + file name + today); place() moves a file there, and set_status.py,
close_stale.py and the writers all go through it. Readers that must see everything (dedup, application limits, resume
retro, build_db) use paths(); triage, fill and apply order use paths(closed=False), which includes parked/. find()
resolves a basename (or a stale path) in any folder.

Dates are flat frontmatter fields so every simple parser still works:
    applied: YYYY-MM-DD
    outcome: assessment
    outcome_at: YYYY-MM-DD
    events: "YYYY-MM-DD submitted; YYYY-MM-DD assessment"
    viewed (an "application viewed" email) is an event only: it keeps status submitted and never sets outcome
"""
import datetime
import glob
import json
import math
import os
import re
import sys
import time
import urllib.parse

PIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = os.environ.get("CENTOIST_JOBS") or os.path.join(PIPELINE, "jobs")   # override: tests point it at a temp dir
CLOSED = os.path.join(JOBS, "closed")
CLOSED_STATUS = {"rejected", "skipped"}
STALE_DAYS = 30
NO_RESPONSE_DAYS = 30
RESULTS = ("rejected", "assessment", "interview", "offer", "role_closed")
OUTCOME = {"rejected": "rejected", "interviewing": "interview"}


PARKED_DIR = "parked"
APPLIED_DIR = "applied"            # under CLOSED
NEVER_DIR = "never-applied"        # under CLOSED, then YYYY-MM
_DATE_PREFIX = re.compile(r"^(\d{4})-(\d{2})-\d{2}")


def paths(active=True, closed=True, parked=None, root=None):
    """Job files, sorted by basename. active: jobs/ plus jobs/parked/ (parked follows active unless given);
    closed: every folder under jobs/closed/ (applied/, never-applied/YYYY-MM/, and any file still flat in closed/).
    root: another jobs/ folder to read the same layout from (build_index.py's root argument, tests)."""
    jobs = root or JOBS
    cl = os.path.join(root, "closed") if root else CLOSED
    out = []
    if active:
        out += glob.glob(os.path.join(jobs, "*.md"))
    if active if parked is None else parked:
        out += glob.glob(os.path.join(jobs, PARKED_DIR, "*.md"))
    if closed:
        out += glob.glob(os.path.join(cl, "*.md"))
        out += glob.glob(os.path.join(cl, APPLIED_DIR, "*.md"))
        out += glob.glob(os.path.join(cl, NEVER_DIR, "*", "*.md"))
    return sorted(out, key=os.path.basename)


def index(active=True, closed=True, root=None):
    """{basename: path} for every job file (one scan; relink.py and other bulk lookups use it instead of find())."""
    return {os.path.basename(p): p for p in paths(active=active, closed=closed, root=root)}


def month_of(name, fm=None):
    """YYYY-MM for jobs/closed/never-applied/: the file name's date prefix (the day the file was created), else the
    `found` date, else 'undated'."""
    m = _DATE_PREFIX.match(os.path.basename(name))
    if m:
        return "%s-%s" % m.groups()
    f = str((fm or {}).get("found") or "")
    return f[:7] if re.match(r"\d{4}-\d{2}", f) else "undated"


def find(name, root=None):
    """A job file by basename (or a stale jobs/ path) wherever it is now; the name unchanged when there is none.
    A few direct checks (jobs/, parked/, closed/applied/, the name's month folder, the old flat closed/), then one glob
    over the month folders. root: another jobs/ folder with the same layout (write_jobs.py --out, tests)."""
    b = os.path.basename(name)
    jobs = root or JOBS
    cl = os.path.join(root, "closed") if root else CLOSED
    never = os.path.join(cl, NEVER_DIR)
    dirs = [jobs, os.path.join(jobs, PARKED_DIR), os.path.join(cl, APPLIED_DIR)]
    m = _DATE_PREFIX.match(b)
    if m:
        dirs.append(os.path.join(never, "%s-%s" % m.groups()))
    dirs.append(cl)
    for d in dirs:
        p = os.path.join(d, b)
        if os.path.exists(p):
            return p
    hits = glob.glob(os.path.join(glob.escape(never), "*", glob.escape(b)))   # a file whose month is not its prefix
    return hits[0] if hits else name


# Paths and git arguments that come from child output or job files (#6). find() keeps its fallback (the name
# unchanged) for the parent's own command lines; a name a subagent wrote goes through find_existing().
_JOB_NAME = re.compile(r"\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]+\.md")
_GIT_REV = re.compile(r"[A-Za-z0-9._~^/@{}-]+")


def under_dir(path, root):
    """True when path resolves (symlinks and '..' followed) to something strictly inside root."""
    if not path or not root:
        return False
    r = os.path.normcase(os.path.realpath(root))
    p = os.path.normcase(os.path.realpath(path))
    try:
        return p != r and os.path.commonpath([r, p]) == r
    except ValueError:   # another drive
        return False


def find_existing(name, root=None):
    """The existing job file a bare basename names (YYYY-MM-DD-<slug>.md, '.md' added when missing), in any folder
    under jobs/ (or root), else None. A path, '..', a drive or any other shape is None: unlike find(), never the name
    back, so a subagent's key cannot point anywhere else."""
    if not isinstance(name, str) or "/" in name or "\\" in name or ":" in name or ".." in name:
        return None
    name = name if name.endswith(".md") else name + ".md"
    if not _JOB_NAME.fullmatch(name):
        return None
    jobs = root or JOBS
    p = find(name, root=root)
    return p if p != name and os.path.isfile(p) and under_dir(p, jobs) else None


def valid_git_rev(rev):
    """rev when it is a plain git revision (HEAD~1, a sha, a branch, main@{1}) that cannot read as an option, else None."""
    if not isinstance(rev, str) or not rev or rev.startswith("-") or ".." in rev or not _GIT_REV.fullmatch(rev):
        return None
    return rev


def valid_git_relpath(rel):
    """rel when it is a clean repo-relative path (forward slashes, no '..', '.', empty part, leading '-' or '/',
    drive, ':' or control character), else None."""
    if not isinstance(rel, str) or not rel or rel.startswith(("-", "/")) or "\\" in rel or ":" in rel or _CTRL.search(rel):
        return None
    if any(part in ("", ".", "..") or part.startswith("-") for part in rel.split("/")):
        return None
    return rel


def git_spec(spec):
    """(rev, rel) from 'git:REV:relative/path', checked with valid_git_rev and valid_git_relpath; ValueError otherwise."""
    parts = spec.split(":", 2) if isinstance(spec, str) else []
    if len(parts) != 3 or parts[0] != "git" or not valid_git_rev(parts[1]) or not valid_git_relpath(parts[2]):
        raise ValueError("not git:REV:relative/path with a plain revision and a clean path: %r" % (spec,))
    return parts[1], parts[2]


_JSON = json.JSONDecoder()


def _fm_value(v):
    """Read a single front matter value, preserving quoted strings and embedded punctuation."""
    v = v.strip()
    if v.startswith('"'):
        try:
            s, end = _JSON.raw_decode(v)
            rest = v[end:].strip()
            if isinstance(s, str) and (not rest or rest.startswith("#")):
                return s
        except ValueError:
            pass
        # not valid JSON (write_jobs puts a raw title between quotes): the text up to the last quote, if only a
        # comment follows it
        last = v.rfind('"')
        rest = v[last + 1:].strip()
        if last > 0 and (not rest or rest.startswith("#")):
            return v[1:last]
    return v.split(" #")[0].strip().strip('"')


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fm = {}
    # one key per "\n" line: str.splitlines() also breaks on U+2028, U+0085, \x1c-\x1e and \x0b / \x0c, which a
    # posting could hide inside a value to start a key of its own (#5)
    for line in (m.group(1) if m else "").split("\n"):
        k, _, v = line.partition(":")
        fm[k.strip()] = _fm_value(v)
    return fm


def read(path):
    with open(path, encoding="utf-8") as f:
        return frontmatter(f.read())


# Front matter values (#5). Posting fields (company, title, location, urls, dates) come from board APIs and job pages,
# and triage fields from a subagent that read them: a line break in one would close the --- block early or add a key
# of its own (status, score, apply_url, form_url, hold, released). Every writer formats values through fm_val() /
# set_fields(), so a value is always one line and reads back as itself.
_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")        # C0 / C1 controls and the Unicode line separators
_CTRL_RUN = re.compile(r"[ \t]*[\x00-\x1f\x7f-\x9f\u2028\u2029]+[ \t]*")
_NEEDS_QUOTES = re.compile(r'[:#;]|^\s|\s$|^"|"$')
# written bare, as the writers always have: an http(s) url with no space or quote, and an ISO date / time
_SAFE_BARE = re.compile(r'^(?:https?://[^\s"]+|\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?)$',
                        re.I)
_FM_KEY = re.compile(r"^[A-Za-z0-9_-]+$")
_URL_BAD = re.compile(r'[\s"<>\\^`{|}]')
_ATS = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
_RESUME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+()-]{0,79}$")


def clean_val(v):
    """One line of text: every run of control characters / line breaks (with the spaces around it) becomes one space,
    then strip. None is ''."""
    return "" if v is None else _CTRL_RUN.sub(" ", str(v)).strip()


def _quote(s):
    """JSON-quote on one line. json.dumps escapes C0 controls; C1 controls and U+2028 / U+2029 stay raw with
    ensure_ascii=False, so escape those too."""
    return re.sub(r"[\x7f-\x9f\u2028\u2029]", lambda m: "\\u%04x" % ord(m.group()), json.dumps(s, ensure_ascii=False))


def fm_val(v, quote=False):
    """A posting / triage value formatted for one front matter line: clean_val() first, then JSON-quoted when quote is
    set or the text needs it (':', '#', ';', edge spaces or quotes); urls and ISO dates stay bare. Numbers pass as is."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    s = clean_val(v)
    if quote:
        return _quote(s)
    if _SAFE_BARE.match(s):
        return s
    return _quote(s) if _NEEDS_QUOTES.search(s) else s


def valid_http_url(v):
    """The url when it is a plain http(s) url with a host (no spaces, quotes, angle brackets, backslashes or control
    characters), else None. javascript:, data:, file:, mailto: and relative urls are None."""
    if not isinstance(v, str) or _CTRL.search(v):   # refused, never stripped into a valid url (a trailing \n too)
        return None
    s = v.strip()
    if not re.match(r"https?://", s, re.I) or _URL_BAD.search(s):
        return None
    try:
        u = urllib.parse.urlsplit(s)
        u.port   # raises on a bad port
    except ValueError:
        return None
    return s if u.hostname else None


def valid_score(v):
    """A triage score: a finite int / float (not bool) from 0 to 10, else None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v if math.isfinite(v) and 0 <= v <= 10 else None


def valid_resume(v):
    """A resume track name (a profile/resumes/ folder name, optionally with a short note in parentheses), else None."""
    s = v.strip() if isinstance(v, str) and not _CTRL.search(v) else ""   # a control character refuses it
    return s if _RESUME.fullmatch(s) and s.lower() != "archive" and ".." not in s else None


def valid_ats(v):
    """An ats vendor word (greenhouse, lever, other, ...): letters, digits, '_', '-', '.', else None."""
    s = v.strip() if isinstance(v, str) and not _CTRL.search(v) else ""   # a control character refuses it
    return s if _ATS.fullmatch(s) else None


def _val(v):
    """set_fields() formatting: keeps the text (a line break is escaped inside quotes, not dropped), quoting when
    needed. An already JSON-quoted one-line string (applicants.fields) passes as is."""
    if isinstance(v, str) and len(v) >= 2 and v[0] == v[-1] == '"' and not _CTRL.search(v):
        try:
            if isinstance(json.loads(v), str):
                return v
        except ValueError:
            pass
    if isinstance(v, str) and (_NEEDS_QUOTES.search(v) or _CTRL.search(v)):
        return _quote(v)
    return v


def write(path, text, tries=6):
    """Write a job file with brief retries for transient Windows locks."""
    for i in range(tries):
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.25 * (i + 1))


def set_fields(path, fields, after="status"):
    """Set frontmatter keys (replace in place, else insert after the `after:` line). Keys must be [A-Za-z0-9_-]; values
    go through _val(), so each stays on its own line (#5)."""
    for k in fields:
        if not (isinstance(k, str) and _FM_KEY.fullmatch(k)):
            raise ValueError("invalid front matter key: %r" % (k,))
    t = open(path, encoding="utf-8").read()
    head, sep, body = t.partition("\n---\n")
    for k, v in fields.items():
        line = f"{k}: {_val(v)}"
        ek, ea = re.escape(k), re.escape(str(after))
        if re.search(rf"^{ek}:.*$", head, re.M):
            head = re.sub(rf"^{ek}:.*$", lambda m: line, head, count=1, flags=re.M)
        else:
            if re.search(rf"^{ea}:.*$", head, re.M):
                head = re.sub(rf"^({ea}:.*)$", lambda m: m.group(1) + "\n" + line, head, count=1, flags=re.M)
            else:
                head += "\n" + line  # no `after:` line: append at the end of the frontmatter
            after = k  # keep new keys in the order given
    write(path, head + sep + body)


AI_HOLD = "employer bars AI-assisted applications: you complete it"
_AI = r"\b(?:generative\s+AI|AI|artificial intelligence|ChatGPT|large language models?|LLMs?)\b"
_AI_BAR = re.compile(
    r"\b(?:do not|don't|must not|may not|cannot|can't|please refrain from|not permitted to|never)"
    r" (?:use|employ|rely on|using|submit|allow|accept)\b[^.!?]{0,80}?" + _AI +
    r"|\bno (?:use of |use of any |use of any form of )?" + _AI + r"(?:[- ](?:tools?|assist\w*|generated|written|use)\b| allowed\b)"
    r"|" + _AI + r"[^.!?]{0,70}?\b(?:prohibited|forbidden|not (?:allowed|permitted|accepted)|will (?:be rejected|disqualify))\b"
    r"|\b(?:without (?:the )?(?:use of |using |assistance (?:of|from) )?|(?:prohibit|ban)s? (?:the )?(?:use of )?)" + _AI +
    r"|\b(?:did not|have not|haven't|didn't) (?:use|used)\b[^.!?]{0,40}?" + _AI, re.I)


def bars_ai(text, *, form=False):
    """Recognize explicit restrictions on AI use by applicants."""
    text = " ".join((text or "").replace("’", "'").split())
    for m in _AI_BAR.finditer(text):
        context = text[max(0, m.start()-100):m.end()+100]
        if re.search(r"\b(?:we|our team) (?:do not|don't) use\b", text[max(0, m.start()-12):m.end()], re.I):
            continue
        if form or re.search(r"\b(?:applic\w+|apply\w*|cover letters?|resumes?|answers?|responses?|essays?|submissions?|candidates?)\b",
                     context, re.I) or re.fullmatch(r"(?:please )?" + re.escape(m[0]) + r"(?: tools?)?[.!]?", text, re.I):
            return True
    return False


def ai_hold(path, form=""):
    """Persist a non-overridable hold when a posting or live form bars AI assistance."""
    if path:
        text = open(path, encoding="utf-8").read()
        fm = frontmatter(text)
        if fm.get("hold") == AI_HOLD:
            return True
        if bars_ai(jd_text(text)) or bars_ai(form, form=True):
            set_fields(path, {"status": "ready_for_review", "hold": AI_HOLD})
            return True
        return False
    return bars_ai(form, form=True)


def events(fm):
    out = []
    for e in (fm.get("events") or "").split(";"):
        d, _, name = e.strip().partition(" ")
        if d:
            out.append((d, name.strip()))
    return out


def add_event(path, day, name):
    """Record an event; also sets applied (first submit) and outcome / outcome_at (latest result)."""
    fm = read(path)
    ev = events(fm)
    if (day, name) not in ev:
        ev.append((day, name))
    ev.sort()
    fields = {"events": "; ".join(f"{d} {n}" for d, n in ev)}
    if name == "submitted" and not fm.get("applied"):
        fields["applied"] = day
    if name in RESULTS and (day >= (fm.get("outcome_at") or "") or fm.get("outcome") == "no_response"):
        fields["outcome"], fields["outcome_at"] = name, day
    elif name == "no_response" and not fm.get("outcome"):
        fields["outcome"], fields["outcome_at"] = name, day
    set_fields(path, fields)



def found_on_linkedin(path):
    """Check the posting URL and source metadata for LinkedIn attribution."""
    fm = frontmatter(open(path, encoding="utf-8").read())
    url = str(fm.get("url") or "")
    raw = str(fm.get("posted_raw") or "")
    return "linkedin.com/" in url or bool(re.search(r"linkedin", raw, re.I))

CHANNELS = ("easy_apply", "ats", "indeed", "email", "wellfound", "yc")
_ATS_VENDORS = {"ashby", "greenhouse", "lever", "workday", "amazon", "avature", "successfactors", "oracle", "icims",
                "workable", "rippling", "paylocity", "keka", "clearcompany", "smartrecruiters", "taleo", "paycom",
                "jobvite", "jazzhr"}

_ATS_HOSTS = {
    "jobs.jobvite.com": "jobvite",
    "app.jazz.co": "jazzhr",
    "jobs.ashbyhq.com": "ashby",
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
    "apply.workable.com": "workable",
    "jobs.smartrecruiters.com": "smartrecruiters",
    "ats.rippling.com": "rippling",
}
_ATS_HOST_SUFFIXES = (
    ("applytojob.com", "jazzhr"),
    ("myworkdayjobs.com", "workday"),
    ("myworkdaysite.com", "workday"),
    ("icims.com", "icims"),
)


def ats_from_url(url):
    """The ATS vendor an apply url's host belongs to (_ATS_HOSTS / _ATS_HOST_SUFFIXES), else None. Only http(s) urls."""
    import urllib.parse
    u = str(url or "").strip().strip('"').strip()
    if not re.match(r"https?://", u, re.I):
        return None
    try:
        host = (urllib.parse.urlsplit(u).hostname or "").rstrip(".").lower()
    except ValueError:
        return None
    if not host:
        return None
    if host in _ATS_HOSTS:
        return _ATS_HOSTS[host]
    for dom, vendor in _ATS_HOST_SUFFIXES:
        if host == dom or host.endswith("." + dom):
            return vendor
    return None


def ats_fix(fm):
    """(old, new) when the file still says ats: linkedin and its apply_url is on a known ATS host, else None. LinkedIn
    finds keep ats: linkedin even when the application goes to the employer's ATS."""
    ats = str(fm.get("ats") or "").strip().strip('"').strip().lower()
    if ats != "linkedin":
        return None
    vendor = ats_from_url(fm.get("apply_url"))
    return (ats, vendor) if vendor else None


def fix_ats(path):
    """Rewrite ats: from the apply url when ats_fix() says so; returns (old, new) or None. set_status.py on submit."""
    fix = ats_fix(read(path))
    if fix:
        set_fields(path, {"ats": fix[1]})
    return fix


def ats_report(root=None):
    """Read-only: {vendor: count} of job files (active, parked and closed) whose ats: linkedin would be corrected."""
    out = {}
    for p in paths(root=root):
        try:
            fm = read(p)
        except (OSError, UnicodeDecodeError):
            continue
        fix = ats_fix(fm)
        if fix:
            out[fix[1]] = out.get(fix[1], 0) + 1
    return out


def channel(fm):
    """Infer the submission channel from the job record."""
    ch = str(fm.get("channel") or "").strip().strip('"').lower()
    if ch:
        return ch
    ats = str(fm.get("ats") or "").strip().strip('"').lower()
    au = str(fm.get("apply_url") or "").strip().strip('"').lower()
    if ats == "linkedin":
        host = _url_host(au)
        on_li = host == "linkedin.com" or host.endswith(".linkedin.com") or host == "lnkd.in"
        off_site = au.startswith("mailto:") or (bool(host) and not on_li)
        if not off_site:
            return "easy_apply"
    elif ats in _ATS_VENDORS:
        return "ats"
    # by scheme / parsed host, never a substring (a Lever url ending ?source=indeed.com is not Indeed Apply)
    if au.startswith("mailto:"):
        return "email"
    h = _url_host(au)

    def on(*domains):
        return any(h == d or h.endswith("." + d) for d in domains)
    if on("indeed.com"):
        return "indeed"
    if on("wellfound.com"):
        return "wellfound"
    if on("workatastartup.com", "ycombinator.com"):
        return "yc"
    return "ats"


def _url_host(url):
    """Lower-case host of an http(s) url ('' for anything else); userinfo and port dropped."""
    m = re.match(r"^https?://([^/?#]*)", str(url or "").strip(), re.I)
    if not m:
        return ""
    return m.group(1).rsplit("@", 1)[-1].split(":", 1)[0].lower().rstrip(".")


_EA = r"(?:the\s+|an?\s+|linkedin(?:'s)?\s+)*easy[\s-]?apply\b"
_EA_NEG = re.compile(
    r"\b(?:instead\s+of|rather\s+than|other\s+than|not|no|never|skip(?:ped|ping|s)?|without"
    r"|avoid(?:ed|ing|s)?|declin(?:ed|ing)|bypass(?:ed|ing)?)\s+"
    r"(?:(?:apply|applied|submit|submitted|sent|go|went)\s+)?"
    r"(?:(?:via|through|with|using|on|use|uses|used)\s+)?" + _EA,
    re.I,
)
_EA_POS = re.compile(
    r"\b(?:via|through|with|using|on)\s+" + _EA
    + r"|\(\s*" + _EA + r"\s*\)"
    + r"|\beasy[\s-]?apply\s*(?::\s*|\s+)(?:application\s+)?(?:submitted|sent|done|completed?)\b",
    re.I,
)


def note_says_easy_apply(note):
    """True when a submit note affirms the application went through LinkedIn Easy Apply ("via Easy Apply", "Easy
    Apply submitted", "applied on Easy Apply"); a negated mention ("instead of Easy Apply") anywhere makes it False."""
    note = str(note or "")
    if _EA_NEG.search(note):
        return False
    return bool(_EA_POS.search(note))


def score_of(fm):
    """Parse a numeric score, returning None for missing or invalid values."""
    try:
        s = float(str(fm.get("score") or "").strip())
    except ValueError:
        return None
    return s if math.isfinite(s) else None   # "nan" / "inf" parse as floats but are not scores


def is_closed(fm, today=None):
    if fm.get("status") in CLOSED_STATUS:
        return True
    if fm.get("status") == "submitted" and fm.get("outcome") == "no_response":
        return True
    if fm.get("status") == "found" and fm.get("found"):
        score = score_of(fm)
        today = today or datetime.date.today()
        age = (today - datetime.date.fromisoformat(fm["found"][:10])).days
        # under 6 closes after STALE_DAYS; so does a blank / unparsable score: never triaged, and stale by then
        return (score is None or score < 6) and age > STALE_DAYS
    return False


def no_response_due(fm, today=None):
    """The day a submitted file with no outcome passes NO_RESPONSE_DAYS (applied + 30), or None when it has not (or
    has an outcome, or no readable applied date)."""
    if fm.get("status") != "submitted" or fm.get("outcome"):
        return None
    try:
        due = datetime.date.fromisoformat(str(fm.get("applied") or "")[:10]) + datetime.timedelta(days=NO_RESPONSE_DAYS)
    except ValueError:
        return None
    return due if due < (today or datetime.date.today()) else None


def mark_no_response(path, today=None):
    """Record outcome no_response (event 'no_response', dated applied + 30) on a silent submitted file. Returns True
    when it marked one. place() then moves it to closed/applied/; set_status.py with any real result reopens it."""
    due = no_response_due(read(path), today)
    if not due:
        return False
    add_event(path, due.isoformat(), "no_response")
    return True


def was_applied(fm):
    """A closed file that went out: an `applied:` date, status rejected (role_closed included), or submitted with
    outcome no_response."""
    return bool(str(fm.get("applied") or "").strip()) or fm.get("status") == "rejected" or (
        fm.get("status") == "submitted" and fm.get("outcome") == "no_response")


def folder(fm, name, today=None):
    """Determine the destination relative to the jobs directory."""
    if is_closed(fm, today=today):
        if was_applied(fm):
            return "closed/" + APPLIED_DIR
        return "closed/%s/%s" % (NEVER_DIR, month_of(name, fm))
    if fm.get("status") == "found":
        s = score_of(fm)
        # a blank / unparsable score is untriaged: it stays in jobs/ while young (is_closed closes it after 30 days)
        if s is not None and s < 6:
            return PARKED_DIR
    return ""


def folder_path(rel):
    """The absolute directory for a folder() value."""
    if not rel:
        return JOBS
    if rel == "closed" or rel.startswith("closed/"):
        return os.path.join(CLOSED, *rel.split("/")[1:])
    return os.path.join(JOBS, *rel.split("/"))


def place(path, today=None):
    """Move the file to the folder folder() names for it (jobs/, parked/, closed/applied/ or
    closed/never-applied/YYYY-MM/). Returns its path now."""
    want = folder_path(folder(read(path), os.path.basename(path), today=today))
    if os.path.normcase(os.path.dirname(os.path.abspath(path))) == os.path.normcase(os.path.abspath(want)):
        return path
    dst = os.path.join(want, os.path.basename(path))
    if os.path.exists(dst) and not os.path.samefile(dst, path):
        # never overwrite: another file with this name is already there (two copies of one role). Leave this one
        # where it is and say so; callers keep working with the path they had
        print("jobfiles.place: NOT MOVED, %s already exists in %s; left at %s" % (
            os.path.basename(path), want, os.path.dirname(os.path.abspath(path))), file=sys.stderr)
        return path
    os.makedirs(want, exist_ok=True)
    os.replace(path, dst)
    return dst


_TITLE_STOP = {"the", "and", "of", "a", "an", "for", "to", "in", "at", "with", "team"}


def near_dups(company, title, existing, ckey=None):
    """Compare titles at the same company by overlapping words."""
    ck = ckey or (lambda s: re.sub(r"[^a-z0-9]", "", s.lower()))
    words = lambda s: {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in _TITLE_STOP}
    t = words(title)
    out = []
    for c, ti, base in existing:
        if ck(c) != ck(company):
            continue
        o = words(ti)
        if o == t:
            continue           # exact matches are the callers' DUP
        if len(t & o) >= 4 and len(t ^ o) <= 1:
            out.append(base)
    return out


_JD_LINE = re.compile(r"(?m)^## Job description[ \t]*$")
# One definition of a line in a job file body, shared by the writers and every section reader (#7): a line ends at
# '\n', and '\r\n' or a bare '\r' is a '\n' (what open() makes of them when a reader loads the file).
_EOL = re.compile(r"\r\n?")
# The other characters str.splitlines() breaks at; demote_jd also quotes a heading that follows one of them.
_ODD_BREAK = "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
_HEADING_START = re.compile(r"(?m)(?:^|(?<=[%s]))(#+[ \t])" % _ODD_BREAK)


def eol(text):
    """text with '\r\n' and a bare '\r' as '\n': the line breaks job-file readers see."""
    return _EOL.sub("\n", text or "")


def head(text):
    """Everything before the first line that is exactly '## Job description' (line ends as eol()), else the whole
    text. The JD is the posting's own text: every parser of our sections (Notes, Gaps, Essay drafts, markers) reads
    only this part, so a posting cannot plant a section or marker of ours (Centoist #7)."""
    t = eol(text)
    m = _JD_LINE.search(t)
    return t[:m.start()] if m else t


def demote_jd(text):
    """Text with line ends as eol() and every Markdown heading line ('# ', '## ', ...) quoted as '> # ...', also one
    after a line separator such as U+2028, so a posting (or triage text written from it) cannot open a section of ours
    when the writers save it; every other character stays as it was (#7)."""
    return _HEADING_START.sub(r"> \1", eol(text))


def _heading(name):
    return re.compile(r"(?m)^## %s[ \t]*$" % re.escape(name))


def section(text, name, to_end=False):
    """The body of our '## <name>' section: the text after the first line that is exactly '## <name>' (trailing
    spaces allowed) up to the next '## ' line, or with to_end up to the job description. Read from head(text) only, and
    never from a mention inside a line ('> ## Notes' in a quoted heading), so neither the posting nor triage text can
    open a section of ours. None when the file has no such section (#7)."""
    t = head(text)
    m = _heading(name).search(t)
    if not m:
        return None
    rest = t[m.end():]
    if to_end:   # as the old split on '\n## Job description': without the newline before that line
        return rest[:-1] if rest.endswith("\n") and _JD_LINE.search(eol(text)) else rest
    return rest.split("\n## ", 1)[0]


def jd_text(text, default=""):
    """The job description: the text after the first line that is exactly '## Job description', the same line head()
    stops at (line ends as eol()); default when there is none (#7)."""
    t = eol(text)
    m = _JD_LINE.search(t)
    return t[m.end():] if m else default


def essays(path):
    """[(prompt, draft)] from a job file's '## Essay drafts' section. Expected layout (modes/tailor.md -> Essay drafts):
    a heading line `### Prompt: "<prompt>"` (or `**Prompt ...:** "<prompt>"`), the draft, then `Resume facts used:`
    (or the next prompt / section). A leading 'Draft:' or '(N words)' line is dropped."""
    text = head(open(path, encoding="utf-8").read())   # never a draft planted in the JD (#7)
    m = _heading("Essay drafts").search(text)   # the heading line, not a mention or a quoted '> ## Essay drafts'
    if not m:
        return []
    sec = text[m.start():]
    nxt = re.search(r"\n## (?!Essay drafts)", sec)
    sec = sec[:nxt.start()] if nxt else sec
    out = []
    sec = re.sub(r"(?m)^### Prompt:?[ \t]*'(.+)'([^\n']*)$",
                 lambda m: '### Prompt: "%s"%s' % (m.group(1).replace("''", "'").replace('"', "'"), m.group(2)), sec)
    sec = re.sub(r'(?m)^### Prompt:[ \t]*(?=[^ \t"\'\n])([^\n]+)$', r"### \1", sec)
    pat = re.compile(r'(?:(?:### Prompt[^\n"]*|\*\*Prompt[^\n"]*\*\*)\s*"([^"\n]+)"[^\n]*|### (?!Prompt)([^\n]+))\n(.*?)'
                     r'(?=\n(?:Resume|Bank|Facts|Sources)[^\n]{0,40}?(?:facts )?used|\n### |\n\*\*Prompt|\Z)', re.S)
    for m in pat.finditer(sec):
        body = re.sub(r"^\s*(Draft( \(\d+ words\))?:\s*)", "", m.group(3).strip())
        body = re.sub(r"^\(\d+ words[^)]*\)\s*", "", body).strip()
        heads = list(re.finditer(r"(?m)^(?:\**Draft\b[^\n]*|[^\n]*(?:pasted|waiting for review)[^\n]*):\**[ \t]*$", body))
        if heads:
            body = body[heads[-1].end():].strip()
        NOTE = (r"status: waiting for review|facts used|STYLE\.md|\(resume[,)]|\((?:CLAUDE\.md|(?:pipeline/)?(?:modes|ops)/[\w-]+\.md)|"
                r"(?:CLAUDE\.md|AGENTS\.md|(?:modes|ops)/[\w-]+\.md)\s*(?:->|\u2192)|canary|\bpasted\b|"
                r"waiting for review|^Helper text|^Note:|^\(?Limit|confirm that is your|^\(\d[\d,]* (?:words|characters)\b")
        paras = [p for p in body.split("\n\n") if p.strip()]
        while paras and re.search(NOTE, paras[-1], re.I | re.M):
            paras.pop()
        while paras and re.search(NOTE, paras[0], re.I | re.M):
            paras.pop(0)
        body = "\n\n".join(paras).strip()
        if body:
            prompt = re.sub(r"\s*\((?:required|optional)\b[^)]*\)\s*$", "", (m.group(1) or m.group(2)).strip(), flags=re.I)
            out.append((prompt, body))
    return out
