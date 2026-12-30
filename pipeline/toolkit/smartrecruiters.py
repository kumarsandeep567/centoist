"""SmartRecruiters one-click apply (jobs.smartrecruiters.com/oneclick-ui/company/{co}/publication/{id}). Needs core.py. Every field is inside nested shadow roots (spl-* web components).

    load("smartrecruiters"); attach("oneclick-ui/company/<tenant>")
    sr_profile(resume_pdf(track)); sr_city(); sr_next()
    for q in sr_questions(): print(q)                 # page 2 (/screening): labels, types, options
    sr_select("<id prefix>", "No"); sr_radio(0, "Yes")   # question uuid prefix / radio group index

The posting's "I'm interested" link opens the form. Page 2 carries its question list as JSON in the `definition`
attribute of sr-screening-questions-form. Consent / "truthful and accurate" / "Select all - acknowledge" checkboxes
are the user's: never tick them.
"""
from sensitive_fields import safe_fields
import profile as _profile
import json
import re as _sr_re

_DEEP = r"""((sel)=>{let res=null;const walk=(root)=>{const h=root.querySelector(sel);if(h){res=h;return}for(const e of root.querySelectorAll('*'))if(e.shadowRoot&&!res)walk(e.shadowRoot)};walk(document);return res})"""
# the one shadow-root walker: the filler below, sr_questions and the pre-submit gate (SR_FORM_JS, inside gate.GATE_JS)
# all use it, so they see the same elements in the same order (radio group N here is radio group N in the gate)
_ALL = r"""((sel,top)=>{const out=[];const walk=(root)=>{for(const e of root.querySelectorAll(sel))out.push(e);for(const e of root.querySelectorAll('*'))if(e.shadowRoot)walk(e.shadowRoot)};walk(top||document);return out})"""


def sr_deep(sel):
    """JS expression for the first element matching `sel` anywhere in the shadow trees."""
    return "%s(%s)" % (_DEEP, json.dumps(sel))


def sr_deep_id(id_):
    """JS expression for the first element with exact `id_` anywhere in the shadow trees (issue #8)."""
    return "%s('[id=\"'+CSS.escape(%s)+'\"]')" % (_DEEP, json.dumps(id_))


def sr_all(sel):
    return "%s(%s)" % (_ALL, json.dumps(sel))


def _sr_type_expr(e, v):
    js("(%s).scrollIntoView({block:'center'})" % e); wait(0.3); click_expr(e); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); type_text(v); wait(0.5)
    return js("JSON.stringify((%s).value)" % e)


def sr_type(sel, v):
    return _sr_type_expr(sr_deep(sel), v)


def sr_profile(resume_path, first=None, last=None, email=None,
               phone=None, linkedin=None,
               website=None):
    """Page 1: name, email (twice), phone, LinkedIn, website and the Resume dropzone (not the autofill one at the top)."""
    pro = _profile.contact()
    first = first if first is not None else pro["first_name"]
    last = last if last is not None else pro["last_name"]
    email = email if email is not None else pro["email"]
    phone = phone if phone is not None else pro["phone"]
    linkedin = linkedin if linkedin is not None else pro.get("linkedin", "")
    website = website if website is not None else pro.get("website", "")
    for sel, v in [("#first-name-input", first), ("#last-name-input", last), ("#email-input", email),
                   ("#confirm-email-input", email), ("input[type=tel]", phone), ("#linkedin-input", linkedin),
                   ("#website-input", website)]:
        if v and js("!!(%s)" % sr_deep(sel)):
            sr_type(sel, v)
    files = js("%s.map(e=>e.id)" % sr_all("input[type=file]"))
    resume_id = files[-1] if files else None          # the last dropzone is "Your Profiles -> Resume"
    if resume_id:
        upload(sr_deep_id(resume_id), resume_path); wait(8)
    return {"files": files, "resume_input": resume_id}


