"""Oracle Cloud HCM CandidateExperience. Needs core.py.

    load("oracle")
    o_open(url)                          # Apply + email typed; the user ticks the terms / privacy box and continues
    o_import(resume_pdf(track))                 # easy-apply upload or the full form's "Import your profile"
    r = o_run(company, on_linkedin)      # address, every question row from the rules, history fixes, Next;
    print(r["paused_for"])               # pauses for the user / unknown rows / the last page; rerun after
    o_full()                             # easy-apply summary -> full form (hidden Work Preferences / Diversity)
    print(o_review())                    # read every section before SUBMIT
    o_submit()                           # after the user's go-ahead; 'code' ->
    o_code("123456")                     # the user's emailed code: VERIFY completes it, returns confirmed + follow-ups

User-only: the gate's terms / privacy box, the e-signature "Full Name", marketing / job-alert boxes, follow-up forms
(a tax credit / WOTC form can ask for an SSN, which is never entered). Sessions expire while idle. cx-select
comboboxes only search on real key events (o_cx / o_cx_search / ocombo: press_key per character, then the exact
[role=gridcell]; a loose match picked 'United States Minor Outlying Islands'). Lower-level helpers below:
yn, ocombo, oopts / opick, pill, add_exp, add_edu, import_resume, edit_item / save_item, clear_combo, graduated,
timeline, ostate, pin_code.
"""
from sensitive_fields import safe_fields
def yn(q, ans):
    # issue #8: JSON-encode ans and q instead of %r
    grp = "[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()===%s&&b.getBoundingClientRect().width>0).find(b=>{let p=b;for(let k=0;k<6;k++){p=p.parentElement;if(p.innerText.includes(%s))return p.querySelectorAll('button').length<=3}return false})" % (_json.dumps(ans), _json.dumps(q))
    click_expr(grp); wait(0.6)
    return js("(()=>{const b=%s;return b.getAttribute('aria-pressed')+' '+b.className.slice(-40)})()" % grp)
def ocombo(idprefix, typed, want, prefix=False):
    """Match the option exactly, or by prefix for partial postal-code rows."""
    inp = "document.querySelector('input[id^=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(idprefix)
    click_expr(inp); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); wait(0.6)
    for ch in typed:
        press_key(ch) if ch != ' ' else press_key(' '); wait(0.25)
    wait(2.5)
    lid = js("(%s).getAttribute('aria-controls')" % inp)
    box = "(document.getElementById(%s)||document)" % _json.dumps(lid or "")
    test = "e.innerText.trim().startsWith(%s)" % _json.dumps(want) if prefix else "e.innerText.trim()===%s" % _json.dumps(want)
    o = "[...%s.querySelectorAll('[role=gridcell],[role=option]')].filter(e=>e.getBoundingClientRect().width>0||%s).find(e=>%s)" % (
        box, "true" if lid else "false", test)
    if not js("!!(%s)" % o):
        raise Exception('no option %r: %s' % (want, js("(%s.innerText||'').slice(0,300)" % (box if lid else "document.body"))))
    click_expr(o); wait(1.5)
    return js("(%s).value" % inp)
def pill(container_text, label):
    # issue #8: JSON-encode label and container_text instead of %r
    e = "[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()===%s&&b.getBoundingClientRect().width>0).find(b=>{let p=b;for(let k=0;k<6;k++){p=p.parentElement;if(p.innerText.startsWith(%s))return true}return false})" % (_json.dumps(label), _json.dumps(container_text))
    click_expr(e); wait(0.6)
    return js("(%s).className.includes('selected')" % e)
MON = {1:('Jan','January'),2:('Feb','February'),3:('Mar','March'),6:('Jun','June'),7:('Jul','July'),9:('Sep','September'),10:('Oct','October'),12:('Dec','December')}
def add_exp(employer, title, sm, sy, em=None, ey=None, first=False):
    if not first:
        click_expr("[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='ADD EXPERIENCE'&&b.getBoundingClientRect().width>0)[0]"); wait(3)
    type_into("document.querySelector('input[id^=\"employerName-\"]')", employer)
    type_into("document.querySelector('input[id^=\"jobTitle-\"]')", title)
    print(ocombo('month-startDate-', MON[sm][0], MON[sm][1]), ocombo('year-startDate-', str(sy), str(sy)), end=' ')
    if em:
        print(ocombo('month-endDate-', MON[em][0], MON[em][1]), ocombo('year-endDate-', str(ey), str(ey)))
    else:
        click_expr("document.querySelector('label[for^=\"af-checkbox-currentJobFlag\"]')||document.querySelector('[id^=\"af-checkbox-currentJobFlag\"]').closest('label')"); wait(0.8)
        print('current', js("document.querySelector('[id^=\"af-checkbox-currentJobFlag\"]').checked"))
    click_expr("[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='ADD EXPERIENCE'&&b.getBoundingClientRect().width>0)[0]"); wait(3)
def oopts(idprefix, typed):
    # issue #8: JSON-encode + CSS.escape idprefix and JSON-encode lid
    inp = "document.querySelector('input[id^=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(idprefix)
    click_expr(inp); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); wait(0.6)
    for ch in typed: press_key(ch); wait(0.25)
    wait(2.5)
    lid = js("(%s).getAttribute('aria-controls')" % inp)
    return js("(()=>{const l=document.getElementById(%s);return l?[...l.querySelectorAll('[role=gridcell],[role=option]')].map(e=>e.innerText.trim()).slice(0,15):'no list'})()" % _json.dumps(lid or ""))
