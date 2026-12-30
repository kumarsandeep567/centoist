"""Jobvite Talemetry forms. Open the application iframe in its own tab. Check parsed dates and education. A blank page after submission may require reloading to see confirmation."""
from sensitive_fields import safe_fields
import json as _json
import re as _re


def tm_launch(wait_s=6):
    """On the careers posting tab: click the launchApplicantJob link and return the apply.talemetry.com iframe url."""
    js("(()=>{const a=[...document.querySelectorAll('a')].find(a=>/launchApplicantJob/.test(a.href));if(a)a.click()})()")
    for _ in range(wait_s):
        wait(1)
        u = js("([...document.querySelectorAll('iframe')].map(f=>f.src).find(s=>/apply\\.talemetry\\.com\\/application\\//.test(s))||'')")
        if u:
            return u
    return None


def tm_step():
    return js("(document.body.innerText.match(/STEP [0-9]+ OF [0-9]+/)||[''])[0]")


def tm_fields():
    """Visible fields: [tag:type, label, value, id-tail]."""
    return js(safe_fields(r"""[...document.querySelectorAll('input,select,textarea')].filter(e=>e.offsetParent&&e.type!='hidden').map(e=>{const l=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');
      if(sensitive(e,l?.textContent))return null;
      return [e.tagName+':'+e.type, l?l.textContent.trim().slice(0,70):'?', e.tagName=='SELECT'?((e.selectedOptions[0]||{}).text||''):(e.type=='radio'||e.type=='checkbox'?String(e.checked):e.value), e.id.slice(-24)]}).filter(Boolean)"""))


def _by_label(rx, tags):
    return ("[...document.querySelectorAll(%s)].filter(e=>e.offsetParent&&e.type!='radio'&&e.type!='checkbox')"
            ".find(e=>{const l=document.querySelector('label[for=\"'+CSS.escape(e.id)+'\"]');return l&&new RegExp(%s,'i').test(l.textContent)})"
            % (_json.dumps(tags), _json.dumps(rx)))


def tm_text(label_rx, value):
    e = _by_label(label_rx, "input,textarea")
    type_into(e, value)
    return field_value(e)


def tm_select(label_rx, text):
    r = select_text(_by_label(label_rx, "select"), text)
    wait(1.5)   # Country re-renders State
    return r


def tm_set(id_suffix, value):
    """A field by the end of its id (labels repeat across entries). Selects by option text ('' = blank option)."""
    ex = "[...document.querySelectorAll('input,select,textarea')].find(e=>e.offsetParent&&e.id.endsWith(%s))" % _json.dumps(id_suffix)
    if js("(%s).tagName" % ex) == "SELECT":
        if value:
            r = select_text(ex, value)
        else:
            r = js("(()=>{const s=%s;Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,s.options[0].value);"
                   "s.dispatchEvent(new Event('change',{bubbles:true}));return 'cleared'})()" % ex)
        wait(1)
        return r
    type_into(ex, value)
    return field_value(ex)


def tm_click(text, idx=0):
    """Real mouse click on the idx-th visible button / link whose text is `text` (case-insensitive: the UI uppercases).
    A final control (SUBMIT; raw_click classifies it, strict, with the text) and NEXT on the last or an unnumbered step
    (tm_final_next, and the shared classifier's step signal) go through submit_guard(); this covers tm_next() and
    direct calls."""
    if str(text).strip().upper() == "NEXT" and tm_final_next():
        submit_guard()
    b = tm_button(text, idx)
    if not js("!!(%s)" % b):
        return False
    js("(%s).scrollIntoView({block:'center'})" % b); wait(0.4)
    raw_click(b, text, strict=True); wait(3)
    return True


def tm_button(text, idx=0):
    """The expression tm_click clicks (run/talemetry.py classifies the same element)."""
    return ("[...document.querySelectorAll('button,a,[role=button]')].filter(b=>b.offsetParent&&b.textContent.trim().toUpperCase()==%s)[%d]"
            % (_json.dumps(str(text).upper()), idx))


def tm_final_next():
    """True when NEXT may send the application: the last step ("STEP N OF N") or a step the page does not number."""
    m = _re.fullmatch(r"STEP ([0-9]+) OF ([0-9]+)", tm_step() or "")
    return not m or not 0 < int(m[1]) < int(m[2])


def tm_next():
    """NEXT with a real mouse click (click_expr left the job-questions step in place with no error). Returns
    the new step, or the step plus any MUI error text when it did not move."""
    before = tm_step()
    tm_click("NEXT"); wait(3)
    after = tm_step()
    if after == before:
        return after, js(r"""[...document.querySelectorAll('.Mui-error,[aria-invalid=true]')].filter(e=>e.offsetParent).map(e=>e.textContent.trim().slice(0,80))""")
    return after


def tm_submit():
    """Click SUBMIT, then reload the application url: 'already been completed' means it went through. submit_guard()
    first, unconditionally: the send never depends on reading the control."""
    submit_guard()
    url = page_info()["url"]
    if not tm_click("SUBMIT"):
        return "NO SUBMIT BUTTON"
    wait(6)
    _check_site(url)
    goto_url(url); wait_for_load(); wait(4)
    t = js("document.body.innerText") or ""
    return "confirmed" if "already been completed" in t else "unclear: " + " ".join(t.split())[:200]
