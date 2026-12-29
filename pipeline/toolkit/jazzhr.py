"""JazzHR single-page applications (applytojob.com). Load after run/_common.py.

jz_submit() needs the resume in the open wrapper, a logged gate PASS since the page loaded, a solved CAPTCHA and a
fresh gate PASS on the live page right before the click (answers can change after a PASS). A signature box
(`eeoc_disability_signature`, or any label with "signature") is the user's (e-signature rule): left blank and
reported. Errors carry field ids and page error texts with any email / phone stripped, never an input value."""
from sensitive_fields import safe_fields
import datetime as _jzdt
import os as _jzos
import re as _jzre

import answers_log as _jzlog
import form_rules as _jzrules
import gate as _jzgate
import jobfiles as _jzjobs
import submit_policy as _jzsubmit


def _jz_tab():
    """The attached tab's CDP target id (core.tab_id in the harness), or None."""
    f = globals().get("tab_id")
    return f() if callable(f) else None


def _jz_job(url):
    """The job this send is for when none was given: in hold mode the one approved on this tab (run/approve.py), else
    the one this tab's posting names (gate.gate_job_for: same exact host and posting id)."""
    tab = _jz_tab() if _jzsubmit.mode() != "auto" else None
    return (_jzsubmit.bound_job(tab) if tab else None) or _jzgate.gate_job_for(url)


def jz_fields():
    """Visible controls, without personal values. Option keys are select values or radio ids."""
    return js(safe_fields(r"""(()=>{
      const fields=[], groups=new Map(), clean=s=>(s||'').replace(/\s+/g,' ').trim();
      const label=e=>{
        const l=e.labels?.[0]?.cloneNode(true);
        l?.querySelectorAll('input,textarea,select').forEach(x=>x.remove());
        return clean(l?.textContent||e.getAttribute('aria-label')||e.placeholder);
      };
      for(const e of document.querySelectorAll('input[id^="resumator-"],select[id^="resumator-"],textarea[id^="resumator-"]')){
        if(!e.getClientRects().length||['hidden','password','submit','button','reset'].includes(e.type))continue;
        const group=e.closest('.form-group,.resumator-field-wrapper');
        const q=group?.querySelector('.control-label,.resumator-label');
        if(sensitive(e,q?.textContent))continue;
        const required=e.required||e.getAttribute('aria-required')==='true'||!!q?.querySelector('.asterisk')||clean(q?.textContent).endsWith('*');
        if(e.type==='radio'){
          if(!groups.has(e.name)){
            const f={id:e.id,type:'radio',label:clean(q?.textContent)||e.name,required,set:false,options:[]};
            groups.set(e.name,f);fields.push(f);
          }
          const f=groups.get(e.name);
          f.set ||= e.checked;
          f.options.push([e.id,label(e)]);
          continue;
        }
        const options=Array.from(e.options||[], o=>[o.value,clean(o.text)]);
        const empty=v=>!v||v==='resumator_no_selection'||(v==='0'&&!e.id.startsWith('resumator-eeo_'));
        const set=e.type==='checkbox'?e.checked:e.type==='file'?!!e.files.length:options.length?!empty(e.value):!!e.value.trim();
        fields.push({id:e.id,type:e.type,label:label(e)||clean(q?.textContent),required,set,options});
      }
      return fields;
    })()"""))


def jz_scrub(text):
    """Error text without any email or phone-shaped substring (server validation messages can quote the input)."""
    return _jzlog._PHONE_A.sub("[phone]", _jzlog._EMAIL_A.sub("[email]", str(text or "")))


def jz_status():
    s = js(r"""(()=>{
      const el=id=>document.getElementById(id), w=el('resumator-resume-upload-wrapper');
      const captcha=el('g-recaptcha-response');
      const errs=[...document.querySelectorAll('.dv_message.msg_error,#recaptcha-required-error,.resumator_label_error')]
                 .filter(e=>e.getClientRects().length).map(e=>e.innerText.replace(/\s+/g,' ').trim()).filter(Boolean);
      return {files:el('resumator-resume-value')?.files.length||0, open:!!w&&!w.classList.contains('none'),
              captcha:captcha?captcha.value.length:document.querySelector('.g-recaptcha')?0:null,
              error:[...new Set(errs)].join(' | '),
              confirmed:document.body?.innerText.includes('Your application has been received.')||false,
              loaded:performance.timeOrigin};
    })()""")
    s["error"] = jz_scrub(s.get("error"))
    return s