def opick(idprefix, want):
    inp = "document.querySelector('input[id^=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(idprefix)
    lid = js("(%s).getAttribute('aria-controls')" % inp)
    click_expr("[...document.getElementById(%s).querySelectorAll('[role=gridcell],[role=option]')].find(e=>e.innerText.trim()===%s)" % (_json.dumps(lid or ""), _json.dumps(want))); wait(1.5)
    return js("(%s).value" % inp)
def add_edu(deg_typed, deg, major, school_typed, school, sm, sy, em, ey, first=False):
    if not first:
        click_expr("[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='Add Education'&&b.getBoundingClientRect().width>0)[0]"); wait(3)
    oopts('contentItemId-', deg_typed); print(opick('contentItemId-', deg), end=' | ')
    type_into("document.querySelector('input[id^=\"major-\"]')", major)
    oopts('educationalEstablishment-', school_typed); print(opick('educationalEstablishment-', school), end=' | ')
    print(ocombo('month-startDate-', MON[sm][0], MON[sm][1]), ocombo('year-startDate-', str(sy), str(sy)), ocombo('month-endDate-', MON[em][0], MON[em][1]), ocombo('year-endDate-', str(ey), str(ey)), end=' | ')
    g = "[...document.querySelectorAll('label,button')].find(e=>e.innerText.trim()==='Graduated'&&e.getBoundingClientRect().width>0)"
    print('grad-ctl', js("(()=>{const e=%s;return e?e.tagName+' '+(e.getAttribute('for')||'')+' '+e.className.slice(0,40):null})()" % g))

def _vis_btn(text):
    # issue #8: JSON-encode text instead of %r
    return "[...document.querySelectorAll('button')].find(b=>b.innerText.trim()===%s&&b.getBoundingClientRect().width>0)" % _json.dumps(text)
def import_resume(path):
    """'Import your profile' (first file input): fills name, links, jobs, degrees, attaches the resume.
    It blanks the Address block (refill Country first; address ids change) and drops the link scheme."""
    upload("document.querySelector('input[type=file]')", path); wait(15)
def edit_item(title_start):
    """Open a Work/Education timeline item for editing. Edit/Remove icons exist only once the item is selected."""
    # trim: item text starts with whitespace on some tenants
    it = "[...document.querySelectorAll('.beautiful-timeline-item, article.apply-flow-profile-item-tile')].find(d=>d.innerText.trim().startsWith(%s))" % _json.dumps(title_start)
    click_expr(it); wait(1.5)
    js("((%s).querySelector('.beautiful-timeline-item__edit-icon')||[...(%s).querySelectorAll('button')].find(b=>/^edit$/i.test((b.getAttribute('aria-label')||b.innerText).trim()))).click()" % (it, it)); wait(3)
def save_item():
    click_expr(_vis_btn('SAVE')); wait(3)
def cancel_item():
    click_expr(_vis_btn('CANCEL')); wait(2)
def clear_combo(idprefix):
    """Empty a cx-select (Ctrl+A/Backspace leaves the value): click its 'Remove value for the ... field' button."""
    return js("(()=>{const i=document.querySelector('input[id^=\"'+CSS.escape(%s)+'\"]');let p=i;for(let k=0;k<4;k++){p=p.parentElement;const b=p.querySelector('button.icon-clear,button[aria-label^=Remove]');if(b){b.click();return true}}return false})()" % _json.dumps(idprefix))
def graduated(on=True):
    g = "[...document.querySelectorAll('label')].find(e=>e.innerText.trim()==='Graduated'&&e.getBoundingClientRect().width>0)"
    cb = "document.getElementById((%s).getAttribute('for'))" % g
    if js("(%s).checked" % cb) != on:
        click_expr(g); wait(1)
    return js("(%s).checked" % cb)
def timeline():
    # visible items only: later sections are in the DOM but hidden
    return js("[...document.querySelectorAll('.beautiful-timeline-item, article.apply-flow-profile-item-tile')].filter(d=>d.getBoundingClientRect().width>0).map(d=>d.innerText.split(String.fromCharCode(10)).filter(s=>s.trim()).join(' / ')+(d.dataset.profileItemInvalid==='true'||d.classList.contains('apply-flow-profile-item-tile--invalid')?' [INVALID]':''))")
def ostate():
    """Read-back before submit: each question row with its selected pill / radio, plus every invalid row."""
    return js(safe_fields("[...document.querySelectorAll('.input-row')].map(r=>{const l=(r.querySelector('label')||{}).innerText||'';const p=[...r.querySelectorAll('button.cx-select-pill-section')].filter(b=>b.className.includes('selected')).map(b=>b.innerText.trim());const rd=[...r.querySelectorAll('input[type=radio]')].filter(x=>x.checked).map(x=>(document.querySelector('label[for=\"'+CSS.escape(x.id)+'\"]')||{}).innerText||x.id);const e=r.querySelector('input:not([type=radio]):not([type=checkbox]),textarea');if(sensitive(e,l))return '';const v=e?.value;return l.trim().slice(0,70)+' => '+(p.concat(rd).join(',')||v||'')+(r.className.includes('invalid')?' [INVALID]':'')}).filter(s=>!s.startsWith(' =>'))"))
from urllib.parse import urlsplit as _urlsplit


