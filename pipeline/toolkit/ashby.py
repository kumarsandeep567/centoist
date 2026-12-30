"""Ashby (jobs.ashbyhq.com/{board}/{id}/application). Needs core.py.

    load("ashby"); open_app(URL)
    print(labels())                       # every question, options, required flags
    print(resume(), ensure('Email', EMAIL), ensure_phone('Phone', PHONE))
    print(yesno(QUESTION, ANSWER), choose('How did you hear', 'LinkedIn'))
    report(); submit(False)               # hit-test only; submit(True) clicks

Field entries are found by label text and tagged data-q (stale tags cleared first). Text fields need real
typing (type_into); radios need a real click on the label; Yes/No are buttons with an _active_ class.
"""
from sensitive_fields import safe_fields
import profile as _profile
import re


def open_app(url):
    """Use a posting-specific tab key so a second application cannot replace the first."""
    parts = url.split('/')
    open_tab(url, '/'.join(['jobs.ashbyhq.com'] + parts[3:5]) if len(parts) > 4 else 'jobs.ashbyhq.com/' + parts[3])


def ashby_extra(pairs):
    """Answers the plan left as 'ask', once the user (or answers.md) gave them: [(kind, label start, value)],
    kind 'yn' (Yes/No buttons) or 'tx' (typed text). Returns [(label, result)]."""
    out = []
    for kind, lab, val in pairs:
        try:
            out.append((lab[:50], yesno(lab, val) if kind == "yn" else ensure(lab, val)))
        except Exception as e:
            out.append((lab[:50], "FAIL " + str(e)[:120]))
    return out


def ashby_essays(jobfile, company=None):
    """Paste the job file's '## Essay drafts' (### Prompt: "..." blocks, see jobfiles.essays) into the fields whose
    label starts with each prompt (cut at '…' / 60 characters; '<Company>' replaced by `company`). Hold afterwards."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import jobfiles
    out = []
    for prompt, draft in jobfiles.essays(jobfile):
        lab = prompt.split("…")[0].split("...")[0][:60]
        if company:
            lab = lab.replace("<Company>", company)
        try:
            out.append((lab[:40], len(ensure(lab, draft))))
        except Exception as e:
            # Read same-origin iframe forms from their own document.
            first = (company or "").split()[0] if company else ""
            short = lab.split(first)[0] if first and first in lab else ""
            if len(short) >= 15:
                try:
                    out.append((short[:40], len(ensure(short, draft))))
                    continue
                except Exception:
                    pass
            out.append((lab[:40], "FAIL " + str(e)[:100]))
    return out


def mark(lab, key='q'):
    """Tag the entry whose normalized label contains the requested text."""
    lab = re.sub(r"\s+", " ", lab)
    return js("""(()=>{const es=[...document.querySelectorAll('[class*=_fieldEntry],fieldset')];
      const e=es.find(e=>{const l=e.querySelector('label,legend');return l&&l.innerText.replace(/\\s+/g,' ').includes(%s)});
      document.querySelectorAll("[data-q]").forEach(x=>x.removeAttribute("data-q"));if(!e)return false;e.setAttribute('data-q',%s);return true})()""" % (json.dumps(lab), json.dumps(key)))


TEXT_IN = "document.querySelector('[data-q=q] input:not([type=hidden]):not([type=radio]):not([type=checkbox]):not([type=file]),[data-q=q] textarea')"


def ensure_date(lab, mmddyyyy=None):
    """Enter a date with key events and check the React date picker after blur. No date given: the profile's start
    date (form_rules.start_date); "+Nd" is N days from today. With neither, nothing is typed (returns None: hold)."""
    import form_rules as _afr
    mmddyyyy = _afr.resolve_date(mmddyyyy) if mmddyyyy else _afr.start_date()
    if not mmddyyyy or not re.fullmatch(r"\d{2}/\d{2}/\d{4}", str(mmddyyyy)):
        return None
    assert mark(lab), lab
    e = "document.querySelector('[data-q=q] input.ashby-application-form-input-date')"
    js("(%s).scrollIntoView({block:'center'})" % e)
    click_expr(e); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace')
    for ch in mmddyyyy:
        press_key(ch); wait(0.08)
    wait(0.5); press_key("Enter"); wait(0.5); press_key("Tab"); wait(0.8)
    return js("(%s).value" % e)


def ensure(lab, text):
    """Type `text` into the field labelled `lab` unless it already holds it (date pickers go to ensure_date: give
    them an MM/DD/YYYY date)."""
    assert mark(lab), lab
    if js("!!document.querySelector('[data-q=q] input.ashby-application-form-input-date')"):
        import form_rules as _afr
        text = _afr.resolve_date(text)
        if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", str(text)):
            raise ValueError("date field %r needs MM/DD/YYYY, got %r" % (lab, text))
        return ensure_date(lab, text)
    if js("(%s).value" % TEXT_IN) != text:
        type_into(TEXT_IN, text)
    return js("(%s).value" % TEXT_IN)[:70]


def ensure_phone(lab, phone):
    assert mark(lab), lab
    digits = ''.join(c for c in phone if c.isdigit())
    if ''.join(c for c in js("(%s).value" % TEXT_IN) if c.isdigit())[-len(digits):] != digits:
        click_expr(TEXT_IN); press_key('a', modifiers=2); press_key('Backspace'); type_text(phone); wait(0.4)
    return js("(%s).value" % TEXT_IN)


def resume(path=None, force=False):
    """Upload to the Resume field (not the autofill box at the top of the form). It skips when a file with the same
    name is already shown, so a new version saved over the same filename needs force=True; then it checks the
    attached file's size against the local file."""
    path = path or resume_pdf(os.environ.get("TRACK"))
    name = os.path.splitext(os.path.basename(path))[0]
    if force or name not in js("document.body.innerText"):
        upload("document.getElementById('_systemfield_resume')", path); wait(7)
    if force:
        got = js("(()=>{const f=document.getElementById('_systemfield_resume').files[0];return f?f.size:0})()")
        return got == os.path.getsize(path)
    return name in js("document.body.innerText")


