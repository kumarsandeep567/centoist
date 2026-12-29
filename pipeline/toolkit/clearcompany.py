"""ClearCompany candidate forms. Repeated blocks share field IDs, so address them by position. Check parser output and money formats after Continue. A confirmation can precede the button state change."""
from sensitive_fields import safe_fields
import profile as _profile
import json as _json
import re as _rx

CC_LAB = ("((i)=>((document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]')||i.closest('label')||i.parentElement)"
          ".innerText||'').trim())")


def cc_start(first=None, last=None, email=None, phone=None):
    pro = _profile.contact()
    first = first if first is not None else pro["first_name"]
    last = last if last is not None else pro["last_name"]
    email = email if email is not None else pro["email"]
    phone = phone if phone is not None else pro["phone"]
    def inp(ph):
        return ("[...document.querySelectorAll('input')].filter(e=>e.getBoundingClientRect().width>0)"
                ".find(e=>e.placeholder===%s)" % _json.dumps(ph))
    pairs = [(inp("First Name"), first), (inp("Last Name"), last),
             ("[...document.querySelectorAll('input[type=email]')].filter(e=>e.getBoundingClientRect().width>0)[0]", email),
             (inp("Re-enter Email"), email), (inp("Mobile Phone"), phone)]
    out = []
    for e, v in pairs:
        if js("!!(%s)" % e):
            type_into(e, v)
            out.append(js("(%s).value" % e))
        else:
            out.append(None)
    return out


def cc_upload(path, idx=0):
    """Upload `path` to the idx-th file input (0 = resume, 1 = cover letter); returns the page's file-name line."""
    fid = js("(()=>{const i=[...document.querySelectorAll('input[type=file]')][%d];if(!i)return null;"
             "if(!i.id)i.id='bh-cc-file-%d';return i.id})()" % (idx, idx))
    if not fid:
        raise Exception("no file input %d" % idx)
    upload("document.getElementById(%s)" % _json.dumps(fid), path)
    wait(8)
    t = js("document.body.innerText") or ""
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    return base if base in t else "NOT SHOWN: " + base


def cc_fields():
    """Visible text inputs / selects in page order: [(index, id, label, value)]. Repeated blocks share ids."""
    return js(safe_fields(r"""[...document.querySelectorAll('input[type=text],select,textarea')].filter(i=>i.getBoundingClientRect().width>0).map((e,k)=>sensitive(e)?null:[k,e.id,((document.querySelector('label[for="'+CSS.escape(e.id)+'"]')||{}).innerText||'').trim().slice(0,60),(e.tagName==='SELECT'?(e.options[e.selectedIndex]||{}).text:e.value)]).filter(Boolean)"""))


def cc_set_index(k, value):
    """Type into (or choose an option of) the k-th field of cc_fields()."""
    e = "[...document.querySelectorAll('input[type=text],select,textarea')].filter(i=>i.getBoundingClientRect().width>0)[%d]" % k
    if js("(%s).tagName" % e) == "SELECT":
        return js("(()=>{const s=%s;const o=[...s.options].find(o=>o.text.trim()===%s);if(!o)return null;s.value=o.value;"
                  "s.dispatchEvent(new Event('change',{bubbles:true}));return o.text})()" % (e, _json.dumps(value)))
    js("(%s).scrollIntoView({block:'center'})" % e)
    type_into(e, value)
    return js("(%s).value" % e)


def cc_text_by_label(label_rx, value, tags="input[type=text],textarea"):
    e = ("[...document.querySelectorAll(%s)].filter(i=>i.getBoundingClientRect().width>0).find(i=>new RegExp(%s,'i')"
         ".test(((document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]')||{}).innerText||'')))"
         % (_json.dumps(tags), _json.dumps(label_rx)))
    if not js("!!(%s)" % e):
        return "NO FIELD " + label_rx
    js("(%s).scrollIntoView({block:'center'})" % e)
    type_into(e, value)
    press_key("Tab")
    wait(0.5)
    return js("(%s).value===%s" % (e, _json.dumps(value)))


