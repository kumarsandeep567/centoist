"""amazon.jobs application helpers. Leave sign-in, identity verification and acknowledgments to the user. Check the selected resume and all answers on repeat applications."""
from sensitive_fields import safe_fields
import json as _json

_LAB = r"""(e=>{const l=(e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]'))||e.closest('label');if(l&&l.innerText.trim())return l.innerText.trim();
  const a=e.getAttribute('aria-label');if(a)return a.trim();const f=e.closest('fieldset');const g=f&&f.querySelector('legend');if(g)return g.innerText.trim();
  let p=e;for(let i=0;i<6&&p;i++){p=p.parentElement;const q=p&&p.querySelector('label,legend');if(q&&q.innerText.trim().length>8)return q.innerText.trim()}return ''})"""
_VIS = "(e=>e.getBoundingClientRect().width>0)"


def amz_click(text, exact=True):
    """Scroll + click_at_xy on the visible button / link with this text (exact, or its start when exact=False). After
    the scroll, the control it resolves to goes through core.control_guard (strict, with the text when exact): a final
    one needs submit_guard, an unreadable one is refused."""
    cond = "(b.innerText||'').trim()===%s" % _json.dumps(text) if exact else "(b.innerText||'').trim().startsWith(%s)" % _json.dumps(text)
    b = "[...document.querySelectorAll('button,a,[role=button]')].find(b=>%s&&b.getBoundingClientRect().width>0)" % cond
    if not js("!!(%s)" % b):
        return False
    js("(%s).scrollIntoView({block:'center'})" % b); wait(0.5)
    control_guard(b, text if exact else None, strict=True)
    r = js("(()=>{const q=(%s).getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()" % b)
    click_at_xy(r["x"], r["y"]); wait(4)
    return True


def amz_step():
    """The step heading (the text just above 'Progress will be auto-saved'), or the url when it is not a form step."""
    t = js("document.body.innerText") or ""
    i = t.find("Progress will be auto-saved")
    if i < 0:
        return page_info()["url"]
    return [l for l in t[:i].split("\n") if l.strip()][-1].strip()


def amz_fields():
    """{'selects': [k, label, value, n options], 'radios': {name: [label, options, checked]}, 'texts': [k, label, value, maxlength]}"""
    return js(safe_fields(r"""(()=>{const L=%s,V=%s;
      const sel=[...document.querySelectorAll('select')].map((s,k)=>sensitive(s,L(s))?null:[k,L(s).slice(0,80),s.multiple?[...s.selectedOptions].map(o=>o.text.trim()).join(', '):((s.options[s.selectedIndex]||{}).text||'').trim(),s.options.length,V(s)||!!s.closest('.select2-container,span.select2')||s.classList.contains('select2-hidden-accessible')]);
      const rad={};[...document.querySelectorAll('input[type=radio]')].filter(V).forEach(i=>{if(sensitive(i,L(i)))return;const g=rad[i.name]||(rad[i.name]=[(()=>{const f=i.closest('fieldset');const l=f&&f.querySelector('legend');return (l?l.innerText:'').trim().slice(0,80)})(),[],null]);
        const t=((i.closest('label')||document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||{}).innerText||i.value||'').trim().slice(0,40);g[1].push(t);if(i.checked)g[2]=t});
      const txt=[...document.querySelectorAll('input[type=text],input:not([type]),input[type=date],textarea')].filter(V).map((e,k)=>sensitive(e,L(e))?null:[k,L(e).slice(0,80),e.value.slice(0,80),e.maxLength>0?e.maxLength:null]);
      return {selects:sel.filter(s=>s&&s[4]).map(s=>s.slice(0,4)),radios:rad,texts:txt.filter(Boolean)}})()""") % (_LAB, _VIS))


def _sel(key):
    if isinstance(key, int):
        return "[...document.querySelectorAll('select')][%d]" % key
    return "[...document.querySelectorAll('select')].find(s=>new RegExp(%s,'i').test(%s(s)))" % (_json.dumps(key), _LAB)


def amz_select(key, text, prefix=True):
    """A native select by index or label regex; option by text (prefix match by default: location options are long)."""
    s = _sel(key)
    return js(r"""(()=>{const s=%s;if(!s)return 'NO SELECT';const o=[...s.options].find(o=>%s);if(!o)return 'NO OPTION: '+[...s.options].map(o=>o.text.trim()).slice(0,10).join(' / ');
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,o.value);['input','change'].forEach(t=>s.dispatchEvent(new Event(t,{bubbles:true})));
      if(window.jQuery)jQuery(s).trigger('change');return s.options[s.selectedIndex].text.trim()})()"""
              % (s, ("o.text.trim().startsWith(%s)" if prefix else "o.text.trim()===%s") % _json.dumps(text)))


