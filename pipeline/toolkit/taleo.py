"""Taleo (<tenant>.taleo.net/careersection/...). Needs core.py. "Apply as Guest" needs no password. Every page
advances with [id$=saveContinueCmdBottom]; errors list at the top. Ids are shared across repeated blocks:
index querySelectorAll('[id$=...]')[n].

    load("taleo"); attach("taleo.net"); print(tpage()[:1500]); print(js(TDUMP)); print(tnext())
    t_open(careers_url, section)          # careers page -> Apply -> privacy "I Accept" (ats_terms consent) -> login / guest
    t_attach(pdf)                # Attachments: upload + Attach; 'overwrite?' when the profile has that filename
    t_mark_resume(filename)      # attach + mark only that file as Resume/CV
    t_questions(); t_radio(n, label); t_text("7-qt", v)   # Job Profile Questions (n = question index, 0-based)
    t_review(email)              # Review text + every place the email shows besides the Email Address row
    t_edit(n)                    # Review -> section n's Edit (0 Attachments, 1 About You, 2 Education, 3 Questions, 4 eSignature)
    t_submit()                   # after the user typed the eSignature and approved the read-back

The eSignature Full Name, the privacy page's terms if they are more than a privacy notice, and the "overwrite the
stored file?" answer are the user's. Browser autofill types the email into the attachment Comments box (on Attach)
and the certification Number/ID (on Save and Continue), so always grep the Review page (t_review) before t_submit.
"""
from sensitive_fields import safe_fields
import profile as _profile
import json as _tj
import re as _tre

TDUMP = safe_fields(r"""[...document.querySelectorAll('input,select,textarea')].filter(e=>e.getBoundingClientRect().width>0&&!['password','hidden','button','submit','file'].includes(e.type)&&e.id).map(e=>{const l=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');let lt=l?l.innerText:'';if(!lt){let p=e.parentElement;while(p&&!p.innerText.trim())p=p.parentElement;lt=p?p.innerText:''}if(sensitive(e,lt))return null;const v=e.tagName==='SELECT'?(e.options[e.selectedIndex]||{}).text:(e.type==='radio'||e.type==='checkbox'?e.checked:e.value);return e.tagName+'|'+e.type+'|'+e.id.split('-').slice(-2).join('-')+'|'+lt.trim().replace(/\s+/g,' ').slice(0,90)+'|'+String(v).slice(0,40)}).filter(Boolean)""")


def tpage():
    t = js("(document.querySelector('main')||document.body).innerText")
    i = t.find('Beginning of the main content'); j = t.find('Social Responsibility')
    return t[i+38:j]


def tflat(n=3000):
    """The page text on one line (tpage() keeps every select option on its own line)."""
    return _tre.sub(r"\s+", " ", tpage())[:n]


def terrors():
    return js("[...document.querySelectorAll('.errorMessage,.error,[class*=error]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.innerText.trim()).filter(Boolean).slice(0,6)")


def tnext():
    js("window.alert=m=>{};window.confirm=()=>true")
    click_expr("document.querySelector('[id$=saveContinueCmdBottom]')"); wait(10)
    js("window.alert=m=>{};window.confirm=()=>true")
    return terrors()


def tsel(suffix, text):
    # issue #8: JSON-encode + CSS.escape suffix and JSON-encode text instead of %r
    sel = "document.querySelector('select[id$=\"'+CSS.escape(%s)+'\"]')" % _tj.dumps(suffix)
    js("(()=>{const s=%s;const o=[...s.options].find(o=>o.text.trim()===%s);s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}))})()" % (sel, _tj.dumps(text))); wait(1.2)
    return js("(()=>{const s=%s;return s.options[s.selectedIndex].text})()" % sel)


def ttext(suffix, val):
    e = "document.querySelector('[id$=\"'+CSS.escape(%s)+'\"]')" % _tj.dumps(suffix)
    type_into(e, val)
    return js("(%s).value" % e)


t_text = ttext


def tlabel(suffix):
    """Full label text of the field whose id ends with `suffix` (TDUMP cuts labels at 90 characters)."""
    return js("(()=>{const e=document.querySelector('[id$=\"'+CSS.escape(%s)+'\"]');const l=e&&document.querySelector('label[for=\"'+CSS.escape(e.id)+'\"]');return l?l.innerText.replace(/\\s+/g,' ').trim():''})()" % _tj.dumps(suffix))


def t_open(careers_url, section):
    """Follow the external Apply link for the specified career section and wait for login or guest access."""
    open_tab(careers_url, careers_url.split("?")[0]); wait_for_load(); wait(3)
    body = js("document.body.innerText")
    if _tre.search(r"was moved, deleted or does not exist", body):
        return {"gone": careers_url}
    links = js("[...document.querySelectorAll('a')].filter(a=>/^apply$/i.test(a.innerText.trim())).map(a=>a.href)") or []
    apply = next((u for u in links if "/careersection/%s/" % section in u), None)
    if not apply:
        return {"error": "no Apply link", "url": page_info()["url"]}
    _check_site(apply)
    goto_url(apply); wait_for_load(); wait(4)
    btn = "document.querySelector('[id$=ContinueButton]')"
    if js("!!%s" % btn):
        if not _profile.ats_terms_consent():      # the privacy "I Accept" is an ATS terms consent: the user's call
            return {"apply": apply, "url": page_info()["url"], "privacy_accept": "left for the user (no ats_terms consent)"}
        click_expr(btn); wait(5); wait_for_load()
    u = page_info()["url"]
    guest = js("!!document.querySelector('[id$=login-guestapply]')")
    return {"apply": apply, "url": u, "login": "login.jsf" in u, "guest_button": guest}


