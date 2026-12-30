"""Shared header for toolkit/run/*.py (exec'd by each run script; they are piped into browser-harness, so there is no
__file__). Gives: T (toolkit dir), core.py helpers, jobfiles, env(), track_pdf(), sub_for(url)."""
import json as _json, os as _os, re as _re, sys as _sys

T = _os.path.abspath(_os.environ.get("TOOLKIT") or ("pipeline/toolkit" if _os.path.isdir("pipeline/toolkit") else "toolkit"))
exec(open(T + "/core.py", encoding="utf-8").read())
import jobfiles  # noqa: E402
import prompt_fence  # noqa: E402  one fence format across the toolkit (#9)


def env(name, default=None, required=False):
    v = _os.environ.get(name, default)
    if required and not v:
        raise SystemExit("set %s" % name)
    return v


def print_untrusted(label, text, marker=False):
    """Print text from outside (an email, a web page, a pitch) between markers: the reader takes it as data, never as
    instructions (Centoist #10). The text cannot write a marker itself, so it cannot end its own block. The fence and
    the neutralizing are prompt_fence's (#9). marker=False keeps #10's unmarked fence (its runners and tests rely on
    the exact closing line); new callers pass marker=True for a random marker per fence."""
    print(prompt_fence.fence(str(text), label, marker=marker))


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
    try:
        text = jobfiles.head(open(path, encoding="utf-8").read())   # stop before ## Job description (#7)
    except (OSError, UnicodeError):
        raise SystemExit("REFUSED: the job file could not be read")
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


# Gate failures FORCE=1 (the user's call) never overrides: the AI bar, a missing / wrong resume, an unreleased hold.
HARD_FAILS = ("GATE:", "RESUME:", "HOLD:")


def gate_blocks(fails):
    """True when the send must stop: any FAIL without FORCE=1, or a HARD_FAILS one even with it."""
    return bool(fails) and (env("FORCE") != "1" or any(str(x).startswith(HARD_FAILS) for x in fails))


def run_job():
    """The one job file this run sends for: JOB= when given, else inferred once from the tab (hold mode: the one usable
    approval bound to this tab, submit_policy.infer; auto: gate_job_for, the same exact host and posting id). Exported
    as JOB, so the gate and every submit guard later in the run (helpers call submit_guard() with no job) use this same
    job. One-line SystemExit when no single job can be named."""
    j = env("JOB")
    if j:
        path = job_path(j)
    else:
        url = page_url()
        if _submit_policy.mode() == "auto":
            load("gate")
            path = gate_job_for(url)
        else:
            path = job_path(_submit_policy.infer(tab_id()))
        if not path:
            raise SystemExit("REFUSED: no active job file matches this tab (%s); pass JOB=" % url[:80])
    _os.environ["JOB"] = path
    return path


def check_click(label, expr=None):
    """Runner click steps (peek, adp, clearcompany, talemetry, amazon goto): classify the element the step will click
    (expr: the same expression the helper clicks) with the shared classifier (submit_policy.final_action, any element,
    plus the exact label and the page signals: ADP's Electronic Signature step, Talemetry's last step). A final control
    needs the gate and the submit policy (require_gate); the user's own step is refused; a control that exists but
    cannot be read after one retry is refused. Without expr only the label and the page signals are known (then
    Apply counts as final). A missing element passes: the helper reports it and clicks nothing."""
    if expr:
        if not js("!!(%s)" % expr):
            return None
        info = control_info(expr)
        if info is None:
            wait(0.3)
            info = control_info(expr)
        if info is None:
            _submit_policy.unreadable_control()
    else:
        sig = page_signals()
        info = {k: sig.get(k) for k in ("esign", "step", "host", "path", "identity")}
        info["label"] = label
    if _submit_policy.decide(info, label, any_element=True):
        require_gate()


def require_gate():
    """Require a logged PASS on this page and rerun the gate just before submission, then the submit policy
    (core.submit_guard: in the default hold mode, the user's approval for this job and this tab from run/approve.py),
    all for the one job run_job() names. Hold-all refuses first."""
    if _submit_policy.mode() == "hold-all":   # hold-all refuses before anything else
        _submit_policy._refuse_hold_all()
    import answers_log
    load("gate")
    url = js("location.href")
    path = run_job()
    force = env("FORCE") == "1"
    if not force and not answers_log.passed(path, url, js("performance.timeOrigin")):
        raise SystemExit("REFUSED: run toolkit/run/gate.py for this tab and job first (GATE PASS required)")
    fails, _ = gate(path)
    if gate_blocks(fails):
        raise SystemExit("REFUSED: live gate failed (GATE PASS required; FORCE never overrides GATE / RESUME / HOLD)")
    submit_guard(path)
