"""Jobvite career-site applications (jobs.jobvite.com/<company>/job/<id>/apply). Load after run/_common.py.

No account. An AngularJS form in two steps on one url:

  page 1  Add Resume (a "Select" menu: Dropbox / File / paste / LinkedIn), Personal Information (names, email, phone,
          address, city, State select, Zip, Country select), custom questions (Desired Annual Base Salary, a three-way
          sponsorship radio "Yes (currently require ...)" / "Yes (will likely require ...)" / "No (will never require
          ...)"), optional LinkedIn profile and cover letter. Button "Next".
  page 2  Voluntary Self Identification: Gender, Hispanic or Latino, race ("If no, what race ..."), veteran ("Choose
          One"), and two "Your Name" + "Today's Date" pairs (input[type=date], value YYYY-MM-DD). Button "Send
          Application".
  sent    url ends /applyConfirmation, text "Application Sent!".

Country is set before State (the Country change rebuilds the State list). The gate reads only the page it is on, so
jv_next() runs the gate on page 1 (its RESUME check covers the page-1 upload) and refuses Next on any FAIL, then logs
page 1's answers to the local answers log (toolkit/answers_log.py, as answers_sent.py --add does) and marks the pass
(window.__jvPage1At) before it clicks Next. jv_submit() needs that mark, a logged gate PASS on page 2, a fresh gate
PASS on the live page right before the click, and no unsolved CAPTCHA. A field labelled "signature" is the user's
(e-signature rule): left blank and reported; a plain "Your Name" / "Full Name" box is filled from the profile.
Nothing here prints a personal value or an EEO answer: field labels and ids only, and page error texts with any
email / phone stripped (server validation text can quote them).

    load("jobvite")
    jv_resume(pdf); unknown, failed = jv_fill(job)     # page 1
    print(jv_next(job))                                # gate on page 1, logs it, clicks Next
    unknown, failed = jv_fill(job)                     # page 2 (EEO, names, dates)
    # toolkit/run/gate.py, then:
    print(jv_submit(job))                              # reruns the gate before the click
"""
from sensitive_fields import safe_fields
import datetime as _jvdt
import json as _jvjson
import os as _jvos
import re as _jvre

import profile as _profile
import answers_log as _jvlog
import form_rules as _jvrules
import gate as _jvgate
import jobfiles as _jvjobs
import submit_policy as _jvsubmit

import optmatch as _jvopt


def _jv_tab():
    """The attached tab's CDP target id (core.tab_id in the harness), or None."""
    f = globals().get("tab_id")
    return f() if callable(f) else None


def _jv_job(url):
    """The job this send is for when none was given: in hold mode the one approved on this tab (run/approve.py), else
    the one this tab's posting names (gate.gate_job_for: same exact host and posting id)."""
    tab = _jv_tab() if _jvsubmit.mode() != "auto" else None
    return (_jvsubmit.bound_job(tab) if tab else None) or _jvgate.gate_job_for(url)


JV_CONFIRM_TEXT = "Application Sent!"
JV_CONFIRM_PATH = "/applyConfirmation"

_JV_PROFILE = [(r"^(legal )?first name$", "first_name"), (r"^(legal )?last name$", "last_name"),
               (r"^(primary |personal )?e-?mail( address)?$", "email"),
               (r"^(primary |mobile |cell |home )?(phone|mobile|cell)( phone)?( number| no\.?| #)?$", "phone"),
               (r"^(your )?linkedin( profile)?( url| link)?$", "linkedin")]
_JV_ADDRESS = [(r"^address ?2$|^address line 2|\bapt\b|\bsuite\b", "address2"),
               (r"^(street )?address( ?1| line 1)?$", "address1"),
               (r"^city$", "city"), (r"^(state|province)", "state"), (r"^(zip|postal)", "zip"),
               (r"^country( ?/ ?region| of residence)?$", "country")]
_JV_EEO_KEYS = ("gender", "hispanic_ethnicity", "race", "veteran_status", "disability_status")


def _jv_clean(label):
    return " ".join(str(label or "").replace("*", " ").split())


def jv_scrub(text):
    """Error text without any email or phone-shaped substring (server validation messages can quote the input)."""
    return _jvlog._PHONE_A.sub("[phone]", _jvlog._EMAIL_A.sub("[email]", str(text or "")))