def _att_rows():
    """[{i, name, resume, attach, rid, aid}] for the stored files on the Attachments page (rid / aid: the full ids of
    the Resume/CV and attach checkboxes)."""
    return js(r"""[...document.querySelectorAll('[id*="AttachedFilesBlock-"][id$=":resumeselectionid"]')].map(r=>{
      const tr=r.closest('tr');const aid=r.id.replace(/:resumeselectionid$/,':selectionid');const a=document.getElementById(aid);
      return {i:+r.id.match(/:(\d+):resumeselectionid$/)[1], name:(tr&&tr.innerText.match(/[\w .()-]+\.(pdf|docx?)/i)||[''])[0].trim(),
      resume:r.checked, attach:a?a.checked:null, rid:r.id, aid:aid}})""")


def _clear_comment():
    js("(()=>{const c=document.querySelector('[id$=AttachedFilesBlock-comment]');if(c){c.setAttribute('autocomplete','off');c.value=''}})()")


def t_attach(pdf):
    """Upload and attach the PDF, then return the attachment rows for review."""
    _clear_comment()
    upload_file('[id$="AttachedFilesBlock-uploadedFile"]', pdf); wait(2)
    _clear_comment()
    js("window.alert=m=>{};window.confirm=()=>true")
    click_expr("document.querySelector('[id$=AttachedFilesBlock-attachFileCommand]')"); wait(10); wait_for_load()
    _clear_comment()
    if js("!!document.querySelector('[id$=YesOverwriteFileCommand]')&&document.querySelector('[id$=YesOverwriteFileCommand]').offsetParent!==null"):
        return "overwrite?"
    return _att_rows()


def t_mark_resume(filename):
    """Tick 'attach' and 'Resume / CV' for `filename` only; untick both for every other stored file (old copies stay
    in the profile but are not sent). Returns the rows."""
    for r in _att_rows():
        want = r["name"] == filename
        for key in ("aid", "rid"):
            q = "document.getElementById(%s)" % _tj.dumps(r[key])
            if js("!!%s" % q) and js("%s.checked" % q) != want:
                click_expr(q); wait(1)
    _clear_comment()
    return [{k: r[k] for k in ("name", "resume", "attach")} for r in _att_rows()]


def t_questions():
    """[(n, question text, [options])] on Job Profile Questions; radios are '<n>-qr_...PossibleAnswer__N', text
    answers '<n>-qt'."""
    text = tflat(20000)
    qs = _tre.findall(r"(\d+)\. (.+?\(\w+\))", text)
    out = []
    for num, q in qs:
        n = int(num) - 1
        opts = js("[...document.querySelectorAll('input[type=radio],input[type=checkbox]')].filter(r=>new RegExp('(^|-)%d-qr').test(r.id)).map(r=>{const l=document.querySelector('label[for=\"'+CSS.escape(r.id)+'\"]');return l?l.innerText.trim():''})" % n)
        if not opts and js("!!document.querySelector('[id$=\"%d-qt\"]')" % n):
            opts = ["<text: %d-qt>" % n]
        out.append((n, q[:240], opts))
    return out


def t_radio(n, label):
    """Click the option of question n (0-based) whose label is exactly `label`; returns checked (or 'NONE')."""
    return js("""(()=>{const rs=[...document.querySelectorAll('input[type=radio],input[type=checkbox]')].filter(r=>new RegExp('(^|-)%d-qr').test(r.id));
      const r=rs.find(r=>{const l=document.querySelector('label[for="'+CSS.escape(r.id)+'"]');return l&&l.innerText.trim()===%s});
      if(!r)return 'NONE';if(!r.checked)r.click();return r.checked})()""" % (n, _tj.dumps(label)))


def t_review(email=None):
    """Review and Submit: (flat text, leaks). A leak is any place the email shows other than the 'Email Address' row
    and the comment of a stored attachment that is not sent ('No No' row)."""
    email = email or _profile.contact()["email"]
    text = tflat(40000)
    leaks = []
    for m in _tre.finditer(_tre.escape(email), text):
        before = text[max(0, m.start() - 120):m.start()]
        if before.rstrip().endswith("Email Address"):
            continue
        if _tre.search(r"No No [\w .()-]+\.(pdf|docx?) \d+/\d+/\d+ $", before):
            continue
        leaks.append(before[-80:])
    return text, leaks


def t_edit(n):
    """Review page -> Edit of section n; Save and Continue (tnext) returns to Review."""
    click_expr("document.querySelector('[id$=page_%d-genericPageSummary-editPageLink]')" % n); wait(8); wait_for_load()
    return tflat(80)


def t_clear(suffix):
    """Empty an autofilled text field (certification [id$=dv_cs_certification_numberId], attachment comment)."""
    e = "document.querySelector('[id$=\"'+CSS.escape(%s)+'\"]')" % _tj.dumps(suffix)
    js("(()=>{const e=%s;e.setAttribute('autocomplete','off');e.value='';e.dispatchEvent(new Event('change',{bubbles:true}))})()" % e)
    return js("(%s).value" % e)


def t_submit():
    """Review page Submit ([id$=ftf-submitCmdBottom]). Confirmation: 'Process completed. Thank you for your online
    job submission...'. Returns 'confirmed' or the page head."""
    submit_guard()
    js("window.alert=m=>{};window.confirm=()=>true")
    click_expr("document.querySelector('[id$=ftf-submitCmdBottom]')", strict=True); wait(12); wait_for_load()
    t = tflat(800)
    return "confirmed" if _tre.search(r"Process completed|Application complete|Thank you for your online job submission", t) else t
