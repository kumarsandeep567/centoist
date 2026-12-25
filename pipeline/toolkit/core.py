"""Shared browser helpers for Centoist form fills. Runs inside browser-harness (helpers like js, cdp,
click_at_xy, type_text, press_key are pre-imported there).

    T = "pipeline/toolkit"
    exec(open(T + "/core.py", encoding="utf-8").read())
    load("ashby")            # or greenhouse, workday, linkedin, phenom, eightfold, avature, ...
    attach("jobs.ashbyhq.com/acme")

Never dump or type into input[type=password]; every dump here filters them out.
"""
import json
import os
import sys
from urllib.parse import urlsplit
from pathlib import Path

TOOLKIT = os.path.abspath(T)
if TOOLKIT not in sys.path:
    sys.path.insert(0, TOOLKIT)
from sensitive_fields import safe_fields
import profile as _profile
import resume_archive as _ra

PIPELINE = str(_profile.PIPELINE)
REPO = str(_profile.ROOT)
resume_pdf = _profile.resume_pdf


def _log_resume(path):
    """Archive the exact resume file being uploaded (see resume_archive.py). Never breaks an upload."""
    try:
        ap = os.path.abspath(path or "")
        if path and (_profile.DRAFTS in Path(ap).parents or "reference" in os.path.basename(ap).lower()):
            return
        if path and (_profile.RESUMES in Path(ap).parents or "resume" in os.path.basename(path).lower()):
            r = _ra.log_upload(path, page_info().get("url", ""), os.environ.get("BU_NAME", "default"))
            print(f"resume archived: {r['file']}")
    except Exception as e:
        print("resume archive failed:", e)


def load(*names):
    """exec toolkit modules into the harness globals."""
    for n in names:
        exec(open(os.path.join(TOOLKIT, n + ".py"), encoding="utf-8").read(), globals())


def js_file(name):
    source = open(os.path.join(TOOLKIT, "js", name + ".js"), encoding="utf-8").read()
    if name in ("form_fields", "easy_apply_form", "ashby_checked"):
        # Bind the shared predicate before the reader maps controls to answers.
        first, marker, rest = source.partition("].map(i=>" if name == "ashby_checked" else "].filter(e=>e.type")
        if not marker:
            raise ValueError("Unknown form reader layout: " + name)
        guard = "!sensitive(e)" if name == "ashby_checked" else "!sensitive(e)&&!sensitive(e,lab(e))"
        return safe_fields(first + "].filter(e=>" + guard + ")" + marker[1:] + rest)
    return source


def stub_dialogs():
    # alert() in a background tab freezes it for good (claude-operations.md -> Browser, tabs, focus, parallel agents, and memory); re-run after navigation
    js("window.__dialogs__=window.__dialogs__||[];window.alert=m=>window.__dialogs__.push(String(m));"
       "window.confirm=m=>{window.__dialogs__.push(String(m));return true}")


# Tab ownership, so 2+ agents can share the job-search Edge. Each agent runs with its own BU_NAME (its own
# daemon); every tab it opens or attaches is recorded as its own, and the helpers below never pick, reuse or
# close a tab another agent owns. Tabs nobody claimed (user tabs, older holds) are free to claim.
OWNER = os.environ.get("BU_NAME", "default")
OWNERS_FILE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "browser-harness", "tab-owners.json")


def _owners(fn=None):
    """{targetId: owner}, pruned to open tabs; `fn(d)` edits it under a lock file shared by all agents."""
    import time
    lock = OWNERS_FILE + ".lock"
    os.makedirs(os.path.dirname(OWNERS_FILE), exist_ok=True)
    for _ in range(100):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > 10: os.remove(lock)  # left by a killed agent
            except OSError: pass
            time.sleep(0.1)
    else:
        raise Exception('tab-owners lock busy: ' + lock)
    try:
        try:
            with open(OWNERS_FILE, encoding="utf-8") as f: d = json.load(f)
        except (OSError, ValueError):
            d = {}
        live = {t['targetId'] for t in list_tabs()}
        d = {k: v for k, v in d.items() if k in live}
        if fn: fn(d)
        with open(OWNERS_FILE + ".tmp", "w", encoding="utf-8") as f: json.dump(d, f)
        os.replace(OWNERS_FILE + ".tmp", OWNERS_FILE)
        return d
    finally:
        try: os.remove(lock)
        except OSError: pass


