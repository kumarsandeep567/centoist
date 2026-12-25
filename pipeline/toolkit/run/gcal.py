# Google Calendar imports in a dedicated tab.
#   STEP=import FILE=<.ics> [CAL=<calendar name>]  open our own tab on Settings -> Import, attach the file, click
#               Import, print Google's result ("Imported 1 out of 1 event."). CAL only when the default calendar is wrong
#   STEP=event  DATE=YYYY-MM-DD TITLE=<substring>  open that day in our tab and print the event's popup (time as the
#               calendar shows it, description, notification list): check that the alarms survived the import
#   STEP=tz     show the primary time zone
#   STEP=settz  ZONE=<full option text> set the primary time zone only at the user's request
#   STEP=close  close our calendar tab
# Keep existing calendar tabs untouched and report tabs that disappear.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())

BASE = "https://calendar.google.com/calendar/u/0/r"
step = env("STEP", required=True)
before = {t["targetId"]: t["url"] for t in list_tabs()}


def own_cal():
    """Switch to the calendar tab this agent owns; None if there is none."""
    own = _owners()
    t = next((x for x in list_tabs() if own.get(x["targetId"]) == OWNER and "calendar.google.com" in x["url"]), None)
    if t:
        switch_tab(t); _focus()
    return t


def go(url):
    """Our calendar tab at `url`: reuse ours, else a brand-new claimed tab (never a matching unclaimed one)."""
    if own_cal():
        goto_url(url)
    else:
        tid = cdp("Target.createTarget", url="about:blank", background=True)["targetId"]
        _claim(tid); switch_tab(tid); goto_url(url)
    wait_for_load(); wait(3); _focus()


def button(text):
    return ("[...document.querySelectorAll('button,[role=button]')].filter(e=>e.getBoundingClientRect().width>0)"
            ".find(e=>(e.innerText||'').trim()===%s)" % _json.dumps(text))


if step == "import":
    f = os.path.abspath(env("FILE", required=True))
    if not os.path.exists(f):
        raise SystemExit("no file " + f)
    go(BASE + "/settings/export")
    upload_file("input[type=file]", f); wait(4)
    cal = env("CAL")
    if cal:  # the "Add to calendar" select
        js("(()=>{const s=[...document.querySelectorAll('[role=listbox],[role=combobox]')].find(e=>/Add to calendar/.test(e.getAttribute('aria-label')||''));s&&s.click()})()"); wait(1)
        click_expr("[...document.querySelectorAll('[role=option]')].find(o=>o.innerText.trim()===%s)" % _json.dumps(cal)); wait(1)
    if not js("!!(%s)" % button("Import")):
        raise SystemExit("NO Import button")
    click_expr(button("Import"))
    res = ""
    for _ in range(8):
        wait(2)
        res = js("[...document.querySelectorAll('[role=dialog],[role=alertdialog],[aria-live]')].map(d=>d.innerText.trim()).filter(Boolean).join(' | ')") or ""
        if "Imported" in res or "rror" in res:
            break
    print(res if "Imported" in res else "NOT IMPORTED (no result after 16 s): rerun STEP=import, then check STEP=event; " + (res or "no dialog"))
elif step == "event":
    y, m, d = env("DATE", required=True).split("-")
    go("%s/day/%s/%d/%d" % (BASE, y, int(m), int(d)))
    e = "[...document.querySelectorAll('[data-eventid],[role=button]')].find(x=>(x.innerText||'').includes(%s))" % _json.dumps(env("TITLE", required=True))
    if not js("!!(%s)" % e):
        raise SystemExit("NO EVENT matching TITLE on " + env("DATE"))
    click_expr(e); wait(3)
    print(js("[...document.querySelectorAll('[role=dialog]')].map(d=>d.innerText.trim()).join(' | ')"))
elif step == "settz":
    want = env("ZONE", required=True)
    go(BASE + "/settings")
    box = "[...document.querySelectorAll('input')].find(e=>e.getAttribute('aria-label')==='Primary time zone')"
    if not js("!!(%s)" % box):
        raise SystemExit("NO Primary time zone control")
    print("before:", js("(%s).value" % box))
    click_expr(box); wait(1.5)
    opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())")
    hit = [o for o in opts if want.lower() in o.lower()]
    if not hit:  # an autocomplete box: it lists only a few zones until something is typed
        fill_input('input[aria-label="Primary time zone"]', want); wait(2)
        opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())")
        hit = [o for o in opts if want.lower() in o.lower()]
    print("options:", opts[:6], "| matching:", hit[:5])
    if len(hit) != 1:
        js("document.activeElement&&document.activeElement.blur()")
        raise SystemExit("need exactly one option matching ZONE; nothing changed")
    click_expr("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim()===%s)" % _json.dumps(hit[0]))
    wait(2)
    print("after:", js("(%s).value" % box))
elif step == "tz":
    go(BASE + "/settings")
    print(js(safe_fields("[...document.querySelectorAll('input:not([type=password])')].filter(e=>!sensitive(e)&&/time zone/i.test(e.getAttribute('aria-label')||'')&&e.value).map(e=>e.getAttribute('aria-label')+' = '+e.value)")))
    print("browser time zone:", js("Intl.DateTimeFormat().resolvedOptions().timeZone"))
closed = None
if step == "close":
    t = own_cal()
    if t:
        closed = t["targetId"]
        print(close_work_tab())
    else:
        print("no calendar tab of ours")
elif step not in ("import", "event", "tz", "settz"):
    raise SystemExit("STEP must be import | event | tz | settz | close")

wait(1)  # list_tabs() right after a close can still show the closed tab
live = {t["targetId"] for t in list_tabs()}
for k, v in before.items():
    if k not in live and k != closed:
        print("WARNING: tab gone during this step:", v[:80])
