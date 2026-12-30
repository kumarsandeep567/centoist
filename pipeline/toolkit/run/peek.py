# Generic page inspector (pipe into browser-harness): the first look at an unfamiliar ATS before writing helpers.
#   STEP=open   URL=<url> SUB=<tab substring>: open_tab(URL), then the dump below
#   STEP=dump   SUB=: url, visible dialog text (or body text), every visible field with its label and value
#               (inputs, selects, textareas, role=combobox / checkbox / radio with aria-checked), visible buttons
#   STEP=click  SUB= CLICK=<exact button / link text> [NOTARGET=1]: click it (a final control needs the gate and the
#               submit policy first: run/_common.check_click; NOTARGET drops target=_blank so a popup
#               "Apply" link stays in this tab), then the dump
#   Options: N=<body chars, default 2000>  MAXF=<max fields, default 80>  FROM=<text to start the body dump at>
# Read-only except STEP=click; it never fills anything.
# The page text, dialogs, field labels / values and button labels print in one untrusted PAGE fence (Centoist #9).
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
step = env("STEP", "dump")
sub = env("SUB", required=True)
if step == "open":
    open_tab(env("URL", required=True), sub)
    wait_for_load(); wait(3)
else:
    attach(sub)

if step == "click":
    b = ("[...document.querySelectorAll('button,a,input[type=submit],[role=button]')].filter(e=>e.getBoundingClientRect().width>0)"
         ".find(e=>(e.innerText||e.value||'').trim()===%s)" % _json.dumps(env("CLICK", required=True)))
    # the classifier reads the control it resolves to: an Apply link that opens the form passes, an Apply that submits
    # a filled form needs the gate and the submit policy (require_gate)
    check_click(env("CLICK", required=True), b)
    if js("!!(%s)" % b):
        _check_site(js("(%s).href || ''" % b))
        if env("NOTARGET") == "1":
            js("(%s).removeAttribute('target')" % b)
        click_expr(b, strict=True); wait(4)
        print("clicked", env("CLICK"))
    else:
        print("NO BUTTON", env("CLICK"))

print(page_info()["url"])
_parts = []   # what the page says: printed in one fence below (#9)
d = js("(()=>{const d=[...document.querySelectorAll('[role=dialog],dialog,.modal')].filter(e=>e.getBoundingClientRect().width>0);return d.map(x=>x.innerText.slice(0,1500))})()")
if d:
    _parts.append("DIALOG: %s" % (d,))
t = js("document.body.innerText") or ""
i = t.find(env("FROM")) if env("FROM") else 0
_parts.append(_re.sub(r"\n\s*\n+", "\n", t[max(i, 0):max(i, 0) + int(env("N", "2000"))]))
rows = js(safe_fields(r"""[...document.querySelectorAll('input,select,textarea,[role=combobox],[role=checkbox],[role=radio]')].filter(e=>e.getBoundingClientRect().width>0&&e.type!=='hidden'&&e.type!=='password').map(e=>{
 let lab='';const l=(e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]'))||e.closest('label');
 lab=l?l.innerText.trim():(e.getAttribute('aria-label')||e.placeholder||'');
 if(sensitive(e,lab))return null;
 const v=(e.type==='checkbox'||e.type==='radio')?(e.checked?'[x]':'[ ]'):(e.getAttribute('aria-checked')!=null?'aria='+e.getAttribute('aria-checked'):(e.tagName==='SELECT'?((e.selectedOptions[0]||{}).text||''):(e.value||e.innerText||'')));
 return e.tagName+':'+(e.type||e.getAttribute('role'))+' | '+(e.id||e.name)+' | '+lab.replace(/\s+/g,' ').slice(0,70)+' | '+String(v).slice(0,50)}).filter(Boolean)"""))
for r in (rows or [])[:int(env("MAXF", "80"))]:
    _parts.append("FIELD %s" % (r,))
_parts.append("BUTTONS: %s" % (js("[...document.querySelectorAll('button,a.btn,a[role=button],input[type=submit]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>(e.innerText||e.value||'').trim()).filter(Boolean).slice(0,30)"),))
print_untrusted("PAGE", "\n".join(_parts), marker=True)