def _claim(tid, take=False):
    """Record `tid` as this agent's tab. False if another agent owns it (unless take=True)."""
    ok = []
    def f(d):
        if take or d.get(tid, OWNER) == OWNER:
            d[tid] = OWNER; ok.append(1)
    _owners(f)
    return bool(ok)


def tabs(sub=None):
    """Tabs this agent may use (its own first, then unclaimed ones), optionally only urls containing `sub`."""
    own = _owners()
    t = [x for x in list_tabs() if own.get(x['targetId'], OWNER) == OWNER and (sub is None or sub in x['url'])]
    return sorted(t, key=lambda x: x['targetId'] not in own)


def _focus():
    cdp("Emulation.setFocusEmulationEnabled", enabled=True)
    stub_dialogs()


def _check_site(url):
    host = (urlsplit(url).hostname or "").rstrip(".")
    if host in ("linkedin.com", "lnkd.in") or host.endswith((".linkedin.com", ".lnkd.in")):
        _profile.linkedin_consent()
    if host == "wellfound.com" or host.endswith(".wellfound.com"):
        _profile.wellfound_consent()
    if host == "dice.com" or host.endswith(".dice.com") or host == "job-search-api.svc.dhigroupinc.com":
        _profile.dice_consent()


def attach(sub, take=False, first=False):
    """Attach by URL substring. Refuse ambiguous matches unless first=True. Use take=True for a handoff."""
    t = tabs(sub) or ([x for x in list_tabs() if sub in x['url']] if take else [])
    if not t:
        others = {v for k, v in _owners().items() if sub in next((x['url'] for x in list_tabs() if x['targetId'] == k), '')}
        raise Exception('no tab for %r%s' % (sub, ' (owned by %s; attach(sub, take=True) to take it)' % ', '.join(others) if others else ''))
    if len(t) > 1 and not first:
        own = _owners()
        exact = [x for x in t if x['url'] == sub]
        mine = [x for x in t if own.get(x['targetId']) == OWNER]
        pick = exact if len(exact) == 1 else mine if len(mine) == 1 else None
        if not pick:
            raise Exception('ambiguous: %d tabs match %r (%s); pass a longer substring, e.g. the job path, or first=True'
                            % (len(t), sub, ' | '.join(x['url'][:70] for x in t)))
        t = pick
    _check_site(t[0]['url'])
    _claim(t[0]['targetId'], take)
    switch_tab(t[0])
    _focus()


def open_tab(url, sub=None, new=False):
    """Open and claim a background tab. Use new=True to avoid navigating away from an existing application."""
    _check_site(url)
    sub = sub or url.split('/')[2]
    t = None if new else next((x for x in tabs(sub) if _claim(x['targetId'])), None)
    if t:
        _check_site(t["url"])
        switch_tab(t)
        if page_info()['url'] != url:
            goto_url(url)
    else:
        tid = cdp("Target.createTarget", url="about:blank", background=True)["targetId"]
        _claim(tid); switch_tab(tid); goto_url(url)
    wait_for_load(); wait(4)
    _focus()


def close_work_tab(sub=None):
    """Close this agent's tab containing `sub` (default: the current tab) after a submit or skip; never another
    agent's. Closing the last tab quits the dedicated Edge, so an about:blank tab is opened first when it is the only one left."""
    if sub:
        t = tabs(sub)
        if not t:
            return 'no tab of ours with ' + sub
        tid = t[0]['targetId']
    else:
        tid = current_tab()['targetId']
    if len(list_tabs()) == 1:
        new_tab("about:blank"); wait(1)
    close_tab(tid)
    _owners()
    return [x['url'][:60] for x in list_tabs()]


def center_of(expr):
    js("(()=>{const e=%s;e.scrollIntoView({block:'center',behavior:'instant'})})()" % expr); wait(0.4)
    return js("(()=>{const e=%s;const b=e.getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()" % expr)


def click_expr(expr):
    r = center_of(expr); click_at_xy(r['x'], r['y']); wait(0.4)


