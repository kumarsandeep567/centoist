"""LinkedIn: discovery (search cards, fetch JDs) and Easy Apply. Needs core.py. Parent agent only, serial,
5-10 s between navigations; stop on a login or checkpoint page.

Discovery (WORK is a scratch dir; outputs feed cli/scan_jds.py and cli/write_jobs.py):
    load("linkedin")
    search_cards([("software engineer", 0), ("software engineer", 25), ("AI engineer", 0)],
                 WORK + "/cards.json", known=known_ids(PIPELINE + "/jobs"))
    fetch_jds(["<job id>", ...], WORK + "/jds.json")

Easy Apply (modal is not role=dialog; ea_page() finds it and sets window.__dlg):
    ea_alive(["<job id>", ...])               # EASY / OFFSITE / CLOSED / APPLIED, before the batch
    ea_open("<job id>")                       # posting + modal; None if closed / already applied
    ea_click('Next'); ea_resume(resume_pdf(track))     # upload the job's track PDF and verify it is the checked one
    ea_walk([('Phone*', 'tel', PHONE), ('Question', 'radio', ANSWER)])   # 'REVIEW' | 'STOP' | 'ERR'
    ea_submit('<track>.pdf')         # checks the review page's resume, unticks Follow, submits, confirms
Radios: radio_q (fieldset / role=radio) or radio_aria (plain inputs with aria-label=question); ea_walk tries both.
"""
import datetime
import glob
import random
import re
import urllib.parse
import profile as _profile
import prompt_fence  # posting and modal text print in untrusted fences (#9)

US_GEO = "103644278"
SENIOR_T = re.compile(r"\b(senior|sr\.?|staff|principal|lead)\b", re.I)

# LinkedIn semantic search may ignore Boolean operators: separate plain queries, from settings.json "search_queries"
# (profile.search_queries()). li_queries() reads the setting at call time; LI_QUERIES is its value at import.
def li_queries():
    return _profile.search_queries()


LI_QUERIES = li_queries()


def known_ids(jobs_dir):
    ids = set()
    for p in glob.glob(os.path.join(jobs_dir, "**", "*.md"), recursive=True):
        ids |= set(re.findall(r'jobs/view/(\d+)', open(p, encoding="utf-8").read()))
    return ids


def search_cards(queries, out, known=(), window="r86400", geo=US_GEO, scrolls=8):
    """queries: [(keywords, start), ...]. window r86400 = 24h, r604800 = week. Appends to `out` (JSON map
    {job_id: {q, lines, seen_at}}); seen_at lets scripts/posted.py turn 'Posted N hours ago' into a timestamp."""
    _profile.linkedin_consent()
    found = {}
    if os.path.exists(out):
        found = json.load(open(out, encoding="utf-8"))
    cards_js = js_file("linkedin_cards")
    open_tab("about:blank", "linkedin.com")
    for q, start in queries:
        goto_url("https://www.linkedin.com/jobs/search/?keywords=%s&geoId=%s&f_TPR=%s&sortBy=DD&start=%d"
                 % (urllib.parse.quote(q), geo, window, start))
        wait_for_load(); wait(4)
        u = page_info()['url']
        if 'login' in u or 'checkpoint' in u:
            print('LOGIN WALL / CHECKPOINT', u); break
        for _ in range(scrolls):
            js("""(()=>{const c=document.querySelector('div[role=button][componentkey^="job-card-component-ref-"]');if(!c)return;let p=c.parentElement;while(p&&!(p.scrollHeight>p.clientHeight+50&&/auto|scroll/.test(getComputedStyle(p).overflowY)))p=p.parentElement;if(p)p.scrollTop+=1500;else window.scrollBy(0,1500)})()""")
            wait(1.2)
        cards = js(cards_js) or []
        seen_at = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        n = 0
        for c in cards:
            if c['id'] not in found and c['id'] not in known:
                found[c['id']] = dict(q=q, lines=c['lines'], seen_at=seen_at); n += 1
        total = js(r"(document.body.innerText.match(/([\d,]+\+?) results?\b/i)||[])[1]||''")
        senior = sum(1 for c in cards if SENIOR_T.search((c.get('lines') or [''])[0]))
        print('==', q, start, len(cards), 'new', n, '| results', total or '?', '| senior titles', senior, flush=True)
        json.dump(found, open(out, "w", encoding="utf-8"), indent=1)
        wait(random.uniform(4, 7))
    print('total', len(found))
    return found


