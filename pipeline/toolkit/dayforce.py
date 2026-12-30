"""Dayforce application helpers. Ant Design selects may require typing and Enter. The user handles sign-in and reCAPTCHA."""

DF_PREFIX = 'jobPostingApplication_personalInfo_'


def df_put(field, v, prefix=DF_PREFIX):
    e = by_id(prefix + field)
    require_public_field(e)
    if field_value(e) != v:
        type_into(e, v)
    return field_value(e)


def df_sel(field, typed, want, prefix=DF_PREFIX):
    e = by_id(prefix + field)
    click_expr(e); wait(1.5)
    if typed:
        type_text(typed); wait(2.5)
    # issue #8: JSON-encode + CSS.escape id in selector
    L = "document.querySelectorAll('#'+CSS.escape(%s)+' [role=option]')" % json.dumps(prefix + field + "_list")
    opts = js("[...%s].map(o=>o.getAttribute('title')||o.innerText.trim())" % L)
    if want not in opts:
        press_key('Escape'); return 'NO %r in %s' % (want, opts[:20])
    o = "[...%s].find(o=>(o.getAttribute('title')||o.innerText.trim())===%s)" % (L, json.dumps(want))
    js("(%s).scrollIntoView({block:'nearest',behavior:'instant'})" % o); wait(0.5)
    r = js("(()=>{const b=(%s).getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2,w:b.width}})()" % o)
    if r['w']:
        click_at_xy(r['x'], r['y']); wait(0.8)
    got = df_value(field, prefix)
    if got != want and typed:
        click_expr(e); wait(0.5); type_text(typed); wait(2); press_key('Enter'); wait(1)
        got = df_value(field, prefix)
    return got


def df_value(field, prefix=DF_PREFIX):
    return js("(()=>{const s=document.getElementById(%s).closest('.ant-select');return s?s.querySelector('.ant-select-selection-item')?.innerText||'':''})()" % json.dumps(prefix + field))



def df_text(id_, v):
    """Plain text input by id (personal info, workHistory_N_reasonForLeaving, ..._city): select-all, type, Tab."""
    e = by_id(id_)
    require_public_field(e)
    js("(%s).scrollIntoView({block:'center'})" % e); click_expr(e); wait(0.2)
    press_key('a', modifiers=2); press_key('Backspace'); type_text(v); wait(0.3); press_key('Tab'); wait(0.3)
    return field_value(e)


def df_date(id_, iso):
    """Native <input type=date> (education end date): typed keys do not stick; set the value and fire input/change."""
    e = by_id(id_)
    require_public_field(e)
    js("(()=>{const i=%s;Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,%s);"
       "i.dispatchEvent(new Event('input',{bubbles:true}));i.dispatchEvent(new Event('change',{bubbles:true}))})()" % (e, json.dumps(iso)))
    wait(0.5)
    return field_value(e)


def df_errors():
    return js("[...document.querySelectorAll('.ant-form-item-explain-error')].map(e=>e.innerText.trim()).filter(Boolean)")


def df_update_all(limit=10):
    """Click every open card's Update button, top first; stops when a click leaves a validation error.
    Returns (cards still open, errors)."""
    upd = "[...document.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()==='Update')"
    for _ in range(limit):
        n = js("%s.length" % upd)
        if not n:
            break
        js("%s[0].scrollIntoView({block:'center'})" % upd); wait(0.3); click_expr("%s[0]" % upd); wait(1.5)
        if df_errors() and js("%s.length" % upd) == n:
            break
    return js("%s.length" % upd), df_errors()


def _df_item(label_start):
    return ("[...document.querySelectorAll('.ant-form-item')].find(it=>((it.querySelector('label')||{}).innerText||'')"
            ".trim().startsWith(%s))" % json.dumps(label_start))


def df_q_text(label_start, v):
    """Questionnaire text answer by the start of its label."""
    e = "(%s).querySelector('input[type=text],textarea')" % _df_item(label_start)
    require_public_field(e)
    js("(%s).scrollIntoView({block:'center'})" % e); click_expr(e); wait(0.2)
    press_key('a', modifiers=2); press_key('Backspace'); type_text(v); wait(0.3); press_key('Tab'); wait(0.3)
    return field_value(e)


def df_q_radio(label_start, want):
    """Questionnaire Yes/No by the start of its label; returns the group's checked flags."""
    it = _df_item(label_start)
    r = "[...(%s).querySelectorAll('label')].find(l=>l.innerText.trim()===%s)" % (it, json.dumps(want))
    js("(%s).scrollIntoView({block:'center'})" % r); click_expr(r); wait(0.5)
    return js("[...(%s).querySelectorAll('input[type=radio]')].map(i=>i.checked)" % it)


def df_next(label="Next"):
    """Click the visible button with this exact text; click_expr classifies it (strict, with the label: "Submit" needs
    submit_guard, an unreadable control is refused)."""
    b = "[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&b.innerText.trim()===%s)" % json.dumps(label)
    click_expr(b, label, strict=True); wait(4)
    return df_errors()