def raw_click(expr):
    """Explicit CDP press/release. Some React menus (some Eightfold tenants) ignore click_at_xy."""
    r = center_of(expr); wait(0.3); r = center_of(expr)
    cdp("Input.dispatchMouseEvent", type="mouseMoved", x=r['x'], y=r['y'])
    cdp("Input.dispatchMouseEvent", type="mousePressed", x=r['x'], y=r['y'], button="left", clickCount=1); wait(0.08)
    cdp("Input.dispatchMouseEvent", type="mouseReleased", x=r['x'], y=r['y'], button="left", clickCount=1)


def require_public_field(expr):
    if js(safe_fields("sensitive(%s)" % expr)):
        raise SystemExit("REFUSED: the user completes this sensitive field")


def field_value(expr):
    """Recheck at read time in case a form replaced the control."""
    return js(safe_fields("((e)=>sensitive(e)?null:e.value)(%s)" % expr))


def type_into(expr, text):
    """Real click + select-all + CDP insertText, then verify. The default for any text field."""
    require_public_field(expr)
    click_expr(expr); wait(0.2)
    press_key('a', modifiers=2); press_key('Backspace')
    type_text(text); wait(0.5)
    v = field_value(expr)
    if v != text:
        require_public_field(expr)
        js("""(()=>{const e=%s;const P=e instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(P,'value').set.call(e,'');e.dispatchEvent(new Event('input',{bubbles:true}))})()""" % expr)
        click_expr(expr); wait(0.3)
        type_text(text); wait(0.5)
        v = field_value(expr)
    if v != text:
        raise Exception('mismatch: %r' % (v or '')[:150])


def set_value(expr, v):
    """Native value setter + input/change. Fine for classic forms, native selects, date/month inputs;
    NOT registered by React state on Ashby/Greenhouse text fields (use type_into)."""
    return js(safe_fields("""(()=>{const e=%s;if(sensitive(e))return;const P=e instanceof HTMLSelectElement?HTMLSelectElement.prototype:e instanceof HTMLTextAreaElement?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(P,'value').set.call(e,%s);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return e.value})()""") % (expr, json.dumps(v)))


def select_text(expr, text, prefix=False):
    """Pick a native <select> option by visible text; also triggers jQuery/select2 listeners."""
    cond = "o.text.trim().startsWith(%s)" if prefix else "o.text.trim()===%s"
    return js("""(()=>{const s=%s;const o=[...s.options].find(o=>%s);if(!o)return 'NO OPT: '+[...s.options].map(o=>o.text.trim()).slice(0,12).join(' / ');
      Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype,'value').set.call(s,o.value);s.dispatchEvent(new Event('input',{bubbles:true}));s.dispatchEvent(new Event('change',{bubbles:true}));
      if(window.jQuery)jQuery(s).trigger('change');return o.text.trim()})()""" % (expr, cond % json.dumps(text)))


def set_date(expr, y, m, d):
    """Fill a date field through its widget and return '<kind> <value>'. jQuery UI datepicker (class
    hasDatepicker, JazzHR): free text like "As soon as possible" bounces the submit, so use setDate and hide the
    popup. Native <input type=date>: ISO value. Anything else returns 'widget? ...' (see claude-operations.md -> Filling inputs and date widgets)."""
    return js("""(()=>{const e=%s;
      if(window.jQuery&&jQuery.fn.datepicker&&jQuery(e).hasClass('hasDatepicker')){const $e=jQuery(e);$e.datepicker('setDate',new Date(%d,%d,%d));
        $e.trigger('change');jQuery('#ui-datepicker-div').hide();return 'jqui('+$e.datepicker('option','dateFormat')+') '+e.value}
      if(e.type==='date'){Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(e,%s);
        e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 'native '+e.value}
      return 'widget? type='+e.type+' class='+e.className})()""" % (expr, y, m - 1, d, json.dumps("%04d-%02d-%02d" % (y, m, d))))


def by_id(id_):
    return "document.getElementById(%s)" % json.dumps(id_)


def upload(expr, path=None, log=True):
    """Set a file input found by `expr` (works for hidden/shadow inputs when expr reaches them). log=False skips the
    resume archive copy (a file that must stay out of git)."""
    path = str(_profile.require(path or resume_pdf(os.environ.get("TRACK"))))
    oid = cdp("Runtime.evaluate", expression=expr, returnByValue=False)['result']['objectId']
    cdp("DOM.enable")
    cdp("DOM.setFileInputFiles", files=[path], objectId=oid)
    if log:
        _log_resume(path)