def sr_city():
    """Try the profile city, then the profile ZIP on postal-code-only tenants."""
    import re
    pro = _profile.contact()
    typed, rx = pro["location_typed"], pro["location_rx"]
    postal = _profile.address().get("zip")
    fallback = [(postal, "^" + re.escape(postal) + r"\b")] if postal else []
    cid = js("(%s.find(e=>e.getAttribute('role')==='combobox'&&e.type==='text')||{}).id" % sr_all("input"))
    menu = sr_deep_id("menu-%s" % cid)
    seen = []
    for t, r in ((typed, rx),) + tuple(fallback or ()):
        _sr_type_expr(sr_deep_id(cid), t); wait(2.5)
        opt = "[...(%s).querySelectorAll('*')].find(c=>c.tagName==='SPL-SELECT-OPTION'&&new RegExp(%s).test((c.innerText||c.textContent).trim()))" % (menu, json.dumps(r))
        if js("!!(%s)" % opt):
            click_expr(opt); wait(1.5)
            return js("JSON.stringify((%s).value)" % sr_deep_id(cid))[:120]
        seen.append((t, js("[...(%s).children].map(c=>(c.innerText||c.textContent).trim()).slice(0,8)" % menu)))
    return "NO OPTION %s in %s" % (rx, seen)


def sr_next(label="Next"):
    """Click the visible spl-button / button with this exact text; click_expr classifies it (strict, with the label:
    "Submit" needs submit_guard, an unreadable control is refused)."""
    b = "%s.find(e=>(e.innerText||'').trim()===%s&&e.getBoundingClientRect().width>0)" % (sr_all("spl-button,button"), json.dumps(label))
    click_expr(b, label, strict=True); wait(6)
    return page_info()["url"]


def sr_questions():
    """[(uuid prefix, type, required, label, options)] from the screening form's definition JSON."""
    defs = js("%s.map(e=>e.getAttribute('definition'))" % sr_all("sr-screening-questions-form")) or []
    return [(qid[:8], typ, req, lab[:120], list(opts.values())) for qid, _f, typ, req, lab, opts in sr_definition(defs)]


def sr_select(uuid_prefix, want):
    """spl-autocomplete#question_<uuid>: click the host; if no options show, type the option text; click it."""
    qid = js("(%s.find(e=>e.id.startsWith(%s))||{}).id" % (sr_all("[id^=question_]"), json.dumps("question_" + uuid_prefix)))
    if not qid:
        return "NO QUESTION " + uuid_prefix
    h = sr_deep_id(qid)
    js("(%s).scrollIntoView({block:'center'})" % h); wait(0.5); click_expr(h); wait(2)
    opts = sr_all("spl-select-option,[role=option]")
    vis = "%s.filter(o=>o.getBoundingClientRect().width>0)" % opts
    if not js("%s.length" % vis):
        type_text(want); wait(2.5)
    o = "%s.find(o=>(o.innerText||o.textContent).trim()===%s)" % (vis, json.dumps(want))
    if not js("!!(%s)" % o):
        inner = "((h)=>(h.shadowRoot&&h.shadowRoot.querySelector('input'))||h.querySelector('input')||h)(%s)" % h
        click_expr(inner); wait(0.8); type_text(want[:12]); wait(2.5)
    if not js("!!(%s)" % o):
        inner = "((h)=>(h.shadowRoot&&h.shadowRoot.querySelector('input'))||h.querySelector('input')||h)(%s)" % h
        click_at_xy(*js("(()=>{const b=(%s).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()" % inner)); wait(1.5)
    if not js("!!(%s)" % o):
        press_key('Escape'); return "NO OPTION %s" % want
    xy = js("(()=>{const b=(%s).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()" % o)
    click_expr(o); wait(1)
    v = js("JSON.stringify((%s).value)" % h)
    if v in (None, "null", '""', "undefined") and xy:   # the click_expr did not register: click it for real
        click_at_xy(*xy); wait(1); v = js("JSON.stringify((%s).value)" % h)
    return v