def premium_applicants():
    """Read the detailed Premium applicant or click count below the posting, when available."""
    _profile.linkedin_consent()
    for _ in range(6):
        if js(r"""/See how you compare to others who|Candidates who clicked apply|Applicants\s*\n/i.test(document.body.innerText)"""):
            break
        js("window.scrollBy(0,900); document.querySelectorAll('*').forEach(e=>{if(e.scrollHeight>e.clientHeight+100&&/auto|scroll/.test(getComputedStyle(e).overflowY))e.scrollTop+=900})"); wait(0.8)
    t = js("document.body.innerText") or ""
    num = lambda s: int(s.replace(",", "")) if s else None
    # external apply: "Candidates who clicked apply | 400 | total | 2 | in the past day"
    m = re.search(r"(Candidates who clicked apply|Candidates who applied)\s*\n+\s*([\d,]+)\s*\n+\s*total(?:\s*\n+\s*([\d,]+)\s*\n+\s*in the past day)?", t, re.I)
    if m:
        return {"label": m.group(1), "total": num(m.group(2)), "day": num(m.group(3))}
    m = re.search(r"Applicants for this job\s*\n+\s*([\d,]+)\s*\n+\s*Applicants(?:\s*\n+\s*([\d,]+)\s*\n+\s*Applicants in the past day)?", t, re.I)
    if m:
        return {"label": "Applicants (Easy Apply)", "total": num(m.group(1)), "day": num(m.group(2))}
    return {}


def fetch_jds(ids, out):
    """Open each /jobs/view/{id}/ and save title, head, JD text and apply links to `out` (resumable).
    Signed out (title starts with an emoji, 'Join now / Sign in'), the guest page still has the JD in
    .show-more-less-html__markup but Apply opens a sign-in modal: entries get guest=True and no apply url."""
    _profile.linkedin_consent()
    res = {}
    if os.path.exists(out):
        res = json.load(open(out, encoding="utf-8"))
    for jid in ids:
        if jid in res and res[jid].get('jd'):
            continue
        try:
            goto_url("https://www.linkedin.com/jobs/view/%s/" % jid); wait_for_load(); wait(3)
            for _ in range(3):
                js("window.scrollBy(0,1200); document.querySelectorAll('*').forEach(e=>{if(e.scrollHeight>e.clientHeight+100&&/auto|scroll/.test(getComputedStyle(e).overflowY))e.scrollTop+=1200})"); wait(0.8)
            js(r"""(()=>{const h=[...document.querySelectorAll('h2,h3')].find(e=>/^about the job$/i.test(e.innerText.trim()));if(!h)return;
let p=h;while(p.parentElement&&p.innerText.trim().length<200)p=p.parentElement;
const m=[...p.querySelectorAll('button,span,a')].reverse().find(e=>/^(…|\.\.\.)?\s*(see )?more$/i.test(e.innerText.trim()));if(m)m.click()})()"""); wait(0.8)
            d = js(r"""(()=>{const id=location.pathname.match(/view\/(\d+)/)[1];
const h=[...document.querySelectorAll('h2,h3')].find(e=>/^about the job$/i.test(e.innerText.trim()));
let sec=h;while(sec&&sec.parentElement&&sec.innerText.trim().length<200)sec=sec.parentElement;
const about=document.querySelector('[data-testid="JobDetails_AboutTheJob_'+id+'"],[componentkey="JobDetails_AboutTheJob_'+id+'"]')||document.querySelector('.show-more-less-html__markup')||sec;
const guest=!!document.querySelector('.sign-up-modal__outlet');
const ap=[...document.querySelectorAll('a,button')].filter(e=>/apply/i.test((e.getAttribute('aria-label')||'')+' '+e.innerText)).map(e=>({t:e.innerText.trim().slice(0,40),aria:e.getAttribute('aria-label'),href:e.href||''}));
return {title:document.title, head:(document.querySelector('main')||document.body).innerText.slice(0,400), jd:about?about.innerText:'', ap, guest};})()""")
            d['seen_at'] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")   # head has "Posted / Reposted N ago"
            d['premium'] = premium_applicants()
            res[jid] = d
            # our status outside; the page title and apply-button label in a fence (#9)
            print(jid, len(d['jd']), 'SIGNED OUT (no apply link)' if d['guest'] else 'ok', flush=True)
            print(prompt_fence.fence("%s | %s" % (d['title'][:80], [a['aria'] for a in d['ap']][:1]), "POSTING"),
                  flush=True)
        except Exception as e:
            res[jid] = {'error': str(e)}; print(jid, 'ERR', e, flush=True)
        json.dump(res, open(out, "w", encoding="utf-8"), indent=1)
        wait(random.uniform(5, 8))
    return res