def jv_kind(label, options=()):
    """What a field is, from its label (and option texts for the bare 'Choose One' veteran radio). Returns
    'profile:<key>' / 'address:<key>' / 'preferred' / 'salary' / 'auth' / 'eeo:<key>' / 'signature' (the user's) /
    'name' (a plain "Your Name" box) / 'date' / None."""
    lab = _jv_clean(label)
    opts = " | ".join(_jv_clean(o) for o in options)
    if _jvre.search(r"hispanic|latino", lab, _jvre.I):
        return "eeo:hispanic_ethnicity"
    if _jvre.search(r"\brace\b", lab, _jvre.I):
        return "eeo:race"
    if _jvre.search(r"^gender$|^sex$|\bgender\b", lab, _jvre.I):
        return "eeo:gender"
    if _jvre.search(r"veteran", lab, _jvre.I) or _jvre.search(r"protected veteran", opts, _jvre.I):
        return "eeo:veteran_status"
    if _jvre.search(r"disabilit", lab, _jvre.I):
        return "eeo:disability_status"
    if _jvre.search(r"signature", lab, _jvre.I):
        return "signature"
    if _jvre.search(r"^(your )?(full )?name$", lab, _jvre.I):
        return "name"
    if _jvre.search(r"today'?s date|^date$", lab, _jvre.I):
        return "date"
    if _jvre.search(r"^preferred name", lab, _jvre.I):
        return "preferred"
    for rx, key in _JV_PROFILE:
        if _jvre.search(rx, lab, _jvre.I):
            return "profile:" + key
    for rx, key in _JV_ADDRESS:
        if _jvre.search(rx, lab, _jvre.I):
            return "address:" + key
    if _jvrules.SALARY_RX.search(lab) and not _jvrules.EQUITY_RX.search(lab):
        return "salary"
    if _jvrules.AUTH_RX.search(lab) or _jvrules.RESIDENCE_RX.search(lab):
        return "auth"
    return None


def _jv_option(f, value_text):
    """The option key whose text equals value_text (stripped), else None."""
    i = _jvopt.pick_option([t for _, t in f["options"]], ["^%s$" % _jvre.escape(_jv_clean(value_text))])
    return None if i is None else f["options"][i][0]


def _jv_answer(f, ctx):
    """(value, why) for one field. value None = leave it (why says so, without any personal value); for a radio the
    value is the option key, for a select the option text, for a date YYYY-MM-DD."""
    kind = jv_kind(f["label"], [t for _, t in f.get("options") or []])
    req = f.get("required")
    profile, entry = ctx["profile"], ctx["address"]
    if f["type"] == "file":
        return None, "resume: STEP=fill attaches it"
    if kind and kind.startswith("profile:"):
        v = profile.get(kind.split(":")[1])
        return (v or None), ("" if v else "not in the profile")
    if kind == "preferred":
        v = profile.get("preferred_name") or profile.get("first_name")
        return (v or None), ("" if v else "not in the profile")
    if kind == "signature":
        return None, "signature: the user types it"
    if kind == "name":
        v = profile.get("full_name") or " ".join(x for x in (profile.get("first_name"), profile.get("last_name")) if x)
        return (v or None), ("" if v else "not in the profile")
    if kind == "date":
        if f["type"] != "date":
            return None, "date box is not input[type=date]"
        return ctx["today"].isoformat(), ""
    if kind and kind.startswith("address:"):
        key = kind.split(":")[1]
        if not req:
            return ("" if f["type"] in ("text", "number", "tel") else None), "optional address stays blank"
        if not entry:
            return None, "profile address %s is blank: ask the user" % ctx.get("address_name", "?")
        if key == "state":
            alts = ["^%s$" % _jvre.escape(x.strip()) for x in (entry.get("state_name"), entry.get("state"))
                    if x and str(x).strip()]
            i = _jvopt.pick_option([t for _, t in f["options"]], alts) if alts else None
            return (None, "state not in the list") if i is None else (f["options"][i][1], "")
        if key == "country":
            if not entry.get("country"):
                return None, "profile address has no country"
            i = _jvopt.pick_option([t for _, t in f["options"]], ["^%s$" % _jvre.escape(entry["country"])])
            return (None, "country not in the list") if i is None else (f["options"][i][1], "")
        v = entry.get(key) or ""
        return (v or None), ("" if v else "profile address has no " + key)
    if kind == "salary":
        if not req:
            return "", "optional salary stays blank"
        t = _jvrules.salary_target()
        return (None, _jvrules.SALARY_HOLD) if t is None else (str(t), "")
    if kind and kind.startswith("eeo:"):
        alts = ctx["rules"].get("eeo", {}).get(kind.split(":")[1], [])
        i = _jvopt.pick_option([t for _, t in f["options"]], alts)   # never print pick_option_why: it quotes the answers
        if i is None:
            return None, "no EEO option picked (%s)" % kind
        return (f["options"][i][0] if f["type"] == "radio" else f["options"][i][1]), ""
    if kind == "auth" and f["type"] in ("radio", "select", "text"):
        opts = [t for _, t in f["options"]]
        field = dict(name=f["id"], label=_jv_clean(f["label"]), required=bool(req), options=opts,
                     type="multi_value_single_select" if opts else "input_text")
        k, answer, source = _jvrules.decide(field, ctx["rules"], ctx["company"], ctx["linkedin"])
        if k != "auto" or source == "only option" or answer is None:
            return None, "no rule answer"
        if not opts:
            return answer, ""
        if f["type"] == "radio":
            key = _jv_option(f, answer)
            return (key, "") if key else (None, "rule answer is not an option")
        return (answer, "") if answer in opts else (None, "rule answer is not an option")
    return None, "unknown question"


