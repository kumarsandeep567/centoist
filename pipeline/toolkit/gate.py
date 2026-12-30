# Pre-submit gate: load("gate") in the harness, then gate(job_path) on the attached form tab before any Submit click.
# Logs answers and records employer AI holds. Returns (fails, warns); a fail means "do not submit": fix the form, or the user decides and the caller
# passes FORCE=1 (run/ashby.py and run/greenhouse.py STEP=send call it and refuse on a fail).
#
import json as _gjson
import os as _gos
import re as _gre
import urllib.request as _gurl
from pathlib import Path as _Path
import profile as _profile
from sensitive_fields import safe_fields, sensitive

_TRACK_PDF = {_Path(_profile.resume_pdf(t)).name.lower(): t for t in _profile.tracks()}
# Some ATSs display the upload with underscores instead of hyphens.
_RESUME_RX = _gre.compile("|".join(_gre.escape(n).replace(r"\-", "[-_]") for n in _TRACK_PDF) or r"(?!)", _gre.I)
_NO_RESUME = "RESUME: no matching resume PDF attached"

GATE_JS = safe_fields(r"""(()=>{
 // Read same-origin iframe forms from their own document.
 const __D=(()=>{const n=d=>{try{return d.querySelectorAll('input:not([type=hidden]),select,textarea').length}catch(e){return -1}};let best=document,bn=n(document);for(const f of document.querySelectorAll('iframe')){let d=null;try{d=f.contentDocument}catch(e){}if(d&&d.body){const k=n(d);if(k>bn){best=d;bn=k}}}return best})();
 const vis=e=>{if(e.type==='file')return true;const r=e.getBoundingClientRect();return r.width>0&&r.height>0};
 const T=e=>((e&&(e.innerText||e.textContent))||'').replace(/\s+/g,' ').trim();
 const forLab=e=>e.id?__D.querySelector('label[for="'+CSS.escape(e.id)+'"]'):null;
 const optText=e=>{const l=forLab(e)||e.closest('label');return l?T(l):''};
 const box=e=>e.closest('fieldset,[class*=_fieldEntry],[class*=field-entry],[class*=application-question],[class*=question],[role=radiogroup],[role=group],.field,.form-group,li');
 const CTL='input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=image]):not([type=reset]),select,textarea';
 const RC=e=>e.type==='radio'||e.type==='checkbox';
 const sameF=(x,e)=>x===e||(RC(e)&&x.type===e.type&&(x.name||'')===(e.name||''));
 const multi=(c,e)=>[...c.querySelectorAll(CTL)].some(x=>!sameF(x,e));
 const LBL='legend,label,[class*=label],[class*=title]';
 const okLab=(l,e,own,opts)=>{
   const t=T(l);if(!t||t===own||opts.has(t.toLowerCase()))return '';
   if(l.contains(e)&&(RC(e)||l.tagName!=='LABEL'))return '';
   if([...l.querySelectorAll(CTL)].some(x=>x!==e))return '';
   if(l.tagName==='LABEL'&&l.htmlFor){const f=__D.getElementById(l.htmlFor);if(f&&f!==e)return ''}
   return t};
 const before=(l,e)=>!!(l.compareDocumentPosition(e)&Node.DOCUMENT_POSITION_FOLLOWING)&&!l.contains(e);
 // the last label (labs) or '?' / '*' line before e inside c
 const nearest=(c,e,own,opts,labs)=>{const all=[...c.querySelectorAll('*')];
   for(let i=all.length-1;i>=0;i--){const l=all[i];if(!(before(l,e)||(l.tagName==='LABEL'&&l.contains(e))))continue;
     const isL=labs&&l.matches(LBL);if(!isL&&(l.children.length>3||!/[?*]$/.test((l.textContent||'').trim())))continue;const t=okLab(l,e,own,opts);if(!t)continue;
     if(isL||(/[?*]$/.test(t)&&t.length>3))return t}
   return ''};
 let QSRC='';
 const question=(e,own)=>{
   QSRC='own';
   if(e.type!=='radio'&&e.type!=='checkbox'){const l=forLab(e);if(l&&T(l))return T(l);const a=e.getAttribute('aria-label');if(a)return a}
   QSRC='near';
   const opts=new Set();
   for(const x of (box(e)||e.parentElement||__D).querySelectorAll('input[type=radio],input[type=checkbox]')){if(sensitive(x))continue;const o=optText(x).toLowerCase();if(o)opts.add(o)}
   let c=box(e);
   for(let k=0;k<6&&c;k++){
     if(multi(c,e)){const t=nearest(c,e,own,opts,true);if(t)return t;break}
     const l=[...c.querySelectorAll(LBL)].find(x=>okLab(x,e,own,opts));let t=l?T(l):'';
     if(!t||t===own){const lines=(c.innerText||'').split('\n').map(s=>s.trim()).filter(Boolean);t=lines.find(s=>s!==own&&s.length>3&&!opts.has(s.toLowerCase()))||''}
     if(t&&t!==own)return t;
     c=c.parentElement&&box(c.parentElement);
   }
   // A group may contain nameless radios without a container class.
   if(!box(e)){let p=e.parentElement;for(let k=0;k<8&&p;k++){const t=nearest(p,e,own,opts,false);if(t)return t;if(multi(p,e))break;p=p.parentElement}}
   return e.getAttribute('aria-label')||e.name||e.id||'';
 };
 // Keep the beginning and end of long labels so the question survives truncation.
 const QS=s=>(s||'').length>600?s.slice(0,300)+' ... '+s.slice(-300):(s||'');
 const out={qa:[],honey:[],blank:[],bn:[],files:[],body:''};const seen=new Set();
 const fname=e=>RC(e)?(e.name||''):(e.name||e.id||'');
 for(const e of __D.querySelectorAll('input,select,textarea')){
   if(sensitive(e)||['hidden','submit','button','image','reset'].includes(e.type)||/recaptcha/i.test(e.name||e.id||''))continue;
   if(sensitive(e,T(forLab(e))))continue;
   const hint=((e.name||'')+' '+(e.id||'')+' '+(e.placeholder||'')+' '+T(forLab(e))).toLowerCase();
   if(/leave (this )?(field )?blank|honeypot|^nickname_|do not fill/.test(hint)||/^nickname_/.test(e.name||'')){out.honey.push([hint.slice(0,60),e.value||''] );continue}
   if(!vis(e))continue;
   if(e.type==='file'){if(e.files&&e.files[0]){out.files.push(e.files[0].name)}else if(!/resume|\bcv\b/i.test(hint)){
     let g=e.parentElement;for(let k=0;k<5&&g&&!/\*/.test(T(g.querySelector('label,[id^=upload-label]')));k++)g=g.parentElement;
     const lab=g?T(g.querySelector('label,[id^=upload-label]')):'';
     if((e.required||/\*\s*$/.test(lab))&&!/\.(pdf|docx?|txt|rtf)\b/i.test(T(g)))out.blank.push((lab||'file upload').slice(0,120)+' (file)')}continue}
   // Skip the hidden validation control beside a visible react-select.
   if(/requiredInput/.test(e.className||'')){let p=e.parentElement;for(let k=0;k<4&&p&&!p.querySelector('[class*=select__control]');k++)p=p.parentElement;if(p&&p.querySelector('[class*=select__control]'))continue}
   const req=e.required||e.getAttribute('aria-required')==='true';
   if(e.type==='radio'||e.type==='checkbox'){
     const own=optText(e),label=question(e,own);
     if(sensitive(e,label))continue;
     if(e.checked)out.qa.push({q:QS(label),a:(own||e.value||'').slice(0,200),k:e.type,n:fname(e),s:QSRC});
     const grp=e.closest('[role=radiogroup],[role=group],fieldset');
     const greq=req||!!(grp&&(grp.getAttribute('aria-required')==='true'||/\*\s*$/.test(T(grp.querySelector('legend')))));
     const gkey=e.name||grp;
     if(greq&&gkey&&!seen.has(gkey)){seen.add(gkey);const g=e.name?[...__D.querySelectorAll('input[name="'+CSS.escape(e.name)+'"]')]:[...grp.querySelectorAll('input[type=radio],input[type=checkbox]')];if(!g.some(x=>x.checked)){const q=label.slice(0,120);out.blank.push(q);out.bn.push({q,n:fname(e),k:e.type,s:QSRC})}}
     continue}
   const questionLabel=question(e,'');
   if(sensitive(e,questionLabel))continue;
   let v='',rs=false;
   // A real first option counts as an answer.
   if(e.tagName==='SELECT'){const o=e.selectedIndex>=0?e.options[e.selectedIndex]:null;v=o&&!(e.selectedIndex===0&&(o.value===''||/^\s*(select|choose|--|please)/i.test(o.text)))?o.text:''}
   else{v=e.value||'';if(!v&&e.tagName!=='TEXTAREA'){const c=e.closest('[class*=select__control]')||e.closest('[class*=value-container]');const sv=c&&c.querySelectorAll('[class*=select__control]').length<=1&&c.querySelector('[class*=single-value],[class*=multi-value__label]');if(sv){v=T(sv);rs=true}}}
   const q=QS(questionLabel);
   // rs: the value is a react-select's chosen option (a dropdown), though k stays 'text' for every other check
   if(v)out.qa.push({q,a:v.slice(0,4000),k:e.tagName==='TEXTAREA'?'textarea':(e.tagName==='SELECT'?'select':'text'),rs,n:fname(e),s:QSRC});
   else if(req){out.blank.push(q.slice(0,120));out.bn.push({q:q.slice(0,120),n:fname(e),k:e.tagName.toLowerCase(),s:QSRC})}
 }
 for(const f of __D.querySelectorAll('[class*=_fieldEntry]')){
   const yn=f.querySelector('[class*=yesno]');if(!yn)continue;
   const act=yn.querySelector('button[class*=active]');const lab=f.querySelector('label');
   if(sensitive(act||f,T(lab)))continue;
   if(act)out.qa.push({q:QS(T(lab)),a:T(act),k:'yesno'});
   else if(lab&&/_required|required/.test(lab.className||''))out.blank.push(T(lab).slice(0,120));
 }
 // Read the selected pill rather than relying on option order.
 for(const r of __D.querySelectorAll('.input-row')){
   const ps=[...r.querySelectorAll('button.cx-select-pill-section')];if(!ps.length||!vis(r))continue;
   const sel=ps.find(b=>/selected/.test(b.className||''));const q=(r.innerText||'').split('\n').map(s=>s.trim()).filter(Boolean)[0]||'';
   if(sensitive(sel||r,q))continue;
   if(sel)out.qa.push({q:QS(q),a:T(sel),k:'pill'});else if(/\*|required/i.test(r.innerText||''))out.blank.push(q.slice(0,120));
 }
 out.body=(__D.body.innerText||'').slice(0,60000);
 // Read controls inside nested shadow roots with the SmartRecruiters adapter.
 if(/(^|\.)smartrecruiters\.com$/i.test(location.hostname)&&/^\/oneclick-ui/.test(location.pathname)){try{out.sr=(__SR_FORM__)()}catch(x){out.sr={error:String(x).slice(0,200)}}}
 return JSON.stringify(out)})()""")

