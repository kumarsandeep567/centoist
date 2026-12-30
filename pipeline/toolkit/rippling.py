"""Rippling single-page applications. Map questions to IDs before answering because selections can replace labels. Leave consent and self-ratings for the user."""
from sensitive_fields import safe_fields
import profile as _profile
import json


def _tid(t):
    # issue #8: JSON-encode + CSS.escape data-testid in selector
    return "document.querySelector('[data-testid=\"'+CSS.escape(%s)+'\"]')" % json.dumps(t)


def rp_open(board, uuid):
    url = "https://ats.rippling.com/%s/jobs/%s/apply?jobBoardSlug=%s&jobId=%s&step=application" % (board, uuid, board, uuid)
    open_tab(url, "ats.rippling.com/%s" % board); wait(4); stub_dialogs()
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    return page_info()["url"]


def rp_resume(path, timeout=15):
    """Upload; Rippling parses name, email, phone, current company and types the city into Location."""
    upload(_tid("input-resume"), path)
    for _ in range(timeout):
        wait(1)
        if js("((e)=>e&&e.value)(%s)" % _tid("input-first_name")):
            break
    wait(3)
    return {k: js("((e)=>e?e.value:'-')(%s)" % _tid(k)) for k in
            ["input-first_name", "input-last_name", "input-email", "input-current_company", "input-phone_number", "input-undefined"]}


def rp_location():
    """The location typeahead needs a clicked suggestion so input-externalPlaceId is set."""
    pro = _profile.contact()
    typed, rx = pro["location_typed"], pro["location_rx"]
    loc = _tid("input-undefined")
    if js("((e)=>e?e.value:'')(%s)" % _tid("input-externalPlaceId")):
        return js("(%s).value" % loc)
    js("(%s).scrollIntoView({block:'center'})" % loc); click_expr(loc); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); type_text(typed); wait(2)
    o = "[...document.querySelectorAll('li[role=option]')].find(o=>o.getBoundingClientRect().width>0&&new RegExp(%s).test(o.innerText.trim()))" % json.dumps(rx)
    if js("!!(%s)" % o):
        click_expr(o); wait(1.5)
    return js("(%s).value" % loc), bool(js("((e)=>e?e.value:'')(%s)" % _tid("input-externalPlaceId")))


def rp_questions():
    """[(id, kind, question, value)] for comboboxes, custom text questions and textareas, in page order."""
    return js(safe_fields(r"""(()=>{const out=[];for(const e of document.querySelectorAll('[role=combobox],input[data-testid^="input-customQuestions"],textarea')){if(e.name==='g-recaptcha-response')continue;let p=e,q='';for(let k=0;k<8&&p;k++){p=p.parentElement;const t=(p&&p.innerText||'').trim();if(t.length>12){q=t.split('\n')[0];break}}const lb=e.getAttribute('aria-labelledby');if(lb){const l=document.getElementById(lb.split(' ')[0]);if(l)q=l.innerText.trim()}if(sensitive(e,q))continue;out.push([e.id||e.getAttribute('data-testid'),e.tagName==='DIV'?'select':(e.tagName==='TEXTAREA'?'textarea':(e.getAttribute('data-testid')==='input-select-search-input'?'search':'text')),q.slice(0,120),(e.tagName==='DIV'?e.innerText.trim():e.value).slice(0,60)])}return out})()"""))


def rp_select(field_id, rx):
    c = "document.getElementById(%s)" % json.dumps(field_id)
    js("(%s).scrollIntoView({block:'center'})" % c); wait(0.4); click_expr(c); wait(1.2)
    vis = "[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0)"
    o = "%s.find(o=>new RegExp(%s,'i').test(o.innerText.trim()))" % (vis, json.dumps(rx))
    if not js("!!(%s)" % o):
        opts = js("%s.map(o=>o.innerText.trim())" % vis)
        press_key("Escape"); return "NO OPTION %s in %s" % (rx, opts)
    click_expr(o); wait(0.8)
    return js("((e)=>e.tagName==='INPUT'?e.value:e.innerText.trim())(%s)" % c)


def rp_text(question_start, v):
    """Custom text question or textarea by the start of its question (ASCII prefix: a heredoc can mangle dashes)."""
    e = r"""[...document.querySelectorAll('input[data-testid^="input-customQuestions"],textarea')].find(e=>{let p=e;for(let k=0;k<8&&p;k++){p=p.parentElement;const t=(p&&p.innerText||'').trim();if(t.length>12)return t.startsWith(%s)}return false})""" % json.dumps(question_start)
    if not js("!!(%s)" % e):
        return "NO FIELD " + question_start
    js("(%s).scrollIntoView({block:'center'})" % e); type_into(e, v); wait(0.4)
    return js("(%s).value" % e)[:60]


def rp_race(want):
    """Race is the search input labelled 'Please identify your race' (the other search inputs are phone code / pronouns)."""
    r = r"""[...document.querySelectorAll('[data-testid=input-select-search-input]')].find(e=>{const l=document.getElementById(e.getAttribute('aria-labelledby')||'');return l&&/race/i.test(l.innerText)})"""
    if not js("!!(%s)" % r):
        return "NO RACE FIELD"
    js("(%s).scrollIntoView({block:'center'})" % r); click_expr(r); wait(0.4); type_text(want); wait(1.5)
    o = "[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim().startsWith(%s))" % json.dumps(want)
    if js("!!(%s)" % o):
        click_expr(o); wait(0.8)
    return js("(%s).value" % r)


def rp_unset():
    return js(safe_fields(r"""[...document.querySelectorAll('[aria-required=true],[required]')].filter(e=>e.getBoundingClientRect().width>0).filter(e=>!sensitive(e)).filter(e=>{const v=e.tagName==='INPUT'||e.tagName==='TEXTAREA'?e.value:e.innerText.trim();return !v||v==='Select'||v==='Select...'}).map(e=>e.id+' '+(e.getAttribute('data-testid')||''))"""))


def rp_apply(timeout=24):
    """Click Apply (the user has accepted the Terms); 'confirmed' | 'unset: [...]' | 'no_confirmation'."""
    left = rp_unset()
    if left:
        return "unset: %s" % left
    submit_button(r'^apply$', do=True)
    for _ in range(timeout // 2):
        wait(2)
        body = js("document.body.innerText") or ""
        if "successfully applied" in body:
            return "confirmed"
        req = js(r"""[...document.querySelectorAll('*')].filter(e=>e.children.length===0&&(e.innerText||'').trim()==='This field is required').map(e=>{let p=e,q='';for(let k=0;k<6&&p;k++){p=p.parentElement;const t=(p.innerText||'').trim();if(t.length>40){q=t.split('\n')[0];break}}return q.slice(0,100)})""")
        if req:
            return "required: %s" % req
    return "no_confirmation"