def jv_plan(fields, ctx):
    """[(field, value)] to set, and [(field, why)] left for the user. Fields already set by an earlier run are kept
    unless their answer differs. Country is set before State."""
    todo, left = [], []
    for f in fields:
        v, why = _jv_answer(f, ctx)
        if v is None:
            kind = jv_kind(f["label"], [t for _, t in f.get("options") or []]) or ""
            if f["type"] != "file" and (f.get("required") or kind.startswith(("eeo:", "auth")) or kind == "signature"):
                left.append((f, why))
            continue
        todo.append((f, v))

    def rank(item):
        k = jv_kind(item[0]["label"])
        return 0 if k == "address:country" else 2 if k == "address:state" else 1
    todo.sort(key=rank)   # stable: page order otherwise
    return todo, left


def jv_context(job, today=None):
    """Profile, form rules, address and today's date."""
    fm = _jvjobs.read(job)
    rules = _jvrules.load_rules()
    _jvrules.set_job(fm.get("location"), rules=rules, salary=_jvrules.jd_range(job), path=job)
    return dict(profile=_jvrules.job_profile(rules), rules=rules, address=_profile.address(rules), address_name="Home",
                company=fm.get("company"), linkedin=_jvjobs.found_on_linkedin(job), today=today or _jvdt.date.today())


def jv_qa(fields):
    """The visible answers as answers_log rows ({q, a, k, n}); radios and selects by option text. File inputs skipped."""
    out = []
    for f in fields:
        if f["type"] == "file" or not f.get("set"):
            continue
        a = f.get("value") or ""
        if f["type"] == "radio":
            a = next((t for k, t in f["options"] if k == f.get("value")), "")
        if str(a).strip():
            out.append({"q": _jv_clean(f["label"]), "a": str(a), "k": "textarea" if f["type"] == "textarea" else f["type"],
                        "n": f["id"]})
    return out


def jv_confirmed(url, text):
    return str(url or "").split("?")[0].rstrip("/").endswith(JV_CONFIRM_PATH) or JV_CONFIRM_TEXT in str(text or "")


def jv_gate_ok(entries, url, since):
    """True when the latest gate run logged for this job was a PASS on this url at or after `since` (epoch seconds)."""
    last = next((r for r in reversed(entries or []) if r.get("source") == "gate"), None)
    if not last or last.get("verdict") != "PASS" or last.get("url") != str(url)[:300]:
        return False
    try:
        return _jvdt.datetime.fromisoformat(last["time"]).timestamp() >= int(since)
    except (KeyError, ValueError):
        return False


# --- browser side (needs core.py globals: js, by_id, set_value, select_text, upload, hit_test, click_at_xy, wait) ---

