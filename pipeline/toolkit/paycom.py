"""Paycom applicant portal. Attach by portal ID. Recheck contact details and dates after resume parsing. Radio IDs can change on each click. Close blocking dialogs before adding history."""
from sensitive_fields import safe_fields
import json as _json

import profile as _profile

_SET = """((fid,v)=>{const e=document.getElementById(fid);if(!e)return 'NO';
  const P=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;e.focus();
  Object.getOwnPropertyDescriptor(P,'value').set.call(e,v);
  for(const t of ['input','change','blur'])e.dispatchEvent(new Event(t,{bubbles:true}));return e.value})"""
_SEL = """((fid,txt)=>{const s=document.getElementById(fid);if(!s)return 'NO';const o=[...s.options].find(o=>o.text.trim()===txt);
  if(!o)return 'no option: '+[...s.options].map(o=>o.text.trim()).slice(0,12).join('; ');
  s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));return s.selectedOptions[0].text})"""


def pc_set(values):
    return {k: js("(%s)(%s,%s)" % (_SET, _json.dumps(k), _json.dumps(v))) for k, v in values.items()}


def pc_select(values):
    return {k: js("(%s)(%s,%s)" % (_SEL, _json.dumps(k), _json.dumps(v))) for k, v in values.items()}


def pc_fix_personal():
    data = _profile.form_answers()
    addr = _profile.address(data)
    pro = data.get("profile", {})
    if not all(addr.get(k) for k in ("address1", "city", "zip", "state")):
        raise ValueError(f"Incomplete address in {_profile.FORM_ANSWERS}. Check CENTOIST_PROFILE.")
    fields = {"personal-information-legal-middle-name-field": pro.get("middle_name", ""),
              "personal-information-linked-in-profile-url-field": pro.get("linkedin", ""),
              "personal-information-street-address-field": addr["address1"],
              "personal-information-street-address-2-field": addr.get("address2", ""),
              "personal-information-city-field": addr["city"],
              "personal-information-zipcode-field": addr["zip"]}
    selects = {"personal-information-state-field": addr.get("state_name") or addr["state"]}
    if pro.get("phone_type"):
        selects["personal-information-primary-phone-type-field"] = pro["phone_type"]
    return pc_set(fields), pc_select(selects)


_RADIOS = "[...document.querySelectorAll('input[type=radio]')].filter(e=>e.getBoundingClientRect().width>0||e.offsetParent)"


def pc_screen(picks):
    """Yes/No knockout radios by group index in page order ({"0": "Yes", "3": "No"}); returns every group's state."""
    for g, ans in sorted(picks.items(), key=lambda x: int(x[0])):
        el = "(%s)[%d]" % (_RADIOS, 2 * int(g) + (0 if ans == "Yes" else 1))
        lab = js("(()=>{const e=%s;if(!e)return null;const l=document.querySelector('label[for=\"'+CSS.escape(e.id)+'\"]')||e.closest('label');"
                 "return l?l.innerText.trim():''})()" % el)
        if lab != ans:
            print("label mismatch at group", g, repr(lab), "want", ans)
            continue
        js("(%s).scrollIntoView({block:'center'})" % el)
        click_expr("(document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]'))||(%s)" % (el, el))
        wait(0.8)
    return js("(()=>{const r=%s;const out=[];for(let i=0;i+1<r.length;i+=2)out.push(r[i].checked?'Yes':r[i+1].checked?'No':'-');return out})()" % _RADIOS)


def pc_qradio(div_id, label):
    """A Questions-section radio inside #<div_id> (questions-NNNN-field) by its label text."""
    # issue #8: JSON-encode + CSS.escape div_id in selector
    r = ("[...document.querySelectorAll('#'+CSS.escape(%s)+' input[type=radio]')].find(i=>((document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]')||{}).innerText||'').trim()===%s)"
         % (_json.dumps(div_id), _json.dumps(label)))
    if not js("!!(%s)" % r):
        return "NO RADIO"
    js("(%s).scrollIntoView({block:'center'})" % r)
    js("(%s).click()" % r)
    wait(0.8)
    if not js("(%s).checked" % r):
        click_expr("(%s).parentElement" % r)
        wait(0.8)
    return js("[...document.querySelectorAll('#'+CSS.escape(%s)+' input[type=radio]')].map(i=>i.checked)" % _json.dumps(div_id))