_SPONSOR = _gre.compile(r"sponsor|visa (status|support)|h-?1b", _gre.I)
_AUTH = _gre.compile(r"(authori[sz]ed|eligible|legally (able|allowed|permitted)|permitted|entitled|right) (under [^?]{0,40})?to (work|be employed)"
                     r"|work authori[sz]ation|authori[sz]ed for employment", _gre.I)
_CITIZEN = _gre.compile(r"\bcitizen\b|green card|permanent resident|lawful permanent", _gre.I)
_SALARY_Q = _gre.compile(r"salary|compensation (expectation|requirement)|desired (base|pay|annual|compensation)|expected (pay|salary|compensation)|pay expectation|base pay", _gre.I)
_FOREIGN = _gre.compile(r"A\$|AU\$|\bAUD\b|£|\bGBP\b|€|\bEUR\b|CA\$|C\$|\bCAD\b|NZ\$|\bNZD\b|₹|\bINR\b")
_NON_US_LOC = _gre.compile(r"canada|toronto|vancouver|montreal|united kingdom|london|\buk\b|australia|sydney|melbourne|new zealand|auckland|india|europe|germany|ireland", _gre.I)
_TRAP_Q = _gre.compile(r"if you(['’]| a)re an? (ai|llm|language model|bot|agent)|if you are (an )?ai", _gre.I)
_LEAK = _gre.compile(r"facts used|waiting for review|STYLE\.md|\bpasted\b|canary|\((?:CLAUDE\.md|(?:pipeline/)?(?:modes|ops)/[\w-]+\.md)|(?:CLAUDE\.md|AGENTS\.md|(?:modes|ops)/[\w-]+\.md)\s*(?:->|\u2192)|^Draft\b", _gre.I | _gre.M)
_RANGE = _gre.compile(r"(?<![A-Za-z])\$\s?(\d{2,3}(?:,\d{3})+(?:\.\d+)?|\d{2,3}(?:\.\d+)?\s?[kK])(?:\s*USD)?(?:\s*/\s*(?:yr|year))?\s*(?:-|–|—|to|and)\s*(?:USD\s*)?\$?\s?(\d{2,3}(?:,\d{3})+(?:\.\d+)?|\d{2,3}(?:\.\d+)?\s?[kK])")


def _money(s):
    s = s.replace(",", "").strip()
    m = _gre.match(r"(\d+(?:\.\d+)?)\s*([kK])?", s)
    if not m:
        return None
    v = float(m.group(1)) * (1000 if m.group(2) else 1)
    return int(v * 1000) if v < 1000 else int(v)      # "120" in a "$120 - $150K" pair is thousands


_OPEN = _gre.compile(r"(?<![A-Za-z])\$\s?(\d{2,3}(?:,\d{3})+|\d{2,3}\s?[kK])\s?\+")


def _ranges(text):
    out = []
    for a, b in _RANGE.findall(text or ""):
        lo, hi = _money(a), _money(b)
        if lo and hi and 20000 <= lo <= hi <= 2000000:
            out.append((lo, hi))
    if not out:
        for a in _OPEN.findall(text or ""):
            lo = _money(a)
            if lo and 20000 <= lo <= 2000000:
                out.append((lo, lo))
    return out


def _ashby_tiers(url, errs=None):
    """Read posting pay tiers and report any lookup errors to the caller."""
    m = _gre.search(r"jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", url or "")
    if not m:
        return []
    try:
        u = "https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % m.group(1)
        d = _gjson.load(_gurl.urlopen(_gurl.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20))
        for j in d.get("jobs", []):
            if j.get("id") == m.group(2):
                c = j.get("compensation") or {}
                return [(t.get("title") or "", t.get("tierSummary") or "") for t in c.get("compensationTiers") or []] or \
                       [("", c.get("compensationTierSummary") or "")]
    except Exception as e:
        if errs is not None:
            errs.append("%s: %s" % (type(e).__name__, str(e)[:80]))
        return []
    return []


