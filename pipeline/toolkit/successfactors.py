"""SAP SuccessFactors Recruiting on jobs2web. Upload the resume first because parsing can reset answers and regenerate controls. Filter long picklists with key events. Leave passwords and consent to the user."""
from sensitive_fields import safe_fields
import profile as _profile
import re

_VIS = "[...document.querySelectorAll('.globalMenuItem')].filter(e=>e.getBoundingClientRect().width>0)"


def _xy(expr):
    return js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % expr)


def sf_pick(iid, want, typed=None):
    """Combobox `iid` -> option text `want`. Opens it, clicks the option; if it is not in the
    first page, clears the box and types `typed` (default: first 6 chars of want) key by key to filter."""
    inp = "document.getElementById(%s)" % json.dumps(iid)
    def click_opt():
        o = js("(()=>{const e=%s.find(e=>e.innerText.trim()===%s);if(!e)return null;e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % (_VIS, json.dumps(want)))
        if o:
            click_at_xy(o["x"], o["y"]); wait(1.5)
        return bool(o)
    press_key("Escape"); wait(0.4)
    js("(%s).scrollIntoView({block:'center'})" % inp); wait(0.5)
    b = _xy(inp); click_at_xy(b["x"], b["y"]); wait(1.5)
    if not click_opt():
        press_key("Escape"); wait(0.4)
        click_expr(inp); wait(0.5); press_key('a', modifiers=2); press_key('Backspace'); wait(0.8)
        for ch in (typed or want[:6]):
            press_key(ch); wait(0.12)
        wait(2)
        click_opt()
    press_key("Tab"); wait(0.8)
    return js("(%s).value" % inp)


def sf_date(picker_id, val):
    """ui5 date picker inside '<id>:_datepicker' -> 'MM/DD/YYYY'. Returns its value."""
    D = "document.getElementById(%s).querySelector('ui5-date-picker-xweb-calendar-widget')" % json.dumps(picker_id)
    I = "(%s).shadowRoot.querySelector('ui5-datetime-input-xweb-calendar-widget').shadowRoot.querySelector('input')" % D
    js("(%s).scrollIntoView({block:'center'})" % D); wait(0.5)
    b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+Math.min(40,r.width/3),y:r.y+r.height/2}})()" % I)
    click_at_xy(b["x"], b["y"]); wait(0.4)
    press_key('a', modifiers=2); press_key('Backspace'); wait(0.3)
    type_text(val); wait(0.4); press_key("Enter"); wait(0.4); press_key("Tab"); wait(0.8)
    return js("(%s).value" % D)


def sf_radio(group_id, want):
    """[role=radiogroup] with id `group_id` -> the radio labelled `want`. Returns the checked label."""
    g = "document.getElementById(%s)" % json.dumps(group_id)
    lab = "((document.getElementById(r.getAttribute('aria-labelledby'))||{}).innerText||'').trim()"
    js("(%s).scrollIntoView({block:'center'})" % g); wait(0.5)
    o = js("(()=>{const r=[...(%s).querySelectorAll('[role=radio]')].find(r=>%s===%s);if(!r)return null;const b=r.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()" % (g, lab, json.dumps(want)))
    if not o:
        return "NO OPTION"
    click_at_xy(o["x"], o["y"]); wait(0.8)
    return js("[...(%s).querySelectorAll('[role=radio]')].filter(r=>r.getAttribute('aria-checked')==='true').map(r=>%s).join()" % (g, lab))


def sf_radio_questions():
    """[(group id, question label, options, checked)] for every radio group on the page."""
    return js(r"""[...document.querySelectorAll('[role=radiogroup]')].map(g=>{const l=document.querySelector('label[for="'+CSS.escape(g.id)+'"]');const rs=[...g.querySelectorAll('[role=radio]')].map(r=>[((document.getElementById(r.getAttribute('aria-labelledby'))||{}).innerText||'').trim(),r.getAttribute('aria-checked')==='true']);return [g.id,(l?l.innerText:'').replace(/\s+/g,' ').replace(/^\*\s*/,'').trim(),rs.map(x=>x[0]),(rs.find(x=>x[1])||[''])[0]]})""")