def pc_dialogs():
    return js("[...document.querySelectorAll('[role=dialog]')].filter(e=>e.getBoundingClientRect().width>0).map(d=>d.innerText.slice(0,400))")


def pc_resume(path, autofill=True):
    """Upload to the first file input (Resume/CV); answer the 'New Resume/CV Uploaded' dialog (autofill or attach only)."""
    upload("document.querySelectorAll('input[type=file]')[0]", path)
    wait(8)
    want = "Yes, replace" if autofill else "No, only attach"
    if _dialog_click(want):
        wait(6)
    if not autofill:
        pc_close_start()
    t = js("document.body.innerText") or ""
    k = t.find("Resume/CV")
    return t[k:k + 120].replace("\n", " | ")


def _dialog_click(prefix):
    """Use a real mouse click on a visible dialog button matching the prefix."""
    b = ("[...document.querySelectorAll('[role=dialog] button')].filter(e=>e.getBoundingClientRect().width>0)"
         ".find(e=>(e.innerText||'').trim().startsWith(%s))" % _json.dumps(prefix))
    if not js("!!(%s)" % b):
        return False
    raw_click(b)
    wait(2.5)
    return True


def pc_close_start():
    """Close leftover 'New Resume/CV Uploaded' ('No, only attach') and 'Start Application' ('Apply Manually')
    dialogs without autofill. Returns the dialogs still open."""
    _dialog_click("No, only attach")
    _dialog_click("Apply Manually")
    return pc_dialogs()


def pc_add(section, n):
    """Make entry `n` exist: raw-click 'Add Employer' / 'Add Institution' until employment-employer-name-field-n /
    education-institution-name-field-n is on the page (open dialogs block it: pc_close_start first)."""
    fid = {"employment": "employment-employer-name-field-%d", "education": "education-institution-name-field-%d"}[section] % n
    label = {"employment": "Add Employer", "education": "Add Institution"}[section]
    # issue #8: JSON-encode label instead of interpolating into /.../
    b = "[...document.querySelectorAll('button')].find(b=>(b.innerText||'').includes(%s))" % _json.dumps(label)
    for _ in range(3):
        if js("!!document.getElementById(%s)" % _json.dumps(fid)):
            return True
        js("(%s).scrollIntoView({block:'center'})" % b); wait(0.5)
        raw_click(b); wait(2)
    return bool(js("!!document.getElementById(%s)" % _json.dumps(fid)))


def pc_radio_after(anchor_id, k, label):
    """The k-th Yes/No radio pair after element #anchor_id (education-state-field-N: 0 = Currently Enrolled,
    1 = Graduated; employment-employer-name-field-N: 0 = Current Employer). Returns the pair's checked states."""
    return js(r"""(()=>{const a=document.getElementById(%s);if(!a)return 'NO ANCHOR';
      const rs=[...document.querySelectorAll('input[type=radio]')].filter(r=>a.compareDocumentPosition(r)&Node.DOCUMENT_POSITION_FOLLOWING);
      const pair=rs.slice(2*%d,2*%d+2);const r=pair.find(r=>{const l=r.closest('label')||document.querySelector('label[for="'+CSS.escape(r.id)+'"]');return l&&l.innerText.trim()==%s});
      if(!r)return 'not found';r.click();if(!r.checked)(r.closest('label')||r.parentElement).click();return pair.map(x=>x.checked)})()"""
              % (_json.dumps(anchor_id), k, k, _json.dumps(label)))