# Check the ATS posting against the job file independently of the applicant address.
_LOC_REGION = _gre.compile(r"^\W*(remote|anywhere|united states( of america)?|usa?|u\.s\.(a\.)?|north america|americas|"
                           r"worldwide|global|multiple locations?|various|flexible|distributed|"
                           r"(us )?(east|west) coast|(eastern|central|pacific|mountain) time( zone)?|"
                           r"[a-z]+ \(remote\))\W*$", _gre.I)
_US_RX = r"(?:united\s+states(?:\s+of\s+america)?|u\.?s\.?a?\.?|usa)"
_JOB_REMOTE_US = _gre.compile(r"^\s*(?:remote\s*[-–,/(:]?\s*(?:in\s+(?:the\s+)?)?%s?|%s\s*[-–,/(:]?\s*remote)\s*\)?\s*$"
                              % (_US_RX, _US_RX), _gre.I)
_LOC_ALIAS = {"sf": "san francisco", "la": "los angeles", "nyc": "new york", "new york city": "new york",
              "dc": "washington", "washington dc": "washington", "washington d.c.": "washington"}
_US_STATES = set("""alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho
illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri
montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah vermont virginia washington wisconsin
wyoming""".split()) | {"new hampshire", "new jersey", "new mexico", "north carolina", "north dakota", "rhode island",
                       "south carolina", "south dakota", "west virginia"}


def _loc_cities(text):
    """City names in a location string.
    Regions, remote markers and bare state names give nothing: those postings are left to location_hint."""
    out = []
    for seg in _gre.split(r"\s*(?:;|\||/|\bor\b|\band\b|\n)\s*", str(text or "")):
        m = _gre.match(r"^\W*(remote|hybrid|on-?site|in-?office)\W*\(([^)]*)\)\W*$", seg, _gre.I)
        seg = m.group(2) if m else _gre.sub(r"\([^)]*\)", " ", seg)
        seg = _gre.sub(r"^\W*(remote|hybrid|on-?site|in-?office)\b\s*[-:–—,]?\s*", "", seg, flags=_gre.I).strip(" -–—,")
        # "US Remote", "United States - Remote", "US-Remote": a trailing work-mode word (they read as a city)
        seg = _gre.sub(r"\s*[-:–—,]?\s*\b(remote|hybrid|on-?site|in-?office)\W*$", "", seg, flags=_gre.I).strip(" -–—,")
        if not seg or _LOC_REGION.match(seg):
            continue
        city = seg.split(",")[0].strip().lower()
        city = _gre.sub(r"\s+(metro(politan)?( area)?|area|hq|office)$", "", city).strip()
        city = _LOC_ALIAS.get(city, city)
        if city and city not in _US_STATES and not _LOC_REGION.match(city) and len(city) > 1:
            out.append(city)
    return out


def posting_location_conflict(job_loc, posting_locs):
    """'' when the job file's location names one of the posting's cities (or the posting names none: remote / region
    only); else a reason string. Pure, for the tests."""
    p_cities = [c for pl in (posting_locs or []) for c in _loc_cities(pl)]
    if not p_cities:
        return ""
    if _JOB_REMOTE_US.match(str(job_loc or "")) and any(
            str(pl).strip() and (_gre.search(r"\bremote\b|anywhere|distributed", str(pl), _gre.I) or not _loc_cities(pl))
            for pl in posting_locs):
        return ""
    j = str(job_loc or "").lower()
    j_cities = _loc_cities(job_loc)
    for c in p_cities:
        if c in j or any(jc in c or c in jc for jc in j_cities):
            return ""
    return "the posting's own location is %s, but the job file says %r" % (
        " / ".join(dict.fromkeys(str(x) for x in posting_locs if str(x).strip())), str(job_loc or ""))


