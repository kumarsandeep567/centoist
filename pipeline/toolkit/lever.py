"""Lever application forms (jobs.lever.co/{co}/{id}/apply). Needs core.py. No account, no API for questions.

    load("lever"); open_tab(url + "/apply", "jobs.lever.co")
    lv_questions()                       # every field: label | tag:type:name | required | options
    lv_fill(resume_pdf(track))                  # standard fields from answers.md; returns lv_questions() after
    lv_file("Please attach your cover letter", PDF)   # custom-card file question (cover letter, second resume)
    lv_unset()                           # required fields still empty ([] = clean)
    lv_send()                            # submit (#btn-submit), poll for /thanks; 'confirmed' | 'captcha' | 'unset: …'

Standard inputs by name: name, email, phone, location (a typeahead: type the city, click div.dropdown-location),
org, urls[LinkedIn] / urls[LinkedIn profile] / urls[GitHub] / urls[Portfolio] / urls[Other], comments (optional
"additional information": leave empty unless the form makes it required, then it is an essay hold). Custom
questions are cards[...] radios / checkboxes / textareas: answer from answers.md or hold. The resume shows
"FILENAME.PDF Success!" (upper case). If a challenge shows, lv_send returns 'captcha' and the user solves it. Optional SMS / marketing
consent radios are the user's: leave them.
"""
from sensitive_fields import safe_fields
import profile as _profile
import json as _json
import os as _os

def lv_questions():
    return js(safe_fields(r"""[...document.querySelectorAll('.application-question, .custom-question')].map(q=>{
      const l=(q.querySelector('.application-label, .text, label')||q).innerText.trim().split('\n')[0].slice(0,150);
      const ins=[...q.querySelectorAll('input,select,textarea')];if(ins.some(e=>sensitive(e,l)))return null;const i=ins[0];
      let v='';if(i){if(i.type==='file')v=(q.innerText.match(/[\w .()-]+\.pdf/i)||[''])[0];
        else if(i.type==='radio'||i.type==='checkbox')v=ins.filter(x=>x.checked).map(x=>x.value).join(',');else v=i.value}
      return {label:l, field:i?(i.tagName+':'+(i.type||'')+':'+(i.name||'')):'-', req:/✱/.test(q.innerText.split('\n').slice(0,3).join(' ')), value:v,
        options:[...q.querySelectorAll('option,label')].map(o=>o.innerText.trim()).filter(x=>x&&x.length<70).slice(0,10)}}).filter(Boolean)"""))


def _set(name, val):
    # issue #8: JSON-encode + CSS.escape field name in selector
    sel = "document.querySelector('[name=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(name)
    if not js("!!(%s)" % sel) or js("(%s).value" % sel) == val:
        return
    click_expr(sel); wait(0.2)
    js("(%s).select()" % sel); type_text(val); wait(0.3)


def lv_location():
    pro = _profile.contact()
    city, want = pro["location_typed"], pro["location_option"]
    sel = "document.querySelector('input[name=location]')"
    if not js("!!(%s)" % sel):
        return None
    click_expr(sel); wait(0.3); press_key('a', modifiers=2); press_key('Backspace'); wait(0.5)
    for ch in city:
        press_key(ch); wait(0.3)
    o = "[...document.querySelectorAll('.dropdown-location')].find(e=>e.innerText.trim()===%s)" % _json.dumps(want)
    for _ in range(3):
        wait(3)
        if js("!!(%s)" % o):
            click_expr(o); wait(1)
            break
    return js("(document.querySelector('input[name=selectedLocation]')||{}).value") or js("(%s).value" % sel)


def lv_fill(resume_path):
    upload("document.querySelector('input[type=file][name=resume]')", resume_path); wait(6)
    pro = _profile.contact()
    name = pro.get("full_name") or " ".join((pro["first_name"], pro["last_name"]))
    for k, v in (("name", name), ("email", pro["email"]), ("phone", pro["phone"]), ("org", pro.get("org"))):
        if v:
            _set(k, v)
    urls = {k: pro.get(k) for k in ("linkedin", "github", "website", "other")}
    urls["portfolio"] = pro.get("portfolio") or pro.get("website")
    for n in js("[...document.querySelectorAll('input[name^=\"urls[\"]')].map(i=>i.name)") or []:
        key = n[5:-1].lower()
        val = next((u for k, u in urls.items() if k in key), None)
        if val:
            _set(n, val)
    lv_location()
    return lv_questions()


def lv_unset():
    out = [q["label"] for q in lv_questions() if q["req"] and not q["value"]]
    loc = js("(document.querySelector('input[name=selectedLocation]')||{}).value")
    if (not loc or '"name":""' in loc) and js("!!document.querySelector('input[name=location]')") \
            and js("!!document.querySelector('input[name=selectedLocation]')"):
        out.append("Current location (typed but not picked from the list: lv_location())")
    if not js(r"/success/i.test((document.querySelector('.resume-upload-label, .application-question .filename, [class*=resume]')||{}).innerText||'') || /\.pdf/i.test(document.body.innerText)"):
        out.append("Resume/CV (no file attached)")
    return out


def lv_send(timeout=30):
    left = lv_unset()
    if left:
        return "unset: %s" % left
    submit_button(r'^submit application$', do=True)
    for _ in range(timeout // 3):
        wait(3)
        try:
            url = page_info()["url"]
        except Exception:
            continue
        if "/thanks" in url:
            return "confirmed"
    # the hCaptcha iframes are always present but visibility:hidden; a challenge is one that became visible
    if js("[...document.querySelectorAll('iframe[src*=hcaptcha]')].some(f=>getComputedStyle(f).visibility!=='hidden'&&f.getBoundingClientRect().width>100)"):
        return "captcha"
    return "no_confirmation"


def lv_file(label_start, path):
    """Upload a custom attachment by question label. Keep its file in place through submission."""
    name = next((q["field"].split(":", 2)[2] for q in lv_questions()
                 if q["field"].startswith("INPUT:file:cards") and q["label"].startswith(label_start)), None)
    if not name:
        return "NO FILE QUESTION " + label_start
    if not isinstance(path, (str, _os.PathLike)) or not str(path):
        raise TypeError("path must be a file path, got %r" % (path,))
    if not _os.path.isfile(path):
        raise FileNotFoundError("file not found: %s" % path)
    # issue #8: JSON-encode + CSS.escape name in selector
    el = "document.querySelector('input[type=file][name=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(name)
    if not js("!!(%s)" % el):
        raise RuntimeError("no file input for %s" % name)
    upload(el, str(path)); wait(4)
    return js("(()=>{const i=%s;return i&&i.files[0]?i.files[0].name:''})()" % el)
