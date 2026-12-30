"""Hold by default: no final submit click without the user's say-so.

settings.json "submit":
    "hold" (the default: also when the key is absent, null or anything other than the exact string "auto"): every final
            submit / apply / send-application click needs a per-form approval recorded with run/approve.py.
    "auto"  clean forms are submitted under AGENTS.md -> Submit or hold (still through the pre-submit gate).
The private profile's hold-all.json or CENTOIST_SUBMIT=hold refuses every guarded click and key, approvals included.
Neither switch can turn auto on.

A per-form approval is bound to the browser tab, not to url parsing. The user approves with the finished form on
screen, and the final click happens in that same tab moments later, so run/approve.py records the tab itself:
    {"<job file name>": {"date": "2099-12-28T14:03:00+00:00", "words": "<the user's own words>",
                         "tab": "<CDP target id>", "url": "<page url at approval>", "host": "<its host>",
                         "ids": ["<posting ids>"], "source_url": "<job URL if the form dropped an ID>",
                         "pinned": true (only for exact forms), "path": "<job file>", "cleared_hold": "<hold text>"}}
One record per job (keyed by the job file's name: files move between jobs/ folders, the name stays). It is valid for
0 <= age < APPROVAL_HOURS (aware UTC; malformed, naive, future or out-of-range dates never count, see _when), and
set_status.py removes it before it writes `submitted`. A toolkit URL load on the tab (core.goto_url / open_tab) turns
it into a {"cleared": "navigation"} marker without the words, so the guard can say the form needs a new approval.
Writes take a lock file and a unique temp file, so an approval
and a clear never undo each other. Each record is validated on its own: a malformed neighbour never breaks a valid one.

guard() in hold mode allows a final click only when
- the job (JOB=, or the one usable approval bound to this tab) has a live approval;
- its job file exists, is readable, has a status, and that status is not submitted / closed;
- the current tab is the approved tab (same CDP target id; a closed, reopened or different tab is refused);
- the current host equals the host at approval and the shared site's tenant or pinned URL still matches;
- the page shows no posting id that conflicts with one recorded at approval (posting_ids(): known positions only).
In auto mode guard() needs no approval, but a job that is already submitted / closed is still refused.

final_action() is the one classifier of final controls, shared by core.control_guard() (toolkit click helpers) and
run/_common.check_click() (runner click steps): it reads the resolved control (label, tag, type, role, href, form) and
page signals (ADP's Electronic Signature step, Talemetry's "STEP n OF n", search / filter forms, filled fields).

Every refusal is one SystemExit line that says what to do. Hit-tests that do not click never call guard().
Plain Python (no browser): core.submit_guard() passes it the tab url and target id; jazzhr.py / jobvite.py call it
directly with the same two.
"""
import contextlib
import datetime
import json
import os
import re
import stat
import tempfile
import time
from functools import cache
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit, urlunsplit

import profile as _profile

APPROVALS = _profile.PROFILE / "submit-approvals.json"
APPROVAL_HOURS = 24
# The hold: line a clean form gets in hold mode (set_status.py JOB ready_for_review "<note>" --hold READY_HOLD).
# approve.py removes a hold that starts with READY_PREFIX (any case), since the approval is its release; every other
# hold still needs cli/release_hold.py.
READY_HOLD = "ready to send: waiting for your go-ahead"
READY_PREFIX = "ready to send"
ENV = "CENTOIST_SUBMIT"
HOLD_ALL = _profile.PROFILE / "hold-all.json"
CLOSED_STATUSES = ("submitted", "interviewing", "rejected", "skipped")
APPROVE_CMD = ('SUB="<unique URL substring>" JOB=JOBFILE WORDS="<their words>" '
               'browser-harness < toolkit/run/approve.py')
_CLEARED = ("a toolkit navigation on its tab cleared it. The form needs a new approval: ask the user again with it on "
            "screen and never reuse their earlier words")
LOCK_WAIT = 10.0      # seconds to wait for another writer
LOCK_STALE = 60.0     # a lock file older than this was left by a crashed writer
UTC = datetime.timezone.utc


class Refused(SystemExit):
    """guard() refused the click (a SystemExit, so the harness prints one line, not a traceback)."""


def is_ready_hold(hold):
    """The ready-to-send hold a clean form gets in hold mode (prefix match, any case)."""
    return str(hold or "").strip().strip('"').strip().lower().startswith(READY_PREFIX)


def _file_hold():
    """Only an absent marker means off. Never print the saved words."""
    try:
        info = HOLD_ALL.lstat()
    except FileNotFoundError:
        return ""
    except OSError:
        return "unreadable hold-all.json"
    try:
        if not stat.S_ISREG(info.st_mode):
            return "unreadable hold-all.json"
        data = json.loads(HOLD_ALL.read_text(encoding="utf-8"))
    except OSError:
        return "unreadable hold-all.json"
    except (ValueError, RecursionError):
        return "malformed hold-all.json"
    if not isinstance(data, dict) or data.keys() - {"date", "words"} or not isinstance(data.get("words", ""), str):
        return "malformed hold-all.json"
    when = _when(data)
    return "hold-all.json since " + when.isoformat() if when else "malformed hold-all.json"


def hold_all_status():
    """One line for the guard, startup and digest, or empty when both switches are off."""
    env = ENV + "=hold" if os.environ.get(ENV, "").strip().lower() == "hold" else ""
    sources = ", ".join(filter(None, (_file_hold(), env)))
    return f"hold-all is on ({sources}). No submissions, even with approval." if sources else ""


def set_hold_all(on, words=None):
    if on:
        record = {"date": _now().isoformat(timespec="seconds")}
        if words:
            record["words"] = words
        HOLD_ALL.parent.mkdir(parents=True, exist_ok=True)
        _save(record, HOLD_ALL)
    else:
        HOLD_ALL.unlink(missing_ok=True)


def mode():
    """Either hold-all switch takes precedence over settings and approvals."""
    if hold_all_status():
        return "hold-all"
    try:
        value = _profile.setting("submit")
    except (OSError, ValueError):
        return "hold"
    return "auto" if value == "auto" else "hold"


# ---------------------------------------------------------------- the store

def _now(now=None):
    now = now or datetime.datetime.now(UTC)
    return now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)


def _key(job):
    return os.path.basename(str(job or "")).strip()


