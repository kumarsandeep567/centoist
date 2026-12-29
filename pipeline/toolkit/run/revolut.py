# Revolut People runner. Check fields after uploads because IDs change.
#   STEP=open    URL=<people-jobs.com/<tenant>/apply/<id> or revolutpeople.com/... url>: the people-jobs page is a shell
#                around a cross-origin iframe, so this opens revolutpeople.com/<tenant>/public/careers/apply/<id> in
#                its own tab, rejects non-essential cookies, then prints the fields
#   STEP=fields  every visible input / textarea: id | type | label | length | value (ids look like ':r7:' and change
#                after the CV upload re-renders the form)
#   STEP=upload  JOB=<abs job file>: upload the job's track PDF first (it parses name / email / phone / company and
#                re-renders the form), then print the fields
#   STEP=fill    FIELDS='[["label substring","text"], ...]' [JOB=... ESSAYS=1]: click each box, select its text and
#                insertText (React inputs ignore value setters); ESSAYS=1 also types the job file's essay drafts into
#                the boxes whose label best matches each prompt. Essay boxes are single-line inputs: newlines become
#                spaces. Answers come from answers.md / the resume only
#   STEP=radio   RADIO='[["question substring","profile answer"], ...]': click the radio whose label is that answer, inside the
#                question's block
#   STEP=check   required-field messages, essay lengths, the CV file, and a Submit hit-test (never clicks)
#   STEP=submit  click Submit application, wait for the "Thank you for your application!" modal (it covers the
#                button, so a second hit-test fails: read the modal instead), print it, close the tab on success
# User items (never Claude): the "Interview transcripts" AI-recording consent, "Preferred work locations" pills when
# the answer is not in answers.md, and any attestation box.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
import difflib
import re as _re2

step = env("STEP", "fields")
SUB = "revolutpeople.com"

FIELDS_JS = safe_fields(r"""[...document.querySelectorAll('input:not([type=hidden]):not([type=password]), textarea')].filter(e=>e.offsetParent||e.type==='file').map(e=>{
  let a=e, lab='';
  for(let i=0;i<8&&a;i++){a=a.parentElement; const t=(a&&a.innerText||'').trim(); if(t && t.length>3){lab=t.split(String.fromCharCode(10)).filter(Boolean)[0];break}}
  if(sensitive(e,lab))return null;
  return {id:e.id, type:e.type||e.tagName, label:lab.slice(0,160), len:(e.value||'').length, value:(e.value||'').slice(0,40), checked:!!e.checked}}).filter(Boolean)""")


def fields():
    return js(FIELDS_JS) or []


def show():
    for f in fields():
        print("%s | %s | %s | len=%s | %s%s" % (f["id"], f["type"], f["label"][:90], f["len"], f["value"],
                                               " [x]" if f["checked"] else ""))


def by_label(sub, kinds=("text", "textarea", "email", "tel", "url", "number", "TEXTAREA")):
    for f in fields():
        if f["type"] in kinds and sub.lower() in f["label"].lower():
            return f["id"]
    return None


def put(fid, text):
    sel = "document.getElementById(%s)" % _json.dumps(fid)
    ok, r = hit_test(sel)
    if not ok:
        js(sel + ".scrollIntoView({block:'center'})"); wait(0.6); ok, r = hit_test(sel)
    if not ok:
        return "not clickable"
    click_at_xy(r["x"], r["y"]); wait(0.3)
    js("(()=>{const e=document.activeElement; if(e&&e.select) e.select()})()")
    cdp("Input.insertText", text=" ".join(text.split()) if js(sel + ".tagName") == "INPUT" else text); wait(0.4)
    return "len=%s" % js(sel + ".value.length")


if step == "open":
    url = env("URL", required=True)
    m = _re2.match(r"https?://(?:www\.)?people-jobs\.com/([^/]+)/apply/([^/?#]+)", url)
    if m:
        url = "https://revolutpeople.com/%s/public/careers/apply/%s" % m.groups()
    open_tab(url, SUB); wait_for_load(); wait(8)
    js("([...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Reject all cookies')||{click(){}}).click()")
    wait(1)
    print(page_info()["url"])
    show()
    raise SystemExit(0)

