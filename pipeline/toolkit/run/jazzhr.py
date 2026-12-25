# JazzHR step runner (pipe into browser-harness). SUB=<tab substring> defaults to applytojob.com.
#   STEP=dump    visible fields, options, essay boxes, CAPTCHA length, error and resume state
#   STEP=fill    JOB=<job file> RESUME=<absolute PDF>: attach, fill and verify. Hold essays for review.
#   STEP=resume  RESUME=<absolute PDF>: re-attach after a failed submit reloads the form
#   STEP=submit  [JOB=<job file>]: only after toolkit/run/gate.py passes and the user solves the CAPTCHA; it reruns
#                the gate on the live page and refuses on any FAIL. FORCE=1 only after the user decided every FAIL left
#                (the gate still runs; the CAPTCHA and resume checks still hold)
# A signature box (eeoc_disability_signature) is the user's: left blank, printed as "signature: the user types it".
# Errors print field ids and page error texts with any email / phone stripped.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("jazzhr")
step = env("STEP", "dump")
attach_for_job("applytojob.com")
stub_dialogs()

if step in ("fill", "resume"):
    check_application_policy()
if step == "submit":
    print(jz_submit(job_path(env("JOB")) if env("JOB") else None, force=env("FORCE") == "1"))
elif step in ("dump", "fill", "resume"):
    unknown, failed = [], []
    if step == "fill":
        path = job_path(env("JOB", required=True))
        jz_resume(env("RESUME", required=True))
        unknown, failed = jz_fill(path)
    elif step == "resume":
        jz_resume(env("RESUME", required=True))
    s = jz_status()
    print("resume files:", s["files"], "wrapper open:", s["open"], "g-recaptcha-response length:", s["captcha"])
    if s["error"]:
        print("ERROR", s["error"])
    if s["confirmed"]:
        print("Your application has been received.")
    if step != "resume":
        fields = jz_fields()
        for f in fields:
            print(" | ".join([f["label"], f["type"], f["id"], "set" if f["set"] else "EMPTY"]))
            if f["options"]:
                print("  options:", [text for _, text in f["options"]])
        for name in failed:
            print("FAIL read-back", name)
        for f in fields:
            if f["id"] in unknown and not jz_signature(f):
                print("UNKNOWN", f["id"], f["label"], [text for _, text in f["options"]])
            if jz_essay(f):
                print("ESSAY (hold for review)", f["id"], f["label"])
            if jz_signature(f):
                print("LEFT", f["id"], "signature: the user types it")
        if step == "fill":
            print("next: the user types the signature and solves the CAPTCHA, then toolkit/run/gate.py, STEP=submit")
else:
    raise SystemExit("STEP must be dump, fill, resume or submit")
