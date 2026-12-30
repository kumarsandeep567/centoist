"""Workable application forms. Verify boolean radio states and check required textareas even if their label says optional. A phone may be reformatted after entry."""
from sensitive_fields import safe_fields
import profile as _profile
import json as _wkj


def _f(name):
    # issue #8: JSON-encode + CSS.escape field name in selector
    return "document.querySelector('[name=\"'+CSS.escape(%s)+'\"]')" % _wkj.dumps(name)


def _type(name, v):
    try:
        type_into(_f(name), v)
    except Exception:
        pass
    return js("(%s).value" % _f(name))


def wk_profile(resume_path, first=None, last=None, email=None, phone=None):
    pro = _profile.contact()
    first = first if first is not None else pro["first_name"]
    last = last if last is not None else pro["last_name"]
    email = email if email is not None else pro["email"]
    phone = phone if phone is not None else pro["phone"]
    sel = "input[type=file][data-ui=resume]" if js("!!document.querySelector('input[type=file][data-ui=resume]')") else "input[type=file]"
    upload_file(sel, resume_path); wait(8)
    out = {n: _type(n, v) for n, v in (("firstname", first), ("lastname", last), ("email", email), ("phone", phone))}
    out["resume"] = js("[...document.querySelectorAll('input[type=file]')].map(i=>(i.getAttribute('data-ui')||'file')+'='+(i.files[0]?i.files[0].name:'-'))")
    out["optional_address_cleared"] = wk_clear_optional_address()
    return out


def wk_clear_optional_address():
    """Clear an optional address that the form or resume parser prefilled."""
    cleared = []
    for n in ("address", "city", "postcode", "country"):
        f = _f(n)
        if not js("!!(%s)" % f) or not (js("(%s).value" % f) or ""):
            continue
        req = js("""(()=>{const e=%s;if(e.required||e.getAttribute('aria-required')==='true')return true;let p=e;for(let k=0;k<4&&p;k++){p=p.parentElement;const t=(p&&p.innerText||'').split('\\n')[0];if(/optional/i.test(t))return false;if(/\\*/.test(t))return true}return false})()""" % f)
        if req:
            continue
        js("(%s).scrollIntoView({block:'center'})" % f); click_expr(f); wait(0.2)
        press_key('a', modifiers=2); press_key('Backspace'); wait(0.3)
        cleared.append(n)
    return cleared


def wk_text(values):
    return {n: _type(n, v)[:60] for n, v in values.items()}


def wk_essays(jobfile, mapping):
    """mapping {field name: prompt start}: paste each matching '## Essay drafts' block (jobfiles.essays) into that field."""
    import sys as _s
    if TOOLKIT not in _s.path:
        _s.path.insert(0, TOOLKIT)
    import jobfiles
    E = jobfiles.essays(jobfile)
    out = {}
    for name, start in mapping.items():
        d = next((v for k, v in E if k.startswith(start)), None)
        out[name] = len(_type(name, d)) if d else "NO DRAFT for %r" % start
    return out


def wk_yes(names, want="yes"):
    out = {}
    for n in names:
        # issue #8: JSON-encode + CSS.escape input name in selector
        r = js("""(()=>{const i=document.querySelector('input[name="'+CSS.escape(%s)+'"]');const fs=i&&i.closest('fieldset');if(!fs)return null;
          const d=[...fs.querySelectorAll('[role=radio]')].find(d=>d.innerText.trim().toLowerCase()===%s);if(!d)return null;
          d.scrollIntoView({block:'center'});const b=d.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()""" % (_wkj.dumps(n), _wkj.dumps(want)))
        if not r:
            out[n] = "NO OPTION"; continue
        click_at_xy(r[0], r[1]); wait(0.8)
        out[n] = js("""[...document.querySelector('input[name="'+CSS.escape(%s)+'"]').closest('fieldset').querySelectorAll('[role=radio]')].map(d=>d.innerText.trim()+'='+d.getAttribute('aria-checked')).join(' ')""" % _wkj.dumps(n))
    return out


def wk_state():
    vals = js(safe_fields("[...document.querySelectorAll('input[type=text],input[type=email],input[type=tel],textarea')].filter(e=>!sensitive(e)&&e.name).map(e=>e.name+'='+e.value.slice(0,50).replace(/\\n/g,' / '))"))
    bad = js("[...document.querySelectorAll('input,textarea')].filter(e=>!e.checkValidity()).map(e=>e.name)")
    return {"values": vals, "invalid": bad}


def wk_submit():
    submit_button(r'^submit application$', do=True)
    for _ in range(10):
        wait(3)
        if "success" in page_info()["url"] or "submitted successfully" in (js("document.body.innerText") or ""):
            return "confirmed"
    return {"url": page_info()["url"], "invalid": js("[...document.querySelectorAll('input,textarea')].filter(e=>!e.checkValidity()).map(e=>e.name)")}