_JV_FIELDS_JS = safe_fields(r"""(()=>{
  const clean=s=>(s||'').replace(/\*/g,' ').replace(/\s+/g,' ').trim(), out=[], groups=new Map();
  const form=document.querySelector('form[name="scopeData.applyForm"]')||document;
  window.__jvN=window.__jvN||0;
  const ar=document.querySelector('#attachResume');
  if(ar&&ar.getClientRects().length)out.push({id:'resume',type:'file',label:'Resume',required:true,
    set:!!ar.querySelector('.jv-file-list li'),value:'',options:[]});
  for(const e of form.querySelectorAll('input,select,textarea')){
    if(['hidden','password','submit','button','reset','file'].includes(e.type))continue;
    const box=e.closest('.jv-form-field');
    if(!box||!box.getClientRects().length)continue;
    if(!e.dataset.jvk)e.dataset.jvk='k'+(window.__jvN++);
    const lab=box.querySelector('.jv-form-field-label,legend,.jv-form-field-legend');
    if(sensitive(e,lab?.textContent))continue;
    if(e.type==='radio'){
      const g=e.name||box;
      if(!groups.has(g)){
        const f={id:e.dataset.jvk,type:'radio',label:clean(lab?.textContent),required:e.required||e.getAttribute('aria-required')==='true',
                 set:false,value:'',options:[]};
        groups.set(g,f);out.push(f);
      }
      const f=groups.get(g), l=e.closest('label');
      f.options.push([e.dataset.jvk,clean(l?.textContent)]);
      if(e.checked){f.set=true;f.value=e.dataset.jvk}
      continue;
    }
    const sel=e.tagName==='SELECT';
    const options=sel?[...e.options].filter(o=>o.value!=='').map(o=>[o.value,clean(o.text)]):[];
    const value=sel?(e.selectedIndex>=0&&e.value!==''?clean(e.options[e.selectedIndex].text):''):e.value;
    out.push({id:e.dataset.jvk,type:sel?'select':e.tagName==='TEXTAREA'?'textarea':e.type,label:clean(lab?.textContent),
              required:e.required||e.getAttribute('aria-required')==='true',set:!!String(value).trim(),value,options});
  }
  return out;
})()""")


def jv_fields():
    """Visible fields: {id (data-jvk key), type, label, required, set, value, options[[key, text]]}. The values stay in
    Python: never print them."""
    return js(_JV_FIELDS_JS)


def _jv_el(key):
    # issue #8: JSON-encode + CSS.escape data-jvk key in selector
    return "document.querySelector('[data-jvk=\"'+CSS.escape(%s)+'\"]')" % _jvjson.dumps(str(key))


def jv_status():
    s = js(r"""(()=>{
      const vis=e=>!!e&&!!e.getClientRects().length&&getComputedStyle(e).display!=='none';
      const btn=rx=>[...document.querySelectorAll('button')].find(b=>vis(b)&&rx.test(b.innerText.trim()));
      const errs=[...document.querySelectorAll('.jv-form-error,.jv-apply-error,.jv-error')].filter(vis)
                 .map(e=>e.innerText.replace(/\s+/g,' ').trim()).filter(Boolean);
      // a visible reCAPTCHA / hCaptcha challenge (invisible badges do not count): null = none, else the token length
      const cap=[...document.querySelectorAll('iframe')].filter(f=>vis(f)&&f.offsetWidth>30&&f.offsetHeight>30&&
                 /recaptcha\/(api2|enterprise)\/anchor|hcaptcha\.com/i.test(f.src||'')&&!/size=invisible/i.test(f.src||''));
      const tok=[...document.querySelectorAll('textarea[name="g-recaptcha-response"],textarea[name="h-captcha-response"]')]
                .map(t=>t.value.length);
      return {url:location.href, next:!!btn(/^Next/), send:!!btn(/^Send Application/),
              resume:!!document.querySelector('#attachResume .jv-file-list li'),
              loading:vis(document.querySelector('#attachResume .jv-spinner')),
              errors:[...new Set(errs)].slice(0,8), text:(document.body?.innerText||'').slice(0,4000),
              captcha:cap.length?Math.max(0,...tok):null,
              page1At:window.__jvPage1At||0, page2At:window.__jvPage2At||0, loaded:performance.timeOrigin};
    })()""")
    s["errors"] = [jv_scrub(e) for e in s.get("errors") or []]
    return s


def jv_page(s=None):
    s = s or jv_status()
    if jv_confirmed(s["url"], s["text"]):
        return "confirmed"
    return "page 1" if s["next"] else "page 2" if s["send"] else "unknown"