def sr_radio(group_index, want):
    """Yes/No questions are spl-radio hosts (label attr) inside unlabelled spl-radio-group elements, in page order."""
    g = "%s[%d]" % (sr_all("spl-radio-group"), group_index)
    r = "[...(%s).querySelectorAll('spl-radio')].find(r=>r.getAttribute('label')===%s)" % (g, json.dumps(want))
    if not js("!!(%s)" % r):
        r = "%s.filter(r=>(%s).contains(r)||r.closest('spl-radio-group')===(%s)).find(r=>r.getAttribute('label')===%s)" % (sr_all("spl-radio"), g, g, json.dumps(want))
    js("(%s).scrollIntoView({block:'center'})" % r); wait(0.3); click_expr(r); wait(0.8)
    return js("(%s).checked" % r)


def sr_text(uuid_prefix, v):
    """Locate the input inside the screening question's shadow root."""
    qid = js("(%s.find(e=>e.id.startsWith(%s))||{}).id" % (sr_all("[id^=question_]"), json.dumps("question_" + uuid_prefix)))
    if not qid:
        return "NO QUESTION " + uuid_prefix
    deep = "%s.find(e=>e.id===%s)" % (sr_all("input,textarea"), json.dumps(qid))
    if js("!!(%s)" % deep):
        inner = deep
    else:
        host = sr_deep_id(qid)
        inner = "((h)=>h.tagName==='INPUT'||h.tagName==='TEXTAREA'?h:(h.shadowRoot&&h.shadowRoot.querySelector('input,textarea'))||h.querySelector('input,textarea'))(%s)" % host
    js("(%s).scrollIntoView({block:'center'})" % inner); click_expr(inner); wait(0.3)
    press_key('a', modifiers=2); press_key('Backspace'); type_text(v); wait(0.5)
    return js("(%s).value" % inner)


def sr_submit():
    """Click Submit on the screening page (the user ticked the privacy / consent boxes); returns the URL (/success).
    submit_guard() first, unconditionally: the send never depends on reading the control."""
    submit_guard()
    return sr_next("Submit")



SR_FORM_URL = _sr_re.compile(r"smartrecruiters\.com/oneclick-ui", _sr_re.I)