def amz_multi(key, texts):
    """A multi-select (area of specialization): set exactly these options. Reloads can add or drop picks: re-check."""
    s = _sel(key)
    return js(r"""(()=>{const s=%s;if(!s)return 'NO SELECT';const want=%s;[...s.options].forEach(o=>o.selected=want.some(w=>o.text.trim().startsWith(w)));
      ['input','change'].forEach(t=>s.dispatchEvent(new Event(t,{bubbles:true})));if(window.jQuery)jQuery(s).trigger('change');return [...s.selectedOptions].map(o=>o.text.trim())})()"""
              % (s, _json.dumps(texts)))


def amz_radio(name_prefix, label):
    """Radio by name prefix (REQUIRE_SPONSORSHIP, ...) and label prefix; a real click on its label, then element.click()."""
    lab = "((i)=>((i.closest('label')||document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]')||i.parentElement).innerText||i.value||'').trim())"
    r = "[...document.querySelectorAll('input[type=radio]')].find(i=>i.name.startsWith(%s)&&%s(i).startsWith(%s))" % (_json.dumps(name_prefix), lab, _json.dumps(label))
    if not js("!!(%s)" % r):
        return "NO RADIO"
    if not js("(%s).checked" % r):
        js("(%s).scrollIntoView({block:'center'})" % r); wait(0.3)
        q = js("(()=>{const e=(%s).closest('label')||(%s);const b=e.getBoundingClientRect();return {x:b.x+Math.min(12,b.width/2),y:b.y+b.height/2}})()" % (r, r))
        click_at_xy(q["x"], q["y"]); wait(0.8)
        if not js("(%s).checked" % r):
            js("(%s).click()" % r); wait(0.5)
    return js("(%s).checked" % r)


def _txt(key):
    base = "[...document.querySelectorAll('input[type=text],input:not([type]),input[type=date],textarea')].filter(e=>e.getBoundingClientRect().width>0)"
    if isinstance(key, int):
        return "(%s)[%d]" % (base, key)
    return "(%s).find(e=>new RegExp(%s,'i').test(%s(e)))" % (base, _json.dumps(key), _LAB)


def amz_text(key, value, limit=200):
    """A text box by index or label regex. Refuses values over the box's maxlength (or `limit`: some fields silently truncate text)."""
    e = _txt(key)
    ml = js("(%s).maxLength" % e)
    cap = ml if ml and ml > 0 else limit
    if len(value) > cap:
        raise ValueError("%d chars > %d for %r" % (len(value), cap, key))
    js("(%s).scrollIntoView({block:'center'})" % e)
    type_into(e, value); press_key("Tab"); wait(0.4)
    return js("(%s).value" % e)


def amz_date_keys(key, value):
    """YYYY-MM-DD boxes (first available start date): click, select-all, press each key, Tab."""
    e = _txt(key)
    js("(%s).scrollIntoView({block:'center'})" % e); click_expr(e); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace')
    for ch in value:
        press_key(ch); wait(0.06)
    press_key("Tab"); wait(0.6)
    return js("(%s).value" % e)


def amz_month(label_rx, year, mon):
    """YYYY-MM month picker (bootstrap datepicker in an aria-controls dialog): open it with a real click, step the
    year with '«' / '»' (element.click works inside), click the month ('Dec'). Typed text is discarded on blur."""
    e = "[...document.querySelectorAll('input[aria-controls]')].find(i=>new RegExp(%s,'i').test(i.getAttribute('aria-label')||''))" % _json.dumps(label_rx)
    if not js("!!(%s)" % e):
        return "NO PICKER"
    dlg = "document.getElementById((%s).getAttribute('aria-controls'))" % e
    if js("(%s).getAttribute('aria-expanded')" % e) != "true":
        js("(%s).scrollIntoView({block:'center'})" % e); wait(0.3)
        q = js("(()=>{const b=(%s).getBoundingClientRect();return {x:b.x+20,y:b.y+b.height/2}})()" % e)
        click_at_xy(q["x"], q["y"]); wait(1)
    leaf = "[...(%s).querySelectorAll('*')].find(x=>x.innerText&&x.innerText.trim()===%%s&&[...x.children].every(c=>c.innerText.trim()!==%%s)&&x.getBoundingClientRect().width>0)" % dlg
    for _ in range(12):
        shown = js("(()=>{const m=((%s).innerText||'').match(/\\b(19|20)\\d{2}\\b/);return m?+m[0]:null})()" % dlg)
        if shown is None or shown == year:
            break
        arrow = "«" if shown > year else "»"
        js("(%s).click()" % (leaf % (_json.dumps(arrow), _json.dumps(arrow)))); wait(0.8)
    js("(%s).click()" % (leaf % (_json.dumps(mon), _json.dumps(mon)))); wait(1)
    return js("(%s).value" % e), js("(%s).getAttribute('aria-invalid')" % e)


