"""Greenhouse (job-boards.greenhouse.io; use the embed URL embed/job_app?for={token}&token={id} when the
board redirects to a company site). Needs core.py. Check questions first with cli/gh_questions.py.

    load("greenhouse"); open_tab(EMBED_URL, 'greenhouse.io/embed')
    txt('first_name', FIRST_NAME); upload("document.getElementById('resume')")
    gcombo('question_123', 'Yes', 'Yes'); print(gh_values()); gh_submit(do=False)

Comboboxes are react-select: real clicks only; selected value shows in [class*=single-value]. The phone
country list (.iti) is always in the DOM with role=option, so options are filtered to visible, non-.iti.
"""
from sensitive_fields import safe_fields
import re
import profile as _profile


def css_id(id_):
    # issue #8: JSON-encode + CSS.escape id in selector
    return "document.querySelector('[id=\"'+CSS.escape(%s)+'\"]')" % json.dumps(id_)


def txt(id_, v):
    e = css_id(id_)
    if js("(%s).value" % e) != v:
        type_into(e, v)
    return js("(%s).value" % e)


def click_radio(id_):
    lbl = "document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(id_)
    click_expr(lbl if js("!!(%s)" % lbl) else css_id(id_)); wait(0.4)
    return js("document.getElementById(%s).checked" % json.dumps(id_))


def opts_visible():
    return js("[...document.querySelectorAll('[class*=select__option],[role=option]')].filter(e=>e.getBoundingClientRect().width>0&&!e.closest('.iti')).map(e=>e.innerText.trim())")


def gcombo(id_, typed, want, exact=True):
    want = " ".join(want.split())
    if typed:
        typed = " ".join(typed.split())
    click_expr(css_id(id_)); wait(0.8)
    if typed:
        press_key('a', modifiers=2); press_key('Backspace'); type_text(typed); wait(2)
    norm = "e.innerText.replace(/\\s+/g,' ').trim()"
    cond = ("%s===%%s" % norm if exact else "%s.startsWith(%%s)" % norm) % json.dumps(want)
    find = """(()=>{const o=[...document.querySelectorAll('[class*=select__option],[role=option]')].filter(e=>e.getBoundingClientRect().width>0&&!e.closest('.iti')).find(e=>%s);if(!o)return null;o.scrollIntoView({block:'nearest',behavior:'instant'});const b=o.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()""" % cond
    r = js(find)
    for _ in range(8):
        if r or not typed:
            break
        wait(0.5); r = js(find)
    if not r:
        o = opts_visible(); press_key('Escape'); raise Exception('option %r not in %r' % (want, o[:15]))
    click_at_xy(r['x'], r['y']); wait(0.8)
    return js("""(()=>{const i=%s;const c=i.closest('[class*=select__control]')||i.closest('[class*=container]')||i.parentElement.parentElement;const s=c.querySelector('[class*=single-value],[class*=multi-value]');return s?s.innerText:i.value})()""" % css_id(id_))


def gh_values():
    """'id=value' for every visible field, plus checkbox-group questions (fieldset id 'question_N[]') as 'question_N[]=<checked labels>'. The plain field list misses those groups."""
    groups = js(safe_fields("""[...document.querySelectorAll('fieldset[id]')].filter(f=>f.querySelector('input[type=checkbox]')).map(f=>f.id.slice(0,22)+'='+
      [...f.querySelectorAll('input[type=checkbox]:checked')].filter(i=>!sensitive(i)).map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;return (l&&l.innerText.trim())||i.value}).join(','))""")) or []
    return _gh_fields() + groups


def _gh_fields():
    return js(safe_fields("""[...document.querySelectorAll('input:not([type=hidden]):not([type=password]):not([type=radio]):not([type=checkbox]),textarea')].filter(e=>!sensitive(e)&&e.id&&e.getBoundingClientRect().width>0).map(e=>{let v=e.value;if(e.getAttribute('role')==='combobox'){const c=e.closest('[class*=select__control]');const s=c&&c.querySelector('[class*=single-value],[class*=multi-value]');v=s?s.innerText:v}if(e.type==='file')v=[...e.files].map(f=>f.name).join(',');return e.id.slice(0,22)+'='+String(v).slice(0,50)})"""))


