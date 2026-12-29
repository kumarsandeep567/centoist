# Ashby step runner (pipe into browser-harness).
#   STEP=fill  PLAN=WORK/plan.json KEY=<job id prefix> [TRACK=<name>] [RESUME=<tailored PDF>] [ESSAY=jobs/FILE.md]
#              [EXTRA='[["yn","label","Yes"], ["choose","label","option text"], ["text","label","typed"]]']
#              (a date question takes ["text","When can you start","+14d"]: ensure() types it into the picker)
#              ashby_autofill(plan entry), extra answers, essays from the job file, then report / required / errors /
#              submit hit-test (never clicks submit)
#   STEP=send  KEY=<job id prefix or tab substring> [JOB=] [FORCE=1]: the pre-submit gate (toolkit/gate.py; any
#              FAIL refuses the click unless FORCE=1; never a GATE / RESUME / HOLD one), the submit policy
#              (core.submit_guard), then send() and close the tab on 'confirmed'
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("ashby")
step = env("STEP", "fill")
key = env("KEY", required=True)

if step == "fill":
    P = _json.load(open(env("PLAN", required=True), encoding="utf-8"))
    P = P if isinstance(P, list) else list(P.values())
    e = [x for x in P if str(x.get("job_id", "")).startswith(key)][0]
    if env("TRACK"):
        e["track"] = env("TRACK")
    print(e["company"], e["title"], e["track"])
    print("autofill:", ashby_autofill(e, resume_path=env("RESUME") or track_pdf(e["track"])))
    for kind, lab, val in _json.loads(env("EXTRA", "[]")):
        try:
            print(kind, lab[:50], "->", yesno(lab, val) if kind == "yn" else
                  choose(lab, val, contains=True) if kind == "choose" else ensure(lab, val))
        except Exception as ex:
            print("FAIL", kind, lab[:50], str(ex)[:120])
    if env("ESSAY"):
        print("essays:", ashby_essays(job_path(env("ESSAY")), e["company"]))
    report()
    print("required:", required())
    print("errors:", errors())
    print("submit hit:", submit(False))
elif step == "send":
    attach(key)
    path = run_job()   # one job for the gate and every submit guard below
    # Refuse a failed gate unless the user explicitly approved an override (never for GATE / RESUME / HOLD).
    load("gate")
    _gf, _gw = gate(path)
    if gate_blocks(_gf):
        print("send: REFUSED by the pre-submit gate (%d FAIL); fix the form or get the user's call, then FORCE=1 "
              "(never over GATE / RESUME / HOLD)" % len(_gf))
        raise SystemExit(0)
    submit_guard(path)
    stub_dialogs()
    report()
    r = send()
    print("send:", r)
    if r == "confirmed":
        close_work_tab()