def apply_url(d):
    """Decode the off-site apply link (linkedin.com/safety/go/?url=...) or 'EASY' for Easy Apply."""
    for a in d.get('ap', []):
        h = a.get('href') or ''
        if 'safety/go' in h:
            return urllib.parse.parse_qs(urllib.parse.urlparse(h).query).get('url', [''])[0]
        if 'Easy Apply' in (a.get('aria') or ''):
            return 'EASY'
    return ''


# --- Easy Apply ---------------------------------------------------------------------------------------

def ea_page():
    _profile.linkedin_consent()
    r = js(js_file("easy_apply_form"))
    if 'err' in r:
        print(r); return r
    print('TEXT:', r['text'][:200].replace('\n', ' | '))
    for f in r['fields']:
        o = f.get('opts')
        print('  ', f['tag'], f['type'], f['id'], '|', f['label'][:110], '|', str(f['value'])[:60], '| req' if f['req'] else '', ('| opts: ' + '; '.join(o[:12])) if o and len(o) < 30 else '')
    print('  buttons:', r['buttons'])
    return r


def ea_click(label):
    """Click a modal button by text or aria-label (Next, Review, Submit application, Save). After the scroll, the
    button goes through core.control_guard (strict, with the label: Submit application needs submit_guard)."""
    _profile.linkedin_consent()
    b = "[...window.__dlg.querySelectorAll('button')].find(b=>(b.innerText.trim()||b.getAttribute('aria-label'))===" + json.dumps(label) + ")"
    r = js("(()=>{const b=" + b + ";if(!b)return null;b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()")
    if not r:
        raise Exception('no button ' + label)
    control_guard(b, label, strict=True)
    click_at_xy(r['x'], r['y']); wait(2.5)


UPLOAD_LABEL = re.compile(r"\b(upload|resume|r\u00e9sum\u00e9|cv|attach|browse|choose file)\b", re.I)


def ea_upload(label='Upload resume', path=None):
    """Open the resume file chooser and set the file. It clicks only an upload control: the label must name an upload
    (upload / resume / CV / attach / browse) and not be a final label, and the element must be a <label> for a file
    input or a button inside the dialog's upload area (one that sits next to an input[type=file])."""
    _profile.linkedin_consent()
    import submit_policy as _sp
    if not UPLOAD_LABEL.search(str(label or "")) or _sp.final_action({"label": label})[0]:
        raise SystemExit("REFUSED: ea_upload clicks only an upload control; %r is not one" % label)
    def click():
        r = js("(()=>{const ok=b=>{if(b.tagName==='LABEL')return !!(b.control&&b.control.type==='file')||!!b.querySelector('input[type=file]');let p=b;for(let k=0;k<4&&p;k++){p=p.parentElement;if(p&&p.querySelector('input[type=file]'))return true}return false};"
               "const b=[...document.querySelectorAll('button,label,[role=button]')].find(b=>b.getBoundingClientRect().width>0&&(b.innerText.trim()||b.getAttribute('aria-label'))===" + json.dumps(label) + "&&ok(b));if(!b)return null;b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()")
        if not r:
            raise Exception('no button ' + label)
        click_at_xy(r['x'], r['y'])
    upload_via_chooser(click, path)


