"""Avature registration and application pages share a form. Leave passwords and signatures to the user. Recheck parsed education and duplicate skill entries."""


from sensitive_fields import safe_fields
def av_sel(id_, text, prefix=False):
    return select_text(by_id(id_), text, prefix)


def av_txt(id_, v):
    e = by_id(id_)
    if js("(%s).value" % e) != v:
        type_into(e, v)
    return js("(%s).value" % e)


def av_month(id_, v):
    """input[type=month|date]: 'YYYY-MM' / 'YYYY-MM-DD'; '' clears a parsed default."""
    return set_value(by_id(id_), v)


def av_select2(id_, query, want):
    """select2 single autocomplete bound to <select id>. Searches are fuzzy ('USD' matched crypto tokens),
    so match `want` exactly."""
    # issue #8: JSON-encode + CSS.escape class suffix in selector
    click_expr("document.querySelector('.'+CSS.escape(%s))" % json.dumps("select2Container" + str(id_))); wait(1)
    js("document.querySelector('.select2-search__field')?.focus()")
    press_key('a', modifiers=2); press_key('Backspace'); type_text(query); wait(3)
    o = "[...document.querySelectorAll('.select2-results__option')].find(o=>o.innerText.trim()===%s)" % json.dumps(want)
    if not js("!!(%s)" % o):
        got = js("[...document.querySelectorAll('.select2-results__option')].map(o=>o.innerText.trim()).slice(0,12)")
        press_key('Escape'); return 'NO %r in %s' % (want, got)
    click_expr(o); wait(1.5)
    return js("(%s).selectedOptions[0]?.text" % by_id(id_))


def av_choice(name, label):
    """Radio / checkbox in group `name` by its label text. Some Avature forms use a hidden twin input with the same
    name first, so querySelector(name) reads and clicks the wrong element; this skips type=hidden and clicks
    the label[for]. Ask the user before certifications / acknowledgments (auto mode blocks Claude ticking them;
    the user ticks, then av_checked() verifies)."""
    # issue #8: JSON-encode + CSS.escape input name in selector
    i = "[...document.querySelectorAll('input[name=\"'+CSS.escape(%s)+'\"]')].filter(e=>e.type!=='hidden').find(e=>{const l=document.querySelector('label[for=\"'+CSS.escape(e.id)+'\"]');return l&&l.innerText.trim()===%s})" % (json.dumps(name), json.dumps(label))
    if not js("!!(%s)" % i):
        return 'NO OPTION ' + label
    if not js("(%s).checked" % i):
        click_expr("document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % i); wait(0.6)
    return js("(%s).checked" % i)


def av_checked(name):
    """Labels of the checked, non-hidden inputs in group `name`."""
    return js(safe_fields("[...document.querySelectorAll('input[name=\"'+CSS.escape(%s)+'\"]')].filter(e=>e.type!=='hidden'&&!sensitive(e)&&e.checked).map(e=>(document.querySelector('label[for=\"'+CSS.escape(e.id)+'\"]')||{innerText:e.value}).innerText.trim())" % json.dumps(name)))


def av_add_row(block_index):
    """'Add Another' links are a.addDatasetRow in page order (work, education, languages)."""
    click_expr("[...document.querySelectorAll('a.addDatasetRow')][%d]" % block_index); wait(2)


def av_remove_skills(names):
    """Drop parsed skill pills (and duplicates) from the select2 multiselect field."""
    return js("""(()=>{const s=[...document.querySelectorAll('select[multiple]')][0];const junk=%s;let n=0;const seen=new Set();
      [...s.options].forEach(o=>{const t=o.text.trim();if(!o.selected)return;if(junk.includes(t)||seen.has(t)){o.selected=false;n++}else seen.add(t)});
      s.dispatchEvent(new Event('change',{bubbles:true}));if(window.jQuery)jQuery(s).trigger('change');return [n,[...s.selectedOptions].map(o=>o.text)]})()""" % json.dumps(names))


def av_dump():
    rows = js(safe_fields(r"""(()=>[...document.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&e.getBoundingClientRect().width>0).map(e=>{
     let lab='';const l=e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(l)lab=l.innerText;
     if(!lab){let p=e;for(let k=0;k<5&&!lab;k++){p=p.parentElement;const q=p&&p.querySelector('label');if(q)lab=q.innerText}}
     if(sensitive(e,lab))return null;
     const v=e.tagName==='SELECT'?[...e.selectedOptions].map(o=>o.text).join(','):(e.type==='checkbox'||e.type==='radio'?e.checked:e.value);
     return e.id+' | '+lab.replace(/\s+/g,' ').slice(0,60)+' = '+String(v).slice(0,60)}).filter(Boolean))()"""))
    for r in rows:
        print(' ', r)
