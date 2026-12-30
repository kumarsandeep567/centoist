"""ApplicantPro and isolved Talent Acquisition forms. Check any submission disclaimers before applying. Resume an interrupted application through My Account."""
from sensitive_fields import safe_fields
import json as _apj
import re as _apre

_VIS = "e.getBoundingClientRect().width>0"
_AP_ADDR_RX = _apre.compile(r"street|address|addr|zip|postal|city", _apre.I)


def _btn(rx):
    return "[...document.querySelectorAll('button,input[type=submit],a,[role=button]')].find(e=>%s&&new RegExp(%s,'i').test(((e.innerText||e.value||'')+'').trim()))" % (_VIS, _apj.dumps(rx))


def ap_click(rx):
    """Click the first visible button matching rx. click_expr classifies the element it resolves to (strict: not rx,
    and an unreadable control is refused), so ap_click("^Sub") reaching Submit needs submit_guard() like
    ap_submit()."""
    b = _btn(rx)
    if not js("!!(%s)" % b):
        return "NO BUTTON " + rx
    click_expr(b, strict=True); wait(5)
    return True


def ap_text(n=2500):
    return _apre.sub(r"\s+", " ", js("document.body.innerText") or "")[:n]


def ap_email_start(email):
    """Identity gate: Continue with email -> type it -> Continue -> 'Send verification code' (after the 'Almost There'
    terms notice; its 'I agree to receive text messages' box is optional and stays unticked)."""
    ap_click(r"^Continue with email"); wait(2)
    e = "document.querySelector('input[type=email]')"
    type_into(e, email)
    ap_click(r"^Continue$"); wait(2)
    if js("!!(%s)" % _btn(r"^Send verification code$")):
        ap_click(r"^Send verification code$")
    return "sent" if "We sent a 6-digit code" in ap_text(20000) else ap_text(600)


def ap_code(code):
    """Six one-character boxes: insertText leaves only the first digit, so clear from the last box, click the first
    and press each digit (focus auto-advances), then Verify."""
    B = "[...document.querySelectorAll('input[type=text]')].filter(e=>%s&&e.autocomplete==='off'&&e.maxLength===1)" % _VIS
    if js("%s.length" % B) != len(code):
        return "boxes: %s" % js("%s.length" % B)
    click_expr("%s[%d]" % (B, len(code) - 1)); wait(0.2)
    for _ in range(len(code) + 2):
        press_key("Backspace"); wait(0.1)
    click_expr("%s[0]" % B); wait(0.3)
    for d in code:
        press_key(d); wait(0.35)
    v = _btn(r"^Verify$")
    if js("(%s).disabled" % v):
        return "Verify disabled"
    click_expr(v); wait(8)
    return "verified" if "Email verified" in ap_text(20000) or "/apply/" in page_info()["url"] else ap_text(600)


_AP_STREET_RX = _apre.compile(r"\b\d{1,6}\s+(?:[A-Za-z0-9][\w.'-]*\s+){0,4}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|"
                              r"Drive|Ln|Lane|Way|Ct|Court|Pl|Place|Ter|Terrace|Pkwy|Parkway|Hwy|Highway|Cir|Circle|Sq|"
                              r"Square)\b\.?", _apre.I)
_AP_ZIP_RX = _apre.compile(r"\b\d{5}(?:-\d{4})?\b")


def _ap_mask(text, location=None):
    """Mask profile values and street / ZIP shapes before printing a review."""
    vals = []
    try:
        import profile as _profile
        e = _profile.address()
        vals = [str(e.get(k) or "") for k in ("address1", "address2", "csz", "zip")]
    except (OSError, ValueError):
        pass
    for v in sorted({v.strip() for v in vals if len(v.strip()) >= 3}, key=len, reverse=True):
        text = _apre.sub(_apre.escape(v), "[address]", text, flags=_apre.I)
    return _AP_ZIP_RX.sub("[zip]", _AP_STREET_RX.sub("[street]", text))


