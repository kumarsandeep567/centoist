"""Microsoft careers (apply.careers.microsoft.com, Eightfold). Needs core.py. The user signs in / creates the
account. One long form: location, resume, contact, work authorization, self-ID, candidate questions,
job-specific questions, acknowledgments, "Submit application".

    load("eightfold"); attach("apply.careers.microsoft.com")
    print(ef_location(LOCATION_OPTION))
    print(ef_pick(QUESTION, PROFILE_ANSWER), ef_txt('Contact_Information_q_addressLine2', ADDRESS_LINE_2))
    ef_state(); submit_button(r'^Submit application$', do=False, raw=True)
    ef_search(0)                          # signed-in recommendations, 10 positions per page; ef_applied(pid) after submit

Comboboxes ignore click_at_xy and keyboard Enter on options: only raw CDP press/release (raw_click) on
the option <button> registers. Combobox ids (input-NN) are regenerated when sections re-render, so they are
looked up by question text every time. Location is a toggle multiselect: clicking a selected option
deselects it (and hides the work-authorization section).
"""

from sensitive_fields import safe_fields
EF_OPT = "[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0)"
EF_FIND = r"""(q=>{for(const e of document.querySelectorAll('main input[role=combobox]')){const lb=e.getAttribute('aria-labelledby');let t=lb?lb.split(' ').map(x=>document.getElementById(x)?.innerText||'').join(' '):'';
  if(!t.trim()){let p=e;for(let k=0;k<8;k++){p=p.parentElement;if(p.innerText.trim().length>8){t=p.innerText;break}}}
  if(t.includes(q))return e.id}return null})"""


def ef_id(q):
    return js("%s(%s)" % (EF_FIND, json.dumps(q)))


def ef_pick(q, want, typed=None, tries=2):
    for _ in range(tries):
        i = ef_id(q)
        if not i:
            return 'NO FIELD ' + q
        e = by_id(i)
        if js("(%s).value" % e) == want:
            return want
        press_key('Escape'); wait(0.3)
        raw_click(e); wait(1)
        if typed:
            js("(%s).select()" % e); type_text(typed); wait(1.5)
        o = "%s.find(o=>o.innerText.trim()===%s)" % (EF_OPT, json.dumps(want))
        if not js("!!(%s)" % o):
            got = js("%s.map(o=>o.innerText.trim())" % EF_OPT); press_key('Escape')
            return 'NO OPT %r in %s' % (want, got[:10])
        raw_click(o); wait(1.2)
        if js("(%s).value" % e) == want:
            press_key('Escape'); return want
    return js("(%s).value" % e)


def ef_location(want):
    i = ef_id('Where would you like to apply')
    raw_click(by_id(i)); wait(1.2)
    o = "%s.find(o=>o.innerText.trim()===%s)" % (EF_OPT, json.dumps(want))
    if js("!!(%s)" % o) and js("(%s).getAttribute('aria-selected')" % o) != 'true':
        raw_click(o); wait(1.5)
    sel = js("(%s)?.getAttribute('aria-selected')" % o)
    press_key('Escape'); wait(0.8)
    return sel


def ef_txt(id_, v):
    press_key('Escape'); wait(0.2)
    e = by_id(id_)
    if js("(%s).value" % e) != v:
        click_expr(e); wait(0.3); js("(%s).select()" % e); type_text(v); wait(0.5)
    return js("(%s).value" % e)


def ef_check(id_):
    """Radios/checkboxes (job-specific Yes, acknowledgments). Ask the user before legal acknowledgments."""
    e = by_id(id_)
    if not js("(%s).checked" % e):
        # issue #8: JSON-encode + CSS.escape id in selector
        lbl = "document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(id_)
        raw_click(lbl if js("!!(%s)" % lbl) else e); wait(1)
    return js("(%s).checked" % e)


