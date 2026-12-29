# SmartRecruiters one-click step runner (pipe into browser-harness).
#   STEP=open       JOB=jobs/FILE.md [URL=<posting or applyUrl>]: opens the posting's applyUrl (the API's
#                   `...?oga=true` link; a bare oneclick-ui/.../publication/<uuid> without ?dcr_ci showed "Exception
#                   occurred") and records it as the job file's form_url for job lookup and approval checks,
#                   then sr_profile(track PDF) + sr_city; prints the page-1 values
#   STEP=questions  sr_next() to /screening (if still on page 1), then the question list (uuid prefix, type, required,
#                   label, options) from the screening definition JSON, and the spl-radio-group count / labels
#   STEP=answer     ANSWERS='[["select","<id>","<school>"],["radio",0,"Yes"],["text","<id>","MM/DD/YYYY"]]'
#   STEP=send       sr_submit() after the user signed / ticked; closes the tab on /success
# Consent / attestation checkboxes, privacy declarations and "Name (Signature Field)" are the user's.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("smartrecruiters")
import urllib.request
step = env("STEP", "open")
SUB = env("SUB", "oneclick-ui/company/")


def apply_url(u):
    m = _re.match(r"https://jobs\.smartrecruiters\.com/([^/]+)/(\d+)", u or "")
    if not m:
        return u
    r = urllib.request.Request("https://api.smartrecruiters.com/v1/companies/%s/postings/%s" % m.groups(),
                               headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    return _json.load(urllib.request.urlopen(r, timeout=30)).get("applyUrl") or u


def values():
    return js(safe_fields("%s.filter(e=>!sensitive(e)&&e.type!=='hidden'&&e.type!=='file'&&/^question_/.test(e.id)).map(e=>e.id.slice(9,17)+(e.id.includes('_',18)?e.id.slice(e.id.lastIndexOf('_')):'')+'='+String(e.value).slice(0,50))") % sr_all("input,textarea"))


if step == "open":
    j = job(env("JOB", required=True))
    u = apply_url(env("URL") or j["url"])
    if "/oneclick-ui/" in u:
        # the form's own url (publication uuid), for gate_job_for and the approval conflict check
        jobfiles.set_fields(job_path(env("JOB")), {"form_url": u.split("#")[0]})
    co = (_re.search(r"/(?:company/)?([A-Za-z0-9]+)/", u.split("smartrecruiters.com", 1)[-1]) or [None, ""])[1]
    open_tab(u, "oneclick-ui/company/" + co if co else "smartrecruiters.com")
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    stub_dialogs(); wait_for_load(); wait(6)
    print(page_info()["url"][:160])
    check_application_policy()
    print(sr_profile(env("RESUME") or track_pdf(j["track"])))
    print("city:", str(sr_city())[:80])
    print(js(safe_fields("%s.filter(e=>!sensitive(e)&&e.type!=='hidden'&&e.type!=='file').map(e=>(e.id||e.name)+'='+String(e.value).slice(0,40))") % sr_all("input,textarea")))
else:
    attach(SUB)
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    if step in ("answer", "questions"):
        check_application_policy()
    if step == "questions":
        if "/screening" not in page_info()["url"]:
            print("url:", sr_next()); wait(3)
        for q in sr_questions():
            print(q[0], "|", q[1], "| req" if q[2] else "|", "|", q[3][:150], "|", q[4][:12])
        print("radio groups:", js("%s.map(g=>[...g.querySelectorAll('spl-radio')].map(r=>r.getAttribute('label')).join('/'))" % sr_all("spl-radio-group")))
    elif step == "answer":
        for kind, key, val in _json.loads(env("ANSWERS", required=True)):
            try:
                r = sr_radio(int(key), val) if kind == "radio" else sr_text(key, val) if kind == "text" else sr_select(key, val)
            except Exception as e:
                r = "FAIL " + str(e)[:120]
            print(kind, key, str(val)[:40], "->", str(r)[:60])
        print(values())
    elif step == "state":
        print(page_info()["url"][:160])
        print(values())
        t = js("document.body.innerText") or ""
        print(t[-700:].replace("\n", " | "))
    elif step == "send":
        require_gate()
        print("send:", sr_submit()); wait(4)
        t = js("document.body.innerText") or ""
        ok = "/success" in page_info()["url"] or "Application submitted" in t
        print("confirmed" if ok else "no confirmation", "|", t[:200].replace("\n", " | "))
        if ok:
            close_work_tab()