def _check(r):
    if not js("(%s).checked" % r):
        js("(%s).scrollIntoView({block:'center'})" % r)
        click_expr("((%s).closest('label')||(%s))" % (r, r))
        wait(0.4)
        if not js("(%s).checked" % r):
            js("(%s).click()" % r)
            wait(0.3)
    return js("(%s).checked" % r)


def cc_labels(labels):
    """Tick the radio / checkbox whose label text equals each entry (first visible match on the page)."""
    out = {}
    for lab in labels:
        r = ("[...document.querySelectorAll('input[type=radio],input[type=checkbox]')].filter(i=>i.getBoundingClientRect().width>0||i.offsetParent)"
             ".find(i=>%s(i)===%s)" % (CC_LAB, _json.dumps(lab)))
        out[lab] = _check(r) if js("!!(%s)" % r) else "NO"
    return out


def cc_radio(name_prefix, label):
    """One radio group: name starts with `name_prefix` (its uuid; repeated groups end -0, -1 ...), option `label`."""
    r = ("[...document.querySelectorAll('input[type=radio]')].find(i=>i.name.startsWith(%s)&&%s(i)===%s)"
         % (_json.dumps(name_prefix), CC_LAB, _json.dumps(label)))
    return _check(r) if js("!!(%s)" % r) else "NO"


def cc_radio_groups():
    """[(name, question)] for every visible radio group: the first ancestor text that is not an option label."""
    return js(r"""(()=>{const g={};[...document.querySelectorAll('input[type=radio]')].filter(i=>i.getBoundingClientRect().width>0).forEach(i=>{if(g[i.name]!==undefined)return;let p=i,q='';for(let k=0;k<6&&p;k++){p=p.parentElement;const t=((p&&p.innerText)||'').trim().split('\n')[0];if(t&&!/^(Yes|No|Mobile|Home|Work|Other|Later)$/.test(t)){q=t;break}}g[i.name]=q.slice(0,90)});return Object.entries(g)})()""")


def cc_button(text):
    """The expression cc_click clicks (run/clearcompany.py classifies the same element)."""
    return ("[...document.querySelectorAll('button,a,input[type=submit]')].find(e=>(e.innerText||e.value||'').trim()===%s"
            "&&e.getBoundingClientRect().width>0)" % _json.dumps(text))


def cc_click(text="Continue"):
    """Click the visible button / link with this exact text; click_expr classifies it (strict, with the text: "Submit"
    needs submit_guard, an unreadable control is refused)."""
    b = cc_button(text)
    if not js("!!(%s)" % b):
        return False
    click_expr(b, text, strict=True)
    wait(6)
    return True


def cc_errors():
    return js(r"""[...document.querySelectorAll('.has-error,.field-validation-error,[class*=error],[role=alert]')].filter(e=>e.getBoundingClientRect().width>0&&(e.innerText||'').trim()).map(e=>(e.innerText||'').replace(/\s+/g,' ').trim().slice(0,160)).filter((v,i,a)=>a.indexOf(v)===i).slice(0,15)""")


def cc_page():
    """'Page N' marker list and the visible buttons."""
    return js(r"""[(document.body.innerText.match(/Page \d(Page \d)*/)||[''])[0],[...document.querySelectorAll('button,a')].filter(e=>e.getBoundingClientRect().width>0).map(e=>(e.innerText||'').trim()).filter(Boolean)]""")


def cc_body(n=3000):
    t = js("document.body.innerText") or ""
    i = t.find("* Indicates")
    return _rx.sub(r"\n\s*\n+", "\n", t[i if i >= 0 else 0:][:n])


def cc_done():
    """The confirmation line ('Thank you for applying.' / 'Thank you for submitting your completed application...')."""
    return js(r"""(()=>{const t=document.body.innerText||'';const m=t.match(/Thank you for (applying|submitting)[^\n]*/);return m?m[0]:null})()""")