def radio_q(q, ans):
    """Yes/No fieldsets have no question text inside; climb to the ancestor holding `q`. Ids regenerate."""
    _profile.linkedin_consent()
    grp = "[...document.querySelectorAll('fieldset')].filter(f=>f.getBoundingClientRect().width>0).find(f=>{let p=f;for(let k=0;k<5;k++){p=p.parentElement;if(p.querySelectorAll('fieldset').length>1)return false;if(p.innerText.includes(%s))return true}return false})" % json.dumps(q)
    e = "[...(%s).querySelectorAll('[role=radio]')].find(r=>r.innerText.trim()===%s)" % (grp, json.dumps(ans))
    if not js("!!(%s) && !!(%s)" % (grp, e)):   # the keyword matched other page text (work history), not a radio question
        return None
    if js("(%s).getAttribute('aria-checked')" % e) != 'true':
        click_expr(e); wait(0.5)
    return js("(%s).getAttribute('aria-checked')" % e)


def radio_aria(q, ans):
    """Select a plain radio by its aria-label question and option label."""
    _profile.linkedin_consent()
    pick = r"""[...window.__dlg.querySelectorAll('input[type=radio]')].filter(i=>(i.getAttribute('aria-label')||'').includes(%s))
      .find(i=>{let p=i.parentElement;while(p&&!p.innerText.trim())p=p.parentElement;return p&&p.innerText.trim()===%s})""" % (json.dumps(q), json.dumps(ans))
    if not js("!!(%s)" % pick):
        return None
    if not js("(%s).checked" % pick):
        lab = "document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % pick
        click_expr("(%s)||(%s)" % (lab, pick)); wait(0.5)
    return js("(%s).checked" % pick)


def sel_q(q, text):
    _profile.linkedin_consent()
    sid = js(r"""(()=>{const s=[...document.querySelectorAll('select')].find(s=>{const l=document.querySelector('label[for="'+CSS.escape(s.id)+'"]');return l&&l.innerText.includes(%s)});return s?s.id:null})()""" % json.dumps(q))
    if not sid:
        return 'NO SELECT ' + q
    return select_text(by_id(sid), text)


def text_lab(q, val):
    """Find text inputs by nearby question text when label associations are missing."""
    _profile.linkedin_consent()
    e = r"""[...document.querySelectorAll('input[type=text],textarea')].filter(i=>i.getBoundingClientRect().width>0).find(i=>{const q=%s;let p=i.parentElement;while(p&&!p.innerText.trim())p=p.parentElement;while(p&&!p.innerText.includes(q)&&p.parentElement&&p.parentElement.querySelectorAll('input[type=text],textarea,input[type=radio],select').length===1)p=p.parentElement;return p&&p.innerText.includes(q)})""" % json.dumps(q)
    type_into(e, val)
    return js("(%s).value" % e)[:60]


def ea_open(jid):
    """Open the posting and its Easy Apply modal. Returns ea_page(), or None when closed / already applied."""
    _profile.linkedin_consent()
    goto_url("https://www.linkedin.com/jobs/view/%s/" % jid); wait_for_load(); wait(4)
    t = js("document.body.innerText")
    if 'No longer accepting' in t or 'Not currently accepting applications' in t:
        print('CLOSED'); return None
    if 'Application submitted' in t or re.search(r'\bApplied (\d+|an?) (second|minute|hour|day|week|month)s? ago|\bApplied on\b', t[:3000]):
        print('ALREADY APPLIED?'); return None
    ok = js("(()=>{const b=document.querySelector('button[aria-label^=\"Easy Apply to\"],a[aria-label^=\"Easy Apply to\"]');if(!b)return false;b.click();return true})()")
    if not ok and 'You last modified this application' in t:
        ok = js("(()=>{const b=[...document.querySelectorAll('a,button')].find(b=>b.innerText.trim()==='Continue');if(!b)return false;b.click();return true})()")
        if ok:
            print('RESUMED DRAFT')
    if not ok:
        print('NO EASY APPLY BUTTON'); return None
    wait(3)
    return ea_page()


