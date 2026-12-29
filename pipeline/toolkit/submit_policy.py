"""Hold by default: no final submit click without the user's say-so.

settings.json "submit":
    "hold" (the default: also when the key is absent, null or anything other than the exact string "auto"): every final
            submit / apply / send-application click needs a per-form approval recorded with run/approve.py.
    "auto"  clean forms are submitted under the CLAUDE.md rules (still through the pre-submit gate).
CENTOIST_SUBMIT=hold in the environment is the `hold-all` run option: every guarded click and key is refused, approvals
included, before anything else is checked. The environment can only make the policy stricter, never turn auto on.

A per-form approval is bound to the browser tab, not to url parsing. The user approves with the finished form on
screen, and the final click happens in that same tab moments later, so run/approve.py records the tab itself:
    {"<job file name>": {"date": "2099-12-28T14:03:00+00:00", "words": "<the user's own words>",
                         "tab": "<CDP target id>", "url": "<page url at approval>", "host": "<its host>",
                         "ids": ["<posting ids>"], "source_url": "<job URL if the form dropped an ID>",
                         "path": "<job file>", "cleared_hold": "<hold text>"}}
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
- the current host equals the host at approval, exactly (a path change on that host passes: Oracle's code page,
  Workday's later steps);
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
import tempfile
import time
from functools import cache
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

import profile as _profile

APPROVALS = _profile.PROFILE / "submit-approvals.json"
APPROVAL_HOURS = 24
# The hold: line a clean form gets in hold mode (set_status.py JOB ready_for_review "<note>" --hold READY_HOLD).
# approve.py removes a hold that starts with READY_PREFIX (any case), since the approval is its release; every other
# hold still needs cli/release_hold.py.
READY_HOLD = "ready to send: waiting for your go-ahead"
READY_PREFIX = "ready to send"
ENV = "CENTOIST_SUBMIT"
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


def mode():
    """'hold-all' when CENTOIST_SUBMIT=hold; 'auto' only when settings.json says exactly "submit": "auto"; else 'hold'."""
    if str(os.environ.get(ENV) or "").strip().lower() == "hold":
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


def approve(job, words, tab, url, now=None, path=None, cleared_hold=None, source_url=None):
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
    if source_url:
        record["source_url"] = source_url
        record["ids"] = sorted(posting_ids(url) | posting_ids(source_url))
    if ambiguous_ids(record["ids"]):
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


def _split(url):
    try:
        s = urlsplit(str(url or "").strip())
        host = s.hostname
    except (ValueError, TypeError):
        return None
    if s.scheme not in ("http", "https") or not host:
        return None
    path, query = s.path, s.query
    if s.fragment.startswith(("/", "!/")):
        route, _, args = s.fragment.lstrip("!").partition("?")
        path += route
        query += "&" + args
    segs = [unquote(x) for x in path.split("/") if x]
    q = {}
    for k, v in parse_qsl(query, keep_blank_values=False):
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
    - elsewhere: the segment after a posting marker (/job/, /jobs/, /requisitions/, /view/, /apply/, /j/ ...) that has
      a digit, uuids in the path (not a tenant's board uuid), known posting query keys (gh_jid, ashby_jid, jobId, job,
      opportunityId ...), Greenhouse embed `token`, ADP `r`.
    Tracking, session and campaign values, sites, locations and tenant names never count."""
    parts = _split(url)
    if parts is None:
        return set()
    host, segs, q = parts
    low = [x.lower() for x in segs]
    ids = set()
    if "gh_jid" in q and not domain(host, "greenhouse.io"):
        # The employer's CMS slug and query numbers are not Greenhouse posting IDs.
        return {t for t in map(_tok, q["gh_jid"]) if t}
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
    elif host == "jobs.smartrecruiters.com" or host == "careers.smartrecruiters.com":
        if low[:2] == ["oneclick-ui", "company"]:
            if "publication" in low and low.index("publication") + 1 < len(low):
                u = low[low.index("publication") + 1]
                if _UUID.fullmatch(u):
                    ids.add("pub:" + u)
        elif len(low) > 1:
            m = re.match(r"\d{6,}", low[1])
            if m:
                ids.add(m.group(0))
    else:
        for i, seg in enumerate(low):
            prev = low[i - 1] if i else ""
            if prev in _CONTAINER:
                continue
            if _UUID.fullmatch(seg):
                ids.add(seg)
            elif prev == "application" and domain(host, "talemetry.com") and _TOKEN.fullmatch(seg):
                ids.add(seg)
            elif prev in _ID_AFTER:
                t = _tok(seg)
                if t:
                    ids.add(t)
    for k, values in q.items():
        if k in _ID_KEYS or (k == "token" and domain(host, "greenhouse.io") and low[:1] == ["embed"]) or \
                (k == "r" and domain(host, "adp.com")):
            ids.update(t for t in map(_tok, values) if t)
    return ids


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