def upload_via_chooser(click_fn, path=None):
    """For widgets with no file input until clicked (LinkedIn Easy Apply)."""
    path = str(_profile.require(path or resume_pdf(os.environ.get("TRACK"))))
    cdp("Page.enable"); cdp("DOM.enable"); cdp("Page.setInterceptFileChooserDialog", enabled=True); drain_events()
    click_fn()
    node = None
    for _ in range(20):
        wait(0.5)
        for e in drain_events():
            if e.get('method') == 'Page.fileChooserOpened':
                node = e['params'].get('backendNodeId')
        if node:
            break
    cdp("Page.setInterceptFileChooserDialog", enabled=False)
    if not node:
        raise Exception('file chooser not opened')
    cdp("DOM.setFileInputFiles", files=[path], backendNodeId=node)
    _log_resume(path)


if "_bh_upload_file" not in globals():
    _bh_upload_file = upload_file


def upload_file(selector, path):
    """The harness upload_file, plus the resume archive log."""
    _bh_upload_file(selector, path)
    for p in [path] if isinstance(path, str) else list(path):
        _log_resume(p)


FIND_SHADOW_FILE = r"""(()=>{const out=[];(function w(r){r.querySelectorAll('input[type=file]').forEach(i=>out.push(i));r.querySelectorAll('*').forEach(e=>{if(e.shadowRoot)w(e.shadowRoot)})})(document);return out[0]})()"""


def button_expr(rx):
    return "[...document.querySelectorAll('button,input[type=submit],a')].filter(b=>b.getBoundingClientRect().width>0).find(b=>new RegExp(%s,'i').test((b.innerText||b.value||'').trim()))" % json.dumps(rx)


def hit_test(expr):
    r = center_of(expr); wait(0.6); r = center_of(expr)
    ok = js("(()=>{const b=%s;const h=document.elementFromPoint(%f,%f);return !!h&&(h===b||b.contains(h))})()" % (expr, r['x'], r['y']))
    return ok, r


def submit_button(rx=r'^submit( application)?$', do=False, raw=False):
    """Hit-test the submit button; click only when do=True. Read the confirmation yourself afterwards."""
    b = button_expr(rx)
    if not js("!!(%s)" % b):
        raise Exception('no button matching ' + rx)
    ok, r = hit_test(b)
    print('hit', ok)
    if ok and do:
        if raw:
            raw_click(b)
        else:
            click_at_xy(r['x'], r['y'])
    return ok


def dump_fields(root="document"):
    """Label/value of every visible input (passwords excluded)."""
    for f in js(js_file("form_fields").replace("__ROOT__", root)) or []:
        print('  ', f['tag'], f['type'], (f['id'] or f['name'])[:40], '|', f['label'][:110], '=', str(f['value'])[:60], '| req' if f['req'] else '')


_FORM_VALUES = (safe_fields("[...document.querySelectorAll('input:not([type=hidden]):not([type=password]):not([type=file]),textarea,select')]"
                ".filter(i=>!sensitive(i)).map(i=>[i.id||i.name, (i.type==='radio'||i.type==='checkbox')?(i.checked?'checked':''):i.value])"))


def form_values():
    """[(id or name, value)] for every field except passwords and file inputs; checkboxes/radios read 'checked'.
    Snapshot before and after a risky step (a resume re-upload can trigger an ATS autofill) and compare with
    form_diff; save it before a submit to keep the essays exactly as sent."""
    return [tuple(v) for v in js(_FORM_VALUES) or []]


def form_diff(before, after):
    """Fields whose value changed between two form_values() snapshots, as (key, old, new); [] if none."""
    a, b = dict(before), dict(after)
    return [(k, a.get(k), b.get(k)) for k in dict.fromkeys(list(a) + list(b)) if a.get(k) != b.get(k)]


def page_text(n=3000, start=None):
    t = js("(document.querySelector('main')||document.body).innerText")
    i = t.find(start) if start else 0
    return t[max(i, 0):max(i, 0) + n]
