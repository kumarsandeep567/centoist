"""ADP myjobs uses sdf-* web components with shadow DOM. Leave sign-in and signatures to the user. Next on the e-sign page can submit the application."""
import json
import re
from sensitive_fields import safe_fields
_SDF_BUTTON = """(()=>{const roots=[];(function w(r){roots.push(r);r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)w(e.shadowRoot)})})(document);
return roots.flatMap(r=>[...r.querySelectorAll('sdf-button,button')]).filter(e=>{const q=e.getBoundingClientRect();return q.width>0&&q.height>0}).find(e=>(e.innerText||e.textContent||'').trim()===%s)||null})()"""


def adp_esign_page():
    """The Electronic Signature step, where Next sends the application (the user signs it and clicks Next): the active
    heading / current step (aria-current) or a visible signature field says so, with word boundaries ("Product Design
    Engineer" is not it; a later "Electronic Signature" entry in the step list is not either). core.page_signals()."""
    return bool(page_signals().get("esign"))


def adp_final_guard(expr, label):
    """The shared final-action check (core.control_guard, strict, with the label) on the control about to be clicked.
    Next or Submit on the Electronic Signature step is the user's: refused outright, approval or not."""
    import submit_policy as _sp
    if str(label or "").strip().lower() in ("next", "submit") and adp_esign_page():
        if _sp.mode() == "hold-all":
            _sp._refuse_hold_all()
        raise _sp.Refused("SUBMIT HOLD: %s: the Electronic Signature step is the user's; they sign it and click "
                          "Next." % _sp.USER_STEP)
    control_guard(expr, label, strict=True)


def sdf_click(label):
    b = _SDF_BUTTON % json.dumps(label)
    if not js("!!(%s)" % b): raise Exception('no sdf button '+label)
    adp_final_guard(b, label)
    r=js("(()=>{const q=(%s).getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()" % b)
    click_at_xy(r['x'],r['y'])
def page_text():
    return js("document.body.innerText")
def field_after(label_text, tag='SDF-INPUT'):
    # first `tag` after the element whose own text nodes equal label_text (issue #8: json.dumps)
    return js("""(()=>{const all=[...document.querySelectorAll('*')];const own=e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim();const L=all.find(e=>own(e)===%s);if(!L)return -1;const i=all.indexOf(L);const f=all.slice(i).find(e=>e.tagName===%s);return f?[...document.querySelectorAll(%s)].indexOf(f):-1})()""" % (json.dumps(label_text), json.dumps(tag), json.dumps(tag.lower())))
def sdf_type(label_text, text):
    k=field_after(label_text)
    if k<0: raise Exception('no field '+label_text)
    if js(safe_fields("sensitive(document.querySelectorAll('sdf-input')[%d].shadowRoot.querySelector('input'),%s)" % (k, json.dumps(label_text)))):
        raise SystemExit("REFUSED: the user completes this field")
    js("document.querySelectorAll('sdf-input')[%d].scrollIntoView({block:'center',behavior:'instant'})" % k); wait(0.3)
    r=js("(()=>{const i=document.querySelectorAll('sdf-input')[%d].shadowRoot.querySelector('input');const q=i.getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()" % k)
    click_at_xy(r['x'],r['y']); wait(0.2); press_key('a', modifiers=2); press_key('Backspace'); type_text(text); press_key('Tab'); wait(0.4)
    return js("document.querySelectorAll('sdf-input')[%d].shadowRoot.querySelector('input').value" % k)
def sdf_select_open(label_text):
    k=field_after(label_text,'SDF-SELECT-SIMPLE')
    js("document.querySelectorAll('sdf-select-simple')[%d].scrollIntoView({block:'center',behavior:'instant'})" % k); wait(0.3)
    r=js("(()=>{const q=document.querySelectorAll('sdf-select-simple')[%d].getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()" % k)
    click_at_xy(r['x'],r['y']); wait(1)
    return k
def sdf_visible_options():
    return js("""(()=>{const roots=[];(function w(r){roots.push(r);r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)w(e.shadowRoot)})})(document);
return roots.flatMap(r=>[...r.querySelectorAll('[role=option],sdf-select-item,li')]).filter(e=>{const q=e.getBoundingClientRect();return q.width>0&&q.height>0}).map(e=>(e.innerText||e.textContent||'').trim()).filter(Boolean).slice(0,60)})()""")
def sdf_pick(text):
    # issue #8: JSON-encode text instead of %r
    r=js("""(()=>{const roots=[];(function w(r){roots.push(r);r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)w(e.shadowRoot)})})(document);
const o=roots.flatMap(r=>[...r.querySelectorAll('[role=option],sdf-select-item,li')]).filter(e=>{const q=e.getBoundingClientRect();return q.width>0&&q.height>0}).find(e=>(e.innerText||e.textContent||'').trim()===%s);if(!o)return null;o.scrollIntoView({block:'nearest',behavior:'instant'});const q=o.getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()""" % json.dumps(text))
    if not r: raise Exception('no option '+text)
    click_at_xy(r['x'],r['y']); wait(0.8)