# a function expression (gate.GATE_JS calls it); returns a plain object: defs, fields, radios, checks, files, honey, body
SR_FORM_JS = safe_fields(r"""(()=>{
 const ALL=__ALL__;
 const R=e=>{try{const b=e.getBoundingClientRect();return b.width>0&&b.height>0}catch(x){return false}};
 const T=s=>String(s==null?'':s).replace(/\s+/g,' ').trim();
 const all=ALL('*');
 const up=n=>n.parentElement||((n.getRootNode&&n.getRootNode().host)||null);
 const hosts=e=>{const out=[];let n=up(e);for(let k=0;k<40&&n;k++){out.push(n);n=up(n)}return out};
 const qhost=e=>{for(const h of hosts(e))if(/^question_/.test(h.id||''))return h.id;return ''};
 const deepVis=e=>{if(R(e))return true;const sub=[...(e.shadowRoot?e.shadowRoot.querySelectorAll('*'):[]),...e.querySelectorAll('*')];for(let i=0;i<sub.length&&i<400;i++)if(R(sub[i]))return true;return false};
 const val=v=>{if(v==null)return '';if(typeof v==='string')return v;try{return JSON.stringify(v)}catch(x){return String(v)}};
 const labelOf=e=>{
   const a=e.getAttribute&&e.getAttribute('aria-label');if(a)return T(a);
   try{if(e.id){const r=e.getRootNode();const l=r.querySelector&&r.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(l&&T(l.textContent))return T(l.textContent)}}catch(x){}
   const lb=e.closest&&e.closest('label');if(lb&&T(lb.textContent))return T(lb.textContent);
   for(const h of hosts(e).slice(0,4)){const l=h.getAttribute&&(h.getAttribute('label')||h.getAttribute('aria-label'));if(l)return T(l)}
   return T(e.getAttribute&&e.getAttribute('placeholder'))};
 // flat-tree text (shadow content in render order): the gate's body, and the text before each radio group / checkbox
 const SKIP={SCRIPT:1,STYLE:1,TEMPLATE:1,NOSCRIPT:1};let buf='';const before=new Map();
 const mark=e=>{before.set(e,buf.slice(-600))};
 const flat=n=>{
   if(buf.length>120000)return;
   if(n.nodeType===3){buf+=n.nodeValue;return}
   if(n.nodeType!==1&&n.nodeType!==11)return;
   let block=false;
   if(n.nodeType===1){
     if(SKIP[n.tagName]||n.tagName==='TEXTAREA'&&sensitive(n,labelOf(n)))return;
     // display:none only (checkVisibility() is false for display:contents hosts, whose shadow content is shown)
     let d='';try{d=getComputedStyle(n).display||''}catch(x){}
     if(d==='none')return;
     block=!!d&&!/^inline|^contents/.test(d);
     const t=n.tagName;if(t==='SPL-RADIO-GROUP'||t==='SPL-CHECKBOX'||(t==='INPUT'&&(n.type==='checkbox'||n.type==='radio')))mark(n);
     if(t==='BR'){buf+='\n';return}
   }
   if(block)buf+='\n';
   if(n.nodeType===1&&n.tagName==='SLOT'){const as=n.assignedNodes({flatten:true});for(const c of (as.length?as:n.childNodes))flat(c)}
   else if(n.nodeType===1&&n.shadowRoot)flat(n.shadowRoot);
   else for(const c of n.childNodes)flat(c);
   if(block)buf+='\n'};
 if(document.body)flat(document.body);
 const near=e=>{const s=(before.get(e)||'').split('\n').map(T).filter(Boolean);return s.slice(-3)};
 const out={defs:[],fields:[],radios:[],checks:[],files:[],honey:[],body:''};
 for(const e of all)if(e.tagName==='SR-SCREENING-QUESTIONS-FORM'){const d=e.getAttribute('definition');if(d)out.defs.push(d)}
 for(const e of all){
   const t=e.tagName,isQ=/^question_/.test(e.id||'');
   if(!(t==='INPUT'||t==='TEXTAREA'||t==='SELECT'||isQ))continue;
   if(t==='SPL-RADIO-GROUP'||t==='SPL-RADIO')continue;
   const ty=(e.type||'').toLowerCase();
   if(t==='INPUT'&&['hidden','submit','button','image','reset','radio'].includes(ty))continue;
   if(/recaptcha/i.test((e.name||'')+(e.id||'')))continue;
   if(t==='INPUT'&&ty==='checkbox')continue;      // read below with the checkbox hosts
   if(sensitive(e,labelOf(e)))continue;
   const hint=((e.name||'')+' '+(e.id||'')+' '+(e.placeholder||'')+' '+labelOf(e)).toLowerCase();
   if(/leave (this )?(field )?blank|honeypot|^nickname_|do not fill/.test(hint)){out.honey.push([hint.slice(0,60),val(e.value)]);continue}
   if(t==='INPUT'&&ty==='file'){if(e.files&&e.files[0])out.files.push(e.files[0].name);continue}
   let v=t==='SELECT'?((e.selectedIndex>=0&&e.options[e.selectedIndex])?(e.selectedIndex===0&&e.options[0].value===''?'':e.options[e.selectedIndex].text):''):val(e.value);
   out.fields.push({id:e.id||'',tag:t,type:ty,v:v.slice(0,4000),req:!!(e.required===true||e.hasAttribute('required')||e.getAttribute('aria-required')==='true'),
     vis:deepVis(e),label:labelOf(e).slice(0,600),qh:isQ?'':qhost(e),name:e.name||''});
 }
 for(const g of all){
   if(g.tagName!=='SPL-RADIO-GROUP'||sensitive(g,labelOf(g)))continue;
   const RS='spl-radio,input[type=radio]';
   const rs=[...ALL(RS,g),...(g.shadowRoot?ALL(RS,g.shadowRoot):[])];
   if(rs.some(x=>sensitive(x,labelOf(x))))continue;
   const hostR=rs.filter(x=>x.tagName==='SPL-RADIO');const use=hostR.length?hostR:rs;
   const lab=x=>T(x.getAttribute('label')||x.getAttribute('aria-label')||x.value||x.textContent);
   const on=x=>x.checked===true||(x.checked!==false&&x.hasAttribute('checked'));
   const c=use.find(on);
   out.radios.push({id:g.id||'',qh:/^question_/.test(g.id||'')?g.id:qhost(g),opts:use.map(lab),checked:c?lab(c):'',
     req:!!(g.required===true||g.hasAttribute('required')||g.getAttribute('aria-required')==='true'),vis:deepVis(g),
     label:T(g.getAttribute('label')||g.getAttribute('aria-label')),near:near(g)});
 }
 const inHost=new Set();
 for(const h of all)if(h.tagName==='SPL-CHECKBOX'){const sub=[...(h.shadowRoot?h.shadowRoot.querySelectorAll('input[type=checkbox]'):[]),...h.querySelectorAll('input[type=checkbox]')];for(const x of sub)inHost.add(x)}
 for(const e of all){
   const isHost=e.tagName==='SPL-CHECKBOX';
   if(!(isHost||(e.tagName==='INPUT'&&e.type==='checkbox'&&!inHost.has(e))))continue;
   const inner=isHost?([...(e.shadowRoot?e.shadowRoot.querySelectorAll('input[type=checkbox]'):[]),...e.querySelectorAll('input[type=checkbox]')][0]||null):null;
   if(sensitive(e,labelOf(e))||sensitive(inner))continue;
   const on=e.checked===true||(e.checked!==false&&e.hasAttribute('checked'))||!!(inner&&inner.checked);
   const own=T(e.getAttribute('label')||e.getAttribute('aria-label')||(isHost?e.textContent:'')||labelOf(e)||(inner?labelOf(inner):''));
   out.checks.push({id:e.id||'',qh:/^question_/.test(e.id||'')?e.id:qhost(e),label:own.slice(0,600),checked:on,
     req:!!(e.required===true||e.hasAttribute('required')||e.getAttribute('aria-required')==='true'||(inner&&inner.required)),vis:deepVis(e),near:near(e)});
 }
 out.body=buf.replace(/[ \t\u00a0]+/g,' ').replace(/\n\s*\n+/g,'\n').trim().slice(0,60000);
 return out})""").replace("__ALL__", _ALL)

