# Taleo step runner (pipe into browser-harness).
#   STEP=open      SECTION=<career section> JOB=jobs/FILE.md [URL=<careers page>]: t_open -> Apply -> privacy "I Accept"
#                  (only with ats_terms consent; without it, stops there for the user)
#                  -> stops at the login page (a signed-in profile needs the user; guest apply refuses a known email)
#   STEP=page      the current page, one line, plus every visible field (TDUMP) and errors
#   STEP=attach    JOB= [TRACK=]: upload the track PDF + Attach; prints 'overwrite?' when the profile already holds that
#                  filename (the user clicks Yes / No in the tab), else marks it as the only Resume/CV
#   STEP=mark      [FILE=<track>.pdf | JOB=]: tick attach + Resume/CV for that file only
#   STEP=next      Save and Continue, then the new page (as STEP=page)
#   STEP=questions Job Profile Questions: index, text (with its code), options
#   STEP=answer    ANSWERS='[[0,"<degree>"],[6,"<answer>"],["7-qt","<text>"]]'
#                  (int = radio question index, string = text field id suffix; answers.md only)
#   STEP=select    SEL='[["recruitmentSourceType","Other"]]'
#                  TEXT='[["recruitmentSourceDetail","LinkedIn"]]'
#   STEP=review    Review and Submit: leaks of the email outside the Email Address row (autofill), then the text
#   STEP=edit      N=<section>: 0 Attachments, 1 About You, 2 Education and Experience, 3 Job Profile Questions, 4 eSignature
#   STEP=clear     SUFFIX=dv_cs_certification_numberId (an autofilled field), then Save and Continue back to Review
#   STEP=submit    t_submit() after the user typed the eSignature and approved the read-back; closes the tab on confirmed
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("taleo")
step = env("STEP", "page")


def show():
    print(page_info()["url"][:160])
    print(tflat(2500))
    for x in js(TDUMP) or []:
        print("  ", x[-200:])
    e = terrors()
    if e:
        print("ERRORS:", e)


if step == "open":
    j = job(env("JOB")) if env("JOB") else {"url": ""}
    url = env("URL") or j["url"]
    if "taleo.net" in url:
        raise SystemExit("URL is already a jobapply link; pass the careers page (URL=) so the posting is checked first")
    print(t_open(url, env("SECTION", required=True)))
else:
    attach("taleo.net")
    if step in ("attach", "mark", "next", "answer", "select", "edit", "clear"):
        check_application_policy()
    if step == "page":
        show()
    elif step == "attach":
        j = job(env("JOB", required=True))
        pdf = track_pdf(j["track"])
        r = t_attach(pdf)
        print("attach:", r)
        if r != "overwrite?":
            print("mark:", t_mark_resume(os.path.basename(pdf)))
    elif step == "mark":
        name = env("FILE") or os.path.basename(track_pdf(job(env("JOB", required=True))["track"]))
        print("mark:", t_mark_resume(name))
    elif step == "next":
        print("next:", tnext())
        show()
    elif step == "questions":
        for n, q, opts in t_questions():
            print(n, q, opts)
    elif step == "answer":
        for k, v in _json.loads(env("ANSWERS", required=True)):
            print(k, v[:60], "->", t_radio(k, v) if isinstance(k, int) else ttext(k, v)[:60])
    elif step == "select":
        for k, v in _json.loads(env("SEL", "[]")):
            print(k, "->", tsel(k, v))
        for k, v in _json.loads(env("TEXT", "[]")):
            print(k, "->", ttext(k, v))
        print("leaks:", [x for x in js(TDUMP) if _profile.contact()["email"].lower() in str(x).lower() and "EmailAddress" not in x])
    elif step == "review":
        text, leaks = t_review()
        print("LEAKS:", leaks or "none")
        print(text[:12000])
    elif step == "edit":
        print(t_edit(int(env("N", required=True))))
    elif step == "clear":
        print("cleared:", repr(t_clear(env("SUFFIX", required=True))))
        print("next:", tnext())
        print("LEAKS:", t_review()[1] or "none")
    elif step == "submit":
        require_gate()
        r = t_submit()
        print("submit:", r)
        if r == "confirmed":
            close_work_tab()