def o_code_final():
    """True unless the code boxes on screen are positively the start-of-flow identity challenge: the tab url
    (core.page_url: page_info, else location.href) ends in /apply/email, it is not easy-apply, and the page says
    'Confirm Your Identity'. Everything else (the easy-apply wizard's last step, the code mailed after SUBMIT, an
    unreadable url or page) counts as final, so the guard runs before the first key."""
    url = page_url()
    if not url:
        return True
    try:
        path = _urlsplit(url).path.lower().rstrip("/")
    except ValueError:
        return True
    try:
        t = js("document.body.innerText") or ""
    except Exception:  # noqa: BLE001
        return True
    return not _submit_policy.oracle_initial_identity(path, _re.search(r"confirm your identity", t, _re.I))


def pin_code(code):
    """Emailed 6-digit code (#pin-code-1..6). On easy-apply and on the standard flow's post-SUBMIT step,
    VERIFY completes the application, so submit_guard() runs before the first digit is typed (o_code_final: only the
    positively identified start-of-flow identity code needs no approval)."""
    if o_code_final():
        submit_guard()
    for i, ch in enumerate(code, 1):
        click_expr("document.getElementById('pin-code-%d')" % i); wait(0.2); press_key(ch); wait(0.3)
    click_expr(_vis_btn('VERIFY'), strict=True); wait(10)
    return js("document.body.innerText.slice(0,400)")


import json as _json
import re as _re

import profile as _profile
# user-only rows: e-signature, terms / privacy / marketing boxes
O_USER_RX = _re.compile(r"full name|e-?signature|i agree|terms and conditions|privacy|receive (updates|marketing)|consent", _re.I)

_O_SCAN = safe_fields(r"""(()=>{
const vis=e=>e&&e.getBoundingClientRect().width>0;
const out=[];
[...document.querySelectorAll('.input-row')].filter(vis).forEach((r,i)=>{
  const lab=(r.querySelector('label,legend')||{}).innerText||r.innerText.split('\n')[0]||'';
  const label=lab.replace(/\s+/g,' ').replace(/\*/g,'').trim();
  if([...r.querySelectorAll('input,textarea,select')].some(e=>sensitive(e,label)))return;
  const pills=[...r.querySelectorAll('button.cx-select-pill-section')].filter(vis);
  const radios=[...r.querySelectorAll('input[type=radio]')];
  const cbs=[...r.querySelectorAll('input[type=checkbox]')];
  const cx=[...r.querySelectorAll('input[aria-controls]')].filter(vis)[0];
  // name inputs carry no type attribute: include input:not([type]) and url links
  const txt=[...r.querySelectorAll('input[type=text],input:not([type]),input[type=email],input[type=tel],input[type=url],textarea')].filter(e=>vis(e)&&!/honey/i.test(e.id)&&!e.getAttribute('aria-controls'))[0];
  const L=x=>{const l=document.querySelector('label[for="'+CSS.escape(x.id)+'"]');return l?l.innerText.trim():''};
  let kind='',opts=[],val='',id='';
  if(pills.length){kind='pill';opts=pills.map(b=>b.innerText.trim());val=(pills.find(b=>/selected/.test(b.className))||{}).innerText||'';}
  else if(radios.length){kind='radio';opts=radios.map(L);const c=radios.find(x=>x.checked);val=c?L(c):'';id=radios[0].name;}
  else if(cbs.length>1){kind='checks';opts=cbs.map(L);val=cbs.filter(x=>x.checked).map(L).join('|');}
  else if(cbs.length===1){kind='check';opts=[L(cbs[0])];val=cbs[0].checked?'checked':'';id=cbs[0].id;}
  else if(cx){kind='cx';val=cx.value;id=cx.id;}
  else if(txt){kind=txt.tagName==='TEXTAREA'?'textarea':'text';val=txt.value;id=txt.id;}
  if(!kind)return;
  // no asterisk on some tenants: a 'This info is required.' message under the row also means required
  const req=/\*/.test(lab)||!!r.querySelector('[aria-required=true],[required]')||/required/i.test((r.querySelector('.input-row__validation')||{}).innerText||'');
  out.push({i,label:label.slice(0,300),kind,opts,val:(val||'').trim(),id,req,invalid:/invalid/.test(r.className)});
});
return out;})()""")


def o_scan():
    """Every visible question row: {i, label, kind (pill|radio|cx|text|textarea|check|checks), opts, val, id, req}."""
    return js(_O_SCAN) or []


def _row(i):
    return "[...document.querySelectorAll('.input-row')].filter(e=>e.getBoundingClientRect().width>0)[%d]" % i


def o_pill(i, want):
    b = "[...(%s).querySelectorAll('button.cx-select-pill-section')].find(b=>b.innerText.trim()===%s)" % (_row(i), _json.dumps(want))
    if not js("!!(%s)" % b):
        return "NO OPTION"
    js("(%s).scrollIntoView({block:'center'})" % b); wait(0.3)
    if "selected" not in (js("(%s).className" % b) or ""):
        click_expr(b); wait(0.7)
    return "selected" in (js("(%s).className" % b) or "")


def o_radio(i, want):
    """Native radios inside one row (label.apply-flow-input-radio); click the option's label."""
    lab = "[...(%s).querySelectorAll('label')].find(l=>l.innerText.trim()===%s&&document.getElementById(l.getAttribute('for')||'')?.type==='radio')" % (_row(i), _json.dumps(want))
    if not js("!!(%s)" % lab):
        return "NO OPTION"
    inp = "document.getElementById((%s).getAttribute('for'))" % lab
    js("(%s).scrollIntoView({block:'center'})" % lab); wait(0.3)
    if not js("(%s).checked" % inp):
        click_expr(lab); wait(0.6)
    return js("(%s).checked" % inp)