# definition field type -> the gate's qa kind (gate_check keys its checks on these)
_SR_KIND = {"TEXTAREA": "textarea", "INPUT_TEXT": "text", "DATE": "text", "NUMBER": "text", "SINGLE_SELECT": "select",
            "MULTI_SELECT": "select", "RADIO": "radio", "CHECKBOX": "checkbox"}
_SR_TAG = _sr_re.compile(r"<[^>]+>")


def _sr_t(s):
    return _sr_re.sub(r"\s+", " ", _SR_TAG.sub(" ", str(s or ""))).strip()


def _sr_qs(s):
    """GATE_JS's QS(): a long label keeps its head and tail (the real question often ends a long preamble)."""
    return s[:300] + " ... " + s[-300:] if len(s) > 600 else s


def _sr_norm(s):
    return _sr_re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def sr_definition(defs):
    """[(question id, field id, TYPE, required, label, {option id: label})] from the definition JSON strings: one row
    per field (an EEO question with gender + ethnicity fields gives two, labelled "<question> <field>")."""
    out = []
    for dj in defs or []:
        try:
            d = json.loads(dj) if isinstance(dj, str) else dj
        except ValueError:
            continue
        for q in (d or {}).get("questions", []) or []:
            fields = q.get("fields") or []
            ql = _sr_t(q.get("label"))
            for f in fields:
                lab = ql
                fl = _sr_t(f.get("label"))
                if fl and _sr_norm(fl) != _sr_norm(ql) and len(fields) > 1:
                    lab = "%s %s" % (ql, fl) if ql else fl
                elif not lab:
                    lab = fl
                opts = {}
                for v in f.get("values") or []:
                    if isinstance(v, dict):
                        opts[str(v.get("id", v.get("label", "")))] = _sr_t(v.get("label"))
                out.append((str(q.get("id") or ""), str(f.get("id") or ""), str(f.get("type") or "").upper(),
                            bool(f.get("required")), lab, opts))
    return out