def pc_idradio(field_id, label):
    """Yes/No radio inside #field_id (employment-current-employer-field-N, employment-can-contact-field-N) by its label;
    'NO FIELD' when the page has no such id. Returns the group's checked states."""
    return js(r"""((fid,lab)=>{const a=document.getElementById(fid);if(!a)return 'NO FIELD';
      const rs=a.matches('input[type=radio]')?[...document.getElementsByName(a.name)]:[...a.querySelectorAll('input[type=radio]')];
      const r=rs.find(r=>{const l=r.closest('label')||document.querySelector('label[for="'+CSS.escape(r.id)+'"]');return l&&l.innerText.trim()==lab});
      if(!r)return 'not found';r.click();if(!r.checked)(r.closest('label')||r.parentElement).click();return rs.map(x=>x.checked)})(%s,%s)"""
              % (_json.dumps(field_id), _json.dumps(label)))


def pc_duties(n, text):
    """Employment 'Job Duties' is a CKEditor (iframe), not a textarea: set it through CKEDITOR.instances. Instance
    names renumber when entries are added (editor1 became editor2), so find the one inside employment-job-duties-field-n."""
    return js(r"""(()=>{const k=Object.keys(window.CKEDITOR?CKEDITOR.instances:{}).find(k=>{let p=CKEDITOR.instances[k].element&&CKEDITOR.instances[k].element.$;
      while(p&&p.id!=='employment-job-duties-field-%d')p=p.parentElement;return !!p});if(!k)return 'NO EDITOR';
      const e=CKEDITOR.instances[k];e.setData(%s);e.fire('change');e.fire('blur');return k+' '+e.getData().length})()""" % (n, _json.dumps(text)))


def pc_country(fid, name):
    """uiLib country combo (#education-country-field-N / #employment-country-field-N): raw click, type, pick.
    The first try can land on the side nav's list; it retries once."""
    # issue #8: JSON-encode + CSS.escape fid in selector
    b = "document.querySelector('#'+CSS.escape(%s)+' button')" % _json.dumps(fid)
    opt = (r"""[...document.querySelectorAll('[role=option],li')].filter(o=>o.getBoundingClientRect().width>0)"""
           r""".find(o=>o.innerText.trim().startsWith(%s))""" % _json.dumps(name))
    for _ in range(2):
        js("(%s).scrollIntoView({block:'center'})" % b); wait(0.4)
        raw_click(b); wait(1)
        type_text(name); wait(1.2)
        if js("!!(%s)" % opt):
            raw_click(opt); wait(1)
            return js("document.getElementById(%s).innerText.replace(/\\s+/g,' ').replace(/^Country\\s*/,'').trim()" % _json.dumps(fid))
        press_key("Escape"); wait(0.5)
    return None


def pc_qselect(qid, option):
    """Dropdown question (#questions-NNNN-field-input, e.g. travel % 0/10/25/50/75/100): raw click, pick the option."""
    # issue #8: JSON-encode id in getElementById
    inp = "document.getElementById(%s)" % _json.dumps(str(qid) + "-input")
    opt = r"""[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim()==%s)""" % _json.dumps(option)
    for _ in range(2):
        if not js("!!(%s)" % opt):
            js("(%s).scrollIntoView({block:'center'})" % inp); wait(0.4); raw_click(inp); wait(1.2)
        if js("!!(%s)" % opt):
            js("(%s).scrollIntoView({block:'nearest'})" % opt); raw_click(opt); wait(1)
            return js("(%s).value" % inp)
    return "options: %s" % js(r"""[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())""")


_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]


def _mdy(month, year, day=None, last=False):
    import calendar
    m = _MONTHS.index(month.lower()) + 1
    d = day or (calendar.monthrange(int(year), m)[1] if last else 1)
    return "%02d" % m, "%02d" % int(d), str(year)