def ea_walk(known, resume=None):
    """Answer profile screening questions and supplied extras. Stop on unanswered fields, consent or review."""
    _profile.linkedin_consent()
    uploaded = False
    for _ in range(10):
        if "check_application_policy" in globals():
            check_application_policy()
        txt = js("window.__dlg.innerText")
        if resume and not uploaded and "Upload resume" in txt:
            print(' resume', ea_resume(resume)); uploaded = True
            txt = js("window.__dlg.innerText")
        if "Review your application" not in txt:
            import form_rules
            handled = set()
            # Resolve the full question, including negations, before any substring-based extras.
            for line in txt.splitlines():
                if not form_rules.profile_only(line):
                    continue
                handled.add(line)
                if not (form_rules.AUTH_RX.search(line) or form_rules.RESIDENCE_RX.search(line)):
                    continue
                ans = form_rules.profile_choice(line, _profile.form_answers())
                if not ans:
                    print("STOP: confirm with the user:", line[:120])
                    return "STOP"
                got = radio_q(line, ans)
                print(" set", line[:40], got if got is not None else radio_aria(line, ans))
            for q, kind, ans in known:
                if q not in txt:
                    continue
                line = next((l for l in txt.split("\n") if q in l), q)
                if line in handled or form_rules.profile_only(line):
                    continue
                handled.add(line)
                if kind == 'radio':
                    got = radio_q(q, ans)
                    print(' set', q[:40], got if got is not None else radio_aria(q, ans))
                elif kind == 'text':
                    print(' set', q[:40], text_lab(q, ans))
                elif kind == 'select':
                    print(' set', q[:40], sel_q(q, ans))
                elif kind == 'tel':
                    e = "window.__dlg.querySelector('input[type=tel]')"
                    if js("(%s)&&!(%s).value" % (e, e)):
                        type_into(e, ans)
        r = ea_page()
        empty = [f for f in r['fields'] if f['req'] and f['value'] in ('', None, 'Select an option')]
        unanswered = js("[...window.__dlg.querySelectorAll('fieldset')].filter(f=>f.getBoundingClientRect().width>0&&f.querySelector('[role=radio],input[type=radio]')&&!f.querySelector('[aria-checked=true],input:checked')).length")
        # plain radio groups (no fieldset / role=radio) by name; they were missed and the walk looped on Next
        unanswered += js("(()=>{const g={};[...window.__dlg.querySelectorAll('input[type=radio][name]')].filter(i=>!i.closest('fieldset')).forEach(i=>{g[i.name]=g[i.name]||i.checked});return Object.values(g).filter(v=>!v).length})()")
        consent = js("[...window.__dlg.querySelectorAll('fieldset')].filter(f=>f.getBoundingClientRect().width>0&&f.querySelector('input[type=checkbox]')&&/\\*|required/i.test((f.querySelector('legend,span')||f).innerText)&&!f.querySelector('input[type=checkbox]:checked')).map(f=>f.innerText.replace(/\\s+/g,' ').trim().slice(0,90))") or []
        if consent and not empty and not unanswered:
            print('STOP: required checkbox (user):', consent)
            print(prompt_fence.fence(js("window.__dlg.innerText.slice(0,1500)"), "PAGE"))
            return 'STOP'
        if empty or unanswered:
            print('STOP: empty', [f['label'][:80] for f in empty], 'unanswered radio groups', unanswered)
            print(prompt_fence.fence(js("window.__dlg.innerText.slice(0,3000)"), "PAGE"))
            return 'STOP'
        if 'Submit application' in r['buttons']:
            return 'REVIEW'
        ea_click('Review' if 'Review' in r['buttons'] else 'Next'); wait(1.5)
        err = js("[...window.__dlg.querySelectorAll('[role=alert],.artdeco-inline-feedback--error')].map(e=>e.innerText.trim()).filter(t=>t&&!/success/i.test(t))")
        if err:
            print('ERR', err); return 'ERR'
    return 'TOO MANY PAGES'


def ea_resume(path):
    """Upload the chosen resume and verify the selected radio. The last upload may be preselected."""
    _profile.linkedin_consent()
    name = os.path.basename(path)
    if 'Upload resume' not in js("window.__dlg.innerText"):
        raise Exception('not on the resume page')
    ea_upload('Upload resume', path); wait(5)
    r = ea_page()
    radios = [f for f in r['fields'] if f['type'] == 'radio']
    if radios and radios[0]['label'] == name and '[x]' not in str(radios[0]['value']):
        # issue #8: JSON-encode + CSS.escape id in selector
        lab = "document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(radios[0]['id'])
        click_expr(lab if js("!!(%s)" % lab) else by_id(radios[0]['id'])); wait(1)
        r = ea_page()
    got = [f['label'] for f in r['fields'] if f['type'] == 'radio' and '[x]' in str(f['value'])]
    if got != [name]:
        raise Exception('resume selection is %r, wanted %r' % (got, name))
    return got


