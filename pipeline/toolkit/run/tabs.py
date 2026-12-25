# Tab helper (pipe into browser-harness).
#   STEP=list (default)   every tab in the job-search Edge (title | url), including ones the user opened
#   STEP=close SUB=<substring>   close this agent's tab matching SUB (close_work_tab; never another agent's tab)
#   STEP=confirm SUB=<sub1,sub2,...>  for tabs the user says they submitted: print each tab's url and the
#                confirmation lines it shows (thank you / submitted / success / received), so the file is marked
#                submitted only on a confirmation; add CLOSE=1 to close the confirmed ones
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
step = env("STEP", "list")
if step == "close":
    attach(env("SUB", required=True), take=env("TAKE") == "1")
    close_work_tab()
elif step == "confirm":
    for sub in [s for s in env("SUB", required=True).split(",") if s.strip()]:
        try:
            attach(sub.strip(), take=True)
        except Exception:
            print("==", sub, "| NO TAB"); continue
        t = js("document.body.innerText") or ""
        hits = _re.findall(r"[^\n]*(?:thank you for (?:applying|your (?:application|interest))|"
                           r"application (?:was |has been )?(?:successfully )?(?:submitted|sent|received)|"
                           r"(?:successfully submitted|submitted successfully)|has been received|"
                           r"^success$|^thank you!?\.?$)[^\n]*", t, _re.I | _re.M)[:3]
        # a form still on screen (a visible Submit / Apply button) is never a confirmation: JD footers say "Thank you
        # for your interest" too
        still_open = bool(hits) and js("[...document.querySelectorAll('button,input[type=submit]')].some(b=>b.getBoundingClientRect().width>0&&/^(submit( application)?|apply( without saving)?|send application)\\s*\\W?$/i.test((b.innerText||b.value||'').trim()))")
        if still_open:
            hits = ["FORM STILL OPEN (submit button visible): " + hits[0][:80]]
        print("==", sub, "|", page_info()["url"][:130], "|", hits or "NO CONFIRMATION TEXT")
        if hits and not still_open and env("CLOSE") == "1":
            close_work_tab()
for t in list_tabs():
    print((t.get("title") or "")[:60], "|", (t.get("url") or "")[:140])
