# Wellfound application runner.
#   JOB=jobs/FILE.md STEP=open     the job's own tab (sub = wellfound.com/jobs/<id>), click Apply, dump the dialog
#   JOB=...          STEP=paste    put each Essay draft into the dialog box whose label matches its prompt; read back
#   JOB=...          STEP=read     the dialog: text, fields, each box's value (the user may have edited it)
#   JOB=...          STEP=send     [SAVE=WORK/answers.json] [FORCE=1]: the pre-submit gate (FORCE never over GATE /
#                                  RESUME / HOLD), the submit policy (settings "submit"; run/approve.py on this tab in hold mode),
#                                  save the boxes for cli/essay_save.py, click "Send application"; Wellfound then holds it ~5 minutes
#                                  ("will be sent in a few minutes", Undo) before it goes out
#   JOB=...          STEP=confirm  /jobs/applications in the job's tab: the company's row and status (Pending = sent)
#   PDF=<abs path>   STEP=resume   [FORCE=1]: upload that PDF as the PROFILE resume (Resume / CV page, own tab)
#
# Applications share a profile resume. Avoid replacing it while a send is pending.
# - After an upload Wellfound offers "Add these to your profile?" (items parsed from the resume). Never click it: the
#   profile is public to every recruiter, so that is the user's call.
# - The Apply button refuses while the profile has no Skills.
import os, json, time
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
_profile.wellfound_consent()
step = env("STEP", required=True)
PENDING = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "browser-harness", "wellfound-pending.json")
UNDO_S = 360

DIALOG = r"""(() => { const ds = [...document.querySelectorAll('[role=dialog], .ReactModal__Content')].filter(d => d.innerText.includes('YOUR APPLICATION') || d.querySelector('textarea')); return ds[ds.length-1] || null; })()"""
BOXES = safe_fields(r"""(() => { const r = %s; if (!r) return null; return [...r.querySelectorAll('textarea')].map(t => {
  let p = t, lab = ''; for (let k = 0; k < 6 && p && !lab; k++) { p = p.parentElement; const l = p && p.querySelector('label, h3, h4, [class*=question i]'); if (l && l.innerText.trim()) lab = l.innerText.trim(); }
  if(sensitive(t,lab))return null;
  return {name: t.name, label: lab, value: t.value, required: t.required}; }).filter(Boolean); })()""") % DIALOG


