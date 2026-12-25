"""Shared header for toolkit/run/*.py (exec'd by each run script; they are piped into browser-harness, so there is no
__file__). Gives: T (toolkit dir), core.py helpers, jobfiles, env(), track_pdf(), sub_for(url)."""
import json as _json, os as _os, re as _re, sys as _sys

T = _os.path.abspath(_os.environ.get("TOOLKIT") or ("pipeline/toolkit" if _os.path.isdir("pipeline/toolkit") else "toolkit"))
exec(open(T + "/core.py", encoding="utf-8").read())
import jobfiles  # noqa: E402


def env(name, default=None, required=False):
    v = _os.environ.get(name, default)
    if required and not v:
        raise SystemExit("set %s" % name)
    return v


def track_pdf(track):
    return str(_profile.require(_profile.resume_pdf(track)))


def sub_for(url):
    """Tab substring for attach(): Workday tenant ('<tenant>.wd5', 'recruiting/<tenant>'), else the host."""
    m = _re.match(r"https://([^./]+)\.(wd\d+)\.myworkdayjobs\.com", url or "")
    if m:
        return "%s.%s" % m.groups()
    m = _re.match(r"https://wd\d+\.myworkdaysite\.com/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/([^/]+)", url or "")
    if m:
        return "recruiting/" + m.group(1)
    return (url or "").split("//")[-1].split("/")[0]


def job_path(path):
    if _os.path.isabs(path) and _os.path.exists(path):
        return path
    base = _os.path.dirname(T)
    for p in (path, _os.path.join(base, path), jobfiles.find(path)):
        if _os.path.exists(p):
            return _os.path.abspath(p)
    return path


def job(path):
    """Read a job record, resolving paths relative to the pipeline and checking archived folders."""
    path = job_path(path)
    text = open(path, encoding="utf-8").read()
    fm = jobfiles.frontmatter(text)
    if jobfiles.ai_hold(path):
        raise SystemExit("REFUSED: " + jobfiles.AI_HOLD)
    track = _profile.job_track(fm)
    return {"company": str(fm.get("company") or "").strip('"'), "track": env("TRACK") or track,
            "on_linkedin": jobfiles.found_on_linkedin(path), "url": str(fm.get("apply_url") or fm.get("url") or ""),
            # Only keep_answers contains a field-label pattern. The keep field controls queue expiry.
            "keep": str(fm.get("keep_answers") or "").strip('"') or None}


def job_url_key(url):
    """The part of a job's apply url that names that one posting, for attach(): the first path segment that looks
    like an id (letters and digits, 6+ chars, with a digit: JazzHR /apply/<token>, Jobvite /job/<id>), else the
    host + path. None when the url is empty."""
    u = (url or "").split("#")[0].split("?")[0].rstrip("/")
    if "//" not in u:
        return None
    host, _, path = u.split("//", 1)[1].partition("/")
    for seg in path.split("/"):
        if len(seg) >= 6 and _re.fullmatch(r"[A-Za-z0-9_-]+", seg) and _re.search(r"\d", seg) and _re.search(r"[A-Za-z]", seg):
            return seg
    return host + ("/" + path if path else "")


def attach_for_job(default_sub):
    """Attach to the specified tab or posting ID so another application on the same ATS cannot receive this resume."""
    sub = env("SUB")
    j = env("JOB")
    key = job_url_key(job(j)["url"]) if j else None
    attach(sub or key or default_sub)
    if key and not sub:
        cur = page_info().get("url", "")
        if key not in cur:
            raise SystemExit("REFUSED: the tab (%s) is not this job's form (%s)" % (cur.split("?")[0], key))


def save_answers(rows):
    """Allow WORK/name.json and paths relative to WORK, never an escape through .. or a symlink."""
    work = _profile.PIPELINE / "WORK"
    if work.resolve() != work:
        raise SystemExit("REFUSED: WORK must be a directory inside pipeline")
    target = Path(env("SAVE", required=True))
    if target.parts and target.parts[0] == "WORK":
        target = Path(*target.parts[1:])
    target = (work / target).resolve()
    if work not in target.parents:
        raise SystemExit("REFUSED: SAVE must be inside pipeline/WORK/")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", len(rows), "answers to", target)


def check_application_policy(path=None):
    """Check before filling and after page transitions, including embedded forms."""
    from gate import gate_job_for
    path = path or env("JOB")
    path = job_path(path) if path else gate_job_for(page_info().get("url") or "")
    form = js(r"""(()=>{
      const text = [];
      function walk(root) {
        if (!root) return;
        text.push(root.innerText || root.textContent || '');
        for (const node of root.querySelectorAll('*')) {
          if (node.shadowRoot) walk(node.shadowRoot);
          if (node.tagName === 'IFRAME') walk(node.contentDocument?.body);
        }
      }
      walk(document.body);
      return text.join('\n');
    })()""")
    if jobfiles.ai_hold(path, form):
        raise SystemExit("REFUSED: " + jobfiles.AI_HOLD)


def check_click(label):
    """Generic click commands must not bypass the application gate."""
    if _re.search(r"\b(submit|send|finish|complete application|quick apply|one.click apply)\b", label, _re.I):
        require_gate()


def require_gate():
    """Require a logged PASS on this page and rerun the gate just before submission."""
    import answers_log
    load("gate")
    url = js("location.href")
    path = job_path(env("JOB")) if env("JOB") else gate_job_for(url)
    force = env("FORCE") == "1"
    if not force and not answers_log.passed(path, url, js("performance.timeOrigin")):
        raise SystemExit("REFUSED: run toolkit/run/gate.py for this tab and job first (GATE PASS required)")
    fails, _ = gate(path)
    if fails and (not force or any(x.startswith(("GATE:", "RESUME:")) for x in fails)):
        raise SystemExit("REFUSED: live gate failed (GATE PASS required)")
