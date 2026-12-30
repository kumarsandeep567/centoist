"""Paylocity Recruiting forms. Click a visible country or state option to commit the value. Check for postal lookup rewrites. Leave SMS permissions and the final acknowledgment to the user."""
from sensitive_fields import safe_fields
import json

import profile as _profile


def py_addr(place=None):
    """Map the profile address to Paylocity field IDs."""
    e = _profile.address()
    if not all(e.get(k) for k in ("address1", "city", "zip", "state")):
        return None
    return {"public-site-address-address-1": e["address1"], "public-site-address-address-2": e.get("address2", ""),
            "public-site-address-city": e["city"], "public-site-address-county": e.get("county", ""),
            "public-site-address-zip": e["zip"]}


def _pid(i):
    return "document.getElementById(%s)" % json.dumps(i)


def py_text(i, v):
    e = _pid(i)
    if not js("!!(%s)" % e):
        return "NO FIELD " + i
    if js("(%s).value" % e) != v:
        js("(%s).scrollIntoView({block:'center'})" % e); type_into(e, v); wait(0.3)
    return js("(%s).value" % e)[:60]


def py_pick(base, typed, want):
    """Custom select (country / state): click, clear, type, click the leaf item with exactly `want`."""
    e = _pid(base); C = _pid(base + "-dropdown-list-container")
    js("(%s).scrollIntoView({block:'center'})" % e); wait(0.4)
    click_expr(e); wait(0.5)
    if js("(%s).value" % e):
        press_key('a', modifiers=2); press_key('Backspace'); wait(0.5)
    if typed:
        type_text(typed); wait(1.5)
    o = "[...(%s).querySelectorAll('li,[role=option],div')].find(x=>x.children.length===0&&x.innerText.trim()===%s)" % (C, json.dumps(want))
    if js("!!(%s)&&!!(%s)" % (C, o)):
        r = js("(()=>{const x=(%s);x.scrollIntoView({block:'nearest'});const b=x.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()" % o)
        click_at_xy(r["x"], r["y"]); wait(1.2)
        return True
    press_key("Escape")
    return False


