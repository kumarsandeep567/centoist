# Paycom step runner (pipe into browser-harness).
#   STEP=page    PORTAL=<portal id>: url, open dialogs, body text head, visible fields (id | label | value)
#   STEP=screen  PORTAL= PICK='{"0":"Yes","2":"Yes","3":"No"}': knockout radios by group index (page order)
#   STEP=resume  PORTAL= TRACK=<name> [AUTOFILL=1|0]: upload + the "New Resume/CV Uploaded" dialog choice (AUTOFILL=0
#                also closes 'Start Application' with Apply Manually; then STEP=history),
#                then (AUTOFILL=1) re-apply the personal-info fixes the autofill overwrites
#   STEP=set     PORTAL= SET='{"id":"value"}' SELECT='{"id":"option text"}' QRADIO='[["questions-0001-field","No"]]'
#   STEP=values  PORTAL= PREFIX=education-: read back fields by id prefix
#   STEP=applied PORTAL=: the candidate home's "Applied MM/DD/YYYY" line or the post-submit 'Application Submitted!' page
#   STEP=close   PORTAL=: close leftover 'New Resume/CV Uploaded' / 'Start Application' dialogs (they block clicks)
#   STEP=history PORTAL=: education + employment from the profile form answers (pc_history: Add Employer, radios, CKEditor
#                duties, country combos); supervisor names stay blank
#   STEP=qselect PORTAL= Q=questions-NNNN-field OPT='50%': a dropdown question
#   STEP=wotc    PORTAL=: the Tax Credit opt-in state (pre-ticked on some forms; the user unticks it)
# User-only: the start dialog's SMS consent + Privacy Policy box, supervisor names / references (not in answers.md),
# the Tax Credit Questionnaire (WOTC, leave unticked) and the Authorization e-signature.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("paycom")
step = env("STEP", "page")
attach(env("PORTAL", required=True))
stub_dialogs()

if step in ("screen", "set", "resume", "history", "qselect"):
    check_application_policy()
if step == "page":
    print(page_info()["url"])
    print("DIALOGS", pc_dialogs())
    print((js("document.body.innerText") or "")[:int(env("N", "1500"))])
    for r in js(safe_fields(r"""[...document.querySelectorAll('input,select,textarea')].filter(e=>e.getBoundingClientRect().width>0&&e.type!=='hidden'&&!sensitive(e)).map(e=>{const l=(e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]'))||e.closest('label');return e.type+' | '+e.id+' | '+(l?l.innerText.trim().replace(/\s+/g,' ').slice(0,60):'')+' | '+((e.type==='radio'||e.type==='checkbox')?e.checked:(e.tagName==='SELECT'?(e.selectedOptions[0]||{}).text:e.value||'').slice(0,40))})"""))[:int(env("MAXF", "80"))]:
        print("FIELD", r)
elif step == "screen":
    print(pc_screen(_json.loads(env("PICK", "{}"))))
elif step == "resume":
    print(pc_resume(track_pdf(env("TRACK", required=True)), autofill=env("AUTOFILL", "1") == "1"))
    if env("AUTOFILL", "1") == "1":
        pc_fix_personal()  # the read-back contains the street and ZIP
        print(pc_values("education-"))
elif step == "set":
    print(pc_set(_json.loads(env("SET", "{}"))))
    print(pc_select(_json.loads(env("SELECT", "{}"))))
    for div, lab in _json.loads(env("QRADIO", "[]")):
        print(div, lab, pc_qradio(div, lab))
elif step == "values":
    for v in pc_values(env("PREFIX", "")):
        print(v)
elif step == "applied":
    print("APPLIED", pc_applied())
elif step == "close":
    print("dialogs left:", pc_close_start())
elif step == "history":
    for r in pc_history(_profile.form_answers()):
        print(r)
elif step == "qselect":
    print(pc_qselect(env("Q", required=True), env("OPT", required=True)))
elif step == "wotc":
    print("WOTC opt-in aria-checked:", pc_wotc_state())
