# Lever application forms (pipe into browser-harness); helpers in toolkit/lever.py.
#   STEP=open   SUB=<tab substring> [URL=<posting url>]  take that tab (a posting tab the user opened and asked us to
#               apply from is fine: TAKE=1 for another agent's) and go to its /apply form; prints the questions
#   STEP=fill   SUB= (RESUME=<pdf> | TRACK=<track>)  upload the resume, fill name / email / phone / org / urls /
#               location from the profile, print every question with its value, then lv_unset()
#   STEP=questions SUB=   print every question (label | field | required | value | options) and lv_unset()
#   STEP=set    SUB= SET='[[name, value]]' SELECT='[[name, option text]]' RADIO='[[name, value]]' CHECK='[[name, value]]'
#               text by input name, select by exact option text, radio /
#               checkbox by name + value (custom cards: cards[<uuid>][field0])
#   STEP=send   SUB= [JOB=]  pre-submit gate first (gate.py; FORCE=1 only after the user's call, never over GATE /
#               RESUME / HOLD), the submit policy, then lv_send():
#               'confirmed' (/thanks) closes nothing; read it back, then set_status.py and tabs.py STEP=close
# Never submits from fill / set. Optional SMS / marketing consents are the user's.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("lever")
step = env("STEP", required=True)
sub = env("SUB", required=True)


def show():
    for q in lv_questions():
        print(("REQ " if q["req"] else "    ") + "%-60s %-40s = %r %s" % (q["label"][:60], q["field"], q["value"][:60],
              q["options"] if (q["field"].split(":") + ["", ""])[1] in ("radio", "checkbox", "") or q["field"].startswith("SELECT") else ""))
    print("unset:", lv_unset())


attach(sub, take=env("TAKE") == "1")
if step in ("fill", "set"):
    check_application_policy()
if step == "open":
    url = env("URL") or page_info()["url"].split("?")[0]
    url = url.rstrip("/")
    if not url.endswith("/apply"):
        url += "/apply"
    _check_site(url)
    goto_url(url); wait_for_load(); wait(3)
    print(page_info()["url"])
    show()
elif step == "fill":
    pdf = env("RESUME") or track_pdf(env("TRACK", required=True))
    if not os.path.isabs(pdf) or not os.path.exists(pdf):
        raise SystemExit("RESUME must be an existing absolute path: %s" % pdf)
    lv_fill(pdf)
    show()
elif step == "questions":
    show()
elif step == "set":
    for name, val in _json.loads(env("SET", "[]")):
        _set(name, val)
    for name, text in _json.loads(env("SELECT", "[]")):
        r = js("""((n,t)=>{const s=[...document.querySelectorAll('select')].find(e=>e.name===n);if(!s)return 'NO SELECT';
          const o=[...s.options].find(o=>o.text.trim()===t);if(!o)return 'NO OPTION';
          s.value=o.value;s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));
          return s.options[s.selectedIndex].text})(%s,%s)""" % (_json.dumps(name), _json.dumps(text)))
        print("select", name[-12:], "->", r)
    for kind in ("RADIO", "CHECK"):
        for name, val in _json.loads(env(kind, "[]")):
            e = safe_fields("[...document.querySelectorAll('input')].find(i=>!sensitive(i)&&i.name===%s&&i.value===%s)") % (_json.dumps(name), _json.dumps(val))
            if not js("!!(%s)" % e):
                print("NO OPTION", name, val); continue
            if not js("(%s).checked" % e):
                click_expr(e); wait(0.4)
    show()
elif step == "send":
    path = run_job()   # one job for the gate and every submit guard below
    # Refuse a failed gate unless the user explicitly approved an override (never for GATE / RESUME / HOLD).
    load("gate")
    _gf, _gw = gate(path)
    if gate_blocks(_gf):
        raise SystemExit("send: REFUSED by the pre-submit gate (%d FAIL); fix the form or get the user's call, then "
                         "FORCE=1 (never over GATE / RESUME / HOLD)" % len(_gf))
    submit_guard(path)
    print(lv_send())
    print(page_info()["url"])
else:
    raise SystemExit("STEP must be open | fill | questions | set | send")
