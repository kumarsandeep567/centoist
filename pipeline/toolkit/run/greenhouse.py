# Greenhouse step runner (pipe into browser-harness).
#   STEP=fill  PLAN=WORK/plan.json JID=<greenhouse job id> [TRACK=<name>] [RESUME=<tailored PDF>] [EXTRA='[["label substring","value"]]']
#              [ESSAYS='[["label substring","prompt prefix"]]' JOB=<job file>]: the job file's essay drafts into those questions
#              gh_autofill(plan entry) (opens the embed form in its own tab), extra answers via gh_fill, then the
#              resume box, question / EEO values, still-required fields and a submit hit-test (never clicks submit)
#   STEP=send  JID=<job id> [TOKEN=<board token>] [JOB=] [FORCE=1]: the pre-submit gate (toolkit/gate.py; a FAIL
#              refuses the click unless FORCE=1, which never overrides GATE: / RESUME: / HOLD:), then the submit hold
#              (hold mode: the user's approval for this job and this tab from run/approve.py), then gh_send(); prints 'confirmed' | 'security_code' (ask the user for the
#              emailed code, they type it, run send again) | 'invalid_code' | 'unset: [...]'; closes the tab on 'confirmed'
#              SAVE=WORK/answers.json: before the click, write every free-text answer in the form ([{"prompt", "answer"}],
#              textareas over 200 chars) for toolkit/cli/essay_save.py (the user's own edits, saved to the profile essays directory)
#   STEP=review JID= [TOKEN=]: the read-back before a submit the user asked for: every question_N label with its
#              full value (essays in full), the contact / education / EEO fields, checked boxes, resume file, unset
#              and the submit hit-test
#   STEP=labels JID=: every question_N field's label, required flag and value (what an EXTRA label must match)
#   STEP=extra  JID= TOKEN= EXTRA='[["label substring","value"]]': gh_fill on the open form, then values / unset
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("greenhouse")
step = env("STEP", "fill")
jid = env("JID", required=True)


def entry_for(plan):
    P = _json.load(open(plan, encoding="utf-8"))
    P = P if isinstance(P, list) else list(P.values())
    return [x for x in P if str(x.get("job_id")) == str(jid)][0]


if step == "fill":
    e = entry_for(env("PLAN", required=True))
    if env("TRACK"):
        e["track"] = env("TRACK")
    print(e["company"], "|", e["title"], "|", e["track"])
    r = gh_autofill(e, resume_path=env("RESUME") or track_pdf(e["track"]))
    form = page_url()
    if (_submit_policy.domain(_submit_policy._host(form) or "", "greenhouse.io")
            and jid in _submit_policy.posting_ids(form)):
        record_form_url("https://job-boards.greenhouse.io/embed/job_app?for=%s&token=%s" % (e["token"], jid),
                        env("JOB") or e.get("file"))
    print("autofill errors:", r.get("errors"))
    extra = _json.loads(env("EXTRA", "[]"))
    for lab, pre in _json.loads(env("ESSAYS", "[]")):
        m = [b for p, b in jobfiles.essays(job_path(env("JOB", required=True))) if p.startswith(pre)]
        if m:
            extra.append([lab, m[0]])
        else:
            print("NO ESSAY DRAFT for", pre)
    if extra:
        print("extra still required:", gh_fill(e["token"], e["job_id"], [tuple(x) for x in extra]))
    print("gdpr consents ticked:", gh_consents())
    print("resume box:", js("(document.querySelector('[aria-labelledby=upload-label-resume]')||{}).innerText"))
    print("\n".join(gh_values_redacted(gh_values())))   # EEO fields as set / EMPTY, never the answer
    print("unset:", gh_unset(e["token"], e["job_id"]))
    print("submit hit:", gh_submit(False))
elif step == "labels":
    attach("token=%s" % jid)
    print(js(safe_fields(r"""[...document.querySelectorAll('[id^=question_]')].filter(e=>!sensitive(e)&&!/-(label|description)$/.test(e.id)).map(e=>{const l=document.getElementById(e.id+'-label');return e.id+' | '+((l&&l.innerText)||'').replace(/\s+/g,' ').trim().slice(0,150)+' | req='+(e.required||e.getAttribute('aria-required')==='true')+' | '+String(e.value||'').slice(0,40)}).join('\n')""")))
elif step == "extra":
    attach("token=%s" % jid)
    check_application_policy()
    tok = env("TOKEN", required=True)
    print("extra:", gh_fill(tok, jid, [tuple(x) for x in _json.loads(env("EXTRA", required=True))]))
    print([v for v in gh_values() if v.startswith("question_")])
    print("unset:", gh_unset(tok, jid))
elif step == "review":
    attach("token=%s" % jid, take=True)
    print(page_info()["url"])
    print(js(safe_fields(r"""[...document.querySelectorAll('[id^=question_]')].filter(e=>!sensitive(e)&&!/-(label|description)$/.test(e.id)&&!/\[\]_/.test(e.id)).map(e=>{const l=document.getElementById(e.id+'-label');let v=e.value;if(e.getAttribute('role')==='combobox'){const c=e.closest('[class*=select__control]');v=c?[...c.querySelectorAll('[class*=single-value],[class*=multi-value]')].map(x=>x.innerText).join(', '):v}return '### '+e.id+' | '+((l&&l.innerText)||'').replace(/\s+/g,' ').trim().slice(0,200)+' | req='+(e.required||e.getAttribute('aria-required')==='true')+'\n'+String(v||'')}).join('\n')""")))
    print("---- other fields")
    print("\n".join(v for v in gh_values() if not v.startswith("question_") or "[]" in v))
    print("checked:", js(r"""[...document.querySelectorAll('input[type=checkbox],input[type=radio]')].filter(i=>i.checked).map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;return i.id.slice(0,30)+': '+((l&&l.innerText)||'').trim().slice(0,80)})"""))
    print("resume box:", " ".join((js("(document.querySelector('[aria-labelledby=upload-label-resume]')||{}).innerText") or "").split()))
    tok = env("TOKEN") or js("new URLSearchParams(location.search).get('for')")
    print("unset:", gh_unset(tok, jid))
    print("submit hit:", gh_submit(False))
elif step == "send":
    tok = env("TOKEN") or entry_for(env("PLAN", required=True))["token"]
    attach("token=%s" % jid)
    path = run_job()   # one job for the gate and every submit guard below
    # Refuse a failed gate unless the user explicitly approved an override (never for GATE / RESUME / HOLD).
    load("gate")
    _gf, _gw = gate(path)
    if gate_blocks(_gf):
        print("send: REFUSED by the pre-submit gate (%d FAIL); fix the form or get the user's call, then FORCE=1 "
              "(never over GATE / RESUME / HOLD)" % len(_gf))
        raise SystemExit(0)
    submit_guard(path)   # before SAVE, so a refused send leaves no side effect
    if env("SAVE"):
        ans = js(safe_fields(r"""[...document.querySelectorAll('textarea[id^=question_]')].filter(t=>!sensitive(t)&&(t.value||'').length>200).map(t=>{const l=document.getElementById(t.id+'-label');return {prompt:((l&&l.innerText)||t.id).replace(/\s+/g,' ').replace(/\*$/,'').trim(),answer:t.value}})""")) or []
        save_answers(ans)
    stub_dialogs()
    r = gh_send(tok, jid)
    print("send:", r)
    if r == "confirmed":
        close_work_tab()