def jv_resume(pdf, wait_s=20):
    """Attach the resume through the Select menu's file input. Returns True when the file list shows one entry."""
    if not (_jvos.path.isabs(pdf) and pdf.lower().endswith(".pdf") and _jvos.path.isfile(pdf)):
        raise ValueError("RESUME must be an absolute path to a PDF")
    if js("!!document.querySelector('#attachResume .jv-file-list li')"):
        js("(()=>{const a=[...document.querySelectorAll('#attachResume .jv-file-list a')].find(a=>/remove/i.test(a.innerText));if(a)a.click()})()")
        wait(1)
    fin = "document.querySelector('#attachResume input[type=file]')"
    if not js("!!(%s)" % fin):
        js("(()=>{const b=document.querySelector('#attachResume button.jv-button');if(b)b.click()})()")
        wait(1)
    if js("!!(%s)" % fin):
        upload(fin, pdf)
    else:
        upload_via_chooser(lambda: js("(()=>{const s=[...document.querySelectorAll('#attachResume .jv-add-attachment-item [role=button]')]"
                                      ".find(s=>/^(File|Photo)$/.test(s.innerText.trim()));if(s)s.click()})()"), pdf)
    for _ in range(wait_s):
        wait(1)
        s = jv_status()
        if s["resume"] and not s["loading"]:
            return True
    return False


def _jv_put(f, value):
    """Set one field and read it back. Returns True when it stuck."""
    e = _jv_el(f["id"])
    if f["type"] == "radio":
        o = _jv_el(value)
        return bool(js("(()=>{const e=%s;if(!e)return false;if(!e.checked)e.click();return e.checked})()" % o))
    if f["type"] == "select":
        key = next((k for k, t in f.get("options") or [] if t == value), None)
        if key is None:
            return False
        r = js("""(()=>{const s=%s;if(!s)return null;const o=[...s.options].find(o=>o.value===%s);if(!o)return null;
          Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,o.value);
          s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));
          if(window.jQuery)jQuery(s).trigger('change');
          return s.value===o.value?o.text.replace(/\\*/g,' ').replace(/\\s+/g,' ').trim():null})()""" % (e, _jvjson.dumps(key)))
        wait(1.5 if jv_kind(f["label"]) == "address:country" else 0.3)
        return r == value
    got = set_value(e, value)
    js("(()=>{const e=%s;e.dispatchEvent(new Event('blur',{bubbles:true}))})()" % e)
    if f["type"] in ("text", "number") and jv_kind(f["label"]) == "salary":
        return _jvre.sub(r"\D", "", str(got or "")) == _jvre.sub(r"\D", "", value)
    return got == value


def jv_fill(job, today=None):
    """Fill what the answers cover on the current page. Returns (left, failed): [(field id, label, why)] for the user
    and [field id] whose value did not read back. Never submits, never clicks Next."""
    ctx = jv_context(job, today)
    todo, left = jv_plan(jv_fields(), ctx)
    failed = []
    for f, v in todo:
        if (f.get("value") or "") == v and f.get("set"):
            continue
        if not _jv_put(f, v):
            failed.append(f["id"])
    # State can be cleared by the Country change: read it back once more
    for f in jv_fields():
        if jv_kind(f["label"]) == "address:state" and f.get("required") and not f.get("set") and ctx["address"]:
            v, _ = _jv_answer(f, ctx)
            if v is None or not _jv_put(f, v):
                failed.append(f["id"])
            else:
                # the first plan ran before Country was set and left State "not in the list": it is set now
                left = [(g, why) for g, why in left if g["id"] != f["id"]]
    return [(f["id"], f["label"], why) for f, why in left], failed


def jv_log_page(job, source="jobvite"):
    """Record the current page's answers in the local answers log (what answers_sent.py --add records). Returns the
    number of answers logged."""
    import answers_log
    qa = jv_qa(jv_fields())
    if qa:
        answers_log.record(job, js("location.href"), qa, source=source)
    return len(qa)


def _jv_gate(job):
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
    return [jv_scrub(x) for x in fails]


def _hard_fails(fails):
    return [x for x in fails or [] if str(x).startswith(("GATE:", "RESUME:", "HOLD:"))]