def py_listbox(cid, rx):
    """div[role=combobox] with a #<id>__listbox (worked before, degree, EEO, authorized to work): real click, pick li."""
    c = _pid(cid)
    if not js("!!(%s)" % c):
        return "NO FIELD " + cid
    js("(%s).scrollIntoView({block:'center'})" % c); wait(0.4)
    b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % c)
    click_at_xy(b["x"], b["y"]); wait(1)
    L = _pid(cid + "__listbox")
    o = "[...((%s)||document).querySelectorAll('li')].find(o=>new RegExp(%s,'i').test(o.innerText.trim()))" % (L, json.dumps(rx))
    q = js("(()=>{const e=%s;if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % o)
    if q:
        click_at_xy(q["x"], q["y"]); wait(0.8)
    else:
        press_key("Escape")
    return js("(%s).innerText.trim()" % c)


def py_resume(path, wait_s=15):
    upload(_pid("btn-resume"), path); wait(wait_s)
    return {"companies": js(safe_fields("[...document.querySelectorAll('[id^=\"workHistory.companyName\"]')].filter(e=>!sensitive(e)).map(e=>e.value)")),
            "schools": js(safe_fields("[...document.querySelectorAll('[id^=\"educationHistory.name\"]')].filter(e=>!sensitive(e)).map(e=>e.value)"))}


def py_fix_education():
    """Match parsed schools to profile rows before correcting the degree and location."""
    import re
    education = list(_profile.education())
    out = []
    n = 0
    while js("!!document.getElementById('educationHistory.name.%d')" % n):
        school = js("document.getElementById('educationHistory.name.%d').value" % n) or ""
        row = next((r for r in education if r["school"].casefold() == school.casefold()), None)
        if row:
            deg, city = row["degree_rx"], row.get("city")
            country = "^" + re.escape(row["country"].upper()) + "$" if row.get("country") else None
            d = py_listbox("educationHistory.degreeId.%d" % n, deg)
            c = py_listbox("educationHistory.country.%d" % n, country) if country else None
            t = py_text("educationHistory.city.%d" % n, city) if city else None
            out.append((n, school, d, c, t))
        else:
            out.append((n, school, "no profile education row", None, None))
        n += 1
    return out


def py_address():
    """Fill required fields from the single profile address."""
    addr = py_addr()
    if addr is None:
        return {"blank": f"Incomplete address in {_profile.FORM_ANSWERS}. Check CENTOIST_PROFILE."}
    state = _profile.address()["state"]
    out = {}
    if not js("(%s||{}).innerText" % _pid("public-site-address-country-select-wrapper")):
        country = _profile.address().get("country")
        if not country:
            return {"blank": "Missing profile country"}
        out["country"] = py_pick("public-site-address-country", country, country)
    for k, v in addr.items():
        out[k.split("-")[-1]] = py_text(k, v)
    out["state"] = py_pick("public-site-address-us-state", state, state)
    return out


def py_heard(value):
    r = safe_fields("[...document.querySelectorAll('input[name=\"info.howDidYouHearAboutUs\"]')].find(i=>!sensitive(i)&&i.value===%s)") % json.dumps(value)
    if not js("!!(%s)" % r):
        return "NO OPTION %s in %s" % (value, js(safe_fields("[...document.querySelectorAll('input[name=\"info.howDidYouHearAboutUs\"]')].filter(i=>!sensitive(i)).map(i=>i.value)")))
    if not js("(%s).checked" % r):
        # issue #8: CSS.escape DOM id in selector
        click_expr("document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')||(%s)" % (r, r)); wait(0.5)
    return js("(%s).checked" % r)


def py_radio(question_start, want):
    """Step-2 Yes/No (or longer) radios by the start of the question text and the option label."""
    r = r"""(()=>{for(const i of document.querySelectorAll('input[type=radio]')){let p=i;for(let k=0;k<6&&p;k++){p=p.parentElement;if(p&&p.innerText&&p.innerText.trim().startsWith(%s)){const lab=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.parentElement;if((lab.innerText||'').trim()===%s)return i;break}}}return null})()""" % (json.dumps(question_start), json.dumps(want))
    if not js("!!(%s)" % r):
        return "NOT FOUND"
    lab = "(document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')||(%s))" % (r, r)
    js("(%s).scrollIntoView({block:'center'})" % lab); click_expr(lab); wait(0.6)
    return js("(%s).checked" % r)


def py_next():
    """Click 'Next Step'; returns the step label ('3 of 5') and whether the validation warning showed."""
    click_expr("[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()==='Next Step')"); wait(6)
    t = js("document.body.innerText") or ""
    return (t.split("Step ")[1][:6] if "Step " in t else "?"), ("Please correct" in t)


def py_send():
    """Submit after the user ticked the acknowledgement; 'confirmed' | 'ack not ticked' | 'no_confirmation'."""
    if not js("(%s||{}).checked" % _pid("applyAcknowledgement")):
        return "ack not ticked"
    submit_guard()
    click_expr("[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()==='Submit')", strict=True)
    for _ in range(10):
        wait(2)
        if "/Success/" in page_info()["url"] or "has been received" in (js("document.body.innerText") or ""):
            return "confirmed"
    return "no_confirmation"


def py_date_keys(fid, mmddyyyy=None):
    """Enter the availability date with key events when a native value setter fails. The date is the profile's
    start date (form_rules.start_date); with none, nothing is typed and None is returned (hold the form)."""
    import form_rules as _pyrules
    mmddyyyy = mmddyyyy or _pyrules.start_date()
    if not mmddyyyy:
        return None
    e = _pid(fid)
    js("%s.scrollIntoView({block:'center'})" % e)
    click_expr(e); wait(0.3)
    for ch in mmddyyyy:
        press_key(ch); wait(0.08)
    wait(0.5); press_key("Tab"); wait(0.8)
    return js("%s.value" % e)


def py_city_refix():
    """Restore the profile city if the postal lookup rewrites it."""
    e = _pid("public-site-address-city")
    city = _profile.address()["city"]
    type_into(e, city); press_key("Tab"); wait(0.4)
    return js("%s.value" % e)