def pc_history(fa):
    """Education + employment from the profile form-answers.json (`fa`: its education[] / employment[] with city, state, zip,
    country, duties, start/end). Supervisor names stay blank (user). Returns a report."""
    out = []
    pc_close_start()
    for n, e in enumerate(fa.get("education", []), 1):
        if n > 1 and not pc_add("education", n):
            out.append("education %d: could not add" % n); continue
        v = {"education-institution-name-field-%d" % n: e["school"], "education-city-field-%d" % n: e.get("city", ""),
             "education-state-field-%d" % n: e.get("state", ""), "education-gpa-field-%d" % n: e.get("gpa", ""),
             "education-major-field-%d" % n: e.get("major") or (e.get("discipline") or [""])[0]}
        if _profile.omit_dates(e):   # settings.json omit_bachelor_dates
            e = {k: x for k, x in e.items() if k not in ("start_month", "start_year", "end_month", "end_year", "end_day")}
        if e.get("start_month"):
            v.update(zip(["education-start-date-field-%d-%s" % (n, k) for k in ("month", "day", "year")], _mdy(e["start_month"], e["start_year"])))
        if e.get("end_month"):
            v.update(zip(["education-end-date-field-%d-%s" % (n, k) for k in ("month", "day", "year")], _mdy(e["end_month"], e["end_year"], e.get("end_day"), last=True)))
        out.append(("education", n, pc_set({k: x for k, x in v.items() if x})))
        rank = _profile.degree_level(e.get("degree", ""))[0]
        deg = {4: "Doctorate", 3: "Masters", 2: "Bachelors", 1: "Associates"}.get(rank, "Other")
        out.append(pc_select({"education-institution-type-field-%d" % n: "Graduate School" if rank >= 3 else "University",
                              "education-degree-field-%d" % n: deg}))
        for index, key in enumerate(("enrolled", "graduated")):
            if key in e:
                out.append((key, pc_radio_after("education-state-field-%d" % n, index, "Yes" if e[key] else "No")))
        if e.get("country"):
            out.append(("country", pc_country("education-country-field-%d" % n, e["country"])))
    for n, j in enumerate(fa.get("employment", []), 1):
        if n > 1 and not pc_add("employment", n):
            out.append("employment %d: could not add" % n); continue
        v = {"employment-employer-name-field-%d" % n: j["company"], "employment-job-title-field-%d" % n: j["title"],
             "employment-city-field-%d" % n: j.get("city", ""), "employment-state-field-%d" % n: j.get("state", ""),
             "employment-zipcode-field-%d" % n: j.get("zip", "")}
        v.update(zip(["employment-start-date-field-%d-%s" % (n, k) for k in ("month", "day", "year")], _mdy(j["start_month"], j["start_year"])))
        if j.get("end_month"):
            v.update(zip(["employment-end-date-field-%d-%s" % (n, k) for k in ("month", "day", "year")], _mdy(j["end_month"], j["end_year"], last=True)))
        out.append(("employment", n, pc_set({k: x for k, x in v.items() if x})))
        cur_id = "employment-current-employer-field-%d" % n
        if js("!!document.getElementById(%s)" % _json.dumps(cur_id)):
            out.append(("current employer", pc_idradio(cur_id, "Yes" if j.get("current") else "No")))
        elif j.get("current"):
            out.append(("current", pc_radio_after("employment-employer-name-field-%d" % n, 0, "Yes")))
        if js("!!document.getElementById(%s)" % _json.dumps("employment-can-contact-field-%d" % n)):
            out.append(("can contact", n, "ASK: employer contact, user's call"))
        if j.get("duties"):
            out.append(("duties", pc_duties(n, j["duties"])))
        if j.get("country"):
            out.append(("country", pc_country("employment-country-field-%d" % n, j["country"])))
    return out


def pc_wotc_state():
    """The Tax Credit Questionnaire opt-in ('I would like to complete this questionnaire'): aria-checked. It came
    preselected on some forms. The user unticks it."""
    return js("(document.getElementById('CheckboxOuterID-tax-credit-opt-in-questionnaire')||{getAttribute(){return null}}).getAttribute('aria-checked')")


def pc_values(prefix):
    return js(safe_fields("[...document.querySelectorAll('input,select,textarea')].filter(e=>!sensitive(e)&&e.id&&e.id.startsWith(%s)&&e.getBoundingClientRect().width>0)"
              ".map(e=>e.id+'='+(e.tagName==='SELECT'?(e.selectedOptions[0]||{}).text:e.value))") % _json.dumps(prefix))


def pc_applied():
    """Check the application list or confirmation page for evidence of submission."""
    return js(r"""(()=>{const t=document.body.innerText||'';const m=t.match(/Applied \d{2}\/\d{2}\/\d{4}/)||t.match(/Application Submitted!/);return m?m[0]:null})()""")