def ea_alive(ids, gap=(5, 8)):
    """Check posting statuses serially without opening application dialogs."""
    _profile.linkedin_consent()
    out = {}
    for jid in ids:
        goto_url("https://www.linkedin.com/jobs/view/%s/" % jid); wait_for_load(); wait(4)
        u = page_info()["url"]
        if "/login" in u or "checkpoint" in u:
            print("LOGIN/CHECKPOINT: stop LinkedIn"); break
        t = js("document.body.innerText") or ""
        if 'No longer accepting' in t or 'Not currently accepting applications' in t:
            out[jid] = 'CLOSED'
        elif 'Application submitted' in t:
            out[jid] = 'APPLIED'
        elif js("!!document.querySelector('button[aria-label^=\"Easy Apply to\"],a[aria-label^=\"Easy Apply to\"]')"):
            out[jid] = 'EASY'
        else:
            out[jid] = 'OFFSITE'
        print(jid, out[jid])
        wait(random.uniform(*gap))
    return out


def ea_submit(expect=None):
    """On the review page: untick 'Follow <company>' (the last checkbox; its label has no stable text match),
    click Submit application, and confirm. Returns True only when 'Application submitted' shows.
    expect = the resume filename that must show in the review page's Resume block (e.g. '<track>.pdf');
    it refuses to submit otherwise. Hold mode: refuses without the user's approval (submit_guard)."""
    _profile.linkedin_consent()
    submit_guard()
    ea_page()
    t = js("window.__dlg.innerText")
    btns = js("[...window.__dlg.querySelectorAll('button')].map(b=>b.innerText.trim())") or []
    if 'Review your application' in t:
        if expect and expect not in t.split('Resume\nEdit', 1)[-1][:400]:
            raise Exception('review page does not show resume %s' % expect)
    elif 'Submit application' in btns and 'Next' not in btns and 'Review' not in btns:
        picked = js(r"""(()=>{const n=i=>i.getAttribute('aria-label')||((document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||{}).innerText||'');const r=[...window.__dlg.querySelectorAll('input[type=radio]')].find(i=>i.checked&&/\.pdf/i.test(n(i)));return r?n(r).trim():null})()""")
        if expect and expect not in (picked or ""):
            raise Exception('single-page form has resume %s checked, not %s' % (picked, expect))
    else:
        raise Exception('not on the review page')
    cbs = js("[...window.__dlg.querySelectorAll('input[type=checkbox]')].map(i=>i.id)")
    if cbs and 'Follow ' in js("window.__dlg.innerText"):
        # issue #8: JSON-encode + CSS.escape checkbox id in selector
        e = "window.__dlg.querySelector('#'+CSS.escape(%s))" % json.dumps(cbs[-1])
        if js("(%s).checked" % e):
            lab = "window.__dlg.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(cbs[-1])
            click_expr(lab if js("!!(%s)" % lab) else e); wait(1)
    ea_click('Submit application'); wait(5)
    t = js("document.body.innerText"); i = t.find('Application submitted')
    print('CONFIRM', t[i-20:i+40].replace('\n', ' ') if i >= 0 else 'NOT FOUND: ' + t[:300])
    return i >= 0


def edit_edu(idx, school, degree, disc):
    """Fix an imported education entry showing N/A: Edit, Education -> set selects -> Save."""
    _profile.linkedin_consent()
    ea_page()
    r = js("(()=>{const b=[...window.__dlg.querySelectorAll('button')].filter(b=>(b.innerText.trim()||b.getAttribute('aria-label'))==='Edit, Education')[%d];b.scrollIntoView({block:'center'});const q=b.getBoundingClientRect();return {x:q.x+q.width/2,y:q.y+q.height/2}})()" % idx)
    click_at_xy(r['x'], r['y']); wait(2.5); js(js_file("easy_apply_form"))
    for lab, text in (('School', school), ('Degree', degree), ('Discipline', disc)):
        sid = js(r"""(()=>{const s=[...window.__dlg.querySelectorAll('select')].find(s=>{const l=document.querySelector('label[for="'+CSS.escape(s.id)+'"]');return l&&l.innerText.trim()===%s});return s?s.id:null})()""" % json.dumps(lab))
        print(lab, select_text(by_id(sid), text) if sid else 'NO SELECT')
    ea_click('Save')
    return ea_page()