def o_cx_options(input_id):
    """Open a cx-select by its toggle button and list its options (exact text)."""
    t = "document.getElementById(%s)" % _json.dumps(input_id + "-toggle-button")
    if js("!!(%s)" % t):
        click_expr(t); wait(2)
    else:
        click_expr("document.getElementById(%s)" % _json.dumps(input_id)); wait(2)
    lid = js("document.getElementById(%s).getAttribute('aria-controls')" % _json.dumps(input_id))
    return lid, js("(()=>{const l=document.getElementById(%s);return l?[...l.querySelectorAll('[role=gridcell],[role=option]')].map(e=>e.innerText.trim()):[]})()" % _json.dumps(lid)) or []


def o_cx(input_id, want):
    """Pick the exact option `want` in a cx-select (a loose match once chose 'United States Minor Outlying Islands')."""
    lid, opts = o_cx_options(input_id)
    if not opts:            # the list sometimes renders empty on a quick reopen: retry
        press_key("Escape"); wait(1)
        lid, opts = o_cx_options(input_id)
    if want not in opts:
        press_key("Escape"); wait(0.3)
        return "NO OPTION %r in %s" % (want, opts[:12])
    click_expr("[...document.getElementById(%s).querySelectorAll('[role=gridcell],[role=option]')].find(e=>e.innerText.trim()===%s)" % (_json.dumps(lid), _json.dumps(want))); wait(1.2)
    return js("document.getElementById(%s).value" % _json.dumps(input_id))


def o_checks(i, want):
    lab = "[...(%s).querySelectorAll('label')].find(l=>l.innerText.trim()===%s)" % (_row(i), _json.dumps(want))
    if not js("!!(%s)" % lab):
        return "NO OPTION"
    inp = "document.getElementById((%s).getAttribute('for'))" % lab
    if not js("(%s).checked" % inp):
        js("(%s).scrollIntoView({block:'center'})" % lab); wait(0.3); click_expr(lab); wait(0.6)
    return js("(%s).checked" % inp)


def o_address(location=None):
    """Fill the profile address. ZIP combo fills City / State / County, then the street lines. A blank
    entry types nothing ('blocked'); a field already holding something else is reported in 'mismatch', never typed
    over. Returns field -> 'set' (no street or ZIP in the output)."""
    out = {}
    # the resume import blanks Country; the address rows appear only once it is set
    # exact country-<n>: 'country-codes-dropdownphoneNumber' (the phone prefix) also starts with 'country-'
    c = js(safe_fields(r"""(()=>{const e=[...document.querySelectorAll('input[id^="country-"]')].find(e=>/^country-\d+$/.test(e.id)&&e.getBoundingClientRect().width>0);return e&&!sensitive(e)?[e.id,e.value]:null})()"""))
    if c and not c[1]:
        country = _profile.address().get("country")
        if not country:
            return {"blocked": "Missing profile country"}
        out["country"] = o_cx(c[0], country); wait(2)
    sel = lambda pre: "document.querySelector('input[id^=\"'+CSS.escape(%s)+'\"]')" % _json.dumps(pre)
    shown = [p for p in ("postalCode-", "addressLine1-", "addressLine2-")
             if js("!!(%s)&&(%s).getBoundingClientRect().width>0" % (sel(p), sel(p)))]
    if not shown:
        return out
    # optional address fields stay blank (modes/fill.md -> What you may type); required as o_scan reads it
    req_js = ("(()=>{const e=%s;const r=e.closest('.input-row')||e.parentElement;const lab=((r.querySelector('label,legend')"
              "||{}).innerText||'');return /\\*/.test(lab)||e.required||e.getAttribute('aria-required')==='true'||"
              "!!r.querySelector('[aria-required=true],[required]')||/required/i.test((r.querySelector('.input-row__validation')"
              "||{}).innerText||'')})()")
    cur = {p: js("(%s).value" % sel(p)) or "" for p in shown}
    todo = []
    for pre in shown:
        if not cur[pre].strip() and not js(req_js % sel(pre)):
            out[pre] = "optional, left blank"
        else:
            todo.append(pre)
    if not todo:
        return out
    ent = _profile.address()
    if not all(ent.get(k) for k in ("address1", "zip", "city", "state")):
        out["blocked"] = f"Incomplete address in {_profile.FORM_ANSWERS}. Check CENTOIST_PROFILE."
        return out
    norm = lambda s: " ".join(str(s or "").split()).lower()
    # an entry with no Address Line 2 matches the empty box, so that box stays empty
    want = {"postalCode-": ent["zip"], "addressLine1-": ent["address1"], "addressLine2-": ent.get("address2") or ""}
    for pre in todo:
        if norm(cur[pre]) == norm(want[pre]):
            continue
        if cur[pre].strip():
            out.setdefault("mismatch", []).append(pre)     # another entry's value (or a prefill): the user's call
            continue
        if pre == "postalCode-":
            label = ", ".join(x for x in (ent["zip"], ent["city"], ent.get("county"), ent["state"]) if x)
            try:
                got = ocombo(pre, ent["zip"], label, prefix=not ent.get("county"))
                out["zip"] = "set" if norm(got) == norm(ent["zip"]) else "not set"
            except Exception as e:
                out["zip"] = "ERR %s" % str(e)[:80].replace(ent["zip"], "<zip>")
        else:
            type_into(sel(pre), want[pre]); wait(0.6); press_key("Escape")
            out[pre] = "set" if norm(js("(%s).value" % sel(pre))) == norm(want[pre]) else "not set"
    return out