def sf_register_basics(email, first, last, phone, country=None):
    """'Create an Account' page: email (+retype), legal name, phone code + number, country of application.
    Never touches the password fields or the notification / marketing consent checkboxes."""
    country = country or _profile.address()["country"]
    def txt(i, v):
        e = by_id(i)
        if not js("!!(%s)" % e):
            return None
        if js("(%s).value" % e) != v:
            type_into(e, v); wait(0.3)
        return js("(%s).value" % e)

    def sel(i, rx):
        return js("""(()=>{const s=document.getElementById(%s);if(!s)return null;const o=[...s.options].find(o=>new RegExp(%s).test(o.text));if(!o)return 'NO OPTION';s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));return s.options[s.selectedIndex].text})()""" % (json.dumps(i), json.dumps(rx)))
    return [txt("fbclc_userName", email), txt("fbclc_emailConf", email), txt("fbclc_fName", first), txt("fbclc_lName", last),
            sel("fbclc_ituCode", r"^%s( of America)? \(\+1\)$" % country), txt("fbclc_phoneNumber", phone),
            sel("fbclc_country", r"^%s( of America)?$" % country)]


def sf_open_apply(posting_url):
    _check_site(posting_url)
    goto_url(posting_url); wait_for_load(); wait(5)
    b = js(safe_fields("(()=>{const e=[...document.querySelectorAll('button,a,input')].filter(e=>!sensitive(e)&&/^apply now\\s*»?$/i.test((e.innerText||e.value||'').trim())&&e.getBoundingClientRect().width>0)[0];if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()"))
    if not b:
        return "no Apply now button"
    point_guard(b["x"], b["y"])   # the posting page's Apply now opens the form; the classifier lets it through
    click_at_xy(b["x"], b["y"]); wait(2)
    m = js("(()=>{const e=[...document.querySelectorAll('.dropdown-menu a')].find(e=>e.innerText.trim()==='Apply Now'&&e.getBoundingClientRect().width>0);if(!e)return null;const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()")
    if m:
        click_at_xy(m["x"], m["y"]); wait(10)
    t = js("document.body.innerText")
    i = t.find("Career Opportunities")
    return t[i:i + 120].replace("\n", " ") if i >= 0 else page_info()["url"]