attach(SUB, take=True)
if step in ("fill", "radio", "upload"):
    check_application_policy()
if step == "fields":
    show()
elif step == "upload":
    j = job(env("JOB", required=True))
    pdf = track_pdf(j["track"])
    upload_file("input[type=file]", pdf); wait(6)
    print("pdf:", os.path.basename(pdf), "| page shows:", [l for l in js("document.body.innerText").split(chr(10)) if ".pdf" in l][:2])
    show()
elif step == "fill":
    for lab, text in _json.loads(env("FIELDS", "[]")):
        fid = by_label(lab)
        print(lab, "->", fid, put(fid, text) if fid else "NO FIELD")
    if env("ESSAYS") == "1":
        import jobfiles
        boxes = [f for f in fields() if f["type"] in ("text", "textarea", "TEXTAREA") and len(f["label"]) > 30]
        for p, body in jobfiles.essays(job_path(env("JOB", required=True))):
            best = max(boxes, key=lambda f: difflib.SequenceMatcher(None, f["label"].lower(), p.lower()).ratio(), default=None)
            r = difflib.SequenceMatcher(None, best["label"].lower(), p.lower()).ratio() if best else 0
            print("essay", p[:50], "->", best and best["id"], round(r, 2), put(best["id"], body) if best and r >= 0.5 else "NO MATCH")
    show()
elif step == "radio":
    for q, ans in _json.loads(env("RADIO", required=True)):
        e = r"""(()=>{const q=%s.toLowerCase(), a=%s;
          const blocks=[...document.querySelectorAll('div,fieldset')].filter(d=>(d.innerText||'').toLowerCase().includes(q)&&d.querySelector('input[type=radio]'));
          const b=blocks[blocks.length-1]; if(!b) return null;
          const r=[...b.querySelectorAll('input[type=radio]')].find(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;return (l.innerText||'').trim()===a});
          return r?r.id:null})()""" % (_json.dumps(q), _json.dumps(ans))
        rid = js(e)
        if rid:
            sel = "document.getElementById(%s)" % _json.dumps(rid)
            ok, r = hit_test(sel)
            if ok:
                click_at_xy(r["x"], r["y"])
            else:
                js(sel + ".click()")
            wait(0.5)
        print(q, ans, "->", rid, rid and js("document.getElementById(%s).checked" % _json.dumps(rid)))
elif step == "check":
    L = [l for l in js("document.body.innerText").split(chr(10)) if l.strip()]
    print("required msgs:", [l for l in L if "required" in l.lower()][:10])
    print("cv:", [l for l in L if ".pdf" in l][:2])
    print("long boxes:", [(f["id"], f["label"][:50], f["len"]) for f in fields() if f["len"] > 200])
    b = "[...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Submit application')"
    js(b + ".scrollIntoView({block:'center'})"); wait(0.8)
    print("submit hit:", hit_test(b)[0])
elif step == "submit":
    require_gate()
    b = "[...document.querySelectorAll('button')].find(b=>b.innerText.trim()==='Submit application')"
    js(b + ".scrollIntoView({block:'center'})"); wait(0.8)
    ok, r = hit_test(b)
    if not ok:
        raise SystemExit("submit not clickable (a modal open? STEP=check)")
    control_guard(b, strict=True)
    click_at_xy(r["x"], r["y"])
    msg = ""
    for _ in range(12):
        wait(1.5)
        msg = js("(()=>{const e=[...document.querySelectorAll('div')].filter(d=>/Thank you for your application/.test(d.innerText||'')&&d.innerText.length<400);const m=e[e.length-1];return m?m.innerText:''})()") or ""
        if msg:
            break
    if msg:
        print("CONFIRMED:", " ".join(msg.split()))
        close_work_tab()
    else:
        L = [l for l in js("document.body.innerText").split(chr(10)) if "required" in l.lower()]
        print("NO CONFIRMATION; required msgs:", L[:10])