def o_autofill(company, on_linkedin, do=True):
    """Answer every visible question row from the rules file (form_rules). Rows that are the user's (e-signature,
    terms / privacy / marketing boxes), unknown questions and essays come back in `left`. Filled rows are kept
    unless a rule says otherwise. Returns {'done': [...], 'left': [...]}."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    rules = form_rules.load_rules()
    done, left = [], []
    for row in o_scan():
        lab, kind = row["label"], row["kind"]
        # profile / address fields (anchored: a bare 'state' matched questions mentioning "United States")
        if not lab or _re.match(r"^((legal )?(first|last|middle) names?|preferred (first|last) name.*|title|email address|phone number|"
                                 r"country code|address line \d|city|state|county|tax district|zip code|postal code|country|link \d)$", lab, _re.I):
            continue
        if _re.match(r"^(cumulative |overall )?(gpa|grade point average|cgpa)\s*\*?$", lab, _re.I):
            if row["req"] and not row["val"]:
                left.append(("user", lab[:90]))
            continue
        if O_USER_RX.search(lab) or (kind == "check" and O_USER_RX.search(" ".join(row["opts"]))):
            if row["req"] and not row["val"]:
                left.append(("user", lab[:90]))
            continue
        opts = row["opts"]
        if kind == "cx" and not row["val"]:
            lid, opts = o_cx_options(row["id"]); press_key("Escape"); wait(0.4)
        f = {"name": lab, "label": lab, "required": row["req"], "group": "question",
             "type": "textarea" if kind == "textarea" else ("multi_value_single_select" if opts else "input_text"),
             "options": [o for o in opts if o]}
        k, ans, src = form_rules.decide(f, rules, company, on_linkedin)
        if k in ("ask", "skip") and opts:
            k2, a2, s2 = form_rules.decide(dict(f, label=lab + " " + " ".join(opts)), rules, company, on_linkedin)
            if k2 == "auto":
                k, ans, src = k2, a2, s2
        if k == "ask" and form_rules.profile_only(lab):
            left.append((k, lab[:120], opts[:10]))
            continue
        if row["val"] and (k != "auto" or ans == row["val"]):
            continue                                   # prefilled and no rule against it
        if k != "auto":
            if row["req"] and not row["val"]:
                left.append((k, lab[:120], opts[:10]))
            continue
        if not do:
            done.append(("dry", lab[:60], ans)); continue
        # re-find the row by its label: answering a row can show / hide follow-ups and shift the indices
        now = next((x for x in o_scan() if x["label"] == lab and x["kind"] == kind), None)
        if not now:
            left.append(("vanished", lab[:90])); continue
        row = dict(row, i=now["i"], id=now["id"] or row["id"])
        if kind == "pill":
            r = o_pill(row["i"], ans)
        elif kind == "radio":
            r = o_radio(row["i"], ans)
        elif kind == "checks":
            r = o_checks(row["i"], ans)
        elif kind == "cx":
            r = o_cx(row["id"], ans)
        elif kind in ("text", "textarea"):
            e = "document.getElementById(%s)" % _json.dumps(row["id"])
            type_into(e, ans); r = js("(%s).value" % e)
        else:
            r = "skip"
        done.append((lab[:60], ans, r))
    return {"done": done, "left": left}


def o_history():
    """Work / education timeline checks: a role with no employer (the list view hides a repeated employer: confirm
    in the edit form), and, when settings.json "omit_bachelor_dates" is true, a Bachelor's item with dates (clear
    them unless the form requires them)."""
    items = timeline() or []
    issues = []
    omit = bool(_profile.setting("omit_bachelor_dates", False))
    for t in items:
        t = " ".join(t.split())
        parts = [p.strip() for p in t.split(" / ")]
        edu = bool(_re.search(r"degree|diploma|major|bachelor|master|doctor|university|college|school", t, _re.I))
        if "[INVALID]" in t:
            issues.append(("invalid item (open it: a required field is empty)", t))
        if omit and _re.match(r"bachelor", parts[0], _re.I) and not _re.search(r"No date provided to No date provided", t) and _re.search(r"\b(19|20)\d\d\b", t):
            issues.append(("bachelor dates", t))
        if not edu and len(parts) >= 2 and parts[1].startswith("From "):
            issues.append(("no employer shown (check the edit form)", t))
    return {"items": items, "issues": issues}


def o_fix_employers():
    """For each job item without an employer in the list view, open its edit form; if Employer Name is really empty,
    type it from the rules file's employment list (matched by title), SAVE. Returns [(title, before, after)]."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    emp = form_rules.load_rules().get("employment", [])
    out = []
    for kind, t in o_history()["issues"]:
        if not kind.startswith("no employer"):
            continue
        title = t.split(" / ")[0].strip()
        want = next((e["company"] for e in emp if _re.sub(r"\W", "", e["title"]).lower() == _re.sub(r"\W", "", title).lower()), None)
        edit_item(title[:20])
        e = "[...document.querySelectorAll('input[id^=\"employerName-\"]')].find(i=>i.getBoundingClientRect().width>0)"
        before = js("(%s)&&(%s).value" % (e, e))
        if not before and want:
            type_into(e, want); wait(0.5)
        after = js("(%s)&&(%s).value" % (e, e))
        save_item()
        out.append((title, before, after))
    return out


# Major options differ by tenant. Try profile choices in order.
def _o_education():
    for entry in _profile.education():
        school = entry["school"]
        yield {"match": _re.escape(school), "degree": entry["degree_rx"],
               "school": (school, "^" + _re.escape(school) + "$"),
               "major": entry["fields"], "area": next(iter(entry["fields"]), ""),
               "graduated": entry.get("graduated")}


