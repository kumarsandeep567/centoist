# Held-tab audit (pipe into browser-harness). Read-only: never fills, clicks or closes anything.
#   STEP=all (default)  every open tab that matches an active job file (url / apply_url id in the tab url)
#   SUB=<substring>     only that tab
# Per tab: blank required fields, radio groups with nothing picked, empty file inputs, an unexpected email address, and every
# essay box compared with the job file's draft (jobfiles.essays): 'exact', 'EDITED (ratio)', 'EMPTY (draft exists)',
# 'JAMMED' (paragraph breaks lost: '...to have.What made...'), 'LEAK' (reviewer notes).
import os
import difflib
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
import sys as _sys
if TOOLKIT not in _sys.path:
    _sys.path.insert(0, TOOLKIT)
import jobfiles

LEAK = r"facts used|waiting for review|STYLE\.md|\bpasted\b|canary|CLAUDE\.md|^Draft\b"
FIELDS = safe_fields(r"""(()=>{
 const vis=e=>{const r=e.getBoundingClientRect();return e.type==='file'||(r.width>0&&r.height>0)};
 const lab=e=>{let l=(e.labels&&e.labels[0])||document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(l)return (l.innerText||l.textContent||'').trim();
   const a=e.getAttribute('aria-label');if(a)return a;let p=e.parentElement;for(let k=0;k<6&&p;k++){const t=(p.innerText||'').trim();if(t.length>2)return t.split('\n')[0];p=p.parentElement}return e.name||e.id};
 const out={blank:[],radios:[],files:[],emails:[],areas:[]};const seen=new Set();
 for(const e of document.querySelectorAll('input,textarea,select')){
  if(e.type==='hidden'||e.type==='submit'||e.type==='button'||/recaptcha/.test(e.name||e.id)||!vis(e))continue;
  if(sensitive(e))continue;
  const label=lab(e)||'';if(sensitive(e,label))continue;
  const L=label.replace(/\s+/g,' ').slice(0,90);const req=e.required||e.getAttribute('aria-required')==='true'||/\*\s*$|✱/.test(L);
  if(e.type==='radio'||e.type==='checkbox'){if(!e.name||seen.has(e.name))continue;seen.add(e.name);
    const g=[...document.querySelectorAll('input[name="'+CSS.escape(e.name)+'"]')];if(req&&!g.some(x=>x.checked))out.radios.push(L);continue}
  if(e.type==='file'){out.files.push([L.slice(0,50),e.files&&e.files[0]?e.files[0].name:'']);continue}
  if(e.tagName==='TEXTAREA'){out.areas.push([L,e.value]);continue}
  const v=(e.tagName==='SELECT'?(e.selectedIndex>0?e.options[e.selectedIndex].text:''):e.value)||'';
  if(/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v))out.emails.push(v);
  if(req&&!v.trim()){const c=e.closest('[class*=select__control],[class*=container]');const sv=c&&c.querySelector('[class*=single-value],[class*=multi-value]');if(!sv)out.blank.push(L)}
 }
 out.yesno=[...document.querySelectorAll('[class*=_fieldEntry]')].filter(f=>f.querySelector('[class*=yesno]')&&!f.querySelector('[class*=yesno] button[class*=active]')&&/_required|required/.test(f.querySelector('label')?.className||'')).map(f=>f.querySelector('label').innerText.slice(0,80));
 out.chips=(document.body.innerText.match(/[^\n]*\.(pdf|docx?)\b[^\n]*/gi)||[]).slice(0,4);
 return JSON.stringify(out)})()""")


def ids(url):
    return [x for x in _re.findall(r"[0-9a-f]{8}-[0-9a-f-]{27}|(?<![\w])[A-Za-z0-9_-]{10,}|\d{6,}", url or "")
            if not _re.fullmatch(r"[a-z-]+", x)]


jobs = []
for p in jobfiles.paths(closed=False):
    fm = jobfiles.read(p)
    if fm.get("status") in ("ready_for_review", "ready_to_fill"):
        jobs.append((p, [i for u in (fm.get("url"), fm.get("apply_url")) for i in ids(u)]))

want = env("SUB")
email = _profile.contact()["email"].casefold()
for t in list_tabs():
    url = t.get("url") or ""
    if want and want not in url:
        continue
    match = [p for p, ks in jobs if any(k in url for k in ks)]
    if not match:
        if want:
            print("==", url[:110], "| no active job file matches")
        continue
    job = match[0]
    try:
        attach(url[:120], take=False)
    except Exception as ex:
        print("==", url[:110], "| attach failed:", ex); continue
    f = _json.loads(js(FIELDS) or "{}")
    print("==", os.path.basename(job), "|", url[:90])
    for k in ("blank", "radios", "yesno"):
        vals = [x for x in dict.fromkeys(f.get(k) or []) if x != "Select..."]
        if vals:
            print("   %-7s %s" % (k, vals))
    print("   files  ", f.get("files"), "| shown:", [c.strip()[:40] for c in f.get("chips", [])])
    bad = [e for e in f.get("emails", []) if email != e.casefold()]
    if bad:
        print("   EMAIL  ", bad)
    drafts = jobfiles.essays(job)
    for lab, v in f.get("areas", []):
        if len(v) < 1 and not drafts:
            continue
        d = next((b for pr, b in drafts if pr[:30].lower() in " ".join(lab.split()).lower()
                  or " ".join(lab.split()).lower()[:30] in pr.lower()), None)
        if not v.strip():
            state = "EMPTY (draft exists)" if d else "empty"
        elif _re.search(LEAK, v, _re.I | _re.M):
            state = "LEAK"
        elif _re.search(r"[a-z][.!?][A-Z]", v):
            state = "JAMMED"
        elif d is None:
            state = "no draft to compare"
        elif v == d:
            state = "exact"
        else:
            state = "EDITED (%.2f)" % difflib.SequenceMatcher(None, d, v).ratio()
        print("   essay   %-45s %5d chars  %s" % (lab[:45], len(v), state))