def jz_resume(pdf):
    if not (_jzos.path.isabs(pdf) and pdf.lower().endswith(".pdf") and _jzos.path.isfile(pdf)):
        raise ValueError("RESUME must be an absolute path to a PDF")
    if not jz_status()["open"]:
        js("document.getElementById('resumator-choose-upload').click()")
    if not jz_status()["open"]:
        raise RuntimeError("Attach resume did not open the upload wrapper")
    upload(by_id("resumator-resume-value"), pdf)
    s = jz_status()
    if not s["open"] or s["files"] != 1:
        raise RuntimeError("JazzHR did not retain one resume in the open wrapper")
    return s


_JZ_CLEAR = {"address", "city", "state", "postal", "referral"}
_JZ_PROFILE = {"firstname": "first_name", "lastname": "last_name", "email": "email",
               "phone": "phone", "linkedin": "linkedin"}
_JZ_EEO = {"eeo_gender": "gender", "eeo_race": "race", "eeoc_veteran": "veteran_status",
           "eeoc_disability": "disability_status"}


def _jz_key(f):
    return f["id"].removeprefix("resumator-").split("-value")[0]


def jz_signature(f):
    """A signature box: the user types it (e-signature rule), never filled here."""
    return _jz_key(f) == "eeoc_disability_signature" or bool(_jzre.search("signature", f.get("label") or "", _jzre.I))


def jz_essay(f):
    return _jz_key(f) == "wmyu" or f["type"] == "textarea" and _jz_key(f) != "resumetext"


def _jz_optmatch():
    import sys as _sys
    tk = globals().get("TOOLKIT") or _jzos.path.dirname(_jzos.path.abspath(__file__))
    if tk not in _sys.path:
        _sys.path.insert(0, tk)
    import optmatch
    return optmatch


def _jz_option(options, patterns):
    """Respect regex preference order via optmatch.pick_option. Ambiguous hits or duplicate labels return None."""
    om = _jz_optmatch()
    opts = list(options or [])
    idx = om.pick_option([text for _, text in opts], patterns)
    if idx is None:
        return None
    picked = om.norm_label(opts[idx][1])
    keys = [key for key, text in opts if om.norm_label(text) == picked]
    return keys[0] if len(keys) == 1 else None


def _jz_answer(f, profile, rules, company, linkedin):
    """None leaves the field alone. Only known custom questions go to the answering engine."""
    key = _jz_key(f)
    if jz_essay(f) or jz_signature(f):
        return None
    if key in _JZ_CLEAR:
        return None if f["required"] else ""
    if key in _JZ_PROFILE:
        return profile.get(_JZ_PROFILE[key]) or None
    if key == "salary":
        if not f["required"]:
            return ""
        t = _jzrules.salary_target()   # None: no salary.minimum setting, the user answers it
        return None if t is None else str(t)
    if key in _JZ_EEO:
        return _jz_option(f["options"], rules.get("eeo", {}).get(_JZ_EEO[key], []))
    label = f["label"]
    if key not in ("relocate", "citizen") and not (key.startswith("questionnaire-q") and _jzrules.profile_only(label)):
        return None
    if f["type"] not in ("select-one", "radio", "text"):
        return None
    opts = [(v, t) for v, t in f["options"] if v not in ("", "0", "resumator_no_selection")]
    field = dict(name=f["id"], label=label, required=f["required"], options=[t for _, t in opts],
                 type="multi_value_single_select" if opts else "input_text")
    kind, answer, source = _jzrules.decide(field, rules, company, linkedin)
    if kind == "auto" and source != "only option":
        return next((v for v, t in opts if t == answer), None) if opts else answer


def _jz_put(f, value):
    if f["type"] == "radio":
        e = by_id(value)
        return js("(()=>{const e=%s;if(!e.checked)e.click();return e.checked})()" % e)
    e = by_id(f["id"])
    set_value(e, value)
    return js("(()=>{const e=%s;e.dispatchEvent(new Event('blur',{bubbles:true}));return e.value})()" % e) == value


def _jz_date_text(start, fmt, today=None):
    """The start date (from the profile) or today's date in the widget's format; None when the profile has no
    start date (the field is left blank and held)."""
    today = today or _jzdt.date.today()
    if start:
        value = _jzrules.start_date(today)
        if not value:
            return None
        date = _jzdt.datetime.strptime(value, "%m/%d/%Y").date()
    else:
        date = today
    return date.strftime({"mm/dd/yy": "%m/%d/%Y", "yy-mm-dd": "%Y-%m-%d"}[fmt])