def load(path=None):
    """{job file name: record}; {} when the file is absent or unreadable. Records are not validated here (valid())."""
    try:
        data = json.loads((path or APPROVALS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and not k.startswith("_") and isinstance(v, dict)}


@contextlib.contextmanager
def _locked(path):
    """Serialize read-modify-write of the store across processes (an O_EXCL lock file next to it)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    deadline = time.monotonic() + LOCK_WAIT
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > LOCK_STALE:
                    os.remove(lock)
                    continue
            except OSError:
                continue
            if time.monotonic() > deadline:
                raise SystemExit("REFUSED: %s is locked by another writer; retry in a moment" % path.name)
            time.sleep(0.02)
    try:
        yield
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


def _save(data, path):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=1))
        for attempt in range(50):          # Windows: a reader holding the file open makes the rename fail briefly
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 49:
                    raise
                time.sleep(0.04)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _update(fn, path=None):
    """Run fn(data) under the lock and save what it returns (None: nothing to save). Returns fn's second value."""
    path = path or APPROVALS
    with _locked(path):
        data = load(path)
        new, result = fn(data)
        if new is not None:
            _save(new, path)
    return result


def _when(record):
    """The record's date as an aware UTC datetime, or None when it is missing, malformed, naive or out of range. The
    one place a date is parsed: listing, validity and every refusal message use it, so none of them can raise."""
    try:
        when = datetime.datetime.fromisoformat(str(record.get("date")))
        return when.astimezone(UTC) if when.tzinfo is not None else None   # no timezone: malformed
    except (TypeError, ValueError, AttributeError, OverflowError):
        return None


def age_problem(record, now=None):
    """None when 0 <= age < APPROVAL_HOURS; else why not ('expired', 'dated in the future', 'no valid date')."""
    when = _when(record) if isinstance(record, dict) else None
    if when is None:
        return "no valid date"
    try:
        age = _now(now) - when
    except OverflowError:
        return "no valid date"
    if age < datetime.timedelta(0):
        return "dated in the future"
    if age >= datetime.timedelta(hours=APPROVAL_HOURS):
        return "expired (%d h)" % APPROVAL_HOURS
    return None


def expired(record, now=None):
    return age_problem(record, now) is not None


def _host(url):
    try:
        s = urlsplit(str(url or "").strip())
        host = s.hostname
    except (ValueError, TypeError):
        return None
    if s.scheme not in ("http", "https") or not host:
        return None
    return host.lower().rstrip(".")


def problem(record, now=None):
    """None for a complete approval inside its window (date, the user's words, a tab id, the url and host at approval);
    else why not. Never raises."""
    try:
        if not isinstance(record, dict):
            return "not a record"
        if record.get("cleared"):
            return _CLEARED
        if not (isinstance(record.get("words"), str) and record["words"].strip()):
            return "no words"
        if not (isinstance(record.get("tab"), str) and record["tab"].strip()):
            return "no tab (approve again with run/approve.py on the form's tab)"
        if not isinstance(record.get("host"), str) or _host(record.get("url")) != record["host"]:
            return "no page url"
        ids = record.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            return "bad ids"
        expected = posting_ids(record["url"]) | posting_ids(record.get("source_url"))
        if set(ids) != expected or ambiguous_ids(expected):
            return "bad ids"
        return age_problem(record, now)
    except Exception:  # noqa: BLE001 (a damaged record is simply not valid)
        return "damaged record"


def valid(record, now=None):
    return problem(record, now) is None


def approve(job, words, tab, url, now=None, path=None, cleared_hold=None, source_url=None, pinned=False):
    """Record the user's go-ahead for this one job on this one tab (replacing an earlier approval for the job). A ready
    hold cleared by an earlier approval of the same job is kept, so revoke can still restore it. Returns the record."""
    if not str(words or "").strip():
        raise ValueError("the user's own words are required")
    if not str(tab or "").strip():
        raise ValueError("the tab's id could not be read; approve with run/approve.py on the form's tab")
    host = _host(url)
    if not host:
        raise ValueError("the tab's url could not be read (%r); open the form and approve again" % str(url)[:80])
    record = {"date": _now(now).replace(microsecond=0).isoformat(), "words": str(words).strip(), "tab": str(tab),
              "url": str(url), "host": host, "ids": sorted(posting_ids(url))}
    if pinned:
        record["pinned"] = True
    if source_url:
        record["source_url"] = source_url
        record["ids"] = sorted(posting_ids(url) | posting_ids(source_url))
    if ambiguous_ids(record["ids"]) or _contradicts(fragment_ids(url), record["ids"]):
        raise ValueError("conflicting posting ids on the form or in the job file")
    if os.path.isfile(str(job)):
        record["path"] = os.path.abspath(str(job))

    def put(data):
        for name, rec in data.items():
            if (name != _key(job) and rec.get("tab") == tab and valid(rec, now)
                    and job_problem(name, rec) is None):
                raise ValueError("this tab already has a live approval for %s. Verify JOB= and SUB=" % name)
        old = data.get(_key(job))
        keep = cleared_hold or (old.get("cleared_hold") if isinstance(old, dict) else None)
        if keep:
            record["cleared_hold"] = str(keep)
        data[_key(job)] = record
        return data, record
    return _update(put, path)


def clear(job, path=None):
    """Remove this job's approval (set_status.py before it writes submitted). Returns the removed record or None."""
    def drop(data):
        rec = data.pop(_key(job), None)
        return (data if rec is not None else None), rec
    return _update(drop, path)


def clear_tab(tab, path=None, now=None):
    """Before a toolkit URL load (including reuse of an ID-less form): every approval on this tab becomes a marker
    {"cleared": "navigation", "tab", "date"}, so the guard can say why the send is refused. The user's words and the
    saved ready-to-send hold are not kept: the form needs a new approval."""
    path = path or APPROVALS
    if not path.exists():
        return
    if not tab:
        raise Refused("SUBMIT HOLD: cannot identify the tab before navigation. Reattach with SUB=")

    def drop(data):
        hit = [k for k, r in data.items() if r.get("tab") == tab and not r.get("cleared")]
        for k in hit:
            data[k] = {"cleared": "navigation", "tab": tab, "date": _now(now).replace(microsecond=0).isoformat()}
        return (data if hit else None), None
    _update(drop, path)


def cleared_on(tab, path=None):
    """Job names whose approval on this tab a toolkit navigation cleared."""
    return sorted(k for k, r in load(path).items() if tab and r.get("cleared") and r.get("tab") == tab)


# ---------------------------------------------------------------- posting ids (known positions only)

# query keys that name a posting; tracking / session / campaign keys never count
_ID_KEYS = {"gh_jid", "ashby_jid", "jobid", "job_id", "jid", "requisitionid", "requisition_id", "reqid", "req_id", "req",
            "postingid", "posting_id", "currentjobid", "jobreqid", "jobpostingid", "job", "pid", "opportunityid",
            "positionid", "jobopeningid", "jobcode", "rx_jobid", "r_id", "tj_id", "showjob", "rpid"}
# the segment after one of these names a posting (any length, with a digit): /job/45678, /jobs/view/4012345678,
# /apply/<JazzHR token>, /j/<Workable code>
_ID_AFTER = {"job", "jobs", "requisition", "requisitions", "preview", "posting", "postings", "position", "positions",
             "opening", "openings", "view", "j", "apply", "jobdetail", "opportunity", "vacancy", "vacancies"}
# containers whose next segment is a site / tenant / board, never a posting
_CONTAINER = {"sites", "careersection", "jobboard", "company", "portal"}
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_TOKEN = re.compile(r"[a-z0-9][a-z0-9_.-]*")


def _tok(v):
    v = str(v or "").strip().lower()
    return v if _TOKEN.fullmatch(v) and re.search(r"\d", v) else None


def _split(url, *, employer_routes=False):
    try:
        s = urlsplit(str(url or "").strip())
        host = s.hostname
    except (ValueError, TypeError):
        return None
    if s.scheme not in ("http", "https") or not host:
        return None
    path, query = s.path, s.query
    if employer_routes and s.fragment.startswith(("/", "!/")) and _site(host.lower().rstrip(".")) not in _SHARED:
        route, _, args = s.fragment.lstrip("!").partition("?")
        path += route
        query += "&" + args
    segs = [unquote(x) for x in path.split("/") if x]
    q = {}
    for k, v in parse_qsl(query, keep_blank_values=True):
        q.setdefault(k.lower(), []).append(v)
    return host.lower().rstrip("."), segs, q


def domain(host, suffix):
    return host == suffix or host.endswith("." + suffix)


def _workday(host):
    return host.endswith((".myworkdayjobs.com", ".myworkdaysite.com"))


def posting_ids(url):
    """The posting ids a url shows, read only from positions that name a posting (whole tokens, any length):
    - Workday: the requisition at the end of the posting slug after /job/ or /details/ (Backend-Engineer_R0012345 ->
      r0012345, ..._JR-12345 -> jr-12345); never the career-site or location segments;
    - SmartRecruiters: the numeric posting after the company, and the oneclick publication uuid as 'pub:<uuid>';
    - Paylocity Jobs/Details and Jobs/Apply, JazzHR tokens (case sensitive on app.jazz.co), Talemetry applications
      (a jobs.talemetry.com careers posting number is 'tm:<n>', another kind);
    - elsewhere: the segment after a posting marker (/job/, /jobs/, /requisitions/, /view/, /apply/, /j/ ...) that has
      a digit, uuids in the path (not a tenant's board uuid), known posting query keys (gh_jid, ashby_jid, jobId, job,
      opportunityId ...), Greenhouse embed `token`, ADP `r`, Taleo Business Edition `rid`.
    Tracking, session and campaign values, sites, locations and tenant names never count."""
    parts = _split(url, employer_routes=True)
    if parts is None:
        return set()
    host, segs, q = parts
    low = [x.lower() for x in segs]
    ids = set()
    site = _site(host)
    if site not in _SHARED:
        # A CMS can have its own numeric slug and query numbers alongside the vendor's posting ID.
        handoff = q.get("gh_jid", []) + q.get("ashby_jid", [])
        if any(handoff):
            return {t for t in map(_tok, handoff) if t}
    route_id = _route_id(host, segs, q)
    if route_id:
        ids.add(route_id)
    if site in _COMPANY_QUERY:
        ids.update(t for t in map(_tok, q.get("career_job_req_id", ())) if t)
    ids.update("seq:" + t for t in map(_tok, q.get("jobseqno", ())) if t)
    if _workday(host):
        for i, seg in enumerate(low):
            if seg in ("job", "details"):
                rest = low[i + 1:]
                if "apply" in rest:
                    rest = rest[:rest.index("apply")]
                if rest:
                    slug = rest[-1]
                    t = _tok(slug.rsplit("_", 1)[1] if "_" in slug else slug)
                    if t:
                        ids.add(t)
                break
    elif host.removeprefix("www.") in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        if low[:2] == ["oneclick-ui", "company"]:
            if "publication" in low and low.index("publication") + 1 < len(low):
                u = low[low.index("publication") + 1]
                if _UUID.fullmatch(u):
                    ids.add("pub:" + u)
        elif len(low) > 1:
            m = re.match(r"\d{6,}", low[1])
            if m:
                ids.add(m.group(0))
    elif not route_id:
        for i, seg in enumerate(low):
            prev = low[i - 1] if i else ""
            if not segs[i].isascii():
                continue  # lower() folds look-alikes such as the Kelvin sign into ASCII
            if prev in _CONTAINER or (i == 1 and ((site == "dover.com" and prev == "apply")
                                                  or (site in ("comeet.co", "comeet.com") and prev == "jobs"))):
                continue
            if _UUID.fullmatch(seg):
                ids.add(seg)
            elif site == "workable.com" and prev == "j" and _TOKEN.fullmatch(seg):
                ids.add(seg)  # A Workable shortcode can be all letters.
            elif prev == "application" and domain(host, "talemetry.com") and _TOKEN.fullmatch(seg):
                ids.add(seg)
            elif prev in _ID_AFTER:
                t = _tok(seg)
                if t:
                    ids.add(t)
    for k, values in q.items():
        if k in _ID_KEYS or (k == "token" and domain(host, "greenhouse.io") and low[:1] == ["embed"]) or \
                (k == "r" and domain(host, "adp.com")) or (k == "rid" and _TBE.fullmatch(host.removeprefix("www."))):
            ids.update(t for t in map(_tok, values) if t)
    if host.removeprefix("www.") == "jobs.talemetry.com":
        # Careers posting numbers and apply.talemetry.com application UUIDs are different kinds of ID.
        return {i if _ns(i) else "tm:" + i for i in ids}
    return ids


def fragment_ids(url):
    """Posting ids in a shared site's hash route (#/jobs/<id>, #/?jobId=<id>). Conflict evidence only: they never
    supply a tenant, never confirm a match and never satisfy a route. posting_ids() already reads employer routes."""
    try:
        s = urlsplit(str(url or "").strip())
        host = (s.hostname or "").lower().rstrip(".")
    except (ValueError, TypeError):
        return set()
    if not host or _site(host) not in _SHARED or not s.fragment.startswith(("/", "!/")):
        return set()
    route, _, args = s.fragment.lstrip("!").partition("?")
    return posting_ids(urlunsplit((s.scheme, s.netloc, route, args, "")))


def _contradicts(ids, against):
    """Ids of a kind `against` has that it does not contain."""
    kinds = {_ns(i) for i in against}
    return sorted(i for i in ids if _ns(i) in kinds and i not in against)


def fragment_clash(left, right):
    """Hash-route ids on one URL that the other URL's ids contradict (or the URL's own path and query ids)."""
    for a, b in ((left, right), (right, left)):
        clash = _contradicts(fragment_ids(a), posting_ids(b) | fragment_ids(b))
        if clash:
            return clash
    return []


def _ns(i):
    return i.split(":", 1)[0] if ":" in i else ""


def ambiguous_ids(ids):
    return len({_ns(i) for i in ids}) != len(ids)


def id_conflict(page_ids, approved_ids):
    """The page's posting ids that conflict with the approved ones: ids of a kind the approval has, that it does not
    have (a SmartRecruiters publication uuid and a numeric posting id are different kinds)."""
    approved = set(approved_ids or ())
    kinds = {_ns(i) for i in approved}
    clash = sorted(i for i in (page_ids or ()) if _ns(i) in kinds and i not in approved)
    return clash or (sorted(page_ids) if ambiguous_ids(page_ids) else [])


# ---------------------------------------------------------------- posting and tenant comparisons

@cache
def _suffix_rules():
    # Offline Public Suffix List, including private domains. The default rule covers single-label suffixes.
    lines = Path(__file__).with_name("public_suffixes.dat").read_text(encoding="ascii").splitlines()
    return {rule for line in lines if not line.startswith("//") for rule in line.split()}


def _site(host):
    """Registrable domain. Never group IP addresses or a public suffix with its tenants."""
    if not host or ":" in host or host.rsplit(".", 1)[-1].isdigit():
        return host
    try:
        labels = host.encode("idna").decode().split(".")
    except UnicodeError:
        return host
    rules = _suffix_rules()
    for i in range(len(labels) - 1):
        suffix = ".".join(labels[i:])
        if "!" + suffix in rules:
            return suffix
        if suffix in rules or "*." + ".".join(labels[i + 1:]) in rules:
            return ".".join(labels[max(0, i - 1):])
    return ".".join(labels[-2:])


# Known board routes. Each path expression captures the tenant and stops at a route boundary.
# The first expression matches the host labels before the vendor domain (after optional www).
_LOCALE = r"[a-z]{2}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|\d{3}))?"
_PATH_TENANTS = {
    "greenhouse.io": (r"(?:job-)?boards(?:\.eu)?", r"([^/]+)(?:/jobs(?:/.*)?)?"),
    "lever.co": (r"jobs(?:\.eu)?", r"([^/]+)(?:/[^/]+(?:/apply)?)?"),
    "ashbyhq.com": ("jobs", r"([^/]+)(?:/[^/]+(?:/application)?)?"),
    "gem.com": ("jobs", r"([^/]+)(?:/[^/]+(?:/apply)?)?"),
    "smartrecruiters.com": ("jobs|careers", r"(?:oneclick-ui/company/)?([^/]+)(?:/(?:publication/|\d).*)?"),
    "workable.com": ("apply", r"([^/]+)(?:/j/[^/]+(?:/.*)?)?"),
    "jobvite.com": ("jobs", r"(?:careers/)?([^/]+)(?:/job(?:/.*)?)?"),
    "rippling.com": ("ats", rf"(?:{_LOCALE}/)?([^/]+)/jobs(?:/.*)?"),
    "adp.com": ("myjobs", r"([^/]+)/(?:cx|apply)(?:/.*)?"),
    "ultipro.com": (r"recruiting\d*", r"([^/]+)/jobboard(?:/.*)?"),
    "people-jobs.com": ("", r"([^/]+)/apply(?:/.*)?"),
    "revolutpeople.com": ("", r"([^/]+)/public(?:/.*)?"),
    "myworkdaysite.com": (r"wd\d+", rf"(?:{_LOCALE}/)?recruiting/([^/]+)(?:/.*)?"),
    "dayforcehcm.com": (r"(?:jobs|[a-z]+\d+)?",
                        rf"(?:([^/]+)/candidateportal|{_LOCALE}/([^/]+)/(?:candidateportal|[^/]+/jobs)|"
                        rf"candidateportal/(?:{_LOCALE}/(?!posting/|jobs/))?([^/]+))(?:/.*)?"),
    "paycomonline.net": ("", r"(?:v4/ats/web\.php/)?portal/([^/]+)(?:/.*)?"),
    "dover.com": ("app", r"apply/([^/]+)(?:/.*)?"),
    "talemetry.com": ("jobs", r"([^/]+)(?:/.*)?"),
    "clearcompany.com": ("apply", r"([^/]+)"),
    "comeet.co": ("", r"jobs/([^/]+)(?:/.*)?"),
    "comeet.com": ("", r"jobs/([^/]+)(?:/.*)?"),
}
_COMPANY_QUERY = {"successfactors.com", "successfactors.eu", "sapsf.com", "ns2cloud.com"}
_QUERY_TENANTS = {
    "workforcenow.adp.com": ("cid", "client"),
    "recruiting.adp.com": ("c",),
    "paycomonline.net": ("clientkey",),
}
_TBE = re.compile(r"[a-z0-9-]+\.tbe\.taleo\.net")  # Taleo Business Edition pods: the company is in org=
# Match the whole prefix. Infrastructure labels before or after the company are vendor-specific.
_HOST_TENANTS = {
    "myworkdayjobs.com": r"([^.]+)\.wd\d+",
    "oraclecloud.com": r"([^.]+)\.fa(?:\.[^.]+)?",
    "teamtailor.com": r"(?:careers\.)?([^.]+)(?:\.(?:na|eu|apac))?",
    "paycomonline.net": r"([^.]+)\.us-(?:east|west)",
    "hibob.com": r"(?:careers\.)?([^.]+)(?:\.careers)?",
    **{site: r"(?:careers\.)?([^.]+)" for site in (
        "keka.com", "zohorecruit.com", "zohorecruit.eu", "zohorecruit.in",
        "inforcloudsuite.com", "taleo.net", "icims.com", "phenompro.com", "applytojob.com",
        "clearcompany.com", "bamboohr.com", "breezy.hr", "avature.net", "pinpointhq.com",
        "applicantpro.com", "isolvedhire.com", "eightfold.ai", "paradox.ai")},
}
_STATIC = {"www", "recruit", "recruiting", "careers", "career", "mingle-portal", "view", "job", "jobs", "auth",
           "apply", "embed", "j", "api", "app", "application", "candidateportal", "portal", "posting", "oneclick-ui",
           "company", "publication", "mascsr", "default", "login", "jobboard", "details", "public", "cx", "search", "review",
           "olivia", "hrmdirect", "pcs", "my", "candidate", "external", "confirmation", "thanks", "signin", "tbe",
           "sites"}
# A denylist: an unknown vendor-wide host label or path word still reads as a tenant until it is listed here.
# Bare language codes Dayforce puts before or after CandidatePortal (two-letter company slugs such as hp still count).
_LANGS = {"en", "fr", "de", "es", "it", "pt", "nl", "ja", "zh", "ko", "pl", "sv", "da", "fi", "no", "nb", "cs", "hu",
          "ro", "tr", "ru", "ar", "he", "el", "th", "vi"}
# Only these routes carry a posting or application identifier independent of a tenant.
_PAYLOCITY = r"(?:recruiting/)?jobs/(?:details|apply)/(\d+)"
_ID_ROUTES = {
    "recruiting.paylocity.com": _PAYLOCITY,
    "2000recruiting.paylocity.com": _PAYLOCITY,
    "app.jazz.co": r"apply/(?:job/)?([a-z0-9]+)(?:/[^/]+)?",
    "apply.talemetry.com": rf"(?:application|apply)/({_UUID.pattern}|[0-9]+)(?:/step/\d+)?",
}
_SHARED = set(_PATH_TENANTS) | set(_HOST_TENANTS) | _COMPANY_QUERY | {h.split(".", 1)[1] for h in _ID_ROUTES}


def _route_id(host, segs, q):
    name = host.removeprefix("www.")
    if re.fullmatch("(?:" + _PATH_TENANTS["greenhouse.io"][0] + r"|app)\.greenhouse\.io", name):
        tokens = q.get("token", [])
        if ([s.lower() for s in segs] == ["embed", "job_app"] and "for" not in q
                and len(tokens) == 1 and re.fullmatch("[0-9]+", tokens[0])):
            return tokens[0]
    if name == "apply.workable.com" and len(segs) in (2, 3) and segs[0].lower() == "j" \
            and [s.lower() for s in segs[2:]] in ([], ["apply"]) and re.fullmatch("[A-Za-z0-9]+", segs[1]):
        # The short-link code is global: cli/workable_form.py fetches a form by code with no company.
        return segs[1].lower()
    pattern = _ID_ROUTES.get(name)
    if pattern and domain(name, "paylocity.com"):
        # A title may contain encoded slashes. Only the real route through the numeric ID matters.
        segs = segs[:4 if segs and segs[0].lower() == "recruiting" else 3]
    if pattern and not any("/" in s for s in segs):
        match = re.fullmatch(pattern, "/".join(segs), re.I | re.ASCII)
        if match and match[1].lower() not in _STATIC:
            return match[1] if domain(host, "jazz.co") else match[1].lower()
    return None


def board(url):
    """Host and tenant, when a known route exposes one unambiguous company."""
    parts = _split(url)
    if parts is None:
        return None, None
    host, segs, q = parts
    site = _site(host)
    name = host.removeprefix("www.")
    prefix = name.removesuffix(site).rstrip(".")
    values = []
    keys = _QUERY_TENANTS.get(name, ("org",) if _TBE.fullmatch(name) else ())
    if site in _HOST_TENANTS and urlsplit(url).netloc.isascii():
        match = re.fullmatch(_HOST_TENANTS[site], prefix)
        if match and match[1] not in _STATIC:
            values.append(match[1])
    if site in _COMPANY_QUERY:
        keys = ("company",)
    if site in _PATH_TENANTS and not any("/" in s for s in segs):
        hosts, route = _PATH_TENANTS[site]
        if name == "jobs.dover.com":
            hosts, route = "jobs", rf"([^/]+)/{_UUID.pattern}"
        embed = site == "greenhouse.io" and bool(segs) and segs[0].lower() == "embed"
        if re.fullmatch(hosts, prefix) or (embed and prefix == "app"):
            path = "/".join(segs)
            if embed:
                keys = ("for",)
            else:
                match = re.fullmatch(route, path, re.I | re.ASCII)
                if match:
                    values.extend(v for v in match.groups() if v)
    # Workforce Now's cid and client are different namespaces. Prefer cid, but never accept duplicate keys.
    if any(len(q.get(key, ())) > 1 for key in keys):
        return host, None
    values.extend(next((q[key] for key in keys if key in q), ()))
    if not values or not all(v.isascii() for v in values):
        return host, None
    slugs = {v.lower() for v in values}
    slug = slugs.pop() if len(slugs) == 1 else None
    if not slug or slug in _STATIC:
        return host, None
    if site == "dover.com" and prefix == "app" and re.fullmatch("[a-z]", slug):
        return host, None
    if site == "dayforcehcm.com" and (slug in _LANGS or ("-" in slug and re.fullmatch(_LOCALE, slug))):
        return host, None
    if not all(_TOKEN.fullmatch(word) for word in (slug.split(" ") if site == "ashbyhq.com" else [slug])):
        return host, None
    return host, slug


def _people_pair(a, b):
    return {a, b} == {"people-jobs.com", "revolutpeople.com"}


def tenant_conflict(left, right):
    lh, ls = board(left)
    rh, rs = board(right)
    a, b = _site(lh), _site(rh)
    if a not in _SHARED or (a != b and not _people_pair(a, b)):
        return False
    if ls or rs:
        if a == b and a in ("greenhouse.io", "workable.com") and not (ls and rs):
            # A Greenhouse token-only embed and a Workable short link identify a global posting even when the other
            # URL names its tenant.
            embed, board_url = (right, left) if ls else (left, right)
            route = _route_id(*_split(embed))
            return not route or route not in posting_ids(board_url)
        return ls != rs
    # A query parameter or arbitrary numeric path cannot substitute for a global posting route.
    posting = _route_id(*_split(left))
    if a == b == "greenhouse.io":
        return not posting or posting != _route_id(*_split(right))  # boards. and app. embeds share token ids
    return lh != rh or not posting or posting != _route_id(*_split(right))


def _successfactors_form(source, page):
    """Only a verified exact form can inherit a company from a matching requisition."""
    parts = _split(source)
    if not parts:
        return False
    sh, _, q = parts
    ph, path, dest = _split(page)
    return (sh == ph and _site(sh) in _COMPANY_QUERY and bool(board(source)[1]) and "company" not in dest
            and len(path) == 3 and [s.lower() for s in path[:2]] == ["talentcommunity", "apply"]
            and path[2].isascii() and path[2].isdigit() and q.get("career_job_req_id") == [path[2]])


def _form_handoff(source, page):
    """Secondary links that need a verified destination. Check posting IDs separately."""
    sh, path, _ = _split(source)
    ph, dest, _ = _split(page)
    first = path[0].lower() if path else ""
    if sh.removeprefix("www.") == "workforcenow.adp.com" and ph.removeprefix("www.") == "myjobs.adp.com":
        # A Workforce Now CID and a MyJobs slug are in different namespaces.
        return first == "mascsr" and bool(board(source)[1] and board(page)[1])
    if sh.removeprefix("www.") == "jobs.talemetry.com" and ph.removeprefix("www.") == "apply.talemetry.com":
        # The careers posting names the company; the application UUID is site-wide.
        return bool(board(source)[1] and _route_id(*_split(page)))
    return _site(ph) in _COMPANY_QUERY and _successfactors_form(source, page)


def posting_conflict(left, right, *, verified_form=False):
    a, b = posting_ids(left), posting_ids(right)
    if ambiguous_ids(a | b):
        return True
    return tenant_conflict(left, right) and not (verified_form and _form_handoff(left, right))


def _mapped(source, page):
    """These URL formats carry the destination's posting ID, even across domains."""
    sh, ph = _site(_host(source)), _site(_host(page))
    if not sh or not ph:
        return False
    q = _split(source)[2]
    return ((ph == "greenhouse.io" and any(q.get("gh_jid", ())))
            or (ph == "ashbyhq.com" and any(q.get("ashby_jid", ())))
            or _people_pair(sh, ph))


def same_posting(job_url, page_url, *, redirects=False):
    """Positive ID match. Resume lookup stays on the exact host except for a Greenhouse embed."""
    jh, ph = _host(job_url), _host(page_url)
    if not jh or not ph or posting_conflict(job_url, page_url):
        return False
    if not posting_ids(job_url) & posting_ids(page_url):
        return False
    if jh == ph or (redirects and _site(jh) == _site(ph)):
        return True
    return _mapped(job_url, page_url) and (redirects or domain(ph, "greenhouse.io"))


def _sources(fm):
    for field in ("form_url", "apply_url", "url"):
        url = str(fm.get(field) or "").strip()
        if _host(url):
            yield field, url


def _describe(field, url):
    ids = ", ".join(sorted(posting_ids(url) | fragment_ids(url))) or "no posting ID"
    host, tenant = board(url)
    return "%s names %s on %s%s" % (field, ids, host, " (tenant %s)" % tenant if tenant else "")


_UNKNOWN_FORM = ("URL shape not recognized: verify this is the job's company and posting, then record this exact form "
                 "URL as form_url: and approve again")


def _same_form(left, right):
    return left.partition("#")[0] == right.partition("#")[0]


def _unknown_form(url):
    host, tenant = board(url)
    return _site(host) in _SHARED and not tenant and not _route_id(*_split(url))


def approval_match(fm, page, *, opening=False):
    """Check comparable URLs. Return the source of missing IDs and whether the send must stay on this exact URL."""
    host, tenant = board(page)
    site = _site(host)
    if not site:
        raise ValueError("the form URL could not be read. Verify SUB=")
    page_ids = posting_ids(page)
    own = _contradicts(fragment_ids(page), page_ids)
    if own:
        raise ValueError("the tab's hash route names posting %s, not %s. Check the posting on the form's tab"
                         % (", ".join(own), ", ".join(sorted(page_ids))))
    sources = list(_sources(fm))
    exact = opening or any(f == "form_url" and _same_form(u, page) for f, u in sources)
    pinned = _unknown_form(page)
    if pinned and not exact:
        raise ValueError(_UNKNOWN_FORM)
    # A known SuccessFactors handoff must still agree on the source company and requisition.
    if pinned and site in _COMPANY_QUERY and re.fullmatch(r"/talentcommunity/apply/[0-9]+/?", urlsplit(page).path, re.I):
        for _, url in sources:
            sh, _, query = _split(url)
            if _site(sh) == site and ("company" in query or "career_job_req_id" in query):
                if not _same_form(url, page) and not _successfactors_form(url, page):
                    raise ValueError("cannot verify the tenant and requisition for the SuccessFactors form")
    evidence = None
    matched = False
    verified = exact
    checked = [("tab", page)]
    for field, url in sources:
        local = _site(_host(url)) == site
        if not local and not _mapped(url, page):
            continue  # An employer CMS or a discovery site has its own ID space.
        if _form_handoff(url, page) and not verified:
            raise ValueError("verify this company's application form and record its URL as form_url: in the job file")
        for name, other in checked:
            if fragment_clash(url, other):
                # Hash-route ids only ever refuse; no pin or verified form overrides them.
                raise ValueError("job file %s conflicts with %s. Check the posting ID, JOB= and SUB="
                                 % (_describe(field, url), _describe(name, other)))
            if not posting_conflict(url, other, verified_form=verified):
                continue
            # A pin can supply missing tenant evidence, never override conflicting tenants or posting IDs.
            if (_unknown_form(url) or _unknown_form(other)) and not ambiguous_ids(posting_ids(url) | posting_ids(other)):
                if not exact:
                    raise ValueError(_UNKNOWN_FORM)
                pinned = True
                continue
            raise ValueError("job file %s conflicts with %s. Check the tenant, posting ID, JOB= and SUB="
                             % (_describe(field, url), _describe(name, other)))
        if field == "form_url" and ((tenant and board(url) == (host, tenant))
                                    or (_host(url) == host and _route_id(*_split(url)) == _route_id(*_split(page))
                                        and _route_id(*_split(page)))):
            verified = True
        checked.append((field, url))
        ids = posting_ids(url)
        if not local and not ids.intersection(page_ids):
            continue
        matched = True
        if ids - page_ids or (not evidence and not tenant and board(url)[1]):
            evidence = url
    if not matched and not opening:
        saved = "; ".join(_describe(f, u) for f, u in sources) or "the job file has no url, apply_url or form_url"
        raise ValueError("no job URL or recognized handoff matches this tab (%s; %s). Verify JOB= and SUB=; if this "
                         "tab is the verified application form, record its URL as form_url: in the job file"
                         % (_describe("tab", page), saved))
    return evidence, pinned


def approval_source(fm, page, *, opening=False):
    """Validate the destination and return the source carrying any missing posting IDs."""
    return approval_match(fm, page, opening=opening)[0]


def sweep_verdict(job_fields: dict, tab_url: str) -> str:
    """Run the hold approval's URL checks only (approval_match): no profile, approvals store, job status, AI hold or
    other-job check, and nothing is written. Returns "ok" or the refusal text."""
    try:
        approval_source(job_fields, tab_url)
    except ValueError as exc:
        return str(exc)
    return "ok"


def check_other_jobs(path, fm, page):
    """A same-site guess loses to another active job's posting ID or exact application URL."""
    import jobfiles

    def strength(fields):
        """(2: shared posting ID, 1: exact URL, 0: neither; the field that matched)."""
        sources = list(_sources(fields))
        for field, url in sources:
            if same_posting(url, page, redirects=True):
                return 2, field
        return next(((1, f) for f, u in sources if u == page), (0, None))

    own = strength(fm)[0]
    if own == 2:
        return
    for other in jobfiles.paths(closed=False):
        if _key(other) == _key(path):
            continue
        try:
            fields = jobfiles.read(other)
            level, field = strength(fields)
            if fields.get("status") not in ("ready_to_fill", "ready_for_review") or level <= own:
                continue
            approval_source(fields, page)
        except (OSError, ValueError):
            continue
        raise ValueError("this tab matches %s better than %s (%s; %s, while %s has %s). Verify JOB= and SUB="
                         % (_key(other), _key(path), _describe("tab", page),
                            _describe("its " + field, dict(_sources(fields))[field]), _key(path),
                            "; ".join(_describe(f, u) for f, u in _sources(fm)) or "no saved URL"))


# ---------------------------------------------------------------- the job file at use time

def _job_file(job, record):
    """The job file now (files move between jobs/ folders): the path given, the path recorded, or jobfiles.find."""
    for p in (str(job or ""), str((record or {}).get("path") or "")):
        if p and os.path.isfile(p):
            return p
    try:
        import jobfiles
        p = jobfiles.find(_key(job))
    except Exception:  # noqa: BLE001
        return None
    return p if p and os.path.isfile(p) else None


def job_status(job, record=None):
    """The job file's status ('' when it has none), or None when the file cannot be found or read."""
    p = _job_file(job, record)
    if not p:
        return None
    try:
        with open(p, encoding="utf-8") as f:
            head = f.read().split("\n---", 1)[0]
    except (OSError, UnicodeDecodeError):
        return None
    m = re.search(r"^status:[ \t]*\"?([A-Za-z_]+)", head, re.M)
    return m.group(1).lower() if m else ""


def job_problem(job, record=None):
    """None when the job file can still be sent for; else why not (missing / unreadable / no status / closed)."""
    status = job_status(job, record)
    if status is None:
        return "the job file for %s was not found or could not be read, so its status cannot be checked" % _key(job)
    if not status:
        return "the job file for %s has no status" % _key(job)
    if status in CLOSED_STATUSES:
        return "%s is already %s; its approval does not cover another send" % (_key(job), status)
    return None


# ---------------------------------------------------------------- the guard

def _none_bound(tab, found, path=None):
    """Why no single approval on this tab can be used: none (saying when a navigation cleared one) or several."""
    if found:
        return "no job file named for this tab and %d approvals are bound to it (pass JOB=)" % len(found)
    cleared = cleared_on(tab, path)
    if cleared:
        return ("no job file named for this tab, and a toolkit navigation on it cleared the approval for %s. "
                "The form needs a new approval: ask the user again with it on screen and never reuse their earlier "
                "words" % ", ".join(cleared))
    return "no job file named for this tab and no approval is bound to it"


def _refuse(why, job=None):
    raise Refused("SUBMIT HOLD: %s. Verify the job and attached URL. With the user's approval, select the finished "
                  "form using %s, rerun the gate on that tab, then retry the send."
                  % (why, APPROVE_CMD.replace("JOBFILE", _key(job) or "JOBFILE")))


def _refuse_hold_all():
    raise Refused(f"SUBMIT HOLD: {hold_all_status() or 'hold-all is on.'} To leave hold-all, turn off the profile "
                  f"switch (toolkit/cli/hold_all.py off) and run without {ENV}.")


def bound(tab, now=None, path=None):
    """[(job name, record)] of usable approvals bound to this tab: valid records whose job file can still be sent for.
    Unusable records (expired, damaged, closed or missing job file) never count toward ambiguity."""
    if not tab:
        return []
    out = []
    for k, v in load(path).items():
        if valid(v, now) and v.get("tab") == tab and job_problem(k, v) is None:
            out.append((k, v))
    return out


def bound_job(tab, now=None, path=None):
    """The job file (path when known, else its name) of the one usable approval bound to this tab, or None."""
    found = bound(tab, now, path)
    if len(found) != 1:
        return None
    name, rec = found[0]
    return _job_file(name, rec) or name


def infer(tab, now=None, path=None):
    """The one job whose usable approval is bound to this tab; Refused when none or more than one is (then the caller
    passes JOB=). Hold-all and auto have nothing to infer from."""
    if mode() == "hold-all":
        _refuse_hold_all()
    found = bound(tab, now, path)
    if len(found) != 1:
        _refuse(_none_bound(tab, found, path))
    name, rec = found[0]
    return _job_file(name, rec) or name


def guard(page_url=None, job=None, tab=None, now=None, path=None):
    """Allow a final submit click, or raise Refused with one line. Hold-all: always refused, first. Auto: allowed (a
    known job that is submitted / closed is refused; the gate still runs where it ran before). Hold: a live approval for
    this job, made on this tab and exact host, with no tenant or posting ID conflict, for a job file that can
    still be sent for. job: the job file (path or name); without one, the one usable approval bound to this tab."""
    m = mode()
    if m == "hold-all":
        _refuse_hold_all()
    if m == "auto":
        if job and job_status(job) in CLOSED_STATUSES:     # auto needs no approval; a closed job still stops it
            raise Refused("SUBMIT HOLD: %s." % job_problem(job))
        return "auto"
    data = load(path)
    if job:
        record = data.get(_key(job))
        why = problem(record, now)
        if why:
            _refuse("no approval recorded for %s" % _key(job) if record is None else
                    "the approval for %s is not usable: %s" % (_key(job), why), job)
    else:
        found = bound(tab, now, path)
        if len(found) != 1:
            _refuse(_none_bound(tab, found, path))
        job, record = found[0]
    why = job_problem(job, record)
    if why:
        if "already" in why:
            raise Refused("SUBMIT HOLD: %s." % why)
        _refuse(why, job)
    if not tab:
        _refuse("the tab's id could not be read, so the form cannot be tied to the approval", job)
    if tab != record["tab"]:
        _refuse("this is not the tab the form was approved on (closed, reopened or another tab); re-approve on the "
                "form's tab", job)
    host = _host(page_url)
    if not host:
        _refuse("the tab's url could not be read, so the form cannot be tied to the approval", job)
    if host != record["host"]:
        _refuse("this tab is now on %s, not %s where the form was approved; re-approve on the form's tab"
                % (host, record["host"]), job)
    source = record.get("source_url")
    inherited = source and _site(host) in _COMPANY_QUERY and _successfactors_form(source, record["url"])
    if record.get("pinned") is True or inherited:
        if not _same_form(page_url, record["url"]):
            form = "SuccessFactors form" if inherited else "exact form URL"
            _refuse("the tenant cannot be verified outside the approved " + form, job)
    elif (tenant_conflict(record["url"], page_url)
          or (board(record["url"])[1] and not board(page_url)[1])
          or (source and tenant_conflict(source, page_url) and not _form_handoff(source, record["url"]))):
        if host.removeprefix("www.") in _ID_ROUTES or _route_id(*_split(record["url"])):
            _refuse("the site-wide posting ID changed or is missing. Check the posting on the form's tab", job)
        _refuse("the tenant changed or cannot be verified. Check the company and posting on the form's tab", job)
    approved = set(record.get("ids") or ()) | fragment_ids(record["url"])
    clash = id_conflict(posting_ids(page_url), approved) or _contradicts(fragment_ids(page_url), approved)
    if clash:
        _refuse("this tab now shows another posting (%s) than the one approved (%s); re-approve on the form's tab"
                % (", ".join(clash), ", ".join(record.get("ids") or ())), job)
    return "approved: %s (%s)" % (_key(job), record["words"][:60])


# ---------------------------------------------------------------- final controls

_SUBMIT = re.compile(r"\bsubmit\b", re.I)
_SEND = re.compile(r"^send$|\bsend (my |your |the |this )?application\b", re.I)
_FINISH = re.compile(r"^finish( application)?$|\bcomplete (my |your |the |this )?application\b", re.I)
_QUICK = re.compile(r"\bquick apply\b|\bone[- ]?click apply\b|\bapply without saving\b|\bapply and save\b|"
                    r"\bconfirm and apply\b", re.I)
_APPLY = re.compile(r"^apply( now| for this (job|role|position)| to this (job|role|position))?$", re.I)
_FORWARD = re.compile(r"^(next|continue|save and continue|next step)$", re.I)
_NOT_FINAL = re.compile(r"\b(submit|send) (a |the |my )?(code|verification|link|otp)\b|\bresend\b|\bfinish later\b|"
                        r"\bsave and finish later\b", re.I)
_BUTTON_TAGS = ("button", "a", "sdf-button", "spl-button")
_BUTTON_INPUTS = ("submit", "button", "image")
USER_STEP = "user step"


def _norm(label):
    return re.sub(r"\s+", " ", str(label or "")).strip()


def button_like(info):
    """A control a click submits or navigates with: button, link, input[type=submit|button|image], [role=button] or the
    ADP / SmartRecruiters button components. Inputs, textareas, selects, labels, options and list items are not."""
    tag = str(info.get("tag") or "").lower()
    typ = str(info.get("type") or "").lower()
    role = str(info.get("role") or "").lower()
    return tag in _BUTTON_TAGS or role == "button" or (tag == "input" and typ in _BUTTON_INPUTS)


def _last_step(step):
    try:
        a, b = int(step[0]), int(step[1])
    except (TypeError, ValueError, IndexError):
        return None
    return not 0 < a < b


def unreadable_control():
    if mode() == "hold-all":
        _refuse_hold_all()
    raise Refused("SUBMIT HOLD: cannot read the target control after a retry. Verify the form and try again.")


def oracle_initial_identity(path, identity):
    path = (path or "").lower().rstrip("/")
    return bool(identity and "easy-apply" not in path and path.endswith("/apply/email"))


def final_action(info, any_element=False):
    """(final, why) for a control about to be clicked. info: {'label', 'tag', 'type', 'role', 'href', 'in_form',
    'search', 'form_filled', 'page_filled', 'page_files', 'esign', 'step', 'host'} from core.CONTROL_JS, or just
    {'label': ...} when only the label is known (then an "Apply" counts as final: the page cannot be read to prove it
    is navigation). any_element=False (the low-level click wrappers): only button-like controls can be final.
    why starts with USER_STEP when the step is the user's own (ADP's Electronic Signature page): never clicked."""
    info = info if isinstance(info, dict) else {"label": info}
    label = _norm(info.get("label"))
    if not label or _NOT_FINAL.search(label):
        return False, "not a final label"
    if "tag" in info and not any_element and not button_like(info):
        return False, "not a button-like control"
    forward = bool(_FORWARD.search(label))
    host = str(info.get("host") or "").lower()
    if info.get("esign") and domain(host, "adp.com") and (forward or _SUBMIT.search(label)):
        return True, USER_STEP + ": the Electronic Signature step is the user's; they sign it and click Next"
    if label.lower() == "verify" and domain(host, "oraclecloud.com"):
        return not oracle_initial_identity(info.get("path"), info.get("identity")), "Oracle verification"
    if forward:
        last = _last_step(info.get("step"))
        if last:
            return True, "%s on the last step (%s of %s)" % (label, info["step"][0], info["step"][1])
        if last is None and domain(host, "talemetry.com"):
            return True, "%s on a Talemetry step the page does not number" % label
        return False, "not a final label"
    if _SUBMIT.search(label) or _SEND.search(label) or _FINISH.search(label) or _QUICK.search(label):
        return True, "final label %r" % label[:40]
    if not _APPLY.search(label):
        return False, "not a final label"
    if "tag" not in info:
        return True, "apply label %r with no page context" % label[:40]
    tag = str(info.get("tag") or "").lower()
    typ = str(info.get("type") or "").lower()
    href = str(info.get("href") or "").strip().lower()
    if tag == "a" and href and href != "#" and not href.startswith("javascript:"):
        return False, "link: opens a page"
    if info.get("search"):
        return False, "apply on a search / filter form"
    submits = (tag == "button" and typ in ("", "submit")) or (tag == "input" and typ in ("submit", "image"))
    if submits and info.get("in_form"):
        return True, "apply submits the application form"
    if int(info.get("page_files") or 0) or int(info.get("page_filled") or 0) >= 1:
        return True, "apply on a filled application page"
    return False, "apply opens the form (no filled fields on the page)"


def decide(info, label=None, any_element=False):
    """True when the click needs the submit policy: final_action() on the control, and on the caller's exact label in
    the control's context. Raises Refused for the user's own step (always) and for any final click under hold-all
    (before anything else is checked)."""
    verdicts = [final_action(info, any_element)]
    if label and _norm(label) != _norm(info.get("label")):
        verdicts.append(final_action(dict(info, label=label), any_element))
    final = any(f for f, _ in verdicts)
    if final and mode() == "hold-all":
        _refuse_hold_all()
    for f, why in verdicts:
        if f and why.startswith(USER_STEP):
            raise Refused("SUBMIT HOLD: %s." % why)
    return final
