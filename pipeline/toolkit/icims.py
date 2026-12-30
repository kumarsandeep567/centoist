"""iCIMS (careers-{co}.icims.com). Needs core.py. The form lives in a same-origin iframe; work through
contentDocument and add the iframe offset to click coordinates. Email gate + privacy consent (+ hCaptcha
on some tenants: user). Profile password: user. Sessions time out in ~10 minutes of waiting.

    load("icims"); attach("icims.com")
    ic_text('PortalProfileFields.Email', EMAIL); print(ic_sel('rcf0001', 'Yes'))

Selects with icimsdropdown-ajax=1 have no options until opened (ic_sel); plain native selects
(icimsdropdown-enabled=0) take set_value on the iframe element.
"""
import json as _icj
D = "document.querySelector('iframe').contentDocument"
def ic_center(expr):
    js("(()=>{const e=%s;e.scrollIntoView({block:'center',behavior:'instant'})})()" % expr); wait(0.5)
    return js("(()=>{const f=document.querySelector('iframe').getBoundingClientRect();const q=(%s).getBoundingClientRect();return {x:f.x+q.x+q.width/2,y:f.y+q.y+q.height/2,w:q.width}})()" % expr)
def ic_click(expr):
    """Click expr (an element in the form iframe); after the scroll, a final button-like control goes through
    core.control_guard (dropdowns, options and fields never do)."""
    r = ic_center(expr)
    control_guard(expr, strict=True)
    click_at_xy(r['x'], r['y']); wait(0.6)
def ic_sel(sid, text):
    # issue #8: JSON-encode ids and option text instead of %r
    sel = "%s.getElementById(%s)" % (D, _icj.dumps(sid))
    cur = js("(()=>{const s=%s;return (s.options[s.selectedIndex]||{}).text||''})()" % sel)
    if cur == text: return cur
    ic_click("%s.getElementById(%s)" % (D, _icj.dumps(sid + '_icimsDropdown'))); wait(1.5)
    li = "[...%s.querySelectorAll('li,[role=option]')].find(l=>l.getBoundingClientRect().width>0&&l.innerText.trim()===%s)" % (D, _icj.dumps(text))
    if not js("!!(%s)" % li):
        opts = js("[...%s.querySelectorAll('li,[role=option]')].filter(l=>l.getBoundingClientRect().width>0).map(l=>l.innerText.trim()).slice(0,20)" % D)
        press_key('Escape'); return 'NO %r in %s' % (text, opts)
    ic_click(li); wait(1)
    return js("(()=>{const s=%s;return (s.options[s.selectedIndex]||{}).text||''})()" % sel)
def ic_text(fid, v):
    # issue #8: JSON-encode fid and v instead of %r
    e = "%s.getElementById(%s)" % (D, _icj.dumps(fid))
    require_public_field(e)
    js(safe_fields("""(()=>{const e=%s;if(sensitive(e))return;e.value=%s;
        e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()""" % (e, _icj.dumps(v))))
    return field_value(e)