def _sr_map_value(v, opts):
    """A select / multiselect value as option labels: a JSON array of option ids -> 'A; B'; an option id -> its
    label; a chosen label stays as it is; ids not in the definition are counted."""
    v = str(v or "").strip()
    if not v or v in ("[]", "null", "undefined", '""'):
        return ""
    vals = None
    if v[:1] in "[{\"":
        try:
            p = json.loads(v)
            vals = p if isinstance(p, list) else [p]
        except ValueError:
            vals = None
    if vals is None:
        return opts.get(v, v)
    labs, unknown = [], 0
    for x in vals:
        if isinstance(x, dict):
            x = x.get("label") or x.get("id") or x.get("value") or ""
        x = str(x)
        if x in opts:
            labs.append(opts[x])
        elif x in opts.values():
            labs.append(x)
        elif x:
            unknown += 1
    if unknown and not labs:
        return "%d option(s) chosen" % unknown
    if unknown:
        labs.append("+%d option(s) not in the definition" % unknown)
    return "; ".join(labs)


def _sr_ids_for(qid, fid, nfields):
    """DOM ids that belong to this question field: question_<uuid> for a one-field question, question_<uuid>_<field>
    for one of several (EEO gender / ethnicity)."""
    base = "question_" + qid
    if nfields > 1 and fid:
        return lambda i: i == base + "_" + fid or i.startswith(base + "_" + fid + "_")
    return lambda i: i == base or i.startswith(base + "_")


def _sr_pick(cands, is_own, text):
    """The record carrying the answer among a question's elements (same-id copies, its host, the inputs inside it).
    Visible ones only when there are any. A text question: the real input / textarea first, then any element. A
    select: the element carrying the question id (spl-autocomplete / multiselect host, or an input that carries the
    id itself), then hosts inside it; never the search box inside an autocomplete, whose text is typed, not chosen."""
    vis = [c for c in cands if c.get("vis")] or list(cands)
    real = lambda c: c.get("tag") in ("INPUT", "TEXTAREA", "SELECT")
    own = lambda c: is_own(str(c.get("id") or ""))
    if text:
        order = [c for c in vis if real(c) and own(c)] + [c for c in vis if real(c) and not own(c)] + \
                [c for c in vis if not real(c)]
    else:
        order = [c for c in vis if own(c) and not real(c)] + [c for c in vis if not own(c) and not real(c)] + \
                [c for c in vis if own(c) and real(c)]
    return next((c for c in order if str(c.get("v") or "").strip()), order[0] if order else None)