def posting_locations(urls):
    """The ATS posting's own location strings, from the first url that is an Ashby / Greenhouse / Lever posting.
    Returns (locations, error). No match -> ([], ''); a failed fetch -> ([], reason) and the gate WARNs."""
    hdr = {"User-Agent": "Mozilla/5.0"}
    get = lambda u: _gjson.load(_gurl.urlopen(_gurl.Request(u, headers=hdr), timeout=20))
    for u in [x for x in urls if x]:
        try:
            m = _gre.search(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", u)
            if m:
                for j in get("https://api.ashbyhq.com/posting-api/job-board/%s" % m.group(1)).get("jobs", []):
                    if j.get("id") == m.group(2):
                        return [j.get("location") or ""] + [x.get("location") or "" for x in
                                                            j.get("secondaryLocations") or []], ""
                return [], "Ashby posting %s not on board %s" % (m.group(2)[:8], m.group(1))
            m = (_gre.search(r"greenhouse\.io/embed/job_app\?(?=.*\bfor=([\w-]+))(?=.*\btoken=(\d+))", u) or
                 _gre.search(r"greenhouse\.io/([\w-]+)/jobs/(\d+)", u))
            if m and m.group(1) != "embed":
                d = get("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s" % (m.group(1), m.group(2)))
                return [(d.get("location") or {}).get("name") or ""], ""
            m = _gre.search(r"jobs\.lever\.co/([^/?#]+)/([0-9a-f-]{36})", u)
            if m:
                c = get("https://api.lever.co/v0/postings/%s/%s" % (m.group(1), m.group(2))).get("categories") or {}
                return [c.get("location") or ""] + list(c.get("allLocations") or []), ""
        except Exception as e:
            return [], "%s: %s" % (type(e).__name__, str(e)[:80])
    return [], ""


# Unresolved confirmation requests in the Gaps section block submission.
_GAP_CONFIRM = _gre.compile(r"\bconfirm\b[^\n]{0,100}?\b(at apply|before (applying|apply|submit|submitting)|on the form|"
                            r"at (the )?(form|fill|submit))\b", _gre.I)


def gaps_unresolved(text):
    """FAIL lines for 'confirm ... at apply' items left open in the job file's ## Gaps section. Pure."""
    import jobfiles as _jf
    gaps = _jf.section(text, "Gaps")   # our ## Gaps heading line, never one in the JD or quoted in triage text (#7)
    if gaps is None:
        return []
    out = []
    for line in gaps.splitlines():
        live = _gre.sub(r"~~.*?~~", "", line)
        if _gre.match(r"\W*resolved\b", live, _gre.I) or _gre.search(r"\(resolved\b|\bresolved:", live, _gre.I):
            continue
        if _GAP_CONFIRM.search(live):
            out.append("GAPS: unresolved item in ## Gaps: %r; settle it with the user, then strike it (~~...~~) or "
                       "append '(resolved: <answer>)'" % live.strip()[:140])
    return out


def salary_expected(lo, hi, minimum=None, rule=None):
    """The settings salary rule for a posted band (minimum M from settings.json, unless given): range at or above M
    -> its low end (rounded up); entirely below -> the upper bound; straddling M -> M; rule "minimum" -> always M.
    None when no minimum is set (the gate then only warns)."""
    if minimum is None or rule is None:
        import form_rules as _fr
        m, r = _fr.salary_setting()
        minimum = m if minimum is None else minimum
        rule = r if rule is None else rule
    if minimum is None:
        return None
    if rule == "minimum":
        return ("min", minimum)
    if lo >= minimum:
        return ("low", int(min(-(-lo // 1000) * 1000, hi)))
    if hi < minimum:
        return ("high", hi)
    return ("straddle", minimum)


def _last_question(q, long=150):
    """A long label (a disclaimer or preamble before the question) is classified by its last question only.
    Sentences break at . ! ? before a capital, so "U.S. work" stays whole. Short labels come back unchanged."""
    if len(q) <= long or "?" not in q:
        return q
    return _gre.split(r"(?<=[.!?])\s+(?=[A-Z])", q[:q.rindex("?") + 1])[-1]


def gate_check(fm, jd, notes, data, company="", drafts=()):
    """Pure checks over the collected form data (testable offline). fm: job front matter dict; jd: JD text;
    data: GATE_JS output dict. Returns (fails, warns)."""
    fails, warns = [], []
    import jobfiles as _jf
    data = dict(data, qa=[x for x in data.get("qa", []) if not sensitive(x)])
    if fm.get("hold") == _jf.AI_HOLD or _jf.bars_ai(jd) or _jf.bars_ai(data.get("body"), form=True):
        fails.append("GATE: " + _jf.AI_HOLD)
    loc = str(fm.get("location") or "")
    import form_rules as _fr
    try:
        rules = _profile.form_answers()
    except FileNotFoundError:
        rules = {}
    pro = rules.get("profile", {})
    email = pro.get("email", "").casefold()
    phone = _gre.sub(r"\D", "", pro.get("phone", ""))[-10:]
    for qa in data.get("qa", []):
        q, a, k = qa.get("q", ""), (qa.get("a") or "").strip(), qa.get("k")
        q, a = q.replace("\u2019", "'").replace("\u2018", "'"), a.replace("\u2019", "'").replace("\u2018", "'")
        if not a:
            if _fr.RESIDENCE_RX.search(q):
                fails.append("LOCATION: confirm unanswered residence question with the user")
            continue
        short = "%s -> %s" % (q[:90], a[:80])
        cq = _last_question(q)
        if _fr.AUTH_RX.search(cq) or _fr.RESIDENCE_RX.search(cq):
            category = "AUTH" if _fr.AUTH_RX.search(cq) else "LOCATION"
            # Check the actual option first, then a rule's free-text equivalent.
            expected = _fr.profile_choice(cq, rules, [a]) or _fr.profile_choice(cq, rules, [])
            if not expected or str(expected).strip().casefold() != a.casefold():
                fails.append(f"{category}: answer not confirmed by the profile. Ask the user about {cq[:90]}")
        # --- salary
        # radio buttons and Oracle pills are bucket lists too
        if _SALARY_Q.search(q) and k in ("text", "select", "textarea", "radio", "pill") and not _gre.search(r"current|most recent|previous", q, _gre.I):
            if _FOREIGN.search(a) and not _NON_US_LOC.search(loc):
                fails.append("SALARY: non-USD amount for a US role (%s): %s" % (loc[:40], short))
            nums = [m for m in (_money(x) for x in _gre.findall(r"\d[\d,]*(?:\.\d+)?\s*[kK]?", a)) if m and m >= 20000]
            num = nums[0] if nums else None
            # Only dropdowns can represent a band. Typed amounts are single values.
            dropdown = k in ("select", "radio", "pill") or bool(qa.get("rs"))
            bucket = (nums[0], nums[1]) if dropdown and len(nums) >= 2 and nums[0] < nums[1] else None
            rngs = _ranges(jd) + [r for _, s in data.get("tiers", []) for r in _ranges(s)]
            # a job file with no JD text is not "no posted range": the range is unknown, so nothing is checked
            # an hourly answer is skipped too: _money reads a bare "55" as $55,000, and an hourly band is never parsed
            # as a range, so its answer cannot be checked here
            hourly = _gre.search(r"/\s*h(ou)?r\b|\bper (hour|hr)\b|\bhourly\b|\ban hour\b", a, _gre.I)
            unread = None
            for _m in _gre.finditer(r"\$\s?\d[\d,]*(?:\.\d+)?\s*[kK]?\s*(?:/\s*h(?:ou)?r\s*)?(?:-|–|—|to)\s*\$?\s?\d[\d,]*(?:\.\d+)?", jd or ""):
                if _gre.search(r"/\s*h(ou)?r\b|\bper (hour|hr)\b|\bhourly\b|\ban hour\b", (jd or "")[max(0, _m.start() - 25):_m.end() + 25], _gre.I):
                    unread = _m
                    break
            floor, srule = _fr.salary_setting()
            if num and floor is None and not hourly:
                warns.append("SALARY: no salary.minimum in settings.json, so '%s' is not checked against a rule; "
                             "confirm it is the user's own figure" % a[:40])
            elif num and not rngs and unread and not hourly:
                warns.append("SALARY: the JD shows a pay band the gate cannot read ('%s'); check '%s' against it by hand"
                             % (unread.group(0)[:40], a[:40]))
            elif num and not rngs and (jd or "").strip() and not hourly:
                if bucket:
                    ok = floor < bucket[0] <= floor + 1000 or bucket[0] <= floor < bucket[1]
                else:
                    ok = num == floor
                if not ok:
                    msg = ("SALARY: %s does not follow the no-posted-range rule (settings salary.minimum: %s; if the "
                           "posting shows a range the job file lacks, add it to the JD; another figure is the user's call)"
                           % (a[:40], "the bucket starting just above $%s" % format(floor, ",") if bucket
                              else "$%s" % format(floor, ",")))
                    # Ashby tiers that could not be fetched may hold the range the answer followed: a WARN, not a FAIL
                    (warns if data.get("tiers_unknown") else fails).append(msg)
            if num and rngs and floor is not None:
                ok = False
                for lo, hi in rngs:
                    kind, exp = salary_expected(lo, hi, floor, srule)
                    if bucket:
                        want = lo if kind == "low" else hi if kind == "high" else floor
                        if bucket[0] <= want <= bucket[1]:
                            ok = True
                    elif (kind == "low" and num == exp) or (kind == "high" and num == hi) or \
                            (kind in ("straddle", "min") and num == floor):
                        ok = True
                if not ok:
                    exp = ", ".join("%s-%s -> %s" % (lo, hi, salary_expected(lo, hi, floor, srule)[1]) for lo, hi in rngs[:4])
                    fails.append("SALARY: %s does not follow the range rule for the posted band(s) %s" % (a[:40], exp))
        # --- AI trap / honeypot-style questions
        if _TRAP_Q.search(q) and not _gre.search(r"AI-trap answer (written|given|typed) by the user", notes or "", _gre.I):
            fails.append("AI-TRAP: '%s' has a value; trap boxes stay empty (only a required one is the user's call): %s" % (q[:70], a[:60]))
        # Compare against the configured contact without echoing either value.
        if "@" in a and _gre.search(r"e-?mail", q, _gre.I) and not _gre.search(r"refer", q, _gre.I):
            if not email or email != a.casefold():
                fails.append("CONTACT: email differs from the profile")
        if _gre.search(r"\bphone|mobile\b", q, _gre.I) and k == "text":
            digits = _gre.sub(r"\D", "", a)
            if len(digits) >= 7 and digits[-10:] != phone:
                warns.append("CONTACT: phone differs from the profile")
    # Multiple unrelated fields sharing a nearby label can hide incorrect answers.
    byq = {}
    for x in list(data.get("qa", [])) + list(data.get("bn", [])):
        if "n" not in x or not str(x.get("q") or "").strip():
            continue
        kk, nn = x.get("k", ""), str(x.get("n") or "")
        if _gre.match(r"security-input-\d+$", nn):
            continue
        key = "checkbox" if kk == "checkbox" else ("radio:" + nn if kk == "radio" else ("field:" + nn if nn else ""))
        if not key:
            continue
        e = byq.setdefault(str(x.get("q")).strip(), [dict(), False])
        e[0].setdefault(key, nn or "(nameless %s)" % kk)
        e[1] = e[1] or x.get("s") != "own"
    for qq, (keys, near) in byq.items():
        if len(keys) >= 2 and near:
            fails.append("QUESTION: fields %s all resolved to %r: the gate may be reading the wrong question for some "
                         "of them; check each answer in the tab (FORCE=1 only after)" % (", ".join(keys.values()), qq[:90]))
    for hint, v in data.get("honey", []):
        if v:
            fails.append("HONEYPOT: '%s' has a value" % hint[:50])
    for b in dict.fromkeys(data.get("blank", [])):
        if b and b != "Select...":
            fails.append("BLANK: required field empty: " + b[:100])
    # --- essays: every draft must be in a box, unchanged or edited by the user, with no notes and no lost breaks
    boxes = [qa["a"] for qa in data.get("qa", []) if qa.get("k") in ("textarea", "text")
             and qa.get("a") and (qa.get("k") == "textarea" or len(qa["a"]) > 40)]
    def check_terms(answer):
        try:
            cl = _load("content_lint.py")
            fails.extend("ESSAY: " + x for x in cl.only_when_asked(answer, jd))
            warns.extend("ESSAY STYLE: " + x for x in cl.wording_warnings(answer))
        except Exception as e:
            fails.append("ESSAY: could not check configured wording (%s)" % str(e)[:80])
    for answer in boxes:
        check_terms(answer)
    page = _gre.sub(r"\s+", " ", data.get("body", "") or "")
    linted = set()
    for prompt, body in drafts:
        flat = _gre.sub(r"\s+", " ", body).strip()
        if not any(b[:40] == body[:40] or b == body for b in boxes) and flat[:80] and flat[:80] in page:
            check_terms(flat)
            if _LEAK.search(page[page.find(flat[:80]):page.find(flat[:80]) + len(flat) + 200]):
                fails.append("ESSAY: reviewer notes beside '%s' on the page" % prompt[:60])
            if flat not in page:
                warns.append("ESSAY: '%s' on the page differs from the draft (fine if the user edited it)" % prompt[:60])
            continue
        if _gre.search(r"cover letter", prompt, _gre.I) and (any(_gre.search(r"cover", f, _gre.I) for f in data.get("files", []))
                                                             or _gre.search(r"Cover-Letter[^\n]*\.pdf", data.get("body", ""))):
            continue      # attached as a PDF (cover_letter_pdf.py), not pasted
        hit = next((b for b in boxes if b[:40] == body[:40] or b == body), None)
        if hit is None:
            hit = next((b for b in boxes if len(set(b.split()) & set(body.split())) > 0.6 * len(set(body.split()))), None)
        if hit is None:
            fails.append("ESSAY: draft for '%s' is not in any box (empty or reloaded tab?)" % prompt[:60])
            continue
        if _LEAK.search(hit):
            fails.append("ESSAY: reviewer notes in the box for '%s'" % prompt[:60])
        if "\n" in body and "\n" not in hit and _gre.search(r"[A-Za-z0-9)\]][.!?][A-Z]", hit):
            fails.append("ESSAY: paragraph breaks lost in '%s'" % prompt[:60])
        if hit != body:
            warns.append("ESSAY: '%s' differs from the draft (fine if the user edited it)" % prompt[:60])
        linted.add(hit)
        for x in _essay_lint(hit):
            if x.startswith("WARN:"):
                continue
            (fails if hit == body else warns).append("ESSAY STYLE: %s in '%s'" % (x, prompt[:50]))
    for b in boxes:
        if _LEAK.search(b):
            fails.append("ESSAY: reviewer-note text in a box: %s" % b[:60])
        if b not in linted and len(b) > 150:
            for x in _essay_lint(b):
                if x.startswith("WARN:"):
                    continue
                warns.append("ESSAY STYLE: %s in a box with no draft in the job file: %s" % (x, b[:50]))
    # --- resume
    if not any(_RESUME_RX.fullmatch(f) for f in data.get("files", [])) and not _RESUME_RX.search(data.get("body", "")):
        fails.append(_NO_RESUME)
    try:
        why = _load("location_hint.py").conflict(loc, str(fm.get("title") or ""), jd, data=rules)
    except (ImportError, OSError, SyntaxError) as exc:
        why = f"location check not run (location_hint.py did not load: {exc})"
    if why:
        warns.append("LOCATION: " + why)
    pwhy = posting_location_conflict(loc, data.get("posting_locs") or [])
    if pwhy:
        fails.append("LOCATION (posting): " + pwhy + ". Verify the selected posting with the user.")
    return list(dict.fromkeys(fails)), list(dict.fromkeys(warns))


def review_qa(body):
    """Read authorization question and answer pairs from a review page."""
    lines = [l.strip() for l in (body or "").splitlines() if l.strip()]
    out = []
    for i, l in enumerate(lines[:-1]):
        if "?" in l and (_SPONSOR.search(l) or _AUTH.search(l) or _CITIZEN.search(l)):
            a = lines[i + 1]
            nxt = lines[i + 2] if i + 2 < len(lines) else ""
            if _gre.fullmatch(r"(?i)yes", a) and _gre.fullmatch(r"(?i)no", nxt):
                continue
            if len(a) <= 150 and "?" not in a:
                out.append({"q": l[:300], "a": a, "k": "select"})
    return out


def wellfound_track():
    """settings.json "wellfound_profile_track": the track whose base PDF must be the Wellfound profile resume
    or '' (default) = none required, the gate only names the resume Wellfound will send."""
    v = _profile.setting("wellfound_profile_track", "")
    return v.strip() if isinstance(v, str) else ""


def _base_sha(track):
    """sha12 of the current base PDF of `track` (resumes/<track>/); None if unreadable."""
    try:
        import resume_archive as _ra
        return _ra.sha12(_profile.require(_profile.resume_pdf(track)))
    except Exception as e:   # noqa: BLE001 (reported: the gate then FAILs with '?')
        print("gate: base %s sha unavailable: %s" % (track, e))
        return None


def wellfound_profile_resume():
    """The newest resume uploaded to the Wellfound profile (archive/uploads.jsonl), as 'source (sha, time)', or None.
    Wellfound sends the profile resume with every application; the dialog has no file input."""
    p = _profile.UPLOADS
    try:
        rows = [_gjson.loads(l) for l in open(p, encoding="utf-8") if "wellfound.com/profile" in l]
    except OSError:
        return None
    if not rows:
        return None
    r = rows[-1]
    return "%s (%s, %s)" % (r.get("source"), r.get("sha"), r.get("time"))


def wellfound_resume_check(fails, warns):
    """Wellfound sends the profile resume (the dialog has no file input). With a wellfound_profile_track setting the
    profile must hold that track's base PDF (FAIL otherwise); without one the gate only WARNs, naming that resume."""
    if _NO_RESUME not in fails:
        return
    fails.remove(_NO_RESUME)
    on, track = wellfound_profile_resume(), wellfound_track()
    if not track:
        warns.append("RESUME: Wellfound sends the profile resume, not a file from this form; on the profile now: %s. "
                     "Check it is the resume you want this employer to see" % (on or "NONE LOGGED (uploaded by hand?)"))
        return
    base, label = _base_sha(track), _profile.track_label(track)
    if on and base and ("(%s," % base) in on:
        warns.append("RESUME: Wellfound sends the profile resume: the base %s PDF (%s), as settings "
                     "wellfound_profile_track says" % (label, base))
    else:
        fails.append("RESUME: Wellfound sends the profile resume, which must be the base %s PDF (%s) (settings "
                     "wellfound_profile_track); on the profile now: %s (run/wellfound.py STEP=resume with the base PDF)"
                     % (label, base or "?", on or "NONE LOGGED"))


def hold_check(text):
    """Keep an application on hold until the user releases it."""
    import jobfiles as _jf
    fm = _jf.frontmatter(text)
    if str(fm.get("released") or "").strip():
        return []
    out, how = [], " (after the user's go-ahead: toolkit/cli/release_hold.py JOB \"<their words>\")"
    hold = str(fm.get("hold") or "").strip()
    import submit_policy as _sp
    if _sp.is_ready_hold(hold):   # hold mode's clean form: the user's approval (approve.py) releases it
        out.append("HOLD: %s (with the user's go-ahead on the finished form, run %s)" % (hold, _sp.APPROVE_CMD))
    elif hold:
        out.append("HOLD: the job file is held: %s%s" % (hold[:160], how))
    try:
        score = float(str(fm.get("score") or "").strip().strip('"'))
    except ValueError:
        score = None
    if score is not None and score < 6:
        out.append("HOLD: score %g is under 6 (submit only 6+ unless the user named it)%s" % (score, how))
    # our section heading lines only, above ## Job description (#7)
    essays = _jf.section(text, "Essay drafts") or ""
    if _gre.search(r"a?waiting (for |on )?(the )?(user'?s? )?review", essays, _gre.I):
        out.append("HOLD: essay drafts are still waiting for the user's review%s" % how)
    gaps = _jf.section(text, "Gaps") or ""
    if _gre.search(r"suspected non-employer", gaps, _gre.I):
        out.append("HOLD: suspected non-employer (heads-up and research before any submit)%s" % how)
    return out


def _gate_tab():
    """The attached tab's CDP target id (core.tab_id in the harness), or None outside it."""
    f = globals().get("tab_id")
    if callable(f):
        try:
            return f()
        except Exception:  # noqa: BLE001
            return None
    return None


def logged_form_upload(url, hours=24, row=False, tab=None, job=None):
    """Require a matching posting, or the same job / tab for an ID-less step. Conflicts always win."""
    import datetime as _dt
    import submit_policy as _sp
    p = _profile.UPLOADS
    try:
        rows = [_gjson.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    except (OSError, ValueError):
        return None
    tab = tab if tab is not None else _gate_tab()
    host = _sp._host(url)
    if not host:
        return None
    ids = _sp.posting_ids(url)
    now = _dt.datetime.now(_dt.timezone.utc)
    for r in reversed(rows):
        try:
            t = _dt.datetime.fromisoformat(str(r.get("time")))
        except ValueError:
            continue
        if t.tzinfo is None or (now - t).total_seconds() > hours * 3600:
            continue
        ru = str(r.get("url") or "")
        name = _gos.path.basename(r.get("source") or r.get("file") or "")
        if _gre.sub(r"^[0-9a-f]{12}-", "", name).lower() not in _TRACK_PDF:
            continue
        if _sp.posting_conflict(ru, url):
            continue
        logged_job = r.get("job")
        if logged_job and job and _sp._key(logged_job) != _sp._key(job):
            continue
        if ids and _sp.posting_ids(ru):
            hit = _sp.same_posting(ru, url)
        else:
            same_job = job and logged_job and _sp._key(logged_job) == _sp._key(job)
            hit = host == _sp._host(ru) and (same_job or (tab and r.get("tab") == tab))
        if hit:
            return r if row else "%s (%s, uploaded %s)" % (r.get("source"), r.get("sha"), r.get("time"))
    return None


def gate_job_for(url):
    """The one active job file whose url / apply_url / form_url names the posting on this tab
    (same site and tenant or a recognized handoff, with a shared posting ID). None when no job or several match
    (then the caller passes JOB=). In hold mode a send resolves its job from the tab-bound approval first
    (run/_common.run_job)."""
    import jobfiles as _jf
    import submit_policy as _sp
    if not _sp.posting_ids(url):
        return None
    found = []
    for p in _jf.paths(closed=False):
        try:
            fm = _jf.read(p)
        except (OSError, UnicodeError):
            continue
        if fm.get("status") not in ("ready_to_fill", "ready_for_review"):
            continue
        if not any(_sp.same_posting(fm.get(k), url, redirects=True) for k in ("url", "apply_url", "form_url")):
            continue
        try:
            _sp.approval_source(fm, url)  # another URL in the same file can still contradict the match
        except ValueError:
            continue
        found.append(p)
    return found[0] if len(found) == 1 else None


def _toolkit_dir():
    return globals().get("TOOLKIT") or (_gos.path.dirname(_gos.path.abspath(globals()["__file__"]))
                                        if globals().get("__file__") else _gos.path.join(_gos.getcwd(), "toolkit"))


_MODS = {}


def _load(rel):
    """Load a toolkit module by path even when the harness omits the toolkit from sys.path."""
    if rel not in _MODS:
        import importlib.util as _gil
        sp = _gil.spec_from_file_location(_gos.path.basename(rel)[:-3], _gos.path.join(_toolkit_dir(), rel))
        m = _gil.module_from_spec(sp)
        sp.loader.exec_module(m)
        _MODS[rel] = m
    return _MODS[rel]


# Read controls inside nested shadow roots with the SmartRecruiters adapter.
try:
    _SRM, _SRM_ERR = _load("smartrecruiters.py"), ""
except Exception as _e:   # noqa: BLE001 (sr_fold turns this into a FAIL on SmartRecruiters pages only)
    _SRM, _SRM_ERR = None, str(_e)[:80]
GATE_JS = GATE_JS.replace("__SR_FORM__", _SRM.SR_FORM_JS if _SRM else "()=>({error:'smartrecruiters.py did not load'})")


def sr_fold(data, url):
    """Fold GATE_JS's SmartRecruiters snapshot (data["sr"]) into data in place; returns (fails, warns). On a one-click
    page a reader that did not run, or that read nothing at all, is a FAIL: the gate must never pass a form it could
    not see (a SmartRecruiters form once read 0 answers and only an essay FAIL stopped it)."""
    raw = data.pop("sr", None)
    if not (_SRM.SR_FORM_URL.search(url or "") if _SRM else "smartrecruiters.com/oneclick-ui" in (url or "").lower()):
        return [], []
    if _SRM is None:
        return ["SMARTRECRUITERS: toolkit/smartrecruiters.py did not load (%s), so this shadow-DOM form was not read; "
                "check every answer in the tab, FORCE=1 only after" % _SRM_ERR], []
    if not isinstance(raw, dict) or raw.get("error"):
        return ["SMARTRECRUITERS: the shadow-DOM reader did not run (%s); check every answer in the tab, FORCE=1 "
                "only after" % (str((raw or {}).get("error") if isinstance(raw, dict) else "no snapshot")[:120])], []
    d = _SRM.sr_gate_fold(raw)
    for k in ("qa", "blank", "bn", "files", "honey"):
        data[k] = list(data.get(k) or []) + d[k]
    if d["body"]:
        data["body"] = d["body"]
    fails = list(d["reader_fails"])
    if not d["qa"] and not d["blank"]:
        fails.append("SMARTRECRUITERS: the reader found no fields on this one-click page; check every answer in the "
                     "tab, FORCE=1 only after")
    return fails, list(d["reader_warns"])


def _essay_lint(text):
    try:
        return _load("content_lint.py").essay_lint(text)
    except Exception as e:   # noqa: BLE001 (a load failure must not read as a clean essay)
        return ["essay style not checked (content_lint.py did not load: %s)" % str(e)[:60]]


def _abs_resume(root, p):
    if not p:
        return ""
    if root is None:
        return _gos.path.normpath(_profile.PIPELINE / p)
    return _gos.path.normpath(_Path(root) / p)


def resume_md_for(root, pdf, sha):
    """The .md source of the PDF being sent: beside it, or beside the upload's source (uploads.jsonl, same sha); ''."""
    cands = [_abs_resume(root, pdf)] if pdf else []
    if sha:
        try:
            log = _profile.at(_profile.UPLOADS, root)
            for l in open(log, encoding="utf-8"):
                if sha in l:
                    r = _gjson.loads(l)
                    if r.get("sha") == sha and r.get("source"):
                        cands.append(_abs_resume(root or _profile.PROFILE, r["source"]))
        except (OSError, ValueError):
            pass
    for c in cands:
        m = _gos.path.splitext(c)[0] + ".md"
        if c and _gos.path.exists(m):
            return m
    return ""


def resume_text_check(fm, jd, sent, root=None):
    """Run wording checks against the uploaded resume's Markdown source."""
    sha, pdf = sent
    if not pdf and not sha:
        return [], []
    md = resume_md_for(root, pdf, sha)
    if not md:
        return [], ["RESUME TEXT: no .md beside the PDF being sent (%s); check CENTOIST_PROFILE. The wording rules were not checked"
                    % (pdf or sha)]
    try:
        cl = _load("content_lint.py")
        out = cl.resume_lint(_Path(md).read_text(encoding="utf-8"), jd)
    except Exception as e:   # noqa: BLE001
        return [], ["RESUME TEXT: wording rules not checked (%s)" % str(e)[:80]]
    fails, warns = [], []
    for x in out:
        (warns if x.startswith("WARN:") else fails).append("RESUME TEXT: %s (%s)" % (x, _profile.rel(md, root or _profile.PROFILE)))
    return fails, warns


def base_pdf_for(root, name, fm):
    """Return the base PDF for an uploaded resume filename."""
    trk = _TRACK_PDF.get(name.lower())
    if not trk:
        return ""
    path = _profile.at(_profile.resume_path(trk), root)   # look in root's profile, not the live one
    if not path.is_file():
        pdfs = (p for p in path.parent.glob("*") if p.is_file() and p.suffix.lower() == ".pdf")
        path = max(pdfs, key=lambda p: p.stat().st_mtime, default=path)
    return str(path)


def keyword_floor_check(fm, jd, sent, root=None, rev=None):
    """(fails, warns): a tailored copy never matches fewer required JD skills word for word than the base it came from
    (modes/tailor.md -> Experience bank and tailored resumes: 'Literal coverage must not drop below the base's').
    Only for a copy under resumes/archive/ (an unmodified base needs no comparison). rev: resume_eval, for tests."""
    sha, pdf = sent
    path = _abs_resume(root, pdf)
    archive = _profile.at(_profile.RESUMES_ARCHIVE, root)
    if not path or not jd.strip() or archive not in _Path(path).parents:
        return [], []
    name = _gre.sub(r"^[0-9a-f]{12}-", "", _gos.path.basename(path))
    base = base_pdf_for(root, name, fm)
    if not base:
        return [], []
    if not (_gos.path.exists(path) and _gos.path.exists(base)):
        return [], ["KEYWORDS: tailored-vs-base keyword check not run (%s missing, check CENTOIST_PROFILE)"
                    % (path if not _gos.path.exists(path) else base)]
    try:
        rev = rev or _load(_gos.path.join("cli", "resume_eval.py"))
        ok = lambda p: {r["skill"] for r in rev.keyword_check(jd, rev.resume_text(p))["rows"]
                        if r["kind"] == "req" and r["status"] == "ok"}
        mine, theirs = ok(path), ok(base)
    except Exception as e:   # noqa: BLE001
        return [], ["KEYWORDS: tailored-vs-base keyword check not run (%s)" % str(e)[:80]]
    if len(mine) < len(theirs):
        rel = _profile.rel(base, root or _profile.PROFILE)
        return ["KEYWORDS: the tailored copy matches %d required JD skills word for word, its base %s matched %d (never "
                "below the base's); put back: %s" % (len(mine), rel, len(theirs), ", ".join(sorted(theirs - mine)))], []
    return [], []


def bank_unresolved(fm):
    """Flag relevant experience missing from the resume."""
    kw = str(fm.get("keyword_check") or "")
    m = _gre.search(r"BANK HAS IT \([^)]*\): (.*?)(?:; [A-Z][A-Za-z ]+[:(]|$)", kw)
    if not m:
        return []
    skills = [p.split(" -> ")[0].strip() for p in m.group(1).split(", ") if " -> " in p]
    skip = {e.split(":", 1)[0].strip().lower() for e in _gre.split(r"[;\n]", str(fm.get("bank_skip") or ""))}
    left = [s for s in skills if s.lower() not in skip]
    return ["BANK: the experience bank shows %s in real work but the resume has no bullet for it (resume_eval.py kw "
            "-v JOB --resume PDF lists where); add a bullet, or record why under bank_skip: in the job file" % s
            for s in left]


def sent_resume(url, fm, job=None):
    """(sha12, pdf path from pipeline/) of the resume this form is sending: the latest upload logged on this form
    (uploads.jsonl), else the job file's resume_file / resume_sha; ('', '') when neither says."""
    r = logged_form_upload(url, row=True, job=job)
    if r and r.get("sha"):
        source = r.get("source") or r.get("file")
        return str(r["sha"]), _profile.rel(_profile.PROFILE / source) if source else ""
    rf = str(fm.get("resume_file") or "")
    m = _gre.search(r"(?:^|/)([0-9a-f]{12})-[^/]*$", rf)
    sha = str(fm.get("resume_sha") or "") or (m.group(1) if m else "")
    return sha, (_profile.rel(_profile.PROFILE / rf) if rf else "")


def keyword_sha_check(fm, sent_sha, pdf=""):
    """Verify that keyword review covered the actual PDF being sent."""
    if not str(fm.get("keyword_check") or "").strip():
        return [], []
    ksha = str(fm.get("keyword_check_sha") or "").strip()
    if not ksha:
        return [], ["KEYWORDS: keyword_check has no keyword_check_sha (older file), so it may be from another PDF; "
                    "rerun resume_eval.py kw JOB --resume %s --write" % (pdf or "<the PDF sent>")]
    if sent_sha and ksha != sent_sha:
        return ["KEYWORDS: keyword_check is from another PDF (%s vs %s): rerun resume_eval.py kw JOB --resume %s --write"
                % (ksha, sent_sha, pdf or "<the PDF sent>")], []
    return [], []


_EMPLOYER_SEARCH = _gre.compile(r"employer(?:'s)? (site|posting|board|ats|careers?( page)?)\b[^.\n]{0,80}\b(none|not found|no\b|nothing)"
                                r"|no employer posting|not on (the|its) (own )?(site|board|careers)", _gre.I)


def easy_apply_check(fm, text, url):
    """Check Easy Apply channel, repost and applicant-count rules, respecting a recorded release."""
    if "linkedin.com" not in (url or "").lower():
        return [], []
    fails, warns = [], []
    import jobfiles as _jf
    head = _jf.head(text).partition("\n---\n")[0]
    notes = _jf.section(text, "Notes", to_end=True) or ""   # our ## Notes heading line, above the JD (#7)
    released = _gre.search(r"^released:\s*\S", head, _gre.M)
    try:
        score = int(str(fm.get("score") or 0))
    except ValueError:
        score = 0
    def _count(v):
        # applicants_premium is sometimes the text it was read from ("Applicants (Easy Apply) 109, read ...")
        m = _gre.search(r"\d+", str(v or "").replace(",", ""))
        return int(m.group(0)) if m else 0
    appl = max(_count(fm.get("applicants_premium")), _count(fm.get("applicants")))
    apply_url = str(fm.get("apply_url") or "")
    ats = str(fm.get("ats") or "").strip().lower()
    if not released:
        # rule 1: one channel, the employer's site first. A job file that already names the employer's posting is
        # applied there, never through Easy Apply as well
        if (apply_url and "linkedin.com" not in apply_url.lower()) or (ats and ats != "linkedin"):
            fails.append("EASY APPLY: the job file names the employer's own posting (ats %s, apply_url %s); apply there, "
                         "never through both" % (ats or "-", apply_url[:70] or "-"))
        if appl > 100 and score < 7:
            fails.append("EASY APPLY: %d applicants needs a score of 7+ (score %d); apply on the "
                         "employer's site or skip, unless the user releases it" % (appl, score))
        if _gre.search(r"(?<!not )(?<!never )(?<!never been )(?<!no ')(?<!no \")(?<!no )\breposted\b", str(fm.get("posted_raw") or "") + "\n" + notes, _gre.I):
            fails.append("EASY APPLY: a LinkedIn repost; "
                         "apply on the employer's site or skip, unless the user releases it")
    if not _EMPLOYER_SEARCH.search(notes):
        warns.append("EASY APPLY: Notes record no search for the employer's own posting (rule 1: board, freehire, "
                     "ats_resolve.py, careers page); apply there instead when it exists")
    return fails, warns


def gate(job_path=None, verbose=True):
    """Collect the attached tab's answers and run gate_check. Prints FAIL / WARN lines; returns (fails, warns)."""
    import jobfiles as _jf
    url = page_info().get("url") or js("location.href")  # a dialog pending in another tab hides "url"
    if not job_path:   # the job approved on this tab first (run/approve.py), else the one this tab's posting names
        import submit_policy as _sp
        if _sp.mode() == "hold":
            job_path = _sp.bound_job(_gate_tab())
        job_path = job_path or gate_job_for(url)
    if not job_path:
        f = ["GATE: no active job file matches this tab (%s); pass JOB=" % url[:80]]
        print("\n".join("   FAIL " + x for x in f))
        return f, []
    try:
        text = open(job_path, encoding="utf-8").read()
    except (OSError, UnicodeError):
        failure = "GATE: the job file could not be read"
        if verbose:
            print("   FAIL", failure)
        return [failure], []
    fm = _jf.frontmatter(text)
    jd = _jf.jd_text(text)
    # our heading lines only: a ## Notes or ## Essay drafts in the JD or quoted in triage text is never read (#7)
    notes = _jf.section(text, "Notes", to_end=True) or ""
    data = _gjson.loads(js(GATE_JS) or "{}")
    sr_fails, sr_warns = sr_fold(data, url)
    if _jf.ai_hold(job_path, data.get("body") or ""):
        fm["hold"] = _jf.AI_HOLD
    tier_errs = []
    data["tiers"] = _ashby_tiers(str(fm.get("apply_url") or fm.get("url") or ""), tier_errs)
    data["tiers_unknown"] = bool(tier_errs)
    if not any(_SPONSOR.search(q["q"]) or _AUTH.search(q["q"]) for q in data.get("qa", [])):
        data["qa"] = data.get("qa", []) + review_qa(data.get("body", ""))     # read-only review page
    data["qa"] = [x for x in data.get("qa", []) if not sensitive(x)]
    data["posting_locs"], ploc_err = posting_locations([url, str(fm.get("apply_url") or ""), str(fm.get("url") or "")])
    drafts = _jf.essays(job_path)
    fails, warns = gate_check(fm, jd, notes, data, company=str(fm.get("company") or ""), drafts=drafts)
    fails += sr_fails
    warns += sr_warns
    fails += hold_check(text)
    try:
        import heads_up as _hu
        po = _hu.portal_only(str(fm.get("company") or ""), url)
        if po:
            fails.append(po)
    except ImportError:
        pass
    try:    # same-company sign-off; a sponsorship answer that differs from one sent there in 60 days
        import same_company as _sc
        co = str(fm.get("company") or "")
        sc_fail = _sc.check(job_path, text, co)
        if sc_fail:
            fails.append(sc_fail)
        cur = next((v for v in (_sc.needs_sponsorship(qa.get("q", ""), qa.get("a", "")) for qa in data.get("qa", []))
                    if v is not None), None)
        mm = _sc.sponsorship_mismatch(co, cur, exclude=job_path)
        if mm:
            warns.append(mm)
    except ImportError:
        pass
    ea_f, ea_w = easy_apply_check(fm, text, url)
    fails += ea_f
    warns += ea_w
    if ploc_err:
        warns.append("LOCATION: the posting's own location could not be fetched (%s); compare it with the job file's "
                     "location by hand" % ploc_err)
    if tier_errs:
        warns.append("SALARY: Ashby pay tiers could not be fetched (%s); a salary answer was checked against the "
                     "JD's range only" % tier_errs[0])
    if "wellfound.com" in url:
        wellfound_resume_check(fails, warns)
    if _NO_RESUME in fails and \
       not _gre.search(r"\b(resume|résumé|cv)\b", data.get("body", ""), _gre.I):
        # a final page with no resume field at all: accept the upload logged earlier on this same form
        up = logged_form_upload(url, job=job_path)
        if up:
            fails.remove(_NO_RESUME)
            warns.append("RESUME: this page has no resume field; uploaded earlier on this form: %s. Check it is "
                         "this job's tailored copy" % up)
    sent = sent_resume(url, fm, job=job_path)
    kfails, kwarns = keyword_sha_check(fm, *sent)
    warns += kwarns
    for f_, w_ in (resume_text_check(fm, jd, sent), keyword_floor_check(fm, jd, sent)):
        kfails += f_
        warns += w_
    fails = kfails + bank_unresolved(fm) + gaps_unresolved(text) + fails
    sec = _jf.section(text, "Essay drafts") or ""
    heads = _gre.findall(r"(?m)^### ", sec)
    if len(heads) > len(drafts):
        fails.insert(0, "ESSAY: %d essay headings in the job file but only %d drafts parse (jobfiles.essays): a box may "
                        "have been skipped" % (len(heads), len(drafts)))
    try:
        import answers_log as _al
        _al.record(job_path, url, data["qa"], "PASS" if not fails else "FAIL %d" % len(fails), source="gate")
    except Exception:
        pass
    if verbose:
        print("== GATE", _gos.path.basename(job_path), "|", len(data.get("qa", [])), "answers read |",
              "PASS" if not fails else "%d FAIL" % len(fails))
        for x in fails:
            print("   FAIL", x)
        for x in warns:
            print("   WARN", x)
    return fails, warns
