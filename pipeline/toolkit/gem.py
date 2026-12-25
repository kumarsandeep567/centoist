"""Gem inline application forms. Radio pairs follow question order. Saving a profile does not submit an application. Check the receipt before closing."""
from sensitive_fields import safe_fields
import profile as _profile
import json

GEM_TEXT = "document.querySelectorAll('input[type=text]')[%d]"


def gem_radio(k, want):
    """Question k (0-based, page order) -> 'Yes' or 'No'. Checks the option's label before clicking."""
    i = 2 * k + (0 if want == "Yes" else 1)
    r = "document.querySelectorAll('input[type=radio]')[%d]" % i
    txt = (js("((i)=>(i&&(i.labels&&i.labels[0]?i.labels[0].innerText:i.parentElement.innerText))||'')(%s)" % r) or "").strip()
    if txt != want:
        return "label mismatch at radio %d: %r" % (i, txt)
    if not js("(%s).checked" % r):
        click_expr("((i)=>i.labels&&i.labels[0]?i.labels[0]:i.parentElement)(%s)" % r); wait(0.6)
    return js("(%s).checked" % r)


def gem_fill(resume_path, yesno=(), essays=(), first=None, last=None,
             email=None, linkedin=None):
    """Fill profile, resume, Yes/No questions (answers in page order) and essays (in page order). Never submits."""
    pro = _profile.contact()
    first = first if first is not None else pro["first_name"]
    last = last if last is not None else pro["last_name"]
    email = email if email is not None else pro["email"]
    linkedin = linkedin if linkedin is not None else pro.get("linkedin", "")
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    linkedin = linkedin.replace("://linkedin.com/", "://www.linkedin.com/")
    for n, v in enumerate([first, last, email, linkedin]):
        if not v:
            continue
        e = GEM_TEXT % n
        if js("!!(%s)" % e) and js("(%s).value" % e) != v:
            type_into(e, v); wait(0.3)
    upload("document.querySelector('input[type=file]')", resume_path); wait(8)
    out = {"radios": [gem_radio(k, w) for k, w in enumerate(yesno)]}
    for k, d in enumerate(essays):
        t = "document.querySelectorAll('textarea')[%d]" % k
        if js("(%s).value" % t) != d:
            js("(()=>{const t=%s;Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(t,%s);"
               "t.dispatchEvent(new Event('input',{bubbles:true}));t.dispatchEvent(new Event('change',{bubbles:true}))})()"
               % (t, json.dumps(d))); wait(0.4)
    out["essay_words"] = js(safe_fields("[...document.querySelectorAll('textarea')].filter(t=>!sensitive(t)).map(t=>t.value.split(/\\s+/).filter(Boolean).length)"))
    out["texts"] = js(safe_fields("[...document.querySelectorAll('input[type=text]')].filter(i=>!sensitive(i)).map(i=>i.value)"))
    out["resume_shown"] = os.path.splitext(os.path.basename(resume_path))[0] in js("document.body.innerText")
    out["buttons"] = js("[...document.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0).map(b=>b.innerText.trim()).filter(Boolean)")
    return out


def gem_send(timeout=20):
    """Click 'Apply without saving' (or 'Apply' when a saved profile replaced it) and wait for the confirmation.
    Returns 'confirmed' | 'no_button' | 'no_confirmation'. Never clicks 'Apply and save'."""
    if not submit_button(r'^(apply without saving|apply)$', do=True):
        return "no_button"
    for _ in range(timeout // 2):
        wait(2)
        if "has been received" in (js("document.body.innerText") or ""):
            return "confirmed"
    return "no_confirmation"
