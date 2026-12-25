# Jobvite career-site step runner (pipe into browser-harness). SUB=<tab substring> defaults to jobs.jobvite.com.
#   STEP=dump    page (1 / 2 / confirmed), visible fields (label | type | key | set/EMPTY, options), errors
#   STEP=fill    JOB=<job file> [RESUME=<absolute PDF>]: page 1 attaches the resume (RESUME required there) and fills
#                names, contact, address (profile address; Country before State), salary,
#                sponsorship; page 2 fills EEO, the "Your Name" + "Today's Date" pairs. Never clicks Next or Send.
#   STEP=next    [JOB=]: runs the gate on page 1 (refuses Next on any FAIL, prints the FAIL lines), logs page 1's
#                answers to the local answers log (the page-2 gate cannot see page 1), clicks Next, prints page 2
#   STEP=submit  [JOB=]: only after STEP=next passed page 1 and toolkit/run/gate.py passes on page 2; refuses on an
#                unsolved CAPTCHA, reruns the gate on the live page and refuses on any FAIL; prints the confirmation
#   FORCE=1      (next / submit) only after the user decided every FAIL left: the gate still runs and prints them
# A field labelled "signature" is the user's: left blank, printed as LEFT ... signature: the user types it.
# Prints labels and field keys only: no personal value, no EEO answer.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("jobvite")
step = env("STEP", "dump")
attach_for_job("jobs.jobvite.com")
stub_dialogs()


def show():
    s = jv_status()
    print("page:", jv_page(s), "| resume attached:", s["resume"], "|", s["url"].split("?")[0])
    for e in s["errors"]:
        print("ERROR", e)
    if jv_page(s) == "confirmed":
        print(JV_CONFIRM_TEXT)
        return
    for f in jv_fields():
        print(" | ".join([f["label"][:90] or "?", f["type"], f["id"], "set" if f["set"] else "EMPTY"]) +
              (" | required" if f["required"] else ""))
        if f["options"] and f["type"] == "radio" or 0 < len(f["options"]) <= 12:
            print("  options:", [t[:60] for _, t in f["options"]])


if step in ("fill", "next"):
    check_application_policy()
if step == "submit":
    print(jv_submit(job_path(env("JOB")) if env("JOB") else None, force=env("FORCE") == "1"))
elif step == "next":
    page, notes = jv_next(job_path(env("JOB")) if env("JOB") else None, force=env("FORCE") == "1")
    for n in notes:
        print(n)
    show()
elif step in ("dump", "fill"):
    if step == "fill":
        path = job_path(env("JOB", required=True))
        if jv_page() == "page 1" and not jv_status()["resume"]:
            print("resume attached:", jv_resume(env("RESUME", required=True)))
        elif env("RESUME") and jv_page() == "page 1":
            print("resume already attached: left as is (remove it in the tab to replace it)")
        left, failed = jv_fill(path)
        for key in failed:
            print("FAIL read-back", key)
        for key, label, why in left:
            print("LEFT", key, label[:90], "->", why)
    show()
    if step == "fill":
        print("next:", "STEP=next JOB=..." if jv_page() == "page 1" else "toolkit/run/gate.py, then STEP=submit JOB=...")
else:
    raise SystemExit("STEP must be dump, fill, next or submit")