def amz_select2(idx, text):
    """The idx-th visible select2 search box (School name, First / Second major): open, type, click the option."""
    box = "[...document.querySelectorAll('.select2-selection')].filter(e=>e.getBoundingClientRect().width>0)[%d]" % idx
    if not js("!!(%s)" % box):
        return "NO SELECT2"
    js("(%s).scrollIntoView({block:'center'})" % box); wait(0.3)
    click_expr(box); wait(0.8)
    type_text(text); wait(1.5)
    opt = "[...document.querySelectorAll('.select2-results__option')].find(o=>o.innerText.trim().startsWith(%s))" % _json.dumps(text)
    if not js("!!(%s)" % opt):
        got = js("[...document.querySelectorAll('.select2-results__option')].map(o=>o.innerText.trim()).slice(0,8)")
        press_key("Escape")
        return "NO OPTION: %s" % got
    click_expr(opt); wait(1)
    return js("(%s).innerText.trim()" % box)


def amz_continue():
    """Blur the last field, click Continue / Save & continue, return the new step."""
    press_key("Tab"); wait(0.3)
    if not (amz_click("Save & continue") or amz_click("Continue") or amz_click("Skip & continue")):
        return "NO CONTINUE BUTTON"
    return amz_step()


def amz_step_expr(step_name):
    """The visible element whose text is step_name (a progress-list step, or whatever else carries that text)."""
    return ("[...document.querySelectorAll('a,button,li,span,div')].filter(x=>x.getBoundingClientRect().width>0&&x.children.length<=1"
            "&&(x.innerText||'').trim()===%s)[0]" % _json.dumps(step_name))


def amz_goto(step_name):
    """Click a step in the progress list (e.g. after a resume upload bounced the page back). The element it resolves to
    goes through core.control_guard: STEPNAME="Submit application" is the final click, not navigation."""
    e = amz_step_expr(step_name)
    if not js("!!(%s)" % e):
        return "NO STEP"
    js("(%s).scrollIntoView({block:'center'})" % e); wait(0.4)
    control_guard(e, step_name, strict=True)
    r = js("(()=>{const b=(%s).getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()" % e)
    click_at_xy(r["x"], r["y"]); wait(4)
    return amz_step()


def amz_review(n=12000):
    """Review & submit with every section expanded, as compact 'Q / answer' text."""
    js("[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='Show all answers').forEach(x=>x.click())")
    wait(2)
    t = js("document.body.innerText") or ""
    i = t.find("Review application and forms")
    if i < 0:
        return "NOT ON REVIEW (%s)" % amz_step()
    j = t.find("Submit application", i)
    seg = _re.sub(r"\n\s*\n+", "\n", t[i:j if j > 0 else None])
    return "\n".join(l for l in seg.split("\n") if l.strip() not in ("Edit", "A.", "Answer", "Show fewer answers", "Hide answers")
                     and not l.startswith("Question"))[:n]


def amz_replace_resume(pdf):
    """Review page: replace the account's last upload with this PDF; returns the resume line after."""
    upload("document.getElementById('document-replace-input')", pdf); wait(10)
    t = js("document.body.innerText") or ""
    i = t.find("Upload your resume")
    return t[i:i + 160].replace("\n", " | ") if i >= 0 else amz_step()


def amz_submit():
    """Submit application (real click), then the result: summary?result=success + the thank-you line."""
    if "Review application and forms" not in (js("document.body.innerText") or ""):
        return "NOT ON REVIEW"
    submit_guard()
    if not amz_click("Submit application"):
        return "NO SUBMIT BUTTON"
    wait(4)
    u = page_info()["url"]
    t = js("document.body.innerText") or ""
    hit = _re.findall(r"[^\n]*(?:Thank you for applying|has been submitted)[^\n]*", t)[:2]
    return {"url": u, "success": "result=success" in u, "text": hit}