def yesno(lab, ans):
    """Yes/No button pair. If it looks active but fails validation, click the other one first."""
    assert mark(lab), lab
    expr = "[...document.querySelectorAll('[data-q=q] button')].find(b=>b.textContent.trim().toLowerCase()===%s)" % json.dumps(ans.strip().lower())
    on = "(b=>!!b&&(/active/.test(b.className)||b.getAttribute('aria-pressed')==='true'))(%s)" % expr
    if js(on):
        return True
    click_expr(expr)
    wait(0.3)
    return js(on)


def choose(lab, opt, kind='radio', contains=False):
    """Radio / checkbox by option label. contains=True for labels with zero-width characters."""
    assert mark(lab), lab
    test = "l.innerText.includes(%s)" if contains else "l.innerText.trim()===%s"
    # issue #8: JSON-encode + CSS.escape input type in selector
    inp = ("[...document.querySelectorAll('[data-q=q] input[type=\"'+CSS.escape(%s)+'\"]')].find(i=>{const l=document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]');return l&&" + test + "})") % (json.dumps(kind), json.dumps(opt))
    if not js("!!(%s)" % inp):
        # no label[for] (SMS consent radio, name=communicationConsent): the option text sits in the
        # input's parent element, and clicking that parent is what registers
        test = test.replace("l.innerText", "i.parentElement.innerText")
        inp = ("[...document.querySelectorAll('[data-q=q] input[type=\"'+CSS.escape(%s)+'\"]')].find(i=>" + test + ")") % (json.dumps(kind), json.dumps(opt))
        if not js("!!(%s)" % inp):
            return 'NO OPTION ' + opt
        if not js("(%s).checked" % inp):
            click_expr("(%s).parentElement" % inp)
        return js("(%s).checked" % inp)
    if js("(%s).checked" % inp):
        return True
    click_expr("document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % inp)
    return js("(%s).checked" % inp)


def combo(lab, typed, opt_rx):
    """Typeahead (Location, School): type, then click the visible option matching opt_rx."""
    assert mark(lab), lab
    inp = "document.querySelector('[data-q=q] input:not([type=hidden]):not([type=radio]):not([type=checkbox])')"
    type_into(inp, typed); wait(2)
    o = "[...document.querySelectorAll('[role=option]')].find(o=>new RegExp(%s,'i').test(o.innerText)&&o.getBoundingClientRect().width>0)" % json.dumps(opt_rx)
    if not js("!!(%s)" % o):
        raise Exception('no option for ' + typed + ': ' + str(js("[...document.querySelectorAll('[role=option]')].map(o=>o.innerText).slice(0,8)")))
    click_expr(o); wait(0.8)
    return js("(%s).value" % inp)


def location(lab="Location", typed=None, rx=None):
    if typed is None:
        pro = _profile.contact()
        typed, rx = pro["location_typed"], pro["location_rx"]
    return combo(lab, typed, rx)


def labels():
    return js(js_file("ashby_labels")) or []


def required():
    return js("[...document.querySelectorAll('label._required, label[class*=required]')].map(l=>l.innerText.slice(0,60))")


def errors():
    return js("(()=>{const t=document.body.innerText;const i=t.indexOf('Your form needs corrections');return i<0?'':t.slice(i,i+600)})()")


def report():
    for l in js(js_file("ashby_checked")):
        print('   checked:', l)
    print('   yesno active:', js("[...document.querySelectorAll('[class*=yesno] button,[class*=_yesno] button')].filter(b=>b.className.includes('active')||b.getAttribute('aria-pressed')==='true').map(b=>{const e=b.closest('[class*=_fieldEntry]');return (e?e.querySelector('label').innerText.slice(0,50):'')+' => '+b.textContent})"))
    print('   texts:', js(safe_fields("[...document.querySelectorAll('input:not([type=hidden]):not([type=radio]):not([type=checkbox]):not([type=file]):not([type=password]),textarea')].filter(i=>!sensitive(i)).map(i=>{const e=i.closest('[class*=_fieldEntry]');return (e?e.querySelector('label').innerText.slice(0,40):i.name)+' = '+i.value.slice(0,60)})")))


def send():
    """Submit and confirm: needs a clean errors() before, clicks Submit Application, then looks for Ashby's 'Success'.
    Returns 'confirmed' | 'errors: ...' | 'no_hit' | 'no_confirmation'. Re-read the form (report()) before calling."""
    e = errors()
    if e:
        return "errors: " + e[:300]
    if not submit(True):
        return "no_hit"
    t = js("document.body.innerText") or ""
    if "successfully submitted" in t or "\nSuccess\n" in t:
        return "confirmed"
    e = errors()
    return ("errors: " + e[:300]) if e else "no_confirmation"


EEO_RX = r"gender|race|ethnic|hispanic|latin|veteran|military|disabilit|sexual orientation|lgbtq|transgender|pronoun"


def _fill_one(lab, atype, ans):
    """Answer one Ashby field by label: Boolean -> Yes/No buttons, ValueSelect -> radio (or typeahead when it renders
    as a combobox), MultiValueSelect -> checkbox, everything else -> typed text."""
    if atype == "Boolean":
        return yesno(lab, ans)
    if isinstance(ans, str) and atype in ("ValueSelect", "MultiValueSelect"):
        ans = ans.strip()
    if atype == "ValueSelect":
        r = choose(lab, ans)
        if r is True:
            return r
        if str(r).startswith("NO OPTION"):
            r2 = choose(lab, ans, contains=True)
            if r2 is True or not js("!!document.querySelector('[data-q=q] input:not([type=hidden]):not([type=radio]):not([type=checkbox])')"):
                return r2
        return combo(lab, ans[:40], '^' + re.escape(ans) + '$')
    if atype == "MultiValueSelect":
        return choose(lab, ans, kind='checkbox')
    return ensure(lab, ans)


def ashby_autofill(entry, resume_path=None):
    """Fill one Ashby form from a form_prep plan entry (toolkit/cli/form_prep.py --out PLAN; entry = one item):
    name, email, phone, location, the track resume, every 'auto' answer, then any EEO question the page shows that
    the API did not list (answered with the same rules). Never consent buttons or essays; does not submit.
    Returns {'errors', 'left', 'form_errors'}; re-read with report() and send() it yourself."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    rules = form_rules.load_rules()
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
    errs = [job_err] if job_err else []

    def step(name, f):
        try:
            r = f()
            if r is False or (isinstance(r, str) and r.startswith('NO OPTION')):
                errs.append("%s: %s" % (name, r))
            return r
        except Exception as e:
            errs.append("%s: %s" % (name, str(e)[:160])); press_key('Escape'); return None

    open_app(entry["url"]); stub_dialogs(); wait(3)
    if "check_application_policy" in globals():
        check_application_policy(entry.get("file"))
    pdf = resume_path or resume_pdf(entry.get("track"))
    for f in entry["fields"]:
        lab, t, path = f["label"][:60], f.get("ashby_type"), f["name"]
        if f["kind"] != "profile":
            continue
        if path == "_systemfield_name":
            nm = (pro.get("first_name") or pro["full_name"].split()[0]) if re.match(r"\s*first\b(?!.*last)", lab, re.I) else pro["full_name"]
            step(lab, lambda nm=nm: ensure(lab, nm))
        elif t == "Email":
            step(lab, lambda: ensure(lab, pro["email"]))
        elif t == "Phone":
            step(lab, lambda: ensure_phone(lab, pro["phone"]))
        elif t == "Location":
            def loc(lab=lab):
                try:
                    return location(lab, pro["location_typed"], pro["location_rx"])
                except Exception:
                    country = _profile.address(rules).get("country")
                    if not country:
                        raise
                    return location(lab, country, "^" + re.escape(country) + "$")
            step(lab, loc)
        elif path == "_systemfield_resume":
            step('resume', lambda: resume(pdf))
        else:   # another system field (LinkedIn, ...): answer it like a question
            k, ans, _ = form_rules.decide(dict(f, group="question"), rules, entry["company"], True)
            if k == "auto":
                step(lab, lambda: _fill_one(lab, t, ans))
    for f in entry["fields"]:
        if f["kind"] == "auto" and f["answer"] is not None:
            lab = f["label"][:60]
            step(lab, lambda: _fill_one(lab, f.get("ashby_type"), f["answer"]))

    # EEO / self-identification blocks the posting API does not list
    planned = {re.sub(r"\s+", " ", f["label"]).strip()[:40] for f in entry["fields"]}
    for row in labels():
        q, _, rest = row.partition(" || ")
        q = q.rstrip(" *").strip()
        if not re.search(EEO_RX, q, re.I) or q[:40] in planned:
            continue
        opts = [o.strip() for o in (rest[6:] if rest.startswith("btns: ") else rest).split(" / ") if o.strip()]
        fd = {"name": q, "label": q, "type": "multi_value_single_select", "required": False, "options": opts}
        k, ans, _ = form_rules.decide(fd, rules, entry["company"], True)
        if k == "auto" and ans:
            step(q[:40], lambda: _fill_one(q[:60], "ValueSelect", ans))

    for f in entry["fields"]:
        if f.get("ashby_type") == "Location" and f["kind"] == "profile":
            lab = f["label"][:60]
            if mark(lab) and not js("(%s).value" % TEXT_IN):
                step(lab + " (retry)", lambda: location(lab, pro["location_typed"], pro["location_rx"]))
                if mark(lab) and not js("(%s).value" % TEXT_IN):
                    errs.append("%s: still empty" % lab)

    if js(_EDU_BLOCK + "!==null") and not js("((%s)||{querySelector:()=>null}).querySelector('input[placeholder^=\"Search schools\"]')?.value" % _EDU_BLOCK):
        r = education()
        if not r.get("school"):
            errs.append("Education History: school not picked (%s)" % r)

    left = [(f["kind"], f["label"][:90]) for f in entry["fields"] if f["kind"] in ("ask", "essay", "consent", "confirm")]
    return {"errors": errs, "left": left, "form_errors": errors()}


def submit(do):
    """Hit-tests 'Submit Application' (elementFromPoint returns an inner span, so compare closest('button')); clicks
    only when do=True, after submit_guard() (hold mode needs the user's approval; the hit-test alone never does)."""
    if do:
        submit_guard()
    btn = "[...document.querySelectorAll('button')].find(b=>/^submit application$/i.test(b.innerText.trim()))"
    r = center_of(btn); wait(0.8); r = center_of(btn)
    ok = js("(()=>{const b=%s;const h=document.elementFromPoint(%f,%f);return !!h&&!!h.closest('button')&&h.closest('button')===b})()" % (btn, r['x'], r['y']))
    print('hit', ok)
    if ok and do:
        control_guard(btn, strict=True)
        click_at_xy(r['x'], r['y']); wait(10)
        print('ERR:', errors()[:500])
        print('AFTER:', js("document.body.innerText")[:500].replace('\n', ' | '))
    return ok


_EDU_BLOCK = ("(()=>{const l=[...document.querySelectorAll('label')].find(x=>/^Education History/.test(x.innerText.trim()));"
              "if(l)return l.closest('[class*=fieldEntry]')||l.parentElement;"
              "const s=document.querySelector('input[placeholder^=\"Search schools\"]');"
              "return s?(s.closest('[class*=fieldEntry]')||s.parentElement.parentElement.parentElement):null})()")


def education():
    """Fill the first profile education row. A domain can disambiguate same-name schools."""
    entry = next(_profile.education(), None)
    if not entry:
        return {"block": "missing profile education"}
    school_typed = entry["school"]
    school_domain = entry.get("school_domain")
    degree = entry.get("degree")
    field = next(iter(entry["fields"]), "")
    F = _EDU_BLOCK
    if not js(F + "!==null"):
        return {"block": None}
    sch = "(%s).querySelector('input[placeholder^=\"Search schools\"]')" % F
    js("(%s).scrollIntoView({block:'center'})" % sch)
    click_expr(sch); wait(0.3)
    for ch in school_typed:
        press_key(ch); wait(0.08)
    wait(2.5)
    match = "o.innerText.includes(%s)" % json.dumps(school_domain) if school_domain else (
        "o.innerText.split('\\n')[0].trim()===%s" % json.dumps(school_typed))
    opts = "[...document.querySelectorAll('[role=option]')].filter(o=>%s&&o.getBoundingClientRect().width>0)" % match
    if js("(%s).length" % opts) != 1:
        return {"block": "school missing or ambiguous"}
    click_expr("(%s)[0]" % opts); wait(1)
    for ph, v in (("e.g. Bachelor of Science", degree), ("e.g. Computer Science", field)):
        # issue #8: JSON-encode + CSS.escape placeholder in selector
        e = "(%s).querySelector('input[placeholder=\"'+CSS.escape(%s)+'\"]')" % (F, json.dumps(ph))
        if v and js("!!(%s)" % e) and (js("(%s).value" % e) or "") != v:
            type_into(e, v); wait(0.3)
    months = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
              "November", "December"]
    want = [entry.get(k) for k in ("start_month", "start_year", "end_month", "end_year")]
    n = js("(%s).querySelectorAll('select').length" % F) or 0
    for i in range(min(n, 4)):
        if not want[i]:
            continue
        w = str(want[i])
        alt = months[int(w)] if i % 2 == 0 else w
        js("""(()=>{const s=(%s).querySelectorAll('select')[%d];const o=[...s.options].find(o=>o.value===%s||o.text===%s);
              if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}))}})()""" % (F, i, json.dumps(w), json.dumps(alt)))
    return {"school": js("(%s).value" % sch), "degree_field": js(safe_fields("[...(%s).querySelectorAll('input[type=text]')].filter(i=>!sensitive(i)).map(i=>i.value).slice(1,3)") % F),
            "dates": js("[...(%s).querySelectorAll('select')].map(s=>s.options[s.selectedIndex].text)" % F)}
