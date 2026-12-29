# Jobvite Talemetry step runner (pipe into browser-harness).
#   STEP=launch  [JOB=<file> to save form_url] SUB=<careers posting tab substring>: click the javascript Apply, open the iframe url in its own tab
#                ('talemetry'), then the dump below
#   STEP=dump    : step, page text head (N=), visible fields (type | label | value | id tail), buttons
#   STEP=fill    FILL='[["text","^First Name","<first name>"],["select","^Country","United States"],["id","<id tail>","v"]]'
#   STEP=click   CLICK=<button text> [IDX=0]: e.g. I ACCEPT, EDIT (IDX picks the entry), DONE, UPLOAD A RESUME/CV
#   STEP=upload  RESUME=<tailored PDF> | TRACK=<name>: the resume step's file input (or the chooser behind
#                UPLOAD A RESUME/CV)
#   STEP=next    : NEXT (raw click) and the new step, or the errors that kept it in place
#   STEP=submit  : SUBMIT, then the reload check ('already been completed' = confirmed)
# SMS opt-in radios are the user's (leave blank); answers only from answers.md / the resume.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("talemetry")
step = env("STEP", "dump")

if step == "launch":
    attach(env("SUB", required=True))
    u = tm_launch()
    print("iframe:", u)
    if not u:
        raise SystemExit("no apply.talemetry.com iframe")
    if urlsplit(u).hostname != "apply.talemetry.com" or not urlsplit(u).path.startswith("/application/"):
        raise SystemExit("REFUSED: unexpected Talemetry iframe URL")
    open_tab(u, "talemetry")
    record_form_url(u.split("?")[0].split("#")[0])
else:
    attach("talemetry")
stub_dialogs()

if step in ("fill", "click", "upload", "next"):
    check_application_policy()
if step == "next" or (step == "click" and env("CLICK", required=True).strip().upper() == "NEXT"):
    progress = _re.fullmatch(r"STEP ([0-9]+) OF ([0-9]+)", tm_step() or "")
    if not progress or not 0 < int(progress[1]) < int(progress[2]):
        require_gate()
if step == "fill":
    for kind, key, val in _json.loads(env("FILL", "[]")):
        try:
            print(kind, key, "->", tm_text(key, val) if kind == "text" else tm_select(key, val) if kind == "select" else tm_set(key, val))
        except Exception as ex:
            print("FAIL", kind, key, str(ex)[:150])
elif step == "click":
    check_click(env("CLICK", required=True), tm_button(env("CLICK", required=True), int(env("IDX", "0"))))
    print("clicked:", tm_click(env("CLICK", required=True), int(env("IDX", "0"))))
elif step == "upload":
    pdf = env("RESUME") or track_pdf(env("TRACK", required=True))
    if js("document.querySelectorAll('input[type=file]').length"):
        upload("document.querySelector('input[type=file]')", pdf)
    else:
        upload_via_chooser(lambda: tm_click("UPLOAD A RESUME/CV"), pdf)
    wait(8)
elif step == "next":
    print("next:", tm_next())
elif step == "submit":
    require_gate()
    print("submit:", tm_submit())

if step in ("launch", "dump", "fill", "click", "upload", "next"):
    print(page_info()["url"])
    print("STEP:", tm_step())
    print(_re.sub(r"\n\s*\n+", "\n", js("document.body.innerText") or "")[:int(env("N", "1200"))])
    for f in tm_fields() or []:
        print("FIELD", " | ".join(f))
    print("BUTTONS:", js("[...document.querySelectorAll('button,a')].filter(b=>b.offsetParent).map(b=>b.textContent.trim()).filter(Boolean)"))
