# LinkedIn Easy Apply step runner (parent only, serial; pipe into browser-harness).
#   STEP=open    JID=<linkedin job id> JOB=jobs/FILE.md: open the modal, page to the resume step, upload the job's
#                track PDF (ea_resume refuses a wrong pre-selected resume), then ea_walk with the answers.md basics;
#                stops ('STOP') on any blank required field or unanswered radio for the user / a page fix
#   STEP=walk    [JID=] continue ea_walk on the open modal (after fixing a page); EXTRA= adds answers for this job
#   STEP=page    [JID=] print the open modal page (fields + text): what the walk stopped or looped on
#   STEP=submit  [JID=] JOB=jobs/FILE.md: print the review's resume + answers block, then ea_submit('<track PDF name>')
#   STEP=status  JID=<linkedin job id>: open the job page (own tab, closed after) and print its application status
#                ('Application submitted <age>' / 'Applied ...' / still 'Easy Apply'): the check for a tab the user
#                submitted and closed, or a confirmation that loaded slower than ea_submit's 5 s wait
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
_profile.linkedin_consent()
load("linkedin")
step = env("STEP", "open")
if step == "status":
    open_tab("https://www.linkedin.com/jobs/view/%s/" % env("JID", required=True), "linkedin.com/jobs/view/" + env("JID"))
    wait_for_load(); wait(4)
    _t = js("document.body.innerText") or ""
    _i = _t.find("Application submitted")
    print("STATUS", " ".join(_t[_i:_i + 60].split()) if _i >= 0 else ("Easy Apply button present" if "Easy Apply" in _t else "no submitted marker"))
    close_work_tab()
    raise SystemExit(0)
j = job(env("JOB", required=True))
# RESUME=<path>.pdf: a tailored copy (resumes/archive/tailored/<date>-<company>/) instead of the track PDF
pdf = env("RESUME") if (env("RESUME") or "").lower().endswith(".pdf") else track_pdf(j["track"])
# Only profile rules can supply screening answers. EXTRA covers other job questions.
KNOWN = [tuple(x) for x in _json.loads(env("EXTRA", "[]"))]
if step in ("open", "walk"):
    phone = _profile.contact().get("phone")
    if phone:
        KNOWN.append(("Mobile phone", "tel", phone))
# Use the posting ID to avoid replacing a held application in another tab.
_jid = env("JID")
_sub = "linkedin.com/jobs/view/%s" % _jid if _jid else "linkedin.com"
if step == "open":
    open_tab("https://www.linkedin.com/jobs/view/%s/" % env("JID", required=True), _sub)
else:
    try:
        attach(_sub)
    except Exception:
        raise SystemExit("no LinkedIn tab%s: run STEP=open first" % (" for job " + _jid if _jid else ""))
cdp("Emulation.setFocusEmulationEnabled", enabled=True)

if step == "open":
    r = ea_open(env("JID", required=True))
    print("modal:", bool(r))
    if r:
        # Check every page, including questions before the resume step.
        print(ea_walk(KNOWN, pdf))
elif step == "walk":
    # RESUME=0 when the track PDF is already uploaded and checked on this application
    print(ea_walk(KNOWN, None if env("RESUME") == "0" else pdf))
elif step == "page":
    # the open modal page: fields (label, value, required) and the modal text, e.g. a consent page the walk loops on
    ea_page()
    print(js("window.__dlg.innerText.slice(0,2500)"))
elif step == "submit":
    require_gate()
    t = js("window.__dlg.innerText") or ""
    i = t.find("Resume\nEdit"); print(t[i:i + 200].replace("\n", " | "))
    k = t.find("Additional"); print(t[k:k + 800].replace("\n", " | "))
    print("submitted:", ea_submit(os.path.basename(pdf)))