def o_cx_search(input_id, typed, want_rx):
    """Searchable cx-select: type with real key events, wait, click the first option matching want_rx."""
    inp = "document.getElementById(%s)" % _json.dumps(input_id)
    js("(%s).scrollIntoView({block:'center'})" % inp); click_expr(inp); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); wait(0.5)
    for ch in typed:
        press_key(ch); wait(0.15)
    wait(2.5)
    lid = js("(%s).getAttribute('aria-controls')" % inp)
    opts = js("(()=>{const l=document.getElementById(%s);return l?[...l.querySelectorAll('[role=gridcell],[role=option]')].map(e=>e.innerText.trim()):[]})()" % _json.dumps(lid)) or []
    hit = next((o for o in opts if _re.search(want_rx, o, _re.I)), None)
    if not hit:
        press_key("Escape"); wait(0.3)
        return "NO OPTION %r in %s" % (want_rx, opts[:10])
    click_expr("[...document.getElementById(%s).querySelectorAll('[role=gridcell],[role=option]')].find(e=>e.innerText.trim()===%s)" % (_json.dumps(lid), _json.dumps(hit))); wait(1.2)
    return js("(%s).value" % inp)


def o_edit_index(n):
    """Open the n-th visible timeline item for editing (titles repeat, e.g. two 'Unnamed Major')."""
    it = "[...document.querySelectorAll('.beautiful-timeline-item, article.apply-flow-profile-item-tile')].filter(d=>d.getBoundingClientRect().width>0)[%d]" % n
    js("(%s).scrollIntoView({block:'center'})" % it); wait(0.4)
    click_expr(it); wait(1.5)
    ic = "((%s).querySelector('.beautiful-timeline-item__edit-icon')||[...(%s).querySelectorAll('button')].find(b=>/^edit$/i.test((b.getAttribute('aria-label')||b.innerText).trim())))" % (it, it)
    if js("!!(%s)" % ic):
        js("(%s).click()" % ic); wait(3)
    return js("document.querySelectorAll('[id^=\"educationalEstablishment\"],[id^=\"employerName-\"]').length")


def o_fix_education():
    """Invalid education items (the import dropped degree / major / school): per item, match a profile education row by its
    text, set the degree pill, the school and major comboboxes, tick Graduated, SAVE. Dates are left as they are."""
    out = []
    for _ in range(4):
        items = timeline() or []
        bad = next(((n, " ".join(t.split())) for n, t in enumerate(items) if "[INVALID]" in t and not _re.search(r"\b(Engineer|Analyst|Developer)\b", t.split(" / ")[0])), None)
        if not bad:
            break
        n, t = bad
        row = next((r for r in _o_education() if _re.search(r["match"], t, _re.I)), None)
        if not row:
            out.append((t, "no profile education row")); break
        o_edit_index(n)
        did = []
        for r in o_scan():
            if r["label"] == "Degree" and r["kind"] == "pill" and not r["val"]:
                want = next((o for o in r["opts"] if _re.search(row["degree"], o)), None)
                if want:
                    did.append(("degree", o_pill(r["i"], want)))
            elif r["label"] == "Degree" and r["kind"] == "cx" and not r["val"]:
                # Tile layout: Degree is a cx-select ("Master's Degree" / "Bachelor's Degree")
                opts = []
                for _t in range(3):
                    _, opts = o_cx_options(r["id"]); press_key("Escape"); wait(1)
                    if opts:
                        break
                want = next((o for o in opts if _re.search(row["degree"], o)), None)
                did.append(("degree", o_cx(r["id"], want) if want else "no %s in %s" % (row["degree"], opts[:8])))
            elif r["label"] == "Area of Study" and r["kind"] == "text" and not r["val"]:
                a = "document.getElementById(%s)" % _json.dumps(r["id"])
                type_into(a, row["area"]); wait(0.4)
                did.append(("area", js("(%s).value" % a)))
            elif r["label"] == "School" and r["kind"] == "cx" and not r["val"]:
                did.append(("school", o_cx_search(r["id"], row["school"][0], row["school"][1])))
            elif r["label"] == "Major" and r["kind"] == "cx" and not r["val"]:
                for m in row["major"]:
                    v = o_cx_search(r["id"], m, "^%s$" % _re.escape(m))
                    if not str(v).startswith("NO OPTION"):
                        did.append(("major", v)); break
                else:
                    did.append(("major", "none of %s" % row["major"]))
            elif r["label"] == "Graduated" and r["kind"] == "check" and not r["val"]:
                if row["graduated"] is not None:
                    did.append(("graduated", graduated(row["graduated"])))
        save_item(); wait(1)
        out.append((t[:60], did))
    return out


def o_clear_degree_dates(match):
    """Clear dates only for a unique degree title containing the requested text."""
    titles = [row.split(" / ", 1)[0].strip() for row in timeline()]
    matches = [i for i, t in enumerate(titles) if match.strip() and match.casefold() in t.casefold()]
    if len(matches) != 1:
        raise ValueError("Expected exactly one matching education item")
    o_edit_index(matches[0])
    if not any(r["label"] == "Degree" for r in o_scan()):
        cancel_item()
        raise ValueError("The selected item is not an education item")
    for pre in ("month-startDate-", "year-startDate-", "month-endDate-", "year-endDate-"):
        for i in js(safe_fields("[...document.querySelectorAll('input[id^=\"'+CSS.escape(%s)+'\"]')].filter(e=>e.getBoundingClientRect().width>0&&!sensitive(e)&&e.value).map(e=>e.id)" % _json.dumps(pre))) or []:
            clear_combo(i); wait(0.6)
    save_item()
    return timeline()


