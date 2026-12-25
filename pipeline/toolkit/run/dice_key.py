# Dice search uses an undocumented frontend key. Ask before using it.
# WRITE=1 browser-harness < toolkit/run/dice_key.py updates pipeline/.env.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
_profile.dice_consent()
open_tab("https://www.dice.com/jobs?q=software", "dice.com/jobs")
wait_for_load(); wait(4)
js(r"""(()=>{window.__dk=[];const f=window.fetch;window.fetch=function(u,o){try{const url=new URL(u instanceof Request?u.url:u,location.href);
  if(url.origin==='https://job-search-api.svc.dhigroupinc.com'){
  const h=new Headers(o?.headers||u.headers);
  const k=h.get('x-api-key');if(k)window.__dk.push(k)}}catch(e){};return f.apply(this,arguments)}})()""")
box = "[...document.querySelectorAll('input')].find(e=>e.getBoundingClientRect().width>0&&/job title|keyword/i.test((e.placeholder||'')+(e.getAttribute('aria-label')||'')))"
key = None
if js("!!(%s)" % box):
    click_expr(box); wait(0.5)
    for ch in "pyth":
        press_key(ch); wait(0.4)
    wait(3)
    keys = sorted(set(js("window.__dk") or []))
    key = keys[0] if len(keys) == 1 else None
    print("keys seen:", len(keys))
else:
    print("NO SEARCH BOX: dice.com changed its search page; capture x-api-key from a job-search-api request by hand")
close_work_tab()
if key and env("WRITE") == "1" and not any(c in key for c in "\r\n"):
    p = os.path.join(PIPELINE, ".env")
    lines = open(p, encoding="utf-8").read().splitlines() if os.path.exists(p) else []
    lines = [l for l in lines if not l.strip().startswith("DICE_API_KEY=")] + ["DICE_API_KEY=" + key]
    open(p, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("DICE_API_KEY updated in", p)