def ap_page(location=None):
    t = _ap_mask(ap_text(20000), location)
    i = t.find("Submit Application")
    rows = js(safe_fields("[...document.querySelectorAll('input,textarea,select')].filter(e=>(%s||e.type==='file')&&!sensitive(e)&&!/faq|refer/.test(e.id+e.name)).map(e=>[e.tagName,e.type,e.name||e.id,e.id+' '+e.name,e.type==='radio'||e.type==='checkbox'?e.checked:String(e.value).slice(0,30)])") % _VIS) or []
    fields = []
    for r in rows:
        tag, typ, name, ids, v = r
        if isinstance(v, bool):
            v = str(v).lower()
        elif _AP_ADDR_RX.search(str(ids)):
            v = "set" if str(v).strip() else ""
        fields.append("%s:%s:%s:%s" % (tag, typ, name, v))
    return t[i:i + 1500] if i >= 0 else t[:1500], fields


def ap_select(id_or_name, text):
    # issue #8: JSON-encode + CSS.escape name in selector
    q = _apj.dumps(str(id_or_name))
    s = "(document.getElementById(%s)||document.querySelector('[name=\"'+CSS.escape(%s)+'\"]'))" % (q, q)
    return select_text(s, text)


def ap_upload(paths):
    """Resume step: each file through input[name=resume] + 'Upload Files'. Returns the Submitted Documents text.
    Attach from final locations (the browser reads files at upload)."""
    for p in paths:
        upload_file("input[type=file][name=resume]", p); wait(3)
        ap_click(r"^Upload Files$"); wait(6); wait_for_load()
    t = ap_text(20000); i = t.find("Submitted Documents")
    return t[i:i + 400]


def ap_eeo(sex, ethnic, vet, disabled):
    """Fill only the voluntary disclosure options specified by the applicant."""
    out = {}
    for n, v in (("sex_type", sex), ("ethnic_type", ethnic), ("is_vet_2014", vet)):
        # issue #8: JSON-encode + CSS.escape name/value in selector
        q = "document.querySelector('input[name=\"'+CSS.escape(%s)+'\"][value=\"'+CSS.escape(%s)+'\"]')" % (_apj.dumps(n), _apj.dumps(str(v)))
        if js("!!(%s)" % q):
            js("(%s).scrollIntoView({block:'center'})" % q); click_expr(q); wait(0.4)
            out[n] = js("(%s).checked" % q)
    if js("!!document.querySelector('[name=is_disabled]')"):
        out["is_disabled"] = select_text("document.querySelector('[name=is_disabled]')", disabled)
    return out


def ap_source(kind="Other", source="Other", text="Online job board"):
    """How did you hear: source_type_id; 'Other' opens a second select source_id, then the source_other text
    (answers.md: LinkedIn only when found there, else Other)."""
    out = [select_text("document.querySelector('[name=source_type_id]')", kind)]; wait(1.5)
    if js("!!document.querySelector('[name=source_id]')"):
        out.append(select_text("document.querySelector('[name=source_id]')", source)); wait(1)
    if text and js("!!document.querySelector('[name=source_other]')"):
        try:
            type_into("document.querySelector('[name=source_other]')", text)
        except Exception:
            set_value("document.querySelector('[name=source_other]')", text)
        out.append(js("document.querySelector('[name=source_other]').value"))
    return out


def ap_next():
    """'Proceed to Next Step' (refuses the final 'Submit Application', which needs the user's go-ahead: ap_submit)."""
    r = ap_click(r"^Proceed to Next Step$")
    errs = _apre.findall(r"Error: [^.]+?(?= Back| If |$)", ap_text(20000))
    return r if not errs else errs[:4]


def ap_resume():
    """From My Account, follow the incomplete application's Continue link."""
    href = js("([...document.querySelectorAll('a')].find(a=>/^Continue$/.test(a.innerText.trim())&&/\\/apply\\//.test(a.href))||{}).href")
    if not href:
        return "no Continue link"
    _check_site(href)
    goto_url(href); wait_for_load(); wait(3)
    return page_info()["url"]


def ap_submit():
    """The final 'Submit Application' (after the user's read-back go-ahead). Confirmation: /apply/thanks.php."""
    submit_guard()
    ap_click(r"^Submit Application$"); wait(6)
    return "confirmed" if "thanks.php" in page_info()["url"] or "Application Complete" in ap_text(3000) else ap_text(500)