def jv_next(job=None, force=False):
    """Page 1 -> page 2: run the gate on page 1 (refuse Next on any FAIL; its RESUME check covers the upload), log page
    1's answers, mark the pass, click Next. Returns (page, notes)."""
    s = jv_status()
    if not s["next"]:
        return jv_page(s), ["no Next button on this page"]
    if not s["resume"]:
        return jv_page(s), ["REFUSED: no resume attached on page 1 (STEP=fill RESUME=...)"]
    job = job or _jv_job(s["url"])
    fails = _jv_gate(job)
    if force and (not job or _hard_fails(fails)):
        return jv_page(s), ["REFUSED: FORCE never overrides: " + (" | ".join(_hard_fails(fails)) or "no job file")]
    if fails and not force:
        return jv_page(s), ["REFUSED: page-1 gate FAIL %d (fix the form, or the user decides)" % len(fails)] + \
            ["FAIL " + x for x in fails]
    logged = jv_log_page(job) if job else None
    js("window.__jvPage1At=Date.now()")
    b = "[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&/^Next/.test(b.innerText.trim()))"
    ok, pos = hit_test(b)
    if not ok:
        return jv_page(s), ["Next obstructed"]
    click_at_xy(pos["x"], pos["y"])
    for _ in range(10):
        wait(1)
        s = jv_status()
        if s["send"] and not s["next"]:
            js("window.__jvPage2At=Date.now()")
            break
    notes = ["page-1 gate PASS"] + list(s["errors"])
    if logged is None:
        notes.append("page 1 answers NOT logged: rerun with JOB=, or use answers_sent.py --add")
    else:
        notes.append("page 1 answers logged: %d" % logged)
    return jv_page(s), notes


def jv_submit(job=None, force=False):
    """Send Application, once: needs the page-1 gate pass from jv_next, a separate logged gate PASS on page 2, no
    unsolved CAPTCHA, and a fresh gate PASS on the live page right before the click (answers can change after a
    PASS). Returns the confirmation or the reason not."""
    s = jv_status()
    if jv_page(s) == "confirmed":
        return JV_CONFIRM_TEXT
    if not s["send"]:
        return "REFUSED: not on the Send Application page (STEP=next first)"
    job = job or _jv_job(s["url"])
    if not s["page2At"]:   # page 2 reached without STEP=next: a page-1 gate PASS must not count
        js("window.__jvPage2At=Date.now()")
        return "REFUSED: page 2 was reached outside STEP=next; run toolkit/run/gate.py on this page now, then submit"
    if not s.get("page1At") or s["page1At"] > s["page2At"]:   # FORCE too: STEP=next FORCE=1 sets it
        return "REFUSED: no page-1 gate pass in this tab (STEP=next runs it); go back to page 1, then STEP=next"
    since = s["page2At"] / 1000.0
    if not job or (not force and not jv_gate_ok(_jvlog.entries(job), s["url"], since)):
        return "REFUSED: run toolkit/run/gate.py on this page first (GATE PASS after reaching page 2)"
    if s.get("captcha") == 0:
        return "REFUSED: the user solves the CAPTCHA"
    # force: the user decided every FAIL left (as run/ashby.py FORCE=1); the gate still runs and its FAILs are reported
    fails = _jv_gate(job)
    if force and _hard_fails(fails):
        return "REFUSED: FORCE never overrides: " + " | ".join(_hard_fails(fails))
    if fails and not force:
        return "REFUSED: live gate FAIL %d: %s" % (len(fails), " | ".join(fails))
    _jvsubmit.guard(s["url"], job, tab=_jv_tab())   # hold mode: the user's approval for this job on this tab (run/approve.py)
    b = "[...document.querySelectorAll('button')].find(b=>b.getClientRects().length&&/^Send Application/.test(b.innerText.trim()))"
    ok, pos = hit_test(b)
    if not ok:
        return "REFUSED: Send Application obstructed"
    control_guard(b, strict=True)
    click_at_xy(pos["x"], pos["y"])
    for _ in range(25):
        wait(1)
        try:
            s = jv_status()
        except Exception:   # the old context can vanish mid-navigation
            continue
        if jv_confirmed(s["url"], s["text"]):
            return JV_CONFIRM_TEXT + " (" + s["url"].split("?")[0][-60:] + ")"
    return "No confirmation: " + (" | ".join(s["errors"]) if s and s.get("errors") else "check STEP=dump before retrying")