def o_next():
    """Wizard 'Next' (text or aria-label) or full-form 'NEXT'. Returns the url tail, or the disabled-pager text."""
    b = "[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&(/^(Next|NEXT)$/.test((b.innerText||'').trim())||b.getAttribute('aria-label')==='Next'))"
    if not js("!!(%s)" % b):
        d = js("[...document.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0).map(b=>b.innerText.trim()).filter(t=>/required fields/i.test(t))")
        return "BLOCKED: %s" % d if d else "NO NEXT"
    click_expr(b); wait(5)
    return page_info()["url"].split("/job/")[-1][-60:]


def o_issues():
    """Visible validation messages ('The X field is required.') and the issue counter."""
    return js("[...document.querySelectorAll('.input-row__validation,.quick-apply-flow-block__instructions--error,[class*=errorCount]')].filter(e=>e.innerText.trim()).map(e=>e.innerText.trim().slice(0,100))")


def o_open(url, sub=None):
    """Open the posting, click APPLY NOW, type the email on the gate. Returns a short state:
    'gate: user ticks terms + continues' | 'quick' (easy-apply upload page) | 'form' | the page text head."""
    open_tab(url, sub or url.split("//")[1].split("/")[0]); wait_for_load(); wait(5)
    b = ("(document.querySelector('button.apply-now-button')&&[...document.querySelectorAll('button.apply-now-button')]"
         ".find(e=>e.getBoundingClientRect().width>0))||[...document.querySelectorAll('a,button')].find(e=>"
         "e.getBoundingClientRect().width>0&&/^apply( now)?$/i.test(e.innerText.trim())&&!/\\/requisitions$/.test(e.getAttribute('href')||''))")
    if js("!!(%s)" % b):
        click_expr(b, strict=True); wait(6)
    if "check_application_policy" in globals():
        check_application_policy()
    em = "document.querySelector('input[type=email],input[id^=\"primary-email\"]')"
    if js("!!(%s)&&(%s).getBoundingClientRect().width>0" % (em, em)):
        email = _profile.contact()["email"]
        if js("(%s).value" % em) != email:
            type_into(em, email)
        return "gate: email typed; the user ticks the terms box (honeypot left empty) and continues; a code may be mailed"
    if js("!!document.getElementById('quickProfileImport')"):
        return "quick"
    if js("document.querySelectorAll('.input-row').length"):
        return "form"
    return (js("document.body.innerText") or "")[:200]


def o_import(path):
    """Easy-apply 'Upload Resume' (#quickProfileImport) or the full form's 'Import your profile'."""
    q = "document.getElementById('quickProfileImport')"
    upload(q if js("!!(%s)" % q) else "document.querySelector('input[type=file]')", path); wait(15)
    return (o_issues() or [""])[0]


def o_full():
    """Easy-apply summary -> full form: clicking a section button there opens apply/section/1 with every section,
    including Work Preferences / Diversity / Disability that the wizard never showed."""
    b = "[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()==='Contact Information')"
    if js("!!(%s)" % b):
        click_expr(b); wait(5)
    return page_info()["url"].split("/job/")[-1]


def o_run(company, on_linkedin, max_steps=12, location=None):
    """Drive the wizard / full form page by page: address, o_autofill, history checks, Next. Pauses (returns) when
    something is the user's or unknown, when the pager is blocked, or at the final page (SUBMIT visible)."""
    log = []
    for _ in range(max_steps):
        if "check_application_policy" in globals():
            check_application_policy()
        a = o_address(location)
        log.append(("address", a))
        r = o_autofill(company, on_linkedin)
        if a.get("blocked") or a.get("mismatch"):
            r = dict(r, left=r["left"] + [a.get("blocked") or "address fields %s do not match the profile"
                                          % ", ".join(a["mismatch"])])
        log.append(("rows", r["done"]))
        h = o_history() if js("[...document.querySelectorAll('.beautiful-timeline-item, article.apply-flow-profile-item-tile')].some(d=>d.getBoundingClientRect().width>0)") else {"issues": []}
        if any(k.startswith("no employer") for k, _ in h["issues"]):
            fixed = o_fix_employers()
            log.append(("employers", fixed))
            ok = {ti for ti, _, after in fixed if after}
            h = o_history()
            # the list view hides a repeated employer: drop flags the edit form confirmed
            h["issues"] = [(k, x) for k, x in h["issues"] if not (k.startswith("no employer") and x.split(" / ")[0].strip() in ok)]
        if any(k.startswith("invalid item") for k, _ in h["issues"]):
            log.append(("education", o_fix_education()))
            h2 = o_history()
            h["issues"] = [i for i in h2["issues"] if not i[0].startswith("no employer")] + [i for i in h["issues"] if i[0].startswith("no employer")]
        if h["issues"]:
            log.append(("history", h["issues"]))
        if r["left"] or h["issues"]:
            return {"paused_for": r["left"] + h["issues"], "log": log, "issues": o_issues()}
        if js("[...document.querySelectorAll('button')].some(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()==='SUBMIT')"):
            return {"paused_for": ["final page: o_review(), then the user's go-ahead for o_submit()"], "log": log, "issues": o_issues()}
        before = page_info()["url"]
        n = o_next()
        log.append(("next", n))
        if n.startswith("BLOCKED") or n == "NO NEXT" or page_info()["url"] == before and o_issues():
            return {"paused_for": ["did not advance: %s" % n], "log": log, "issues": o_issues()}
    return {"paused_for": ["max_steps"], "log": log, "issues": o_issues()}


