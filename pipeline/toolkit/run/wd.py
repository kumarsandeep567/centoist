# Workday step runner (pipe into browser-harness).
#   env BU_CDP_URL=http://127.0.0.1:9222 JOB=jobs/FILE.md STEP=open   browser-harness < toolkit/run/wd.py
#   STEP=open    wd_open(apply_url): 'sign in' (user creates the account) | 'guest: ...' | 'gone'
#   STEP=run     wd_run from the current page (company / track / on_linkedin from the job file; TRACK= overrides)
#                RESUME=<tailored PDF>: upload that copy (and audit skills against its .md) instead of the track PDF
#   STEP=next    wd_next() on a page the user answered, then wd_run
#   STEP=review  print wd_review()
#   STEP=submit  the pre-submit gate (toolkit/gate.py; any FAIL refuses unless FORCE=1, never a GATE / RESUME / HOLD
#                one), the submit policy, then wd_submit() (after the
#                re-read) and close the tab on a confirmation
# KEEP=<label regex> (or the job file's `keep_answers:` field; `keep:` is stale.py's expiry exemption, not read here): questions whose current answer is the user's choice; never changed.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("workday")
j = job(env("JOB", required=True))
import form_rules as _fr
import gate as _gate
_text = open(job_path(env("JOB")), encoding="utf-8").read()
import jobfiles as _jobfiles
_jd = _jobfiles.jd_text(_text)   # from the heading line, not a quoted mention (#7)
_sal_lines = " ".join(l for l in _text.splitlines() if re.search(r"^\W*salary\b|pay range", l, re.I))
# gate._ranges wants "$"; Dice / board notes write "USD 80,000.00 - 120,000.00"
_usd = [(int(float(a.replace(",", ""))), int(float(b.replace(",", "")))) for a, b in
        re.findall(r"USD\s*([\d,]+(?:\.\d+)?)\s*(?:-|–|to)\s*(?:USD\s*)?([\d,]+(?:\.\d+)?)", _jd + " " + _sal_lines)]
_sal = (_gate._ranges(_jd) or _gate._ranges(_sal_lines) or [r for r in _usd if 20000 <= r[0] <= r[1] <= 2000000] or [None])[0]
_fr.set_job(salary=_sal, path=job_path(env("JOB")))
print("posted range:", _sal or "none", "| salary answer:", _fr.salary_target() or "none (no salary.minimum setting: the user answers)")
step = env("STEP", "run")
sub = env("SUB") or sub_for(j["url"])
print(j["company"], "|", j["track"], "| linkedin find:", j["on_linkedin"], "| tab:", sub)

if step == "open":
    print(wd_open(j["url"], sub))
    print(page_info()["url"][:150])
else:
    attach(sub)
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    if step in ("next", "run"):
        check_application_policy()
    if step == "next":
        errs = [e for e in (wd_next() or []) if "successfully uploaded" not in e]; wait(3)
        print("next:", errs, wd_step())
        if errs:
            raise SystemExit(0)
        step = "run"
    if step == "run":
        print("at:", wd_step())
        r = wd_run(j["company"], j["track"], on_linkedin=j["on_linkedin"], keep=env("KEEP") or j.get("keep"),
                   resume_path=env("RESUME") or track_pdf(j["track"]))
        print("STEP:", r["step"]); print("PAUSED:", r["paused_for"])
        for l in r["log"]:
            print("  ", str(l)[:1500])
        for line in for_you(r["paused_for"]):
            print(line)
    elif step == "review":
        print(wd_step()); print(wd_review())
    elif step == "submit":
        path = run_job()   # one job for the gate and every submit guard below
        # Refuse a failed gate unless the user explicitly approved an override (never for GATE / RESUME / HOLD).
        load("gate")
        _gf, _gw = gate(path)
        if gate_blocks(_gf):
            print("submit: REFUSED by the pre-submit gate (%d FAIL); fix the form or get the user's call, then FORCE=1 "
                  "(never over GATE / RESUME / HOLD)" % len(_gf))
            raise SystemExit(0)
        submit_guard(path)
        r = wd_submit(); print("SUBMIT:", r)
        if r.startswith("Application Submitted") or r.startswith("Candidate Home"):
            if re.search(r"more tasks|tasks to complete|my tasks", r, re.I) and not re.search(r"\bno\s+more\s+tasks\b", r.replace("\xa0", " "), re.I):   # NBSP-safe; the pattern held backspace chars in an earlier version
                print("TASKS: Workday lists post-apply tasks for the user; tab kept open (never fill an SSN / WOTC task)")
            else:
                close_work_tab()