def _sr_radio_match(radios, qfields):
    """{radio group index: index into qfields}. By the question id on the group or a host around it; else by the
    group's own label or the text line just before it; else by the last lines before it; else by order when the
    unmatched visible groups and RADIO fields are the same count. Unmatched groups are reported by their nearby text."""
    rf = [j for j, f in enumerate(qfields) if f[2] == "RADIO"]
    nq = {}
    for f in qfields:
        nq[f[0]] = nq.get(f[0], 0) + 1
    got, used = {}, set()

    def hit(lab, txt):
        return bool(lab and txt and (lab[:80] in txt or (len(txt) > 15 and txt[-80:] in lab)))

    for i, g in enumerate(radios):
        qh = str(g.get("qh") or "")
        j = next((j for j in rf if j not in used and qh and _sr_ids_for(qfields[j][0], qfields[j][1], nq[qfields[j][0]])(qh)), None)
        if j is not None:
            got[i] = j
            used.add(j)
    for texts in (lambda g: [str(g.get("label") or ""), (list(g.get("near") or [""]) or [""])[-1]],
                  lambda g: [" ".join(g.get("near") or [])]):
        for i, g in enumerate(radios):
            if i in got:
                continue
            for t in texts(g):
                t = _sr_norm(t)
                j = next((j for j in rf if j not in used and hit(_sr_norm(qfields[j][4]), t)), None)
                if j is not None:
                    got[i] = j
                    used.add(j)
                    break
    rest_g = [i for i in range(len(radios)) if i not in got and radios[i].get("vis", True)]
    rest_f = [j for j in rf if j not in used]
    if rest_g and len(rest_g) == len(rest_f):
        got.update(zip(rest_g, rest_f))
    return got