def o_review():
    """Every visible row with its value, the timeline and the checkboxes, for the read-back before SUBMIT."""
    rows = ["%s => %s%s" % (r["label"][:70], r["val"] or "-", " [INVALID]" if r["invalid"] else "") for r in o_scan()]
    cbs = js("[...document.querySelectorAll('input[type=checkbox]')].map(c=>{const l=document.querySelector('label[for=\"'+CSS.escape(c.id)+'\"]');return l&&l.getBoundingClientRect().width>0?(l.innerText.trim().slice(0,60)+'='+c.checked):null}).filter(Boolean)")
    return "\n".join(rows + ["timeline: %s" % t for t in (timeline() or [])] + ["box: %s" % c for c in cbs or []])


def o_code(code):
    """Finish any Oracle emailed-code step with the code the user read out: the start-of-flow 'Confirm Your Identity',
    the easy-apply final step, or the post-SUBMIT code. Types the 6 digits (pin-code-1..6), clicks VERIFY, waits,
    and reports where it landed: {'state': 'confirmed' | 'continue' | 'wrong code' | 'no code boxes' | 'unknown',
    'apps': my-profile application lines, 'followups': tasks the site asks for afterwards (e.g. a tax credit form,
    which is the user's: never an SSN)}. Entering the code can submit the application: call it only with a code the
    user supplied, which is their go-ahead."""
    code = _re.sub(r"\D", "", str(code))
    if len(code) != 6:
        return {"state": "bad code (need 6 digits)"}
    if not js("!!document.getElementById('pin-code-1')"):
        return {"state": "no code boxes"}
    try:
        pin_code(code)
    except Exception as e:
        return {"state": "entry failed: %s" % str(e)[:80]}
    for _ in range(6):
        wait(2)
        t = js("document.body.innerText") or ""
        if "/my-profile" in page_info()["url"] or "Thank you for" in t:
            break
    t = js("document.body.innerText") or ""
    url = page_info()["url"]
    if _re.search(r"invalid|incorrect|expired|doesn.t match|try again|isn.t valid|not valid", t[:1500], _re.I) and js("!!document.getElementById('pin-code-1')"):
        return {"state": "wrong code", "text": t[:300]}
    if "/my-profile" in url or "Thank you for" in t:
        apps = _re.findall(r"(?:[^\n]+\n){1,3}Status\n[^\n]+\n[^\n]*Applied on [\d/]+", t)
        follow = _re.findall(r"You need to [^\n.]+[.]?|[^\n]*(?:tax credit|complete (?:the|a|your) [^\n]{0,40}form)[^\n]*", t, _re.I)
        return {"state": "confirmed", "apps": [" | ".join(a.split("\n"))[:200] for a in apps][:5],
                "followups": sorted(set(f.strip() for f in follow if f.strip()))[:5], "text": t[:200]}
    if js("document.querySelectorAll('.input-row').length"):
        return {"state": "continue", "url": url.split("/job/")[-1]}       # identity confirmed at the start; the form follows
    return {"state": "unknown", "text": t[:300]}


def o_submit():
    """Click SUBMIT (after the user's go-ahead). Returns 'code' when a verification code was mailed (then pin_code),
    'confirmed' on my-profile, else the page head."""
    # Read same-origin iframe forms from their own document.
    submit_guard()   # unconditionally, before any read decides whether to click
    if js("!!(%s)" % _vis_btn("SUBMIT")):
        click_expr(_vis_btn("SUBMIT"), strict=True); wait(10)
    t = js("document.body.innerText") or ""
    if "verification code was sent" in t:
        return "code"
    if js("document.querySelectorAll('[id^=pin-code-]').length"):
        return "code"
    if "/my-profile" in page_info()["url"] or "Thank you for your job application" in t:
        return "confirmed"
    return t[:300]


def o_skills():
    """Read skills added to the Experience section by the resume parser."""
    sm = "[...document.querySelectorAll('button,a')].find(b=>b.getBoundingClientRect().width>0&&/show more/i.test(b.innerText))"
    for _ in range(4):
        if not js("!!(%s)" % sm):
            break
        click_expr(sm); wait(1.5)
    t = js("document.body.innerText") or ""
    i, j = t.find("Add your skills."), t.find("Add Skill")
    return [s.strip() for s in t[i + len("Add your skills."):j].split("\n") if s.strip()] if i >= 0 and j > i else []


def o_delete_skill(name):
    """Delete one skill tag by its exact text (the tag's Delete button sits 3 levels up from the label span)."""
    sp = "[...document.querySelectorAll('span')].find(s=>s.innerText.trim()===%s&&s.getBoundingClientRect().width>0)" % _json.dumps(name)
    if not js("!!(%s)" % sp):
        return False
    d = "(()=>{let p=%s;for(let k=0;k<3;k++)p=p.parentElement;return [...p.querySelectorAll('button')].find(b=>(b.getAttribute('aria-label')||b.innerText||'').trim()==='Delete')})()" % sp
    if not js("!!(%s)" % d):
        return False
    js("(%s).scrollIntoView({block:'center'})" % d); click_expr(d); wait(2)
    c = "[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&/^(yes|delete|remove|ok|confirm)$/i.test(b.innerText.trim()))"
    if js("!!(%s)" % c):
        click_expr(c); wait(2)
    return name not in o_skills()