def gh_api_questions(token, job_id):
    """[(label, field name, field type, required, [option labels])] from the board API (no page needed)."""
    j = json.loads(http_get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs/{job_id}?questions=true"))
    out = []
    for q in j.get("questions", []):
        for f in q["fields"]:
            out.append((q["label"].strip(), f["name"], f["type"], q["required"], [v["label"] for v in f.get("values", [])]))
    return out


def gh_fill(token, job_id, plan):
    """Answer questions by label. plan = [(label substring, value)], first match wins; value for a select is the
    option label (exact, else prefix). Leave consent / acknowledgement / e-signature questions out of the plan:
    the user ticks those. Prints each answer and returns the required custom questions still unanswered."""
    qs = gh_api_questions(token, job_id)
    done = set()
    for sub, val in plan:
        hit = next((q for q in qs if sub.lower() in q[0].lower() and q[2] != "input_file" and q[1] not in done), None)
        if not hit:
            fid = js("(()=>{const l=[...document.querySelectorAll('label[for]')].find(l=>l.innerText.toLowerCase().includes(%s));return l?l.htmlFor:null})()"
                     % json.dumps(sub.lower()))
            if fid and js("!!document.getElementById(%s)" % json.dumps(fid)):
                try:
                    print("  * %-60s = %s" % (("[dom] " + sub)[:60], str(gcombo(fid, "", val))[:70]))
                    done.add(fid)
                except Exception as e:
                    print("  FAIL [dom]", repr(sub), str(e)[:120])
                continue
            print("  NO QUESTION for", repr(sub)); continue
        label, name, typ, req, opts = hit
        if typ in ("input_text", "textarea"):
            got = txt(name, val)
        elif typ == "multi_value_single_select":
            want = val if val in opts else next((o for o in opts if o.startswith(val)), val)
            got = gcombo(name, "", want)
        else:
            print("  SKIP type", typ, label[:60]); continue
        done.add(name)
        print("  %s %-60s = %s" % ("*" if req else " ", label[:60], str(got)[:70].replace("\n", " ")))
    std = {"first_name", "last_name", "email", "phone", "resume", "resume_text", "cover_letter", "cover_letter_text"}
    return [q[0][:90] for q in qs if q[3] and q[1] not in done and q[1] not in std]


def gh_resume(path=None, field="resume"):
    """Attach a resume, replacing one already attached (e.g. a new version saved over the same filename on a held
    form). Once a file is attached, Greenhouse removes the #resume input and shows the filename with a 'Remove file'
    button; removing brings the input back. Returns the field's text (should show the filename) after the upload."""
    grp = "document.querySelector('[aria-labelledby=\"'+CSS.escape(%s)+'\"]')" % json.dumps("upload-label-" + field)
    if not js("!!document.getElementById(%s)" % json.dumps(field)):
        click_expr("%s.querySelector('button[aria-label=\"Remove file\"]')" % grp); wait(2)
        assert js("!!document.getElementById(%s)" % json.dumps(field)), "file input did not come back after Remove file"
    upload("document.getElementById(%s)" % json.dumps(field), path); wait(6)
    return js("(%s||{}).innerText" % grp)


def gh_submit(do=False, rx=r'^submit( application)?$'):
    """After submit, Greenhouse may ask for an 8-character emailed code (#security-input-0..7): ask the user."""
    return submit_button(rx, do=do)


def gh_consents():
    """Tick the GDPR data-processing and retention boxes, only with the user's ats_terms consent (consents.json).
    Without it nothing is ticked and gh_unset lists the boxes for the user. Returns [(id, checked)]."""
    out = []
    if not _gh_rules()._profile.ats_terms_consent():
        return out
    for i in js("[...document.querySelectorAll('input[type=checkbox][id^=gdpr_processing_consent],input[type=checkbox][id^=gdpr_retention_consent]')].filter(i=>!i.checked).map(i=>i.id)") or []:
        b = "document.getElementById(%s)" % json.dumps(i)
        js("(%s).scrollIntoView({block:'center'})" % b); wait(0.5)
        ok, r = hit_test(b)
        if ok:
            click_at_xy(r["x"], r["y"])
        else:
            js("(%s).click()" % b)
        wait(0.5)
        out.append((i, js("(%s).checked" % b)))
    return out


def gh_unset(token, job_id):
    """Required questions still blank in the open form (checkbox groups included; the resume's paste-in textarea and
    cover letter are not counted). Run it before gh_send: [] means every required answer is set."""
    vals = dict(v.split("=", 1) for v in gh_values() if "=" in v)
    skip = {"resume", "resume_text", "cover_letter", "cover_letter_text"}
    out = []
    for label, name, typ, req, opts in gh_api_questions(token, job_id):
        if req and name not in skip and typ != "input_file" and not vals.get(name[:22]):
            out.append(label[:90])
    if not js("/\\.(pdf|docx?)/i.test((document.querySelector('[aria-labelledby=upload-label-resume]')||{}).innerText||'')"):
        out.append("Resume/CV (no file attached)")
    # GDPR boxes still unticked: processing / retention are ticked by gh_consents only with the ats_terms consent;
    # the demographic-data box (gdpr_demographic_data_consent_given_1) is always the user's
    out += ["consent box unticked: " + t for t in js("""[...document.querySelectorAll('input[type=checkbox][id^=gdpr]')].filter(i=>!i.checked).map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;return ((l&&l.innerText)||i.id).trim().slice(0,90)})""") or []]
    return out


def _gh_rules():
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    return form_rules


def _gh_optmatch():
    """toolkit/optmatch.py, imported the way _gh_rules imports form_rules: this file is exec'd into core.py's globals
    by load() (no package, no __file__), so TOOLKIT goes on sys.path first."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import optmatch
    return optmatch


def _gh_eeo_pick(opts, pats):
    """Return the visible EEO option matching the supplied alternatives, or None."""
    i = _gh_optmatch().pick_option(opts or [], pats)
    return None if i is None else opts[i]


def _gh_select(id_, label, n_opts):
    """gcombo by exact option label; long lists (school, country) are filtered by typing first."""
    typed = label[:30] if n_opts > 25 else ''
    return gcombo(id_, typed, label)


def _gh_checkbox_group(id_, labels):
    """Checkbox-group question (fieldset id 'question_N[]'): click each wanted label."""
    # issue #8: JSON-encode + CSS.escape fieldset id in selector
    for lab in labels:
        e = ("[...document.querySelectorAll('fieldset[id=\"'+CSS.escape(%s)+'\"] input[type=checkbox]')].find(i=>{const l=document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]')||i.closest('label');return l&&l.innerText.trim()===%s})"
             % (json.dumps(id_), json.dumps(lab)))
        if js("!!(%s) && !(%s).checked" % (e, e)):
            lb = "document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % e
            click_expr("(%s)||(%s)" % (lb, e)); wait(0.4)
    return js("[...document.querySelectorAll('fieldset[id=\"'+CSS.escape(%s)+'\"] input:checked')].length" % json.dumps(id_))


def _gh_eeo(pats_by_id, errs):
    """EEOC selects by DOM id, in page order (gender, hispanic_ethnicity, race, veteran_status, disability_status):
    race only renders after hispanic_ethnicity is answered, so each id is looked up after the previous one is set."""
    for id_, pats in pats_by_id.items():
        if not js("!!document.getElementById(%s)" % json.dumps(id_)):
            continue
        cur = js("""(()=>{const i=document.getElementById(%s);const c=i.closest('[class*=select__control]')||i.parentElement.parentElement;const s=c.querySelector('[class*=single-value]');return s?s.innerText:''})()""" % json.dumps(id_))
        if cur:
            continue
        click_expr(css_id(id_)); wait(0.8)
        opts = opts_visible(); press_key('Escape'); wait(0.3)
        hit = _gh_eeo_pick(opts, pats)
        if not hit:   # options only: the patterns are the user's EEO answers and errs is printed
            errs.append("%s: no single option matched (%d patterns) in %s" % (id_, len(pats or []), opts[:6])); continue
        try:
            gcombo(id_, '', hit); wait(0.8)
        except Exception as e:   # the error text can quote the picked EEO label: field id and exception type only
            errs.append("%s: selection failed (%s)" % (id_, type(e).__name__)); press_key('Escape')


GH_EEO_FIELDS = ("gender", "race", "veteran_status", "hispanic_ethnicity", "disability_status")


def gh_values_redacted(values):
    """Read back form answers with sensitive disclosure values masked."""
    out = []
    for v in values or []:
        k, _, val = str(v).partition("=")
        if k in GH_EEO_FIELDS:
            out.append("%s=%s" % (k, "set" if val.strip() else "EMPTY"))
        elif k.startswith("question_"):
            out.append(str(v))
    return out


def gh_autofill(entry, resume_path=None, keep_open=True):
    """Fill one Greenhouse form from a gh_prep plan entry (toolkit/cli/gh_prep.py --out PLAN; entry = one item).
    Opens the embed form in its own tab, then fills: profile (name, email, phone country + number, location), the
    track resume (gh_resume, replacing any attached file), employment / education rows when the form has them, every
    'auto' answer (and 'confirm' answers the plan was built with --ok), EEOC + demographic selects. It never touches
    consent / acknowledgement / e-signature fields or essays. Returns {'errors', 'unset', 'left'}; re-read the form
    and gh_send() it yourself (this does not submit)."""
    gr = _gh_rules()
    rules = gr.load_rules()
    form_rules = gr
    try:
        import jobfiles as _jf
        _jp = _jf.find(__import__('os').path.basename(entry.get("file") or "")) if entry.get("file") else None
        form_rules.set_job(rules=rules, salary=form_rules.jd_range(_jp) if _jp else None,
                           path=_jp)   # "previously applied?" never counts this job itself
    except Exception as e:
        form_rules.set_job("", rules=rules)
        job_err = "job file %r not read (%s); salary and application history may be incomplete" % (
            entry.get("file"), type(e).__name__)
        print("WARN", job_err)
    else:
        job_err = None
    pro = form_rules.job_profile(rules)
    tok, jid = entry["token"], entry["job_id"]
    errs = [job_err] if job_err else []

    def step(name, f):
        try:
            return f()
        except Exception as e:
            errs.append("%s: %s" % (name, str(e)[:160])); press_key('Escape'); return None

    open_tab("https://job-boards.greenhouse.io/embed/job_app?for=%s&token=%s" % (tok, jid), "for=%s&token=%s" % (tok, jid))
    stub_dialogs(); wait(2)
    if "check_application_policy" in globals():
        check_application_policy(entry.get("file"))
    step('first', lambda: txt('first_name', pro['first_name']))
    step('last', lambda: txt('last_name', pro['last_name']))
    if js("!!document.getElementById('preferred_name')"):
        step('preferred', lambda: txt('preferred_name', pro['preferred_first_name']))
    step('email', lambda: txt('email', pro['email']))
    if js("!!document.getElementById('country')"):
        step('country', lambda: gcombo('country', pro['phone_country'], pro['phone_country'], exact=False))

    def phone():
        if ''.join(c for c in (js("document.getElementById('phone').value") or '') if c.isdigit())[-10:] != pro['phone']:
            click_expr(css_id('phone')); press_key('a', modifiers=2); press_key('Backspace'); type_text(pro['phone']); wait(0.4)
        return js("document.getElementById('phone').value")
    if js("!!document.getElementById('phone')"):
        step('phone', phone)
    if js("!!document.getElementById('candidate-location')"):
        step('location', lambda: gcombo('candidate-location', pro['location_typed'], pro['location_option'], exact=False))
    path = resume_path or resume_pdf(entry.get("track"))
    step('resume', lambda: gh_resume(path))

    # employment rows ("+ Add another")
    if js("!!document.getElementById('company-name-0')"):
        add = "[...document.querySelectorAll('.employment--container button')].find(b=>/add another/i.test(b.innerText))"
        for i, e in enumerate(rules.get("employment", [])):
            if not js("!!document.getElementById('company-name-%d')" % i):
                if not js("!!(%s)" % add):
                    break
                click_expr(add); wait(1.2)
            step('co%d' % i, lambda: txt('company-name-%d' % i, e['company']))
            step('ti%d' % i, lambda: txt('title-%d' % i, e['title']))
            step('sm%d' % i, lambda: gcombo('start-date-month-%d' % i, '', e['start_month']))
            step('sy%d' % i, lambda: txt('start-date-year-%d' % i, e['start_year']))
            if e.get('current'):
                cb = "document.querySelector('[id^=\"current-role-%d\"]')" % i
                if js("!!(%s) && !(%s).checked" % (cb, cb)):
                    lb = "document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % cb
                    click_expr("(%s)||(%s)" % (lb, cb)); wait(0.6)
            else:
                step('em%d' % i, lambda: gcombo('end-date-month-%d' % i, '', e['end_month']))
                step('ey%d' % i, lambda: txt('end-date-year-%d' % i, e['end_year']))
    if js("!!document.getElementById('school--0')") and rules.get("education"):
        # one education row: the profile's highest degree
        ed = _profile.highest_degree(rules["education"]) or rules["education"][0]
        step('school', lambda: gcombo('school--0', ed['school'], ed['school']))
        def _degree():
            try:
                return gcombo('degree--0', '', ed['degree'])
            except Exception:
                level = _profile.degree_level(ed['degree'])[1]   # the exact name is not offered: try its level word
                if not level:
                    raise
                press_key('Escape')
                return gcombo('degree--0', '', level, exact=False)
        step('degree', _degree)
        for d in ed['discipline']:
            try:
                gcombo('discipline--0', d, d); break
            except Exception:
                press_key('Escape')
        else:
            errs.append('discipline: none of %s offered' % ed['discipline'])
        no_dates = _profile.omit_dates(ed)   # settings.json omit_bachelor_dates
        for fid, key in (('start-year--0', 'start_year'), ('end-year--0', 'end_year')):
            if js("!!document.getElementById(%s)" % json.dumps(fid)) and ed.get(key) and not no_dates:
                step(fid, lambda fid=fid, key=key: txt(fid, ed[key]))
        for fid, key in (('start-month--0', 'start_month'), ('end-month--0', 'end_month')):
            if js("!!document.getElementById(%s)" % json.dumps(fid)) and ed.get(key) and not no_dates:
                step(fid, lambda fid=fid, key=key: gcombo(fid, ed[key], ed[key]))

    _gh_eeo(rules.get("eeo", {}), errs)
    # planned answers (custom + demographic questions)
    for f in entry["fields"]:
        if f["kind"] != "auto":
            continue
        if f["answer"] is None:
            continue
        id_, ans = f["name"], f["answer"]
        if f["group"] in ("eeoc", "data_compliance"):
            continue   # eeoc: filled by DOM id in _gh_eeo (race only appears after hispanic_ethnicity is answered)
        # issue #8: JSON-encode + CSS.escape fieldset id in selector
        if not js("!!document.getElementById(%s)" % json.dumps(id_)) and not js("!!document.querySelector('fieldset[id=\"'+CSS.escape(%s)+'\"]')" % json.dumps(id_)):
            errs.append("%s: not on the page (%s)" % (id_, f["label"][:50])); continue
        if f["type"] in ("input_text", "textarea"):
            step(id_, lambda: txt(id_, ans))
        elif f["type"] == "multi_value_multi_select" and js("!!document.querySelector('fieldset[id=\"'+CSS.escape(%s)+'\"] input[type=checkbox]')" % json.dumps(id_)):
            step(id_, lambda: _gh_checkbox_group(id_, [ans]))
        else:
            step(id_, lambda: _gh_select(id_, ans, len(f["options"])))

    left = [(f["kind"], f["label"][:90]) for f in entry["fields"] if f["kind"] in ("ask", "essay", "consent", "confirm")]
    return {"errors": errs, "unset": gh_unset(tok, jid), "left": left}


def gh_code(code):
    """Type the emailed security code one character per box."""
    box = lambda k: "document.getElementById('security-input-%d')" % k
    for k, ch in enumerate(code):
        click_expr(box(k)); wait(0.15)
        press_key('Backspace'); wait(0.1)
        type_text(ch); wait(0.2)


def gh_send(token, job_id, timeout=24):
    """Check unanswered fields before submitting, then poll for confirmation or a verification challenge."""
    left = gh_unset(token, job_id)
    if left:
        return "unset: %s" % left
    code_sent = js("!!document.querySelector('#security-input-0')")   # user already typed the emailed code
    for attempt in range(2):
        gh_submit(True)
        for _ in range(timeout // 3):
            wait(3)
            if "confirmation" in (page_info() or {}).get("url", ""):
                return "confirmed"
            if js("[...document.querySelectorAll('.helper-text--error,[role=alert]')].some(e=>/invalid security code/i.test(e.innerText))"):
                return "invalid_code"
            if not code_sent and js("!!document.querySelector('#security-input-0')"):
                return "security_code"
        print("no confirmation after submit click %d" % (attempt + 1))
    return "no_confirmation"