ADP_LIB = safe_fields(r"""window.__adp={
 all:(root,sel)=>{const out=[];const walk=(r)=>{r.querySelectorAll(sel).forEach(e=>out.push(e));r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)walk(e.shadowRoot)})};walk(root);return out},
 grp:(n)=>window.__adp.all(document,'adp-form-group').find(g=>g.getAttribute('data-name')===n),
 inputs:(n)=>{const g=window.__adp.grp(n);return g?window.__adp.all(g,'input,textarea').filter(e=>!sensitive(e,g.innerText)):[]},
 text:(n,v)=>{const e=window.__adp.inputs(n).find(e=>(e.tagName==='INPUT'&&e.getAttribute('role')!=='combobox')||e.tagName==='TEXTAREA');if(!e)return 'NO';
   const P=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;e.focus();Object.getOwnPropertyDescriptor(P,'value').set.call(e,v);
   ['input','change'].forEach(t=>e.dispatchEvent(new Event(t,{bubbles:true,composed:true})));e.blur();e.dispatchEvent(new Event('blur',{bubbles:true,composed:true}));return e.value},
 trig:(n)=>{const g=window.__adp.grp(n);return g?window.__adp.all(g,'div[role=button]').find(e=>e.getBoundingClientRect().width>0):null},
 deep:(txt,sel)=>{let f=null;const walk=(r)=>{r.querySelectorAll(sel||'*').forEach(x=>{if(!f&&x.getBoundingClientRect().width>0&&(x.textContent||'').trim()===txt&&[...x.children].every(c=>(c.textContent||'').trim()!==txt))f=x});r.querySelectorAll('*').forEach(x=>{if(x.shadowRoot&&!f)walk(x.shadowRoot)})};walk(document);return f},
}""")


def adp_lib():
    js(ADP_LIB)


def adp_groups():
    adp_lib()
    return js(r"""window.__adp.all(document,'adp-form-group').filter(g=>g.getBoundingClientRect().width>0).map(g=>(g.getAttribute('data-name')||'')+' | '+(g.innerText||'').replace(/\s+/g,' ').trim().slice(0,70))""")


def adp_expand(label):
    """Click a collapsed accordion header ('Employer 2', 'Education 1') or any deep element by exact text."""
    adp_lib()
    e = "window.__adp.deep(%s)" % json.dumps(label)
    if not js("!!(%s)" % e):
        return False
    adp_final_guard(e, label)   # a deep "Submit" / e-sign "Next" is a final click, whatever the caller meant
    click_expr(e)
    wait(2)
    return True


def adp_text(group, value):
    adp_lib()
    return js("window.__adp.text(%s,%s)" % (json.dumps(group), json.dumps(value)))


def adp_shows(group):
    """The dropdown's displayed value (trigger text) or the text input's value."""
    adp_lib()
    return js("(()=>{const t=window.__adp.trig(%s);if(t)return (t.textContent||'').trim();const e=window.__adp.inputs(%s).find(e=>e.tagName==='TEXTAREA'||e.getAttribute('role')!=='combobox');return e?e.value:null})()"
              % (json.dumps(group), json.dumps(group)))


def adp_pick(group, text, filt=None, tries=2):
    """sdf-select in a form group: click its div[role=button], optionally type into the Filter box, click the option."""
    adp_lib()
    G = "window.__adp.grp(%s)" % json.dumps(group)
    for _ in range(tries):
        t = "window.__adp.trig(%s)" % json.dumps(group)
        if not js("!!(%s)" % t):
            return "NO TRIGGER (entry collapsed?)"
        js("(%s).scrollIntoView({block:'center'})" % t); wait(0.3)
        click_expr(t); wait(1.2)
        if filt:
            f = "window.__adp.all(%s,'input[role=combobox]').find(e=>e.getBoundingClientRect().width>0)" % G
            if js("!!(%s)" % f):
                click_expr(f); type_text(filt); wait(1.5)
        o = ("window.__adp.all(%s,'[role=option]').filter(o=>o.getBoundingClientRect().width>0).find(o=>(o.textContent||'').trim()===%s)"
             % (G, json.dumps(text)))
        if js("!!(%s)" % o):
            click_expr(o); wait(1)
        else:
            press_key("Escape"); wait(0.5)
        if adp_shows(group) == text:
            return text
    return "NOT SET; options: %s" % js("window.__adp.all(%s,'[role=option]').map(o=>(o.textContent||'').trim()).slice(0,20)" % G)


def adp_click(text):
    """Deep sdf-button / button by exact text (Next, Save, Previous); a final control (Submit, or Next on the e-sign
    page) goes through submit_guard() (adp_final_guard)."""
    adp_lib()
    e = "window.__adp.deep(%s,'sdf-button,button')" % json.dumps(text)
    if not js("!!(%s)" % e):
        return False
    adp_final_guard(e, text)
    click_expr(e)
    wait(5)
    return True


def adp_resume(path):
    """Documents step: 'upload Resume' opens a dialog whose input is #Select_a_file in a shadow root; then Save."""
    adp_lib()
    if not js("!!window.__adp.all(document,'input[type=file]#Select_a_file')[0]"):
        b = "window.__adp.deep('upload Resume')"
        if js("!!(%s)" % b):
            js("(%s).click()" % b); wait(3)
    f = "window.__adp.all(document,'input[type=file]#Select_a_file')[0]"
    if not js("!!(%s)" % f):
        return "no file input"
    upload(f, path)
    wait(3)
    adp_click("Save")
    t = js("document.body.innerText") or ""
    base = path.replace("\\", "/").rsplit("/", 1)[-1]
    return base if base in t else "NOT SHOWN: " + base


# --- ADP WOTC (tcs.adp.com/txcs-ui/taxcredits/?cc=<co>) ---------------------------------------------------------
# WOTC may request an SSN. Leave any remaining questions to the user.
def wotc_opt_out():
    """Opt out and return the remaining required fields for user review."""
    adp_lib()
    e = "window.__adp.deep('Opt Out')"
    if not js("!!(%s)" % e):
        return "no Opt Out"
    click_expr(e); wait(3)
    c = "window.__adp.all(document,'sdf-button').find(x=>x.getBoundingClientRect().width>0&&(x.textContent||'').trim()==='Opt out')"
    if js("!!(%s)" % c):
        click_expr(c); wait(4)
    t = js("document.body.innerText") or ""
    return [l for l in t.split("\n") if l.strip().endswith("*") or "Social Security" in l][:10]
