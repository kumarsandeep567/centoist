"""Keep the exact resume each application used. Plain Python: imported by core.py, set_status.py and
cli/resume_snap.py.

Each track has a current PDF. Archive records store paths relative to the profile.
Uploads append to uploads.jsonl and submitted jobs retain the exact version sent.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import urllib.parse

import profile as _profile

PIPELINE = str(_profile.PIPELINE)
RESUMES = str(_profile.RESUMES)
ARCHIVE = str(_profile.RESUMES_ARCHIVE)
LOG = str(_profile.UPLOADS)
VERSIONS = os.path.join(ARCHIVE, "versions.jsonl")


def current(track):
    """The current PDF, or None when this track has no PDF."""
    if track not in _profile.tracks():
        return None
    path = _profile.resume_pdf(track)
    return path if os.path.isfile(path) else None


def resolve(arg):
    """A configured track means its current resume. Otherwise treat the argument as a path."""
    return current(arg) if arg in _profile.tracks() else arg


def track_of(name):
    name = str(name).replace("\\", "/").lower()
    tracks = sorted(_profile.tracks(), key=len, reverse=True)
    for track in tracks:
        if name.endswith(_profile.resume_filename(track, "pdf").lower()):
            return track
        if name.endswith(os.path.basename(_profile.resume_pdf(track)).lower()):
            return track
    for track in tracks:
        if re.search(r"(?:^|[/-])" + re.escape(track.lower()) + r"(?:[/.-]|$)", name):
            return track
    return None


def sha12(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 16), b""):
            h.update(b)
    return h.hexdigest()[:12]


def snap(path):
    """Copy `path` into the archive (no-op if that version is already there). Returns its record."""
    path = str(_profile.require(path).absolute())
    s = sha12(path)
    base = os.path.basename(path)
    # an archived copy passed back in (set_status --resume resumes/archive/<sha>-X.pdf) keeps its name, no <sha>-<sha>-X
    name = base if base.startswith(s + "-") else f"{s}-{base}"
    dst = os.path.join(ARCHIVE, name)
    rec = {"sha": s, "file": _profile.rel(dst, _profile.PROFILE), "source": _profile.rel(path, _profile.PROFILE)}
    if not os.path.exists(dst):
        os.makedirs(ARCHIVE, exist_ok=True)
        shutil.copy2(path, dst)
        mod = datetime.datetime.fromtimestamp(os.path.getmtime(path)).astimezone()
        with open(VERSIONS, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec | {"track": track_of(rec["source"]), "modified": mod.isoformat(timespec="seconds"),
                                      "archived": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}) + "\n")
    return rec


def log_upload(path, url="", agent="", tab=None, job=None):
    """Archive the file and log the upload: time, page url, agent and the tab's CDP target id (tab, when known: the
    gate matches an upload to the form by tab first, see gate.logged_form_upload)."""
    rec = snap(path)
    rec.update(time=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), url=url, agent=agent)
    if tab:
        rec["tab"] = str(tab)
    if job:
        rec["job"] = os.path.basename(str(job))
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def _host(u):
    h = urllib.parse.urlparse(u or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h


def _is_resume(r):
    """Exclude cover letters when identifying a resume in the upload log."""
    s = (str(r.get("source") or "") + " " + str(r.get("file") or "")).replace("\\", "/").lower()
    name = s.rsplit("/", 1)[-1]
    return "cover-letter" not in s or "resume" in name


def find_upload(apply_url, url="", hours=12):
    """Latest logged upload in the last `hours` on the job's apply_url host; only if none, on its url host.
    (A LinkedIn find with an ATS apply_url must not match some other job's Easy Apply upload.)"""
    if not os.path.exists(LOG):
        return None
    cut = datetime.datetime.now().astimezone() - datetime.timedelta(hours=hours)
    recent = [r for r in map(json.loads, open(LOG, encoding="utf-8"))
              if datetime.datetime.fromisoformat(r["time"]) >= cut and _is_resume(r)]
    for want in (_site(apply_url), _site(url)):
        hits = [r for r in recent if want[0] and _site(r.get("url")) == want]
        if hits:
            return hits[-1]
    return None


def find_posting_upload(*urls):
    """Latest logged upload whose url carries this posting's id (Ashby / Lever uuid, Greenhouse token / gh_jid,
    SmartRecruiters publication or posting id, any 6+ digit path id), with no age limit."""
    if not os.path.exists(LOG):
        return None
    ids = set()
    for u in urls:
        u = u or ""
        ids.update(re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", u.lower()))
        ids.update(re.findall(r"(?:token|gh_jid|jid)=(\d{5,})", u))
        ids.update(re.findall(r"/(\d{6,})(?:[-/?#]|$)", u))
    if not ids:
        return None
    rx = re.compile(r"(?<![0-9a-f])(?:%s)(?![0-9a-f])" % "|".join(map(re.escape, sorted(ids, key=len, reverse=True))))
    hits = [r for r in map(json.loads, open(LOG, encoding="utf-8")) if rx.search((r.get("url") or "").lower()) and _is_resume(r)]
    return hits[-1] if hits else None


def _site(u):
    """(host, board): shared ATS hosts (jobs.ashbyhq.com/<board>) differ by first path segment; LinkedIn by job id."""
    p = [s for s in urllib.parse.urlparse(u or "").path.lower().split("/") if s]
    if p and re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", p[0]):   # Workday inserts a locale: /en-US/<tenant>/...
        p = p[1:]
    h = _host(u)
    if h.endswith("linkedin.com") and "view" in p and p.index("view") + 1 < len(p):
        return h, p[p.index("view") + 1]
    if h.endswith("amazon.jobs") and "jobs" in p and p.index("jobs") + 1 < len(p):
        return "amazon.jobs", p[p.index("jobs") + 1]   # account.amazon.jobs too
    return h, p[0] if p else ""


_CTRL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    fm = {}
    for line in (m.group(1) if m else "").split("\n"):   # \n only, as in jobfiles.frontmatter (#5)
        k, _, v = line.partition(":")
        fm[k.strip()] = v.strip().strip('"')
    return fm


def write_fields(job_file, fields):
    """Set resume_* keys in the job file's frontmatter, right after the `resume:` line."""
    t = open(job_file, encoding="utf-8").read()
    for k in fields:
        t = re.sub(rf"^{k}: .*\n", "", t, count=1, flags=re.M)
    # a value with a control or line-separator character is JSON-quoted too, so it stays on its one line (#5)
    block = "".join(f"{k}: {json.dumps(v) if isinstance(v, str) and (':' in v or ' ' in v or _CTRL.search(v)) else v}\n"
                    for k, v in fields.items())
    t, n = re.subn(r"^(resume: .*\n)", lambda m: m.group(1) + block, t, count=1, flags=re.M)
    if not n:
        t = t.replace("\nstatus: ", "\n" + block + "status: ", 1)
    import time
    for attempt in range(5):
        try:
            with open(job_file, "w", encoding="utf-8", newline="\n") as f:
                f.write(t)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(0.5 * (attempt + 1))


def record_submit(job_file, path=None):
    """Pick the resume this submit used and write it to the job file. Returns (record, evidence)."""
    fm = frontmatter(open(job_file, encoding="utf-8").read())
    if path:
        rec, ev = snap(path), "given to set_status"
    else:
        rec = find_posting_upload(fm.get("apply_url"), fm.get("url"))
        ev = "upload log " + rec["time"] + " (this posting)" if rec else None
        if not rec:
            rec = find_upload(fm.get("apply_url"), fm.get("url"))
            ev = "upload log " + rec["time"] if rec else None
        if not rec:
            r = _profile.job_track(fm)
            path = current(r)
            if not path:
                return None, f"No current resume for {r} in {RESUMES}. Check CENTOIST_PROFILE."
            rec = snap(path)
            ev = f"resume: {fm.get('resume')} at submit time (upload not logged; LinkedIn Easy Apply may reuse a stored copy)"
    write_fields(job_file, {"resume_file": rec["file"], "resume_sha": rec["sha"], "resume_evidence": ev})
    return rec, ev