def pending():
    try:
        return json.load(open(PENDING, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def job_tab(j):
    import re as _r
    m = _r.search(r"wellfound\.com/jobs/(\d+)", j["url"] or "")
    if not m:
        raise SystemExit("not a wellfound.com/jobs/<id> url: %s" % j["url"])
    return "wellfound.com/jobs/" + m.group(1), "https://wellfound.com/jobs/" + j["url"].split("wellfound.com/jobs/", 1)[1].split("?")[0]


def open_dialog():
    if js("!!(%s)" % DIALOG):
        return "open"
    r = js(r"""(() => { const b = [...document.querySelectorAll('button')].find(b => /^apply$/i.test(b.innerText.trim())); if (!b) return 'no apply button'; b.scrollIntoView({block:'center'}); b.click(); return 'clicked'; })()""")
    wait(4)
    return r


def match(boxes, prompt):
    import difflib
    best = max(boxes, key=lambda b: difflib.SequenceMatcher(None, b["label"].lower(), prompt.lower()).ratio(), default=None)
    return best if best and difflib.SequenceMatcher(None, best["label"].lower(), prompt.lower()).ratio() > 0.6 else None


if step == "resume":
    pdf = env("PDF", required=True)
    recent = [p for p in pending() if time.time() - p["t"] < UNDO_S]
    if recent and env("FORCE") != "1":
        raise SystemExit("REFUSED: %s was sent %.0f s ago and leaves with the profile resume when its undo window ends; "
                         "wait %.0f s (STEP=confirm shows Pending once it is out)" % (recent[-1]["job"], time.time() - recent[-1]["t"], UNDO_S - (time.time() - recent[-1]["t"])))
    open_tab("https://wellfound.com/profile/edit/resume", "wellfound.com/profile/edit/resume")
    upload_file("input[type=file][accept*=pdf]", pdf); wait(8)
    t = js("document.body.innerText") or ""
    i = t.find("Upload your recent resume")
    print(t[i:i + 260] if i >= 0 else t[:400])
    if js("[...document.querySelectorAll('[role=dialog], .ReactModal__Content')].some(d => /Add these to your profile/i.test(d.innerText))"):
        print("NOTE: 'Add these to your profile?' modal is open; it is the user's call (never clicked)")
    raise SystemExit(0)

j = job(env("JOB", required=True))
sub, url = job_tab(j)

if step == "open":
    open_tab(url, sub)
    print(open_dialog())
    print(json.dumps({"boxes": js(BOXES), "text": (js("(%s||{}).innerText" % DIALOG) or "")[-600:]}, indent=1, ensure_ascii=False))

elif step == "paste":
    attach(sub)
    print(open_dialog())
    check_application_policy()
    drafts = jobfiles.essays(job_path(env("JOB")))
    boxes = js(BOXES) or []
    for prompt, body in drafts:
        b = match(boxes, prompt) or (boxes[0] if len(boxes) == 1 and len(drafts) == 1 else None)
        if not b:
            print("NO BOX for", prompt[:70], "| labels:", [x["label"][:50] for x in boxes]); continue
        # issue #8: JSON-encode and CSS.escape textarea name in selector
        js("""(() => { const e = document.querySelector('textarea[name="'+CSS.escape(%s)+'"]'); const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
          set.call(e, %s); e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); e.blur(); })()""" % (json.dumps(b["name"]), json.dumps(body)))
        wait(1)
        back = js("""document.querySelector('textarea[name="'+CSS.escape(%s)+'"]').value""" % json.dumps(b["name"]))
        leak = [w for w in ("Resume facts", "status:", "waiting for review", "###") if w in back]
        print("%s | READBACK EXACT: %s | paragraphs: %d | words: %d | leak: %s" % (prompt[:50], back == body, back.count("\n\n") + 1, len(back.split()), leak))

elif step == "read":
    attach(sub)
    print(json.dumps({"boxes": js(BOXES), "text": (js("(%s||{}).innerText" % DIALOG) or "NO DIALOG")[-900:],
                      "buttons": js("[...((%s)||document).querySelectorAll('button')].map(b => b.innerText.trim() + (b.disabled ? ' [disabled]' : '')).filter(Boolean)" % DIALOG)}, indent=1, ensure_ascii=False))

elif step == "send":
    attach(sub)
    path = run_job()   # one job for the gate and the submit guard
    load("gate")
    fails, warns = gate(path)
    if gate_blocks(fails):
        raise SystemExit("GATE FAIL %d: not sent (fix the form, or the user decides and FORCE=1; never over GATE / "
                         "RESUME / HOLD)" % len(fails))
    submit_guard(path)   # hold mode: the user's approval for this job and tab (run/approve.py); before SAVE, no side effect
    boxes = js(BOXES) or []
    if env("SAVE"):
        save_answers([{"prompt": b["label"], "answer": b["value"]} for b in boxes])
    r = js(r"""(() => { const d = %s; if (!d) return 'no dialog'; const b = [...d.querySelectorAll('button')].find(b => b.innerText.trim() === 'Send application');
      if (!b || b.disabled) return 'no enabled Send application'; b.click(); return 'clicked'; })()""" % DIALOG)
    print(r)
    if r == "clicked":
        wait(6)
        import re as _r
        t = js("document.body.innerText") or ""
        m = _r.search(r".{0,80}(will be sent in a few minutes|application (was )?sent|applied).{0,60}", t, _r.I)
        print(m.group(0).replace("\n", " ") if m else t[:300])
        os.makedirs(os.path.dirname(PENDING), exist_ok=True)
        json.dump([p for p in pending() if time.time() - p["t"] < 3600] + [{"job": os.path.basename(env("JOB")), "t": time.time()}],
                  open(PENDING, "w", encoding="utf-8"))
        print("undo window: about 5 minutes; STEP=confirm after it, and no STEP=resume until then")

elif step == "confirm":
    attach(sub)
    goto_url("https://wellfound.com/jobs/applications"); wait_for_load(); wait(4)
    t = js("document.body.innerText") or ""
    i = t.find(j["company"])
    print(page_info()["url"]); print(t[i:i + 160] if i >= 0 else "NOT LISTED: " + t[:600])

else:
    raise SystemExit("unknown STEP %s" % step)