# Tenant locations, not an allowlist of destinations. Any vendor can be a recorded form_url.
_PATH_TENANTS = {"greenhouse.io", "lever.co", "ashbyhq.com", "smartrecruiters.com", "workable.com", "jobvite.com",
                 "rippling.com", "gem.com", "adp.com", "ultipro.com", "people-jobs.com", "revolutpeople.com"}
_HOST_TENANTS = {"myworkdayjobs.com", "oraclecloud.com", "taleo.net", "icims.com", "phenompro.com", "applytojob.com",
                 "clearcompany.com", "bamboohr.com", "breezy.hr", "avature.net", "pinpointhq.com", "applicantpro.com",
                 "isolvedhire.com", "eightfold.ai", "paradox.ai"}


def board(url):
    """Host and tenant, when exposed by the shared application service."""
    parts = _split(url)
    if parts is None:
        return None, None
    host, segs, q = parts
    site = _site(host)
    low = [x.lower() for x in segs]
    slug = None
    if site in _PATH_TENANTS:
        if low[:1] == ["embed"]:
            slug = (q.get("for") or [""])[0].lower() or None
        elif low[:2] == ["oneclick-ui", "company"] and len(low) > 2:
            slug = low[2]
        elif low:
            slug = low[0]
    elif site == "myworkdaysite.com":
        s = low[1:] if low and re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", low[0]) else low
        slug = s[1] if s[:1] == ["recruiting"] and len(s) > 1 else None
    elif site in _HOST_TENANTS:
        slug = host.removeprefix("www.").split(".")[0]
    elif site in {"successfactors.com", "successfactors.eu", "sapsf.com", "ns2cloud.com"}:
        slug = (q.get("company") or [""])[0].lower() or None
    return host, slug


def _people_pair(a, b):
    return {a, b} == {"people-jobs.com", "revolutpeople.com"}


def tenant_conflict(left, right):
    lh, ls = board(left)
    rh, rs = board(right)
    a, b = _site(lh), _site(rh)
    return bool((a == b or _people_pair(a, b)) and ls and rs and ls != rs)


def posting_conflict(left, right):
    a, b = posting_ids(left), posting_ids(right)
    return tenant_conflict(left, right) or ambiguous_ids(a | b)


def _mapped(source, page):
    """These URL formats carry the destination's posting ID, even across domains."""
    sh, ph = _site(_host(source)), _site(_host(page))
    if not sh or not ph:
        return False
    q = _split(source)[2]
    return ((ph == "greenhouse.io" and "gh_jid" in q)
            or (ph == "ashbyhq.com" and "ashby_jid" in q)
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
    ids = ", ".join(sorted(posting_ids(url))) or "no posting ID"
    host, tenant = board(url)
    return "%s names %s on %s%s" % (field, ids, host, " (tenant %s)" % tenant if tenant else "")


def approval_source(fm, page, *, opening=False):
    """Check comparable URLs before releasing a hold. Retain IDs missing on this step."""
    site = _site(_host(page))
    if not site:
        raise ValueError("the form URL could not be read. Verify SUB=")
    page_ids = posting_ids(page)
    evidence = None
    matched = False
    checked = [("tab", page)]
    for field, url in _sources(fm):
        local = _site(_host(url)) == site
        if not local and not _mapped(url, page):
            continue  # An employer CMS or a discovery site has its own ID space.
        for name, other in checked:
            if posting_conflict(url, other):
                raise ValueError("job file %s conflicts with %s. Check the saved URLs, JOB= and SUB="
                                 % (_describe(field, url), _describe(name, other)))
        checked.append((field, url))
        ids = posting_ids(url)
        if not local and not ids.intersection(page_ids):
            continue
        matched = True
        if ids - page_ids or (not evidence and board(url)[1] and not board(page)[1]):
            evidence = url
    if not matched and not opening:
        saved = "; ".join(_describe(f, u) for f, u in _sources(fm)) or "the job file has no url, apply_url or form_url"
        raise ValueError("no job URL or recognized handoff matches this tab (%s; %s). Verify JOB= and SUB=; if this "
                         "tab is the verified application form, record its URL as form_url: in the job file"
                         % (_describe("tab", page), saved))
    return evidence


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
    raise Refused("SUBMIT HOLD: hold-all is on for this run (%s=hold): no form is submitted, approvals included; "
                  "run the send step without %s to leave hold-all." % (ENV, ENV))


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
    this job, made on this tab, on this exact host, with no conflicting posting id on the page, for a job file that can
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
    if tenant_conflict(record["url"], page_url) or tenant_conflict(record.get("source_url"), page_url):
        _refuse("this tab now shows another tenant. Re-approve on the form's tab", job)
    clash = id_conflict(posting_ids(page_url), record["ids"])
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
