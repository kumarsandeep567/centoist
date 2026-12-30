"""Pinpoint Rails application forms. Native selects have adjacent search inputs. Leave consent and reCAPTCHA to the user and check the receipt after submission."""
from sensitive_fields import safe_fields
import profile as _profile
import json

PP = "application_form[application]"
def _byname(n):
    # issue #8: JSON-encode + CSS.escape field name in selector
    return "document.querySelector('[name=\"'+CSS.escape(%s)+'\"]')" % json.dumps(n)


def pp_fields():
    return js(safe_fields(r"""[...document.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden').map(e=>{const l=e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]');let t=l?l.innerText:'';let p=e;for(let k=0;k<5&&p&&!t;k++){p=p.parentElement;const x=p&&p.querySelector('label,legend');if(x)t=x.innerText}if(sensitive(e,t))return null;return [e.tagName,e.type,(e.name||e.id).slice(0,70),e.required?'REQ':'',(t||'').replace(/\s+/g,' ').slice(0,100),(e.tagName==='SELECT'?[...e.options].map(o=>o.text).slice(0,8).join('/'):(e.value||'')).slice(0,60)].join(' | ')}).filter(Boolean).join('\n')"""))


def pp_questions():
    """{k: question text} for answers_attributes[k] (the label sits in the nearest question block)."""
    return js(r"""(()=>{const o={};for(let k=0;k<20;k++){const e=document.querySelector('[name^="application_form[application][answers_attributes]['+k+']"]');if(!e)continue;let p=e,t='';for(let i=0;i<8&&p;i++){p=p.parentElement;const l=p&&p.querySelector('legend,label');if(l&&l.innerText.trim().length>3){t=l.innerText.trim();break}}o[k]=t.replace(/\s+/g,' ').slice(0,200)}return o})()""")


def pp_text_field(name, v):
    e = _byname(name)
    js("(%s).scrollIntoView({block:'center'})" % e); type_into(e, v); wait(0.2)
    return js("(%s).value" % e)


def pp_profile(resume_path, profile=None):
    out = {}
    if profile is None:
        pro = _profile.contact()
        profile = {k: pro[k] for k in ("first_name", "last_name", "email", "phone")}
        if pro.get("linkedin"):
            profile["linkedin_url"] = pro["linkedin"]
    for n, v in profile.items():
        if js("!!(%s)" % _byname("%s[%s]" % (PP, n))):
            out[n] = pp_text_field("%s[%s]" % (PP, n), v)
    upload(_byname("%s[cv]" % PP), resume_path); wait(6)
    return out


def pp_yn(k, val):
    """val is the radio's value: "true" (Yes) / "false" (No)."""
    # issue #8: JSON-encode + CSS.escape val and id in selectors
    r = "document.querySelector('input[type=radio][name^=\"%s[answers_attributes][%d]\"][value=\"'+CSS.escape(%s)+'\"]')" % (PP, k, json.dumps(val))
    lab = "(document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')||(%s))" % (r, r)
    js("(%s).scrollIntoView({block:'center'})" % lab); click_expr(lab); wait(0.4)
    return js("(%s).checked" % r)


def pp_text(k, v):
    e = "document.querySelector('[name^=\"%s[answers_attributes][%d]\"][name$=\"[text_answer]\"]')" % (PP, k)
    js("(%s).scrollIntoView({block:'center'})" % e); type_into(e, v); wait(0.2)
    return js("(%s).value" % e)


def pp_eeo(want):
    """want = {select id fragment: option text prefix}; selects are application_form_equality_monitoring_<Name>."""
    out = {}
    for frag, txt in want.items():
        s = "[...document.querySelectorAll('select')].find(s=>s.id.startsWith('application_form_equality_monitoring_')&&s.id.includes(%s))" % json.dumps(frag)
        out[frag] = select_text(s, txt, prefix=True) if js("!!(%s)" % s) else "NO SELECT"
    return out


def pp_state():
    t = js("document.body.innerText") or ""
    cv = js("(e=>e&&e.files&&e.files[0]?e.files[0].name:'')(%s)" % _byname("%s[cv]" % PP))
    return {"resume_shown": bool(cv) or "RESUME" in t.upper() and ".PDF" in t.upper(),
            "consent_ticked": js("(document.querySelector('input[type=checkbox][name=\"application[process_information]\"]')||{}).checked"),
            "captcha": js("!!document.querySelector('iframe[src*=recaptcha], .g-recaptcha, [data-sitekey]')"),
            "invalid": js("[...document.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&!e.checkValidity()).map(e=>e.name||e.id)")}