def ef_state():
    print(js(safe_fields(r"""[...document.querySelectorAll('main input[role=combobox]')].map(e=>{const lb=e.getAttribute('aria-labelledby');let t=lb?lb.split(' ').map(x=>document.getElementById(x)?.innerText||'').join(' '):'';
      if(!t.trim()){let p=e;for(let k=0;k<8;k++){p=p.parentElement;if(p.innerText.trim().length>8){t=p.innerText;break}}}
      return sensitive(e,t)?null:t.replace(/\s+/g,' ').slice(0,60)+' = '+e.value}).filter(Boolean)""")))
    print(js(safe_fields("[...document.querySelectorAll('main input')].filter(e=>e.type!=='hidden'&&!sensitive(e)&&e.getAttribute('role')!=='combobox').map(e=>e.type+' '+e.id+' = '+(e.type==='checkbox'||e.type==='radio'?e.checked:e.value))")))
    print('missing location:', js("(document.querySelector('main').innerText.match(/Select at least one value/g)||[]).length"))


def ef_api(path, key='__ef'):
    """Read a careers JSON endpoint in the signed-in session."""
    js("window[%s]=null;fetch(%s,{credentials:'include'}).then(r=>r.json()).then(j=>window[%s]=j).catch(e=>window[%s]={error:String(e)})"
       % (json.dumps(key), json.dumps(path), json.dumps(key), json.dumps(key)))
    for _ in range(30):
        wait(0.5)
        r = js("window[%s]" % json.dumps(key))
        if r is not None:
            return r
    return {'error': 'timeout'}


def ef_search(start=0, location='United States', query=''):
    """Positions list for one page (10) of the signed-in, match-sorted search ('Strong match' first).
    Raises with the raw reply when it has no positions (signed out, or the endpoint changed)."""
    import urllib.parse
    j = ef_api("/api/pcsx/search?domain=microsoft.com&query=%s&location=%s&start=%d&sort_by=match&filter_include_remote=1"
               % (urllib.parse.quote(query), urllib.parse.quote(location), start))
    d = (j.get('data') or j) if isinstance(j, dict) else {}
    if 'positions' not in d:
        raise Exception('pcsx search: %s' % json.dumps(j)[:300])
    return d['positions']


def ef_applied(pid):
    """True once the position shows the user's application (positionUserActions.applyAction.status == 'applied').
    Check this before retrying a submission when the confirmation page is slow."""
    d = ef_api("/api/pcsx/position_details?position_id=%s&domain=microsoft.com" % pid)
    d = d.get('data', d) if isinstance(d, dict) else {}
    return ((d.get('positionUserActions') or {}).get('applyAction') or {}).get('status') == 'applied'


def ef_all_locations():
    """Multi-location roles: select every location (they share one work-authorization section). Clicking a
    selected option deselects it, so only unselected ones are clicked."""
    i = ef_id('Where would you like to apply')
    raw_click(by_id(i)); wait(1.2)
    for k in range(js("%s.length" % EF_OPT)):
        o = "%s[%d]" % (EF_OPT, k)
        if js("(%s).getAttribute('aria-selected')" % o) != 'true':
            raw_click(o); wait(1.2)
            if not js("%s.length" % EF_OPT):
                raw_click(by_id(ef_id('Where would you like to apply'))); wait(1.2)
    r = js("%s.map(o=>o.innerText.trim()+'|'+o.getAttribute('aria-selected'))" % EF_OPT)
    press_key('Escape'); wait(1)
    return r

def ef_kb_pick(labelled_by_part, want, tries=6):
    """Pick a combobox option by keyboard using aria-activedescendant."""
    el = ("[...document.querySelectorAll('main input[role=combobox]')].find(e=>(e.getAttribute('aria-labelledby')||'')"
          ".includes(%s))" % json.dumps(labelled_by_part))
    if js("(%s).value" % el) == want:
        return want
    press_key('Escape'); wait(0.4)
    js("(%s).scrollIntoView({block:'center'})" % el); wait(0.4)
    js("(%s).focus()" % el); wait(0.4)
    for _ in range(tries):
        press_key('ArrowDown'); wait(0.4)
        a = js("(e=>{const i=e.getAttribute('aria-activedescendant');const o=i&&document.getElementById(i);"
               "return o?o.innerText.trim():null})(%s)" % el)
        if a == want:
            press_key('Enter'); wait(1.2)
            break
    return js("(%s).value" % el)