def sf_swap_resume(path):
    """Replace the attached resume (the profile's last upload) with `path`; returns the Resume block text."""
    e = "[...document.querySelectorAll('.attachActions')].find(x=>{let p=x;for(let k=0;k<6;k++){p=p.parentElement;if(p&&/Resume/.test(p.innerText)&&!/Cover letter/.test(p.innerText.split('Resume')[0]))return true}return false})"
    b = js("(()=>{const x=%s;if(!x)return null;x.scrollIntoView({block:'center'});const r=x.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % e)
    if not b:
        return "no resume edit control"
    click_at_xy(b["x"], b["y"]); wait(2.5)
    fid = js("(()=>{const f=[...document.querySelectorAll('input[type=file]')].find(x=>x.getBoundingClientRect().width>0);return f?f.id:null})()")
    upload("document.getElementById(%s)" % json.dumps(fid), path); wait(8)
    t = js("document.body.innerText")
    i = t.find("Resume")
    return t[i:i + 140].replace("\n", " ")


def sf_fill_dropdowns(company, on_linkedin=False, do=True):
    """Answer every empty combobox from form_rules (label, then label + options for EEO-style questions).
    Consent / contact questions are left. Returns [(kind, label, answer, value after)]."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    R = form_rules.load_rules()
    VIS = "[...document.querySelectorAll('.globalMenuItem')].filter(e=>e.getBoundingClientRect().width>0)"
    out = []
    for iid, label, val in js(safe_fields("[...document.querySelectorAll('input[role=combobox]')].filter(e=>!sensitive(e)&&e.getBoundingClientRect().width>0).map(e=>[e.id,e.getAttribute('aria-label')||'',e.value])")) or []:
        if val:
            continue
        inp = "document.getElementById(%s)" % json.dumps(iid)
        js("(%s).scrollIntoView({block:'center'})" % inp); wait(0.4)
        b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % inp)
        click_at_xy(b["x"], b["y"]); wait(1.2)
        opts = [o for o in (js(VIS + ".map(e=>e.innerText.trim())") or []) if o and o != "No Selection"]
        f = {"name": iid, "label": label, "type": "multi_value_single_select", "required": True, "options": opts}
        kind, ans, _ = form_rules.decide(f, R, company, on_linkedin)
        if kind in ("ask", "skip") and opts:
            k2, a2, _ = form_rules.decide(dict(f, label=label + " " + " ".join(opts)), R, company, on_linkedin)
            if k2 == "auto":
                kind, ans = k2, a2
        if kind == "auto" and do:
            o = js("(()=>{const e=%s.find(e=>e.innerText.trim()===%s);if(!e)return null;const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % (VIS, json.dumps(ans)))
            if o:
                click_at_xy(o["x"], o["y"]); wait(1)
            out.append((kind, label[:80], ans, js("(%s).value" % inp)))
        else:
            press_key("Escape"); wait(0.4)
            out.append((kind, label[:80], ans, None))
    return out


def sf_job_questions(years=None):
    """Job-specific 'Questions' block (fbjq_question_N): screening answers from the profile; text boxes asking
    'how many years ... on X' -> years.get(X) or '0' (a skill not on the resume is 0, answers.md policy)."""
    years = years or {}
    out = []
    for qid, typ, lab in js("[...document.querySelectorAll('[id^=fbjq_question_]')].filter(e=>e.type==='radio'||e.type==='text').map(e=>[e.id,e.type,(e.labels&&e.labels[0]&&e.labels[0].innerText)||e.getAttribute('aria-label')||''])") or []:
        if typ == "radio" and qid.endswith("_No"):
            q = js("(()=>{let p=document.getElementById(%s);for(let k=0;k<8&&p;k++){p=p.parentElement;if(/\\?/.test(p.innerText))return p.innerText}return ''})()" % json.dumps(qid)) or ""
            import form_rules
            q = q.split("?")[0].strip() + "?"
            answer = form_rules.profile_choice(q, form_rules.load_rules()) if form_rules.profile_only(q) else None
            if answer not in ("Yes", "No"):
                out.append(("ask", q[:80], None)); continue
            qid = qid[:-2] + answer
            # issue #8: JSON-encode + CSS.escape qid in selectors and getElementById
            lb = "document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(qid)
            tgt = lb if js("!!(%s)" % lb) else "document.getElementById(%s)" % json.dumps(qid)
            js("(%s).scrollIntoView({block:'center'})" % tgt); wait(0.5)
            b = js("(()=>{const q=(%s).getBoundingClientRect();return {x:q.x+Math.min(8,q.width/2),y:q.y+q.height/2}})()" % tgt)
            click_at_xy(b["x"], b["y"]); wait(0.8)
            out.append((q[:80], answer, js("document.getElementById(%s).checked" % json.dumps(qid))))
        elif typ == "text":
            m = re.search(r"years of experience .{0,20}?on (.+?)\?", lab, re.I)
            if not m:
                out.append(("ask", lab[:80], None)); continue
            v = str(years.get(m.group(1).strip().lower(), "0"))
            e = "document.getElementById(%s)" % json.dumps(qid)
            if js("(%s).value" % e) != v:
                type_into(e, v); press_key("Tab"); wait(0.4)
            out.append(("years", m.group(1), js("(%s).value" % e)))
    return out


def sf_unset():
    return js(safe_fields("""[...document.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&!sensitive(e)&&(e.required||e.getAttribute('aria-required')==='true')).filter(e=>{if(e.type==='radio'){return !document.querySelector('input[name="'+CSS.escape(e.name)+'"]:checked')}if(e.type==='checkbox')return !e.checked;return !e.value}).map(e=>(e.getAttribute('aria-label')||e.id||e.name).slice(0,90))"""))
