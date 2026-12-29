# Oracle HCM step runner (pipe into browser-harness).
#   env BU_CDP_URL=http://127.0.0.1:9222 JOB=jobs/FILE.md STEP=open browser-harness < toolkit/run/oracle.py
#   STEP=open    o_open(apply_url): email typed; the user ticks the terms / privacy box and continues
#   STEP=import  [RESUME=<tailored PDF>] o_import(that PDF, else the track PDF)
#   STEP=run     o_run (address, question rows, history fixes, Next) until the user / unknown rows / the last page
#   STEP=full    o_full() then o_run (easy-apply summary -> full form)
#   STEP=review  every section: BACK to section 1, o_review() per section, NEXT
#   STEP=submit  o_submit() (after the user's go-ahead) -> 'code' | 'confirmed'
#   STEP=code    CODE=123456: o_code(CODE) (VERIFY completes it: the gate and the submit policy first, except for the
#                start-of-flow identity code); closes the tab on 'confirmed'
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("oracle")
j = job(env("JOB", required=True))
import form_rules as _fr
_fr.set_job(path=job_path(env("JOB")))
step = env("STEP", "run")
sub = env("SUB") or sub_for(j["url"])
print(j["company"], "|", j["track"], "| linkedin find:", j["on_linkedin"], "| tab:", sub)

if step == "open":
    print(o_open(j["url"], sub))
    print(page_info()["url"].split("/job/")[-1])
else:
    attach(sub)
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    if step in ("import", "full", "code"):
        check_application_policy()
    if step == "import":
        # RESUME=<abs path>: the application's tailored copy (CLAUDE.md -> Fill -> Experience bank and tailored resumes)
        pdf = env("RESUME") or track_pdf(j["track"])
        if not os.path.isabs(pdf) or not os.path.exists(pdf):
            raise SystemExit("RESUME must be an existing absolute path: %s" % pdf)
        print("import:", pdf, o_import(pdf))
        step = "run"
    if step == "full":
        print("full:", o_full())
        step = "run"
    if step == "run":
        r = o_run(j["company"], j["on_linkedin"], location=jobfiles.read(job_path(env("JOB"))).get("location"))
        print("PAUSED:", r["paused_for"]); print("ISSUES:", r["issues"])
        for l in r["log"]:
            print("  ", str(l)[:800])
        print("at:", page_info()["url"].split("/job/")[-1])
    elif step == "review":
        for _ in range(6):
            if _re.search(r"/section/1$", page_info()["url"]) or not js("!!(%s)" % _vis_btn("BACK")):
                break
            click_expr(_vis_btn("BACK")); wait(4)
        for _ in range(8):
            print("=====", page_info()["url"].split("/job/")[-1])
            print(o_review())
            if js("!!(%s)" % _vis_btn("SUBMIT")):
                break
            if o_next().startswith(("BLOCKED", "NO NEXT")):
                break
        print("issues:", o_issues())
    elif step == "submit":
        require_gate()
        print("SUBMIT:", o_submit())
    elif step == "code":
        if o_code_final():   # easy-apply's last step or the post-SUBMIT code: VERIFY sends the application
            require_gate()
        r = o_code(env("CODE", required=True))
        print(r)
        if r.get("state") == "confirmed":
            close_work_tab()