def jz_dates(fields=None):
    """Use each widget's own format. A plain start input accepts MM/DD/YYYY, never prose."""
    failed = []
    for f in fields if fields is not None else jz_fields():
        key = _jz_key(f)
        if key not in ("start", "eeoc_disability_date"):
            continue
        start = key == "start"
        if start and not _jz_date_text(True, "mm/dd/yy"):
            failed.append(f["id"])   # no start date in the profile: leave it blank, the form is held
            continue
        e = by_id(f["id"])
        if not js("(%s).classList.contains('hasDatepicker')" % e):
            if not start or not _jz_put(f, _jz_date_text(True, "mm/dd/yy")):
                failed.append(f["id"])
            continue
        date = "new Date()"
        if start:
            y, m, d = map(int, _jz_date_text(True, "yy-mm-dd").split("-"))
            date = "new Date(%d,%d,%d)" % (y, m - 1, d)
        fmt, value, expected = js("""(()=>{const e=%s, $e=jQuery(e), date=%s;
          const fmt=$e.datepicker('option','dateFormat');
          $e.datepicker('setDate',date).trigger('change').datepicker('hide');
          return [fmt,e.value,jQuery.datepicker.formatDate(fmt,date)]})()""" % (e, date))
        if fmt in ("yy-mm-dd", "mm/dd/yy"):
            expected = _jz_date_text(start, fmt)
        if value != expected:
            failed.append(f["id"])
    return failed


def jz_fill(job):
    """Fill known answers only. Return field ids for reporting, never personal data."""
    fm = _jzjobs.read(job)
    rules = _jzrules.load_rules()
    _jzrules.set_job(fm.get("location"), rules=rules, salary=_jzrules.jd_range(job), path=job)
    profile = _jzrules.job_profile(rules)
    linkedin = _jzjobs.found_on_linkedin(job)
    unknown, failed = [], []
    fields = jz_fields()
    for f in fields:
        key = _jz_key(f)
        if key in ("resume", "start", "eeoc_disability_date", "wmyu") or jz_signature(f):
            continue
        value = _jz_answer(f, profile, rules, fm.get("company"), linkedin)
        if value is None:
            unknown.append(f["id"])
        elif not _jz_put(f, value):
            failed.append(f["id"])
    return unknown, failed + jz_dates(fields)


def _jz_passed(job, url, loaded):
    """Require a separate gate pass on this URL since the last full-page reload."""
    job = job or _jz_job(url)
    return _jzlog.passed(job, url, loaded)


def _jz_gate(job):
    """Run the pre-submit gate (toolkit/gate.py, the entry run/gate.py uses) on the attached tab. Returns its FAIL
    lines, email / phone stripped. In the harness the gate is load()ed into these globals; elsewhere a test patches
    this function."""
    g = globals().get("gate")
    if not callable(g) and callable(globals().get("load")):
        load("gate")
        g = globals().get("gate")
    if not callable(g):
        return ["GATE: toolkit/gate.py is not loaded"]
    fails, _ = g(job)
    return [jz_scrub(x) for x in fails]


def _hard_fails(fails):
    return [x for x in fails or [] if str(x).startswith(("GATE:", "RESUME:", "HOLD:"))]


def jz_submit(job=None, force=False):
    """One click only. A failed submission reloads the form, dropping the file."""
    before = jz_status()
    if before["confirmed"]:
        return "Your application has been received."
    if not before["open"] or before["files"] != 1:
        return "REFUSED: run STEP=resume, then the gate"
    url = js("location.href")
    job = job or _jz_job(url)
    if not force and not _jz_passed(job, url, before["loaded"]):
        return "REFUSED: run toolkit/run/gate.py for this tab and job first (GATE PASS required)"
    if before["captcha"] == 0:
        return "REFUSED: the user solves the CAPTCHA"
    # force: the user decided every FAIL left (as run/ashby.py FORCE=1); the gate still runs and its FAILs are reported
    fails = _jz_gate(job)
    if force and (not job or _hard_fails(fails)):
        return "REFUSED: FORCE never overrides: " + (" | ".join(_hard_fails(fails)) or "no job file")
    if fails and not force:
        return "REFUSED: live gate FAIL %d: %s" % (len(fails), " | ".join(fails))
    forced = (" | FORCE (user's call) over %d FAIL" % len(fails)) if fails else ""
    _jzsubmit.guard(url, job, tab=_jz_tab())   # hold mode: the user's approval for this job on this tab (run/approve.py)
    ok, pos = hit_test(by_id("resumator-submit-resume"))
    if not ok:
        return "REFUSED: submit link obstructed"
    control_guard(by_id("resumator-submit-resume"), strict=True)
    click_at_xy(pos["x"], pos["y"])
    s = None
    for _ in range(20):
        wait(1)
        try:
            s = jz_status()
        except Exception:  # the old JS context can disappear mid-navigation
            s = None
        if not s:
            continue
        if s["confirmed"]:
            return "Your application has been received." + forced
        if s["error"] and (s["loaded"] != before["loaded"] or s["error"] != before["error"]):
            break
    if not s:
        return "No confirmation. Check STEP=dump before retrying."
    resume = "resume retained" if s["files"] and s["open"] else "resume dropped: run STEP=resume"
    return (s["error"] or "No confirmation") + " | " + resume
