# ClearCompany step runner (pipe into browser-harness).
#   STEP=start   SUB=<co>.clearcompany.com [URL=<apply url>]: open (or attach) and fill the start page (name, email x2,
#                phone); the SMS + "consider for other positions" radios are the user's, then Continue
#   STEP=upload  SUB= TRACK=<name> [IDX=0]: resume (or IDX=1 cover letter) into the file input
#   STEP=page    SUB=: page marker + buttons, the radio groups (name prefix | question), cc_fields() index list, errors
#   STEP=labels  SUB= LABELS='["<option label>"]': tick radios / checkboxes by label text
#   STEP=radios  SUB= RADIOS='[["00000001","No"],["00000002","Yes"]]': radio groups by name prefix + option label
#   STEP=fields  SUB= SET='[[5,"<Address 1 from the profile address>"],[8,"<state>"]]' and/or TEXT='[["salary expectations","$85000.00"]]'
#                (cc_fields() index -> value; label regex -> value), then the field list again
#   STEP=next    SUB= [BTN=Continue|Submit|Back]: click it, then errors + page marker (Submit only after the user signed)
#   STEP=done    SUB= [CLOSE=1]: print the confirmation line; close the tab when there is one
# The last page's certify / at-will statement, name + date signature and "I Agree" are the user's.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("clearcompany")
step = env("STEP", "page")
sub = env("SUB", required=True)
if step == "start" and env("URL"):
    open_tab(env("URL"), sub)
    wait_for_load(); wait(3)
else:
    attach(sub)

if step in ("start", "upload", "radios", "fields", "next"):
    check_application_policy()
if step == "start":
    print(cc_start())
    print(cc_body(800))
elif step == "upload":
    print("file:", cc_upload(track_pdf(env("TRACK", required=True)), int(env("IDX", "0"))))
elif step == "page":
    print(cc_page())
    for name, q in cc_radio_groups():
        print("RADIO", name[:40], "|", q)
    for row in cc_fields():
        print("FIELD", row)
    print("ERRORS", cc_errors())
elif step == "labels":
    print(cc_labels(_json.loads(env("LABELS", "[]"))))
elif step == "radios":
    for name, lab in _json.loads(env("RADIOS", "[]")):
        print(name[:12], lab, cc_radio(name, lab))
elif step == "fields":
    for k, v in _json.loads(env("SET", "[]")):
        print(k, "=", cc_set_index(int(k), v))
    for rx, v in _json.loads(env("TEXT", "[]")):
        print(rx[:30], cc_text_by_label(rx, v))
    for row in cc_fields():
        print("FIELD", row)
elif step == "next":
    check_click(env("BTN", "Continue"), cc_button(env("BTN", "Continue")))
    print("clicked:", cc_click(env("BTN", "Continue")))
    print("ERRORS", cc_errors())
    print(cc_page())
elif step == "done":
    d = cc_done()
    print("CONFIRM", d)
    if d and env("CLOSE") == "1":
        close_work_tab()
