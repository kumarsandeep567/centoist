"""Phenom multi-step application helpers. Recheck the DOM after navigation because it can lag behind the URL. Never repeat a submit click."""

from sensitive_fields import safe_fields
PH_DUMP = safe_fields(r"""(()=>{const m=document.querySelector('main')||document.body;return [...m.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&!sensitive(e)&&e.getBoundingClientRect().width>0).map(e=>{let l=(e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]'));l=l?l.innerText:(e.closest('fieldset')?.querySelector('legend')?.innerText||e.getAttribute('aria-label')||e.placeholder||'');return e.tagName+'|'+e.type+'|'+e.id+'|'+l.replace(/\s+/g,' ').slice(0,120)+'|req='+(e.required||e.getAttribute('aria-required'))+'|'+(e.type==='checkbox'||e.type==='radio'?e.checked:(e.value||'')).toString().slice(0,50)+(e.tagName==='SELECT'?'|opts:'+[...e.options].map(o=>o.text).slice(0,15).join(';'):'')})})()""")


def ph_apply(url, job=None):
    """Open the posting's application link and save its sequence number for approval and job lookup."""
    from urllib.parse import parse_qs, urlencode, urlsplit
    open_tab(url, new=True)
    form = urlsplit(page_url())
    seq = parse_qs(form.query).get("jobSeqNo")
    if not seq or len(seq) != 1 or not form.path.rstrip("/").endswith("/apply"):
        raise SystemExit("REFUSED: verify the Phenom apply link and jobSeqNo after sign-in")
    record_form_url(form._replace(query=urlencode({"jobSeqNo": seq[0]}), fragment="").geturl(), job)


def ph_dump():
    print(page_info()['url'][-80:])
    for x in js(PH_DUMP):
        print(' ', x)
    print('dialogs', js("window.__dialogs__||[]"))


def ph_sel(id_, text, prefix=False):
    """Returns the option text; the select's displayed text can lag, so trust a re-dump."""
    return select_text(by_id(id_), text, prefix)


def ph_click(rx):
    """Click the first visible button matching rx; after the hit-test scroll, the button it resolves to goes through
    core.control_guard (strict: a final one needs submit_guard, an unreadable one is refused), whatever rx was."""
    b = "[...document.querySelectorAll('button')].find(b=>b.getBoundingClientRect().width>0&&new RegExp(%s,'i').test(b.innerText.trim()))" % json.dumps(rx)
    ok, r = hit_test(b)
    if not ok:
        raise Exception('button not under cursor: ' + rx)
    control_guard(b, strict=True)
    click_at_xy(r['x'], r['y'])


def ph_next():
    ph_click(r'^next$'); wait(10)
    ph_dump()