def sr_gate_fold(raw):
    """GATE_JS-shaped data from an SR_FORM_JS snapshot: qa [{q, a, k, n, s}], blank, bn, files, honey, body, plus
    reader_fails / reader_warns for what the reader could not match (gate.sr_fold adds them to the gate's lists)."""
    raw = raw or {}
    out = {"qa": [], "blank": [], "bn": [], "files": list(raw.get("files") or []), "honey": list(raw.get("honey") or []),
           "body": raw.get("body") or "", "reader_fails": [], "reader_warns": []}
    fields = list(raw.get("fields") or [])
    radios = list(raw.get("radios") or [])
    checks = list(raw.get("checks") or [])
    qf = sr_definition(raw.get("defs") or [])
    nf = {}
    for f in qf:
        nf[f[0]] = nf.get(f[0], 0) + 1
    # a question with several fields whose DOM ids do not end in the definition's field ids: its question_<uuid>_*
    # ids in page order, one per field
    by_order = {}
    for qid in [q for q, c in nf.items() if c > 1]:
        fids = [f[1] for f in qf if f[0] == qid]
        base = "question_" + qid + "_"
        ids = list(dict.fromkeys(str(x.get("id") or "") for x in fields + checks if str(x.get("id") or "").startswith(base)))
        if not any(i == base + fid or i.startswith(base + fid + "_") for i in ids for fid in fids if fid):
            sfx = list(dict.fromkeys(i[len(base):].split("_")[0] for i in ids))
            if len(sfx) == len(fids):
                by_order.update({(qid, fid): base + x for fid, x in zip(fids, sfx)})

    def add(q, a, k, n, req, s="own"):
        q = _sr_qs(q)
        if str(a or "").strip():
            out["qa"].append({"q": q, "a": str(a)[:4000], "k": k, "n": n, "s": s})
        elif req:
            out["blank"].append(q[:120])
            out["bn"].append({"q": q[:120], "n": n, "k": k, "s": s})

    rmatch = _sr_radio_match(radios, qf)
    r_by_f = {j: i for i, j in rmatch.items()}
    claimed, found, missing_req = set(), 0, []
    for fi, f in enumerate(qf):
        qid, fid, typ, req, lab, opts = f
        if typ == "INFORMATION":
            continue
        k = _SR_KIND.get(typ, "text")
        is_mine = _sr_ids_for(qid, fid, nf[qid])
        if (qid, fid) in by_order:
            _b = by_order[(qid, fid)]
            is_mine = lambda i, _b=_b: i == _b or i.startswith(_b + "_")
        cands = [x for x in fields if is_mine(str(x.get("id") or "")) or (x.get("qh") and is_mine(str(x.get("qh"))))]
        n = "question_%s%s" % (qid, ("_" + fid) if nf[qid] > 1 and fid else "")
        if typ == "RADIO" and fi in r_by_f:
            g = radios[r_by_f[fi]]
            found += 1
            add(lab, g.get("checked") or "", "radio", n, req or g.get("req"))
            continue
        if typ == "CHECKBOX":
            cb = [c for c in checks if is_mine(str(c.get("id") or "")) or (c.get("qh") and is_mine(str(c.get("qh"))))]
            for c in cb:
                claimed.add(id(c))
            if cb or cands:
                found += 1
                on = [c.get("label") or "Yes" for c in cb if c.get("checked")]
                if not cb:
                    v = str((_sr_pick(cands, is_mine, False) or {}).get("v") or "").strip().lower()
                    on = ["Yes"] if v in ("true", "on", "yes", "1") else []
                add(lab, "; ".join(on), "checkbox", n, req or any(c.get("req") for c in cb))
            elif req:
                missing_req.append(lab)
            continue
        for x in cands:
            claimed.add(id(x))
        if not cands:
            if req:
                missing_req.append(lab)
            continue
        # hidden copies of a question (a conditional one not shown) are not on the form
        if not any(x.get("vis") for x in cands):
            continue
        found += 1
        rec = _sr_pick(cands, is_mine, k in ("text", "textarea")) or {}
        v = str(rec.get("v") or "")
        if k in ("select", "radio"):
            v = _sr_map_value(v, opts)
        add(lab, v.strip(), k, n, req or any(x.get("req") for x in cands if is_mine(str(x.get("id") or ""))))
    # radio groups with no question in the definition (page 1, or a definition the page did not carry)
    for i, g in enumerate(radios):
        if i in rmatch or not g.get("vis", True):
            continue
        q = g.get("label") or (g.get("near") or [""])[-1] or "radio group %d" % i
        add(q, g.get("checked") or "", "radio", "spl-radio-group-%d" % i, g.get("req"), s="near")
    # checkboxes outside the definition: consent / certify boxes (the user's to tick; a required one unticked = BLANK)
    for i, c in enumerate(checks):
        if id(c) in claimed or not c.get("vis", True):
            continue
        q = c.get("label") or (c.get("near") or [""])[-1] or "checkbox %d" % i
        add(q, (c.get("label") or "Yes") if c.get("checked") else "", "checkbox", c.get("id") or "spl-checkbox-%d" % i,
            c.get("req"), s="own" if c.get("label") else "near")
    # profile fields (page 1) and any field that is not a definition question
    for x in fields:
        i = str(x.get("id") or "")
        if id(x) in claimed or x.get("qh") or i.startswith("question_") or not x.get("vis"):
            continue
        k = "textarea" if x.get("tag") == "TEXTAREA" else ("select" if x.get("tag") == "SELECT" else "text")
        q = x.get("label") or x.get("name") or i
        add(q, str(x.get("v") or "").strip(), k, i or x.get("name") or "", x.get("req"), s="own" if x.get("label") else "near")
    # question fields on the page that the definition does not list (no definition, or one the reader could not parse)
    for x in fields:
        i = str(x.get("id") or "")
        if id(x) in claimed or not i.startswith("question_") or not x.get("vis"):
            continue
        k = "textarea" if x.get("tag") == "TEXTAREA" else "text"
        add(x.get("label") or i, str(x.get("v") or "").strip(), k, i, x.get("req"), s="own" if x.get("label") else "near")
    real = [f for f in qf if f[2] != "INFORMATION"]
    if real and not found:
        out["reader_fails"].append("SMARTRECRUITERS: the screening definition lists %d questions but none was found on "
                                   "the page (smartrecruiters.SR_FORM_JS could not read this form); check every answer "
                                   "in the tab, FORCE=1 only after" % len(real))
    for lab in missing_req:
        out["reader_warns"].append("SMARTRECRUITERS: required question not on the page (conditional, or not read): %s"
                                   % lab[:100])
    return out
