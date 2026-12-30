"""Workday ({tenant}.wdN.myworkdayjobs.com). Needs core.py. The user creates the account and types the
password; never read input[type=password].

    load("workday"); attach("<tenant>.wd5")
    r = wd_run("Company", track)                 # whole flow; pauses for the user (sign-in, consents,
    print(r["paused_for"])                         # signature, unknown questions) and at Review; rerun
    wd_submit()                                    # after they act; submit only after re-reading Review
    wd_state()                                     # current step, errors, every control and value
    wd_select('How Did You Hear', 'LinkedIn'); wd_radio('former employee', 'No')
    wd_prompt('source--source', ['Job Board', 'LinkedIn'])   # nested multiselect prompt
    wd_list_pick(field_id, ['Computer Science'])
    wd_dedupe(); wd_remove_pills(['Marketing'])          # My Experience after a resume parse
    wd_text('base annual salary expectations', AMOUNT)   # questionnaire text boxes (type_into)
    # Questions can appear after an answer: match by text, not index.
    wd_digits("[id$='startDate-dateSectionMonth-input']", '03')
    wd_next()                                      # pageFooterNextButton (Save and Continue; refuses Submit)
    j = wd_job("jobs/FILE.md"); wd_open(j["url"])  # posting -> Apply -> Autofill with Resume; returns wd_step()
    wd_run(j["company"], j["track"], on_linkedin=j["on_linkedin"]); print(wd_review()); wd_submit()
    wd_edu_required()                              # only after "From / Degree is required" errors on My Experience

Check that the posting is still open before asking the user to create an account.
"""
from sensitive_fields import safe_fields
import re
from urllib.parse import unquote, urlsplit

import profile as _profile


def _wd_education():
    return [(e["school"].lower(), e["degree_rx"], str(e.get("start_year") or ""), str(e.get("end_year") or ""))
            for e in _profile.education()]


def _wd_fields():
    return {e["school"].lower(): e["fields"] for e in _profile.education()}


WD_EDU_ERR = re.compile(r"field (From|To \(Actual or Expected\)|Degree) is required", re.I)
# a degree option that is a requirement statement, an enrollment status or a diploma, not the degree itself
_WD_DEG_NOT = re.compile(r"diploma|required|enrol|accredit|program|standing|in related field", re.I)


def _wd_pick_degree(options, degree):
    """Prefer a plain degree option. Avoid picking an arbitrary specialization."""
    hits = [o for o in options if re.match(degree, o, re.I) and not _WD_DEG_NOT.search(o)]
    plain = [o for o in hits if re.fullmatch(r"(master|bachelor)('?s)?( degree)?", o, re.I)]
    if plain:
        return min(plain, key=len)
    return hits[0] if len(hits) == 1 else None


def wd_posting_url(url):
    """Accept one Workday posting. Drop tracking parameters and any application step."""
    if re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "https" or re.search(r"%2f|%5c", parts.path, re.I):
        return None
    if any(segment in (".", "..") for segment in unquote(parts.path).split("/")):
        return None
    path = re.sub(r"/apply(?:/.*)?$", "", parts.path.rstrip("/"))
    url = "https://" + parts.netloc.lower() + path
    if re.fullmatch(r"https://(?:[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?"
                    r"|wd\d+\.myworkdaysite\.com/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/[^/]+/)"
                    r"[^/]+/job/[^:]+", url):
        return url
    return None


def wd_posting_state(text, has_apply):
    """Classify visible posting text and an enabled Apply control. Never echo page content."""
    lines = [" ".join(line.lower().replace("\u2019", "'").split()).rstrip(".!") for line in text.splitlines()]
    if any(re.match(r"(?:access denied|too many requests|forbidden|verify you are human|"
                    r"sign in to continue|(?:http )?(?:error )?(?:403|429))\b", line) for line in lines):
        return "UNSURE", "access blocked or sign-in required"
    gone = any(re.fullmatch(r"the page you are looking for (?:doesn't|does not) exist|"
                            r"(?:this|the) (?:job|job posting|position) (?:is no longer available|has been removed)",
                            line) for line in lines)
    if gone and has_apply:
        return "UNSURE", "removal message and Apply both visible"
    if gone:
        return "GONE", "Workday reports the posting is missing"
    if has_apply and any(lines):
        return "LIVE", "visible Apply control"
    return "UNSURE", "no Apply control or clear removal message"


def wd_open(url, sub=None):
    """Open a posting in its own tab, click Apply, then 'Autofill with Resume' in the popup. Returns wd_step()
    ((0, 0, 'sign in') when the tenant wants an account: hand over to the user). A removed posting shows
    "The page you are looking for doesn't exist": returns (0, 0, 'gone')."""
    open_tab(url, sub or url.split("//")[1].split("/")[0]); wait_for_load(); wait(5)
    if "doesn't exist" in (js("document.body.innerText") or ""):
        return (0, 0, "gone")
    for rx in (r"^apply$", r"^autofill with resume$"):
        # issue #8: JSON-encode regex pattern into new RegExp()
        b = "[...document.querySelectorAll('a,button')].find(e=>e.getBoundingClientRect().width>0&&new RegExp(%s,'i').test(e.innerText.trim()))" % json.dumps(rx)
        if js("!!(%s)" % b):
            click_expr(b); wait(4)
    st = wd_step()
    pop = js("[...document.querySelectorAll('[data-automation-id=wd-popup-frame]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.innerText).join(' ')") or ""
    if st[2] == "?" and re.search(r"Apply Manually", pop) and not re.search(r"Autofill with Resume", pop):
        return (0, 0, "guest: user signs in first (Sign In, top right), then Apply Manually")
    return st


def wd_job(jobfile):
    """Return the company, track, source and URL for wd_run."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import jobfiles
    text = jobfiles.head(open(jobfile, encoding="utf-8").read())   # stop before ## Job description (#7)
    fm = jobfiles.frontmatter(text)
    track = _profile.job_track(fm)
    return {"company": str(fm.get("company") or "").strip('"'), "track": track,
            "on_linkedin": jobfiles.found_on_linkedin(jobfile), "url": str(fm.get("apply_url") or fm.get("url") or "")}


def wd_review(max_chars=6000):
    """Review page as compact text for the re-read before wd_submit(): role descriptions collapsed, each work
    experience on one line."""
    t = js("document.body.innerText") or ""
    s = t[t.find("My Information", t.find("Review")):]
    s = re.sub(r"Role Description\n.*?(?=\n(Work Experience \d|Education))", "Role Description [..]", s, flags=re.S)
    s = re.sub(r"(Work Experience \d\n)(.*?)(?=\nWork Experience \d|\nEducation\n)",
               lambda m: m.group(1) + " / ".join(x for x in m.group(2).split("\n") if x)[:200], s, flags=re.S)
    # Mask street lines and postal codes before printing the review.
    return _wd_mask_address(re.sub(r"\n{2,}", "\n", s))[:max_chars]


_WD_CSZ = re.compile(r"^(.*?,\s*[A-Za-z][A-Za-z .]*?)\s+(\d{5}(?:-\d{4})?)\s*$")
_WD_STREET_LBL = re.compile(r"\s*(Address( Line)? ?\d|Street( Address| Line \d)?)\s*:?\s*", re.I)
_WD_ZIP_LBL = re.compile(r"\s*((Postal|ZIP)( ?/ ?(Postal|ZIP))?( Code)?|Postcode)\s*:?\s*", re.I)
# Address blocks can have multiple headings and include phone or email labels.
_WD_ADDR_HEAD = re.compile(r"\s*((Home|Mailing|Current|Permanent|Residential|Street) )?Address\s*:?\s*", re.I)
_WD_ADDR_KEEP = re.compile(r"\s*(City|Town|State|State ?/ ?Province|Province|Region|County|Country)\s*:?\s*", re.I)
_WD_ADDR_END = re.compile(r"\s*(Phone.*|Email.*|E-mail.*|Legal Name.*|"
                          r"Preferred Name.*|Name|How Did You Hear.*|Have you .*|Are you .*|Previous.*|My Experience.*)\s*",
                          re.I)
_WD_ZIP_TOKEN = re.compile(r"(?<![\w$./-])\d{5}(?:-\d{4})?(?![\w/-]|[.,]\d)")
# a street line: a number, then up to five words, then a street-suffix word
_WD_STREET_SHAPE = re.compile(r"^\s*#?\d+[A-Za-z]?\s+(?:[\w.'-]+\s+){0,5}?(?:st|street|ave|avenue|rd|road|dr|drive|blvd"
                              r"|boulevard|ln|lane|way|ct|court|pike|hwy|highway|pl|place|cir|circle|ter|terrace|pkwy"
                              r"|parkway|apt|suite|ste|unit)\b\.?", re.I)
_WD_MASKED = "[street masked]"
# Handle required stars and inline street values even outside address blocks.
_WD_STAR = re.compile(r"\s*\*\s*$")
_WD_CITY_ST = re.compile(r"^\s*[A-Za-z][A-Za-z .'-]*,\s*[A-Za-z][A-Za-z .]*?(?:\s+\d{5}(?:-\d{4})?)?\s*$")
_WD_STREET_INLINE = re.compile(r"^(\s*(?:Address Line \d|Street[^:]*|Address)\s*\*?:\s*)(\S.*)$", re.I)


def _wd_address_values():
    """Mask the profile address by value in addition to the review's shape rules."""
    try:
        addr = _profile.address()
    except (OSError, ValueError):
        return []
    out = []
    for key in ("address1", "address2", "zip"):
        v = str(addr.get(key) or "").strip()
        if key == "zip" and re.fullmatch(r"\d{5}(-\d{4})?", v):
            out += [(v, "#####")] + ([(v[:5], "#####")] if len(v) > 5 else [])
        elif v:
            out.append((v, _WD_MASKED))
    return out


def _wd_mask_line(x, in_block):
    """One line of the My Information part with its ZIP / street masked; in_block: the line sits under an address
    heading, so any other line with a digit is a street line too."""
    if re.fullmatch(r"\s*\d{5}(-\d{4})?\s*", x):
        return "#####"
    m = _WD_CSZ.match(x)
    if m:
        # Keep only city and state. Mask any preceding street line.
        parts = [p.strip() for p in m.group(1).split(",")]
        keep = []
        for p in reversed(parts):
            if re.search(r"\d", p) or len(keep) == 2:
                break
            keep.insert(0, p)
        return (_WD_MASKED + "\n" if len(keep) < len(parts) else "") + (", ".join(keep) + " " if keep else "") + "#####"
    x = _WD_ZIP_TOKEN.sub("#####", x)
    m = _WD_STREET_SHAPE.match(x)
    if m:
        k = x.find(",", m.end())
        return _WD_MASKED + (x[k:] if k >= 0 else "")
    if in_block and re.search(r"\d", x):
        return _WD_MASKED
    return x


def _wd_mask_address(s):
    """Review text with the address masked, for printing (run/wd.py). By value: any profile street line or ZIP,
    anywhere. By shape, inside the My Information part (from 'My Information' to 'My Experience'; all of s when it has
    no such heading): a standalone 5-digit ZIP, a line starting '<number> <words> <street suffix>', and under an
    'Address' heading every line with a digit up to the country / the next field. City and state stay readable
    ('Springfield, IL #####'). A labelled layout ('Address Line 1' / 'Address 1' / 'Zip/Postal Code' then the value)
    masks the value. Consecutive masked street lines print as one."""
    vals = _wd_address_values()
    try:
        country = str(_profile.address().get("country") or "").strip().casefold()
    except (OSError, ValueError):
        country = ""
    lines = s.split("\n")
    lo = next((i for i, x in enumerate(lines) if x.strip() == "My Information"), 0)
    hi = next((i for i in range(lo + 1, len(lines)) if lines[i].strip().startswith("My Experience")), len(lines))
    labels = (_WD_ADDR_HEAD, _WD_STREET_LBL, _WD_ZIP_LBL, _WD_ADDR_KEEP, _WD_ADDR_END)
    out, block, pending = [], 0, None

    def emit(text):
        for t in text.split("\n"):
            if not (t == _WD_MASKED and out and out[-1] == _WD_MASKED):
                out.append(t)

    def is_country(t):
        return bool(country and t.strip().casefold() == country)

    def is_lbl(t):
        t = _WD_STAR.sub("", t)
        return is_country(t) or any(rx.fullmatch(t) for rx in labels)

    def before_city(j):
        """lines[j] sits above the 'City, ST [ZIP]' line of its address block (no label in between)."""
        if _WD_CITY_ST.match(lines[j]):
            return False
        for y in lines[j + 1:j + 4]:
            if is_lbl(y):
                return False
            if _WD_CITY_ST.match(y):
                return True
        return False

    for i, x in enumerate(lines):
        for v, rep in vals:
            x = re.sub((r"(?<!\d)%s(?!\d)" if rep == "#####" else "%s") % re.escape(v), rep, x, flags=re.I)
        xs = _WD_STAR.sub("", x)
        is_label = is_lbl(x)
        if pending and not is_label:
            emit(pending); pending = None; block = max(block - 1, 0)
            continue
        pending = None
        if _WD_STREET_LBL.fullmatch(xs):
            emit(x); pending, block = _WD_MASKED, 6
        elif _WD_ZIP_LBL.fullmatch(xs):
            emit(x); pending = "#####"
        elif not lo <= i < hi:
            emit(x)
        elif _WD_ADDR_HEAD.fullmatch(xs):
            emit(x); block = 6
        elif block and (is_country(xs) or _WD_ADDR_END.fullmatch(xs)):
            emit(x); block = 0
        elif _WD_STREET_INLINE.match(x):
            m = _WD_STREET_INLINE.match(x)
            v = _wd_mask_line(m.group(2), True)
            emit(m.group(1) + (v if v != m.group(2) else _WD_MASKED))
        elif block and not is_label and before_city(i):
            emit(_WD_MASKED)
            block = max(block - 1, 0)
        else:
            emit(x if is_label else _wd_mask_line(x, bool(block)))
            block = max(block - 1, 0)
    return "\n".join(out)


def wd_edu_required(errors=None):
    """Fill only the missing degree and attendance years required by Workday validation."""
    errs = " ".join(errors or ["From To (Actual or Expected) Degree"])
    want_deg = "Degree" in errs
    want_years = bool(re.search(r"field (From|To \(Actual or Expected\)) is required", errs)) or errors is None
    out = []
    panels = js(safe_fields(r"""[...new Set([...document.querySelectorAll('[id^=education-]')].map(e=>e.id.split('--')[0]))].map(p=>{const g=f=>{const e=document.getElementById(p+'--'+f);return sensitive(e)?null:e};
      const c=g('school')&&g('school').closest('[data-automation-id^=formField-]');
      return [p,((g('schoolName')||{}).value||(c?[...c.querySelectorAll('[data-automation-id=selectedItem]')].map(x=>x.innerText.trim()).join('|'):'')).trim()]})""")) or []
    for p, school in panels:
        row = next((r for r in _wd_education() if r[0] in school.lower()), None)
        if not row:
            out.append((p, school, "no profile education row")); continue
        _, degree, y0, y1 = row
        did = []
        btn = "document.getElementById(%s)" % json.dumps(p + "--degree")
        if want_deg and js("!!(%s)&&/^Select One$/.test((%s).innerText.trim())" % (btn, btn)):
            js("(%s).scrollIntoView({block:'center'})" % btn); wait(0.4)
            click_expr(btn); wait(1.5)
            o = None
            opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []
            pick = _wd_pick_degree(opts, degree)
            if pick:
                o = "[...document.querySelectorAll('[role=option]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(pick)
            if o:
                click_expr(o); wait(1); did.append(js("(%s).innerText.trim()" % btn))
            else:
                press_key("Escape")
        for fld, y in ((("firstYearAttended", y0), ("lastYearAttended", y1)) if want_years else ()):
            if not y:
                continue
            e = "document.getElementById(%s)" % json.dumps("%s--%s-dateSectionYear-input" % (p, fld))
            for _ in range(3):            # the first digits sometimes land before the segment has focus
                if not js("!!(%s)" % e) or js("(%s).value" % e):
                    break
                js("(%s).scrollIntoView({block:'center'})" % e); wait(0.4)
                wd_digits(e, y); wait(0.4)
            if js("!!(%s)" % e) and js("(%s).value" % e) == y:
                did.append("%s %s" % (fld[:4], y))
        out.append((p, school, did))
    return out


def wd_select(q, ans):
    """Listbox button for question `q`: first by its aria-label ("<question> <value> Required"), else the button
    whose ancestor text contains `q` (stops when the ancestor holds >1 button). The aria-label pass keeps
    'State' from matching the Country button, whose text is "United States of America"."""
    vis = "[...document.querySelectorAll('button[aria-haspopup=listbox]')].filter(b=>b.getBoundingClientRect().width>0)"
    btn = "(%s.find(b=>(b.getAttribute('aria-label')||'').startsWith(%s))||%s.find(b=>{let p=b;for(let k=0;k<6;k++){p=p.parentElement;if(p.querySelectorAll('button[aria-haspopup=listbox]').length>1)return false;if(p.innerText.includes(%s))return true}return false}))" % (vis, json.dumps(q), vis, json.dumps(q))
    if not js("!!(%s)" % btn):
        return 'NO BUTTON'
    o = "[...document.querySelectorAll('[role=option]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(ans)
    for _ in range(3):                 # the menu sometimes closes on the first click
        if js("!!(%s)" % o):
            break
        click_expr(btn); wait(1.2)
    if not js("!!(%s)" % o):
        opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())")
        press_key('Escape'); return 'NO OPTION %r in %s' % (ans, opts)
    click_expr(o); wait(1)
    return js("(%s).innerText.trim()" % btn)


def wd_radio(q, ans):
    i = "[...document.querySelectorAll('input[type=radio]')].find(i=>{const l=document.querySelector('label[for=\"'+CSS.escape(i.id)+'\"]');if(!l||l.innerText.trim()!==%s)return false;let p=i;for(let k=0;k<8;k++){p=p.parentElement;if(p.innerText.includes(%s))return true}return false})" % (json.dumps(ans), json.dumps(q))
    click_expr("document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % i); wait(0.6)
    return js("(%s).checked" % i)


def wd_prompt(input_id, path):
    """Nested multiselect prompt (How Did You Hear: Job Board -> LinkedIn). Click rows by promptOption text."""
    click_expr(by_id(input_id)); wait(1.5)
    for name in path:
        o = "[...document.querySelectorAll('[data-automation-id=promptOption]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(name)
        if not js("!!(%s)" % o):
            return 'NO %r in %s' % (name, js("[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim()).slice(0,30)"))
        click_expr(o); wait(1.5)
    press_key('Escape'); wait(0.5)
    return js("[...document.querySelectorAll('[data-automation-id=selectedItem]')].map(e=>e.innerText.trim())")


def wd_text(q, v):
    """Questionnaire text box whose nearest ancestor (holding only that box) contains `q`. Uses type_into:
    the native value setter shows the text, but Save and Continue reports the field empty."""
    e = "[...document.querySelectorAll('textarea,input[type=text]')].filter(e=>e.getBoundingClientRect().width>0).find(e=>{let p=e;for(let k=0;k<6;k++){p=p.parentElement;if(p.querySelectorAll('textarea,input[type=text]').length>1)return false;if(p.innerText.includes(%s))return true}return false})" % json.dumps(q)
    if not js("!!(%s)" % e):
        return 'NO FIELD ' + q
    if js("(%s).value" % e) != v:
        type_into(e, v)
    press_key('Tab'); wait(0.4)
    return js("(%s).value" % e)[:60]


def wd_dedupe():
    """The resume parser may duplicate jobs and schools. Delete the later panel
    of each repeated job title / school name; the first set keeps the parsed role descriptions. Returns the
    deleted panel ids. Re-read company names afterwards: the parser can leave them blank."""
    DEL = "(()=>{const e=document.getElementById(%s);if(!e)return null;let p=e;for(let k=0;k<12;k++){p=p.parentElement;const b=[...p.querySelectorAll('button')].filter(b=>b.innerText.trim()==='Delete');if(b.length===1)return b[0];if(b.length>1)return null}return null})()"
    dropped = []
    for suffix in ('--jobTitle', '--schoolName'):
        seen, drop = set(), []
        for i, v in js(safe_fields("[...document.querySelectorAll('input[id$=\"'+CSS.escape(%s)+'\"]')].filter(e=>!sensitive(e)).map(e=>[e.id,e.value])" % json.dumps(suffix))):
            if v in seen:
                drop.append(i)
            seen.add(v)
        for i in reversed(drop):
            e = DEL % json.dumps(i)
            if js("!!(%s)" % e):
                click_expr(e); wait(1.5)
                dropped.append(i)
    return dropped


def _wd_delete_panel(input_id):
    """Click the Delete button of the panel (work experience / education entry) holding element id `input_id`."""
    e = "(()=>{const e=document.getElementById(%s);if(!e)return null;let p=e;for(let k=0;k<12;k++){p=p.parentElement;const b=[...p.querySelectorAll('button')].filter(b=>b.innerText.trim()==='Delete');if(b.length===1)return b[0];if(b.length>1)return null}return null})()" % json.dumps(input_id)
    if js("!!(%s)" % e):
        click_expr(e); wait(1.5)
        return True
    return False


def wd_fix_experience():
    """Repair missing, duplicated and misparsed work history from the profile employment entries."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    emp = form_rules.load_rules().get("employment", [])
    wd_dedupe()
    panels = js(safe_fields("[...document.querySelectorAll('input[id$=\"--jobTitle\"]')].filter(e=>!sensitive(e)).map(e=>{const p=e.id.split('--')[0];const c=document.getElementById(p+'--companyName');const y=document.getElementById(p+'--startDate-dateSectionYear-input');return [p,e.value.trim(),c&&!sensitive(c)?c.value.trim():'',y&&!sensitive(y)?y.value.trim():'']})")) or []
    norm = lambda s: re.sub(r"\W+", " ", (s or "").lower()).strip()
    used = {}
    for e in emp:
        t = norm(e["title"])
        cands = [p for p in panels if p[0] not in used and p[1] and (t.startswith(norm(p[1])) or norm(p[1]).startswith(t))] \
            or [p for p in panels if p[0] not in used and norm(p[2]) and t.startswith(norm(p[2]))]
        same_year = [p for p in cands if p[3] and p[3] == str(e.get("start_year", ""))]
        # a same-title panel whose year belongs to another entry is that entry's, not this one's
        other_years = {str(x.get("start_year", "")) for x in emp if x is not e and norm(x["title"]) == t}
        hit = (same_year or [p for p in cands if not (p[3] and p[3] in other_years)] or [None])[0]
        if hit:
            used[hit[0]] = e
    # Use remaining panels for entries the parser merged or mislabeled.
    for e in emp:
        if any(v is e for v in used.values()):
            continue
        co = norm(e["company"])
        spare = [p for p in panels if p[0] not in used and p[3] == str(e.get("start_year", ""))
                 and (not p[2] or norm(p[2]) == co or co in norm(p[1]))]
        if spare:
            used[spare[0][0]] = e
    for pid, e in used.items():
        for field, want in (("jobTitle", e["title"]), ("companyName", e["company"])):
            el = by_id("%s--%s" % (pid, field))
            if js("!!(%s) && (%s).value !== %s" % (el, el, json.dumps(want))):
                type_into(el, want); press_key('Tab'); wait(0.6)
        # Fill a required experience location from that job's employment record.
        loc = ", ".join(x for x in (e.get("city"), e.get("state") if e.get("country") in (None, "", "United States") else e.get("country")) if x)
        el = by_id("%s--location" % pid)
        if loc and js("!!(%s) && (%s).tagName==='INPUT' && !(%s).value" % (el, el, el)):
            type_into(el, loc); press_key('Tab'); wait(0.6)
    for pid, _, _, _ in panels:
        if pid not in used:
            _wd_delete_panel(pid + "--jobTitle")     # the section's first row has no Delete button
    for e in emp:
        if not any(v is e for v in used.values()):
            _wd_add_work(e)
    return js(safe_fields("[...document.querySelectorAll('input[id$=\"--jobTitle\"]')].filter(e=>!sensitive(e)).map(e=>{const p=e.id.split('--')[0];const c=document.getElementById(p+'--companyName');return [p,e.value,c&&!sensitive(c)?c.value:null]})"))


WD_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]


def _wd_add_work(e):
    """Add an employment panel from one profile entry."""
    panels = lambda: js("[...document.querySelectorAll('input[id$=\"--jobTitle\"]')].map(e=>e.id.split('--')[0])") or []
    before = panels()
    # the Work Experience section's add button: its own aria-label when the tenant sets one, else the first add
    # button on the page (work comes before education on every tenant seen)
    btn = ("[...document.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0&&/^add( another)?$/i.test(b.innerText.trim()))"
           ".sort((a,b)=>(/work/i.test(b.getAttribute('aria-label')||'')?1:0)-(/work/i.test(a.getAttribute('aria-label')||'')?1:0))[0]")
    if not js("!!(%s)" % btn):
        return None
    click_expr(btn); wait(2)
    new = [p for p in panels() if p not in before]
    if not new:
        return None
    p = new[0]
    for field, v in (("jobTitle", e["title"]), ("companyName", e["company"])):
        type_into(by_id("%s--%s" % (p, field)), v); press_key("Tab"); wait(0.6)
    parts = [("startDate-dateSectionMonth", "%02d" % (WD_MONTHS.index(e["start_month"]) + 1)), ("startDate-dateSectionYear", e["start_year"])]
    if e.get("current"):
        cb = by_id("%s--currentlyWorkHere" % p)
        if js("!!(%s)" % cb) and not js("(%s).checked" % cb):
            click_expr(cb); wait(1)
    else:
        parts += [("endDate-dateSectionMonth", "%02d" % (WD_MONTHS.index(e["end_month"]) + 1)), ("endDate-dateSectionYear", e["end_year"])]
    for part, v in parts:
        el = by_id("%s--%s-input" % (p, part))
        if js("!!(%s)" % el):
            js("(%s).scrollIntoView({block:'center'})" % el); click_expr(el); wait(0.3); type_text(v); wait(0.4)
    if e.get("duties") and js("!!document.getElementById(%s)" % json.dumps(p + "--roleDescription")):
        wd_set_text(p + "--roleDescription", e["duties"]); wait(0.5)
    return p


def _wd_prompt_pick(input_id, terms):
    """Try search terms in order, clearing the prompt before each attempt."""
    inp = by_id(input_id)
    clear = "(()=>{const i=%s;if(i.value){i.focus();i.setSelectionRange(0,i.value.length);return true}return false})()" % inp
    pills_q = "(()=>{const c=%s.closest('[data-automation-id^=formField-]');return c?[...c.querySelectorAll('[data-automation-id=selectedItem]')].map(p=>p.innerText.trim().toLowerCase()):[]})()" % inp
    for term in terms:
        before = js(pills_q) or []
        js("(()=>{const i=%s;i.scrollIntoView({block:'center'});i.focus()})()" % inp); wait(0.3)
        if js(clear):
            press_key('Backspace'); wait(0.3)
        type_text(term); wait(0.5); press_key("Enter"); wait(2.5)
        b = js(r"""(()=>{const o=[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim().toLowerCase()===%s);
          if(!o)return null;const m=o.closest('[data-automation-id=menuItem]');const r=((m&&m.querySelector('input'))||o).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()""" % json.dumps(term.lower()))
        if b:
            click_at_xy(b["x"], b["y"]); wait(1.5)
        if js(clear):
            press_key('Backspace'); wait(0.3)
        press_key('Escape'); wait(0.5)
        pills = js(pills_q) or []
        # Reject unrelated pills inserted by Enter.
        for x in _wd_field_pills(input_id):
            if x.lower() not in before and x.lower() != term.lower():
                _wd_remove_pill_in(input_id, x)
        # A typed search term alone does not select an item.
        if b and term.lower() in pills:
            return term
        if not b and term.lower() in pills:
            _wd_remove_pill_in(input_id, next(x for x in _wd_field_pills(input_id) if x.lower() == term.lower()))
    return None


WD_SKILLS_ERR = re.compile(r"field Type to Add Skills is required|field Skills is required", re.I)
# Generic abbreviation -> Workday skill-catalog names; a resume term not listed here is searched as written.
WD_SKILL_ALIAS = {
    "aws": ["Amazon Web Services (AWS)", "Amazon Web Services"], "gcp": ["Google Cloud Platform"],
    "azure": ["Microsoft Azure"], "k8s": ["Kubernetes"], "js": ["JavaScript"], "ts": ["TypeScript"],
    "node": ["Node.js"], "nodejs": ["Node.js"], "postgres": ["PostgreSQL"], "sql": ["SQL", "Structured Query Language"],
    "ml": ["Machine Learning"], "ai": ["Artificial Intelligence"], "nlp": ["Natural Language Processing"],
    "llm": ["Large Language Models"], "llms": ["Large Language Models"], "rag": ["Retrieval Augmented Generation"],
    "airflow": ["Apache Airflow"], "kafka": ["Apache Kafka"], "spark": ["Apache Spark"],
    "github actions": ["GitHub Actions"], "ci/cd": ["CI/CD", "Continuous Integration"], "rest": ["REST APIs"],
    "oop": ["Object-Oriented Programming"],
}


def wd_skill_terms(md_path, limit=16):
    """Skill names from a resume .md's SKILLS lines ('**Label:** a, b (c, d), e'), in page order: the text before
    a parenthesis, commas inside parentheses not split. AI-tool lines are skipped (not job skills)."""
    terms, on = [], False
    for line in open(md_path, encoding="utf-8"):
        if re.match(r"#\s*\*\*SKILLS", line):
            on = True; continue
        if on and line.startswith("#"):
            break
        m = re.match(r"\*\*([^*]+):\*\*\s*(.+)", line.strip()) if on else None
        if not m or re.search(r"AI tools", m.group(1), re.I):
            continue
        depth, cur, parts = 0, "", []
        for ch in m.group(2):
            depth += ch == "("; depth -= ch == ")"
            if ch == "," and depth == 0:
                parts.append(cur); cur = ""
            else:
                cur += ch
        parts.append(cur)
        for part in parts:
            t = re.sub(r"\s*\(.*?\)", "", part).strip()
            if t and t.lower() not in {x.lower() for x in terms}:
                terms.append(t)
    return terms[:limit]


def wd_skills_required(md_path, limit=16):
    """Add resume skills when the form requires them, checking which choices persist."""
    inp = "document.getElementById('skills--skills')"
    pills = "[...document.querySelectorAll('[data-automation-id=formField-skills] [data-automation-id=selectedItem]')].map(e=>e.innerText.trim())"
    if not js("!!(%s)" % inp):
        return [], ["no skills field"]

    def clear():
        for _ in range(3):
            n = js("(%s).value.length" % inp) or 0
            if not n:
                return True
            click_expr(inp); wait(0.2)
            for _ in range(n + 2):
                press_key("Backspace")
            wait(0.3)
        return not js("(%s).value" % inp)
    added, missing = [], []
    for term in wd_skill_terms(md_path, limit):
        have = [x.lower() for x in (js(pills) or [])]
        labels = WD_SKILL_ALIAS.get(term.lower(), []) + [term]
        if any(l.lower() in have for l in labels):
            continue
        js("(%s).scrollIntoView({block:'center'})" % inp); wait(0.3); click_expr(inp); wait(0.3)
        if not clear():
            missing.append(term + " (search box would not clear)"); break
        type_text(term); wait(0.4)
        if js("(%s).value" % inp) != term:
            clear(); missing.append(term + " (typing mismatch)"); continue
        press_key("Enter"); wait(2.5)
        opts = js("[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []
        hit = next((o for l in labels for o in opts if o.lower() == l.lower()), None)
        if hit:
            click_expr("[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim()===%s)" % json.dumps(hit)); wait(1.2)
            added.append(hit)
        else:
            missing.append(term)
        clear(); press_key("Escape"); wait(0.4)
    junk = [p for p in (js(pills) or []) if p not in added and any(p != t and p.startswith(t) for t in added)]
    if junk:
        wd_remove_pills(junk)
    return added, missing


def wd_clear_parsed_locations():
    """Clear optional experience locations because parsers can insert unrelated words."""
    out = []
    for iid, v, req in js(safe_fields("[...document.querySelectorAll('input[id^=workExperience-][id$=--location]')].filter(i=>!sensitive(i)).map(i=>[i.id,i.value,i.getAttribute('aria-required')==='true'])")) or []:
        if not v or req:
            continue
        e = "document.getElementById(%s)" % json.dumps(iid)
        # Delete the whole selection before trying Backspace.
        js("(()=>{const t=%s;t.scrollIntoView({block:'center'});t.focus();t.select()})()" % e); wait(0.2)
        press_key("Delete"); wait(0.3)
        if js("(%s).value" % e):
            js("(()=>{const t=%s;t.focus();t.setSelectionRange(t.value.length,t.value.length)})()" % e)
            for _ in range(len(v) + 2):
                press_key("Backspace")
        press_key("Tab"); wait(0.4)
        out.append((iid, v, js("(%s).value" % e)))
    return out


WD_GPA_ERR = re.compile(r"field Overall Result \(GPA\) is required", re.I)


def wd_gpa_required():
    """Fill empty required GPA fields from the profile school mapping."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    gpa = {k: v for k, v in (form_rules.load_rules().get("gpa") or {}).items() if not k.startswith("_")}
    out = []
    for p, school, _, _ in js(WD_EDU_STATE) or []:
        iid = p + "--gradeAverage"
        if not js("!!document.getElementById(%s)" % json.dumps(iid)) or js("document.getElementById(%s).value" % json.dumps(iid)):
            continue
        v = next((g for k, g in gpa.items() if k in (school or "").lower()), None)
        out.append((p, school, v if v and wd_set_text(iid, v) else None))
    return out


def wd_fill_required_locations(required_only=True):
    """Fill required work history locations using the corresponding employment entries."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    emp = form_rules.load_rules().get("employment", [])
    out = []
    rows = js(safe_fields("[...document.querySelectorAll('input[id^=workExperience-][id$=--location]')].filter(i=>!sensitive(i)).map(i=>{const p=i.id.replace(/--location$/,'');"
              "const c=document.getElementById(p+'--companyName');return [i.id,i.value,i.getAttribute('aria-required')==='true',c&&!sensitive(c)?c.value:'']})")) or []
    for iid, v, req, company in rows:
        if v or (required_only and not req):
            continue
        e = next((x for x in emp if company and re.sub(r"\W", "", x.get("company", "")).lower() in re.sub(r"\W", "", company).lower()), None)
        if not e or not e.get("city"):
            out.append((iid, company, None)); continue
        us = (e.get("country") or "United States").lower() in ("united states", "usa", "us", "united states of america")
        val = "%s, %s" % (e["city"], (e.get("state") if us else e.get("country")) or e.get("country") or e.get("state"))
        out.append((iid, company, val if wd_set_text(iid, val) else None))
    return out


WD_LOC_ERR = re.compile(r"field Location is required", re.I)
WD_EDU_STATE = safe_fields(r"""[...new Set([...document.querySelectorAll('[id^=education-]')].map(e=>e.id.split('--')[0]))].map(p=>{const g=f=>{const e=document.getElementById(p+'--'+f);return sensitive(e)?null:e};
      const pills=f=>{const e=g(f);const c=e&&e.closest('[data-automation-id^=formField-]');return c?[...c.querySelectorAll('[data-automation-id=selectedItem]')].map(x=>x.innerText.trim()).join('|'):''};
      return [p,((g('schoolName')||{}).value||pills('school')).trim(),((g('degree')||{}).innerText||'').trim(),pills('fieldOfStudy')||((g('fieldOfStudy')||{}).value||'')]})""")


# Use the Education section's own Add button, outside the work history panels.
WD_EDU_ADD = r"""[...document.querySelectorAll('button')].find(b=>{if(!(b.getBoundingClientRect().width>0&&/^add( another)?$/i.test(b.innerText.trim())))return false;
      const s=b.closest('[role=group],section');return !!s&&/^education\b/i.test(s.innerText.trim())&&!s.querySelector('input[id$="--jobTitle"]')})"""


def _wd_add_education():
    """Add one panel per profile school if the resume parser added none."""
    panels = lambda: [r[0] for r in (js(WD_EDU_STATE) or [])]
    if panels():
        return [], []
    if not js("!!(%s)" % WD_EDU_ADD):
        # a section heading with no Add button found is still a blocker; no Education section at all is not
        if re.search(r"(^|\n)Education\s*\n", js("document.body.innerText") or ""):
            return [], ["Education is empty (the resume parse added no school) and no Add button was found in its section; add the schools by hand"]
        return [], []
    added, problems = [], []
    for entry in _profile.education():
        names = [entry["school"]]
        before = panels()
        if not js("!!(%s)" % WD_EDU_ADD):
            problems.append("Education is empty: no Add button for %s" % names[0]); continue
        js("(%s).scrollIntoView({block:'center'})" % WD_EDU_ADD); wait(0.4)
        click_expr(WD_EDU_ADD); wait(2)
        new = [p for p in panels() if p not in before]
        if not new:
            problems.append("Education is empty: Add did not open a panel for %s" % names[0]); continue
        p = new[0]
        if js("!!document.getElementById(%s)" % json.dumps(p + "--schoolName")):
            type_into(by_id(p + "--schoolName"), names[0]); press_key("Tab"); wait(0.6)
        elif js("!!document.getElementById(%s)" % json.dumps(p + "--school")):
            _wd_prompt_pick(p + "--school", names)
        added.append((p, names[0]))
    if added:
        wd_edu_required(["The field Degree is required"])
    # read the schools back: a school the prompt could not find leaves a blank panel (deleted as empty below)
    have = " ".join(r[1].lower() for r in (js(WD_EDU_STATE) or []))
    problems += ["Education is empty: school %r did not stick in %s" % (s, p) for p, s in added
                 if s.lower() not in have]
    return added, problems


def _wd_fos_ok(held, terms, parsed):
    """Accept preferred fields of study or the original parsed values."""
    held = [h.lower() for h in held if h]
    if any(t.lower() in held for t in terms):
        return True
    parsed = [x.lower() for x in parsed if x]
    return any(x in held for x in parsed)


def wd_fix_education(fields=None, report=None):
    """Repair parsed panels using profile schools, degrees and preferred fields of study."""
    fields = fields or _wd_fields()
    state = WD_EDU_STATE
    if report is not None:
        report.setdefault("problems", []); report.setdefault("parsed", {})
    seen = set()
    for p, school, deg, fos in js(state) or []:
        k = school.lower()
        if (k and k in seen) or (not k and not fos and deg in ("", "Select One")):
            for f in ("schoolName", "school", "degree"):
                if _wd_delete_panel("%s--%s" % (p, f)):
                    break
        seen.add(k)
    # Repair empty education after deleting parser duplicates.
    _, add_problems = _wd_add_education()
    if report is not None:
        report["problems"] += add_problems
    for p, school, deg, fos in js(state) or []:
        if school or not fos:
            continue
        matches = [e["school"] for e in _profile.education() if fos.lower() in [x.lower() for x in e["fields"]]]
        if len(matches) == 1 and js("!!document.getElementById(%s)" % json.dumps(p + "--school")):
            _wd_prompt_pick(p + "--school", matches)
    for p, school, deg, fos in js(state) or []:
        row = next((r for r in _wd_education() if r[0] in school.lower()), None)
        btn = "document.getElementById(%s)" % json.dumps(p + "--degree")
        wrong = bool(deg) and deg != "Select One" and row is not None and (
            _wd_pick_degree([deg], row[1]) is None or bool(_WD_DEG_NOT.search(deg)))
        if wrong and js("!!(%s)" % btn):
            js("(%s).scrollIntoView({block:'center'})" % btn); wait(0.5); click_expr(btn); wait(1.5)
            # Restrict choices to the listbox because skill pills also have role=option.
            vis = "[...document.querySelectorAll('[role=listbox] [role=option]')].filter(o=>o.getBoundingClientRect().width>0)"
            pick = _wd_pick_degree(js("%s.map(o=>o.innerText.trim())" % vis) or [], row[1])
            o = "%s.find(o=>o.innerText.trim()===%s)" % (vis, json.dumps(pick))
            if pick and pick != deg and js("!!(%s)" % o):
                click_expr(o); wait(1)
            else:
                press_key("Escape")
    for p, school, _, fos in js(state) or []:
        terms = next((v for k, v in fields.items() if k in school.lower()), None)
        # Validate each selected pill independently before replacing a field.
        parsed = [x.strip() for x in (fos or "").split("|") if x.strip()]
        if report is not None:
            report["parsed"][p] = parsed
        if not terms or any(_wd_field_ok(x, terms) for x in parsed) or not js("!!document.getElementById(%s)" % json.dumps(p + "--fieldOfStudy")):
            continue
        _wd_field_replace(p + "--fieldOfStudy", terms, parsed[0] if parsed else "")
        held = _wd_field_pills(p + "--fieldOfStudy")
        if not _wd_fos_ok(held, terms, parsed):
            msg = "Field of Study (%s, %s): holds %r, neither %s nor the parsed %r" % (p, school, " | ".join(held), " / ".join(terms), " | ".join(parsed))
            if report is not None:
                report["problems"].append(msg)
    final = js(state)
    if (report is not None and not any(r[1] for r in final or [])
            and not any(x.startswith("Education is empty") for x in report["problems"])
            and (final or re.search(r"(^|\n)Education\s*\n", js("document.body.innerText") or ""))):
        report["problems"].append("Education is empty: no panel holds a school; add the schools by hand")
    return final


def _wd_edu_readback(after, parsed, fields=None):
    """Education problems since wd_fix_education returned `after` (its state): fewer panels, a school gone, or a
    field of study holding neither a preferred term nor the parsed value. [] when all is as it was."""
    fields = fields or _wd_fields()
    now = js(WD_EDU_STATE) or []
    after = after or []
    out = []
    if len(now) < len(after):
        out.append("Education: %d panels before the other My Experience steps, %d now" % (len(after), len(now)))
    have = {r[1].lower() for r in now}
    out += ["Education: school %r is gone" % r[1] for r in after if r[1] and r[1].lower() not in have]
    for p, school, _, fos in now:
        terms = next((v for k, v in fields.items() if k in school.lower()), None)
        if terms and not js("!!document.getElementById(%s)" % json.dumps(p + "--fieldOfStudy")):
            continue        # this tenant has no Field of Study box
        held = [x.strip() for x in (fos or "").split("|") if x.strip()]
        if terms and not _wd_fos_ok(held, terms, parsed.get(p, [])):
            out.append("Field of Study (%s, %s): holds %r, neither %s nor the parsed %r" % (p, school, " | ".join(held), " / ".join(terms), " | ".join(parsed.get(p, []))))
    return out


def _wd_field_pills(input_id):
    return js("(()=>{const c=%s.closest('[data-automation-id^=formField-]');return c?[...c.querySelectorAll('[data-automation-id=selectedItem]')].map(p=>p.innerText.trim()):[]})()" % by_id(input_id)) or []


def _wd_field_ok(fos, terms):
    """Match the complete field of study against the configured terms, ignoring case."""
    return bool(fos) and fos.strip().lower() in [t.lower() for t in terms]


def _wd_field_replace(input_id, terms, fos):
    """Replace an existing field of study only after locating a preferred option."""
    def pick(t):
        # Restore the parsed value if the replacement fails.
        try:
            return _wd_prompt_pick(input_id, [t]) or wd_list_pick(input_id, [t])
        except Exception:
            return None
    before = _wd_field_pills(input_id)
    for t in terms:
        # Do not probe existing pills because Enter can toggle them off.
        if t.lower() in [b.lower() for b in before] or pick(t):
            got = _wd_field_pills(input_id)
            if t.lower() in [g.lower() for g in got]:
                for g in got:           # a multiselect prompt keeps the parsed pill beside the new one
                    if g.lower() != t.lower():
                        _wd_remove_pill_in(input_id, g)
                return t
    # Remove stray selections and restore the parsed value.
    for g in _wd_field_pills(input_id):
        if g.lower() not in [b.lower() for b in before]:
            _wd_remove_pill_in(input_id, g)
    if fos and fos.lower() not in [g.lower() for g in _wd_field_pills(input_id)]:
        pick(fos)
    got = _wd_field_pills(input_id)
    return got[0] if got else None


def _wd_remove_pill_in(input_id, name):
    q = "(()=>{const c=%s.closest('[data-automation-id^=formField-]');const p=c&&[...c.querySelectorAll('[data-automation-id=selectedItem]')].find(e=>e.innerText.trim()===%s);return p&&p.querySelector('[data-automation-id=DELETE_charm]')})()" % (by_id(input_id), json.dumps(name))
    if js("!!(%s)" % q):
        click_expr(q); wait(1)
        return True
    return False


def wd_social_linkedin(url=None):
    """Fill the profile LinkedIn URL and normalize the host and trailing slash for validation."""
    e = by_id("socialNetworkAccounts--linkedInAccount")
    if not js("!!(%s)" % e):
        return None
    cur = (js("(%s).value" % e) or "").strip()
    if cur and (re.match(r"^https://www\.linkedin\.com/in/[^/?#]+$", cur) or not re.search(r"linkedin\.com/in/", cur, re.I)):
        return ""
    url = cur or (url or "").strip()
    if not url:
        import form_rules
        try:
            url = (form_rules.load_rules().get("profile") or {}).get("linkedin")
        except Exception:
            url = None
        if not url:
            return ""
        url = url.strip()
    # The validator expects the www host and no trailing slash.
    m = re.search(r"linkedin\.com/in/([^/?#\s]+)", url, re.I)
    if m:
        url = "https://www.linkedin.com/in/" + m.group(1)
    type_into(e, url); press_key("Tab"); wait(0.6)
    return js("(%s).value" % e)


def wd_add_websites(urls=None):
    """Add missing profile URLs, reusing empty panels before adding more."""
    if urls is None:
        import form_rules
        try:
            fa = form_rules.load_rules().get("profile", {}) or form_rules.load_rules()
        except Exception:
            fa = {}
        urls = [fa[k] for k in ("website", "linkedin", "github") if fa.get(k)]
    # The first Add button after the Websites heading and before the next section.
    btn = r"""(()=>{const hs=[...document.querySelectorAll('h2,h3,h4,h5')];const i=hs.findIndex(e=>/^websites$/i.test(e.innerText.trim()));if(i<0)return null;const h=hs[i],nx=hs.slice(i+1).find(e=>!/^websites\b/i.test(e.innerText.trim()));return [...document.querySelectorAll('button')].find(b=>/^add( another)?$/i.test(b.innerText.trim())&&(h.compareDocumentPosition(b)&4)&&(!nx||(b.compareDocumentPosition(nx)&4)))||null})()"""
    boxes = lambda: js(safe_fields("[...document.querySelectorAll('input[id^=webAddress-][id$=--url]')].filter(i=>!sensitive(i)).map(i=>[i.id,i.value])")) or []
    if not js("!!" + btn) and not boxes():
        return []
    # scheme, www (with or without a scheme), query / fragment and trailing slashes do not make a new site
    norm = lambda u: re.sub(r"^(https?://)?(www\.)?|/+$", "", re.sub(r"[?#].*$", "", (u or "").strip().lower()))
    have = {norm(v) for _, v in boxes() if v}
    added = []
    for u in urls:
        if norm(u) in have:
            continue
        empty = [i for i, v in boxes() if not v]
        if not empty:
            if not js("!!" + btn):
                break
            click_expr(btn); wait(2)
            empty = [i for i, v in boxes() if not v]
            if not empty:
                break
        type_into(by_id(empty[0]), u); press_key("Tab"); wait(0.6)
        have.add(norm(u)); added.append(u)
    return added


def wd_remove_pills(names):
    """Remove only the requested pills within the selected panel."""
    out = []
    for n in names:
        p = ("[...document.querySelectorAll('[data-automation-id=selectedItem]')].find(e=>e.innerText.trim()===%s&&"
             "!/fieldOfStudy|school|degree/i.test((e.closest('[data-automation-id^=formField-]')||{getAttribute:()=>''}).getAttribute('data-automation-id')||'')&&"
             "!e.closest('[id^=education-],[data-automation-id^=education]'))" % json.dumps(n))
        if js("!!(%s)" % p):
            click_expr("(%s).querySelector('[data-automation-id=DELETE_charm]')" % p); wait(1)
            out.append(n)
    return out


def wd_list_pick(input_id, wanted):
    """Virtualized single-select prompt (Field of Study). Search text does not filter, so scroll the open
    list, scoped to activeListContainer (other menus such as suggested skills stay in the DOM), and click
    the radio inside the matching menuItem; clicking the promptOption text does not select it.
    `wanted` is a list of labels in preference order. Returns the label picked, or None."""
    LC = "document.querySelector('[data-automation-id=activeListContainer]')"
    SC = "(()=>{let p=%s&&%s.querySelector('[data-automation-id=menuItem]');while(p&&!(p.scrollHeight>p.clientHeight+5&&getComputedStyle(p).overflowY!='visible'))p=p.parentElement;return p})()" % (LC, LC)
    LAB = "(m.getAttribute('aria-label')||'').replace(/ (not )?checked$/,'')"
    click_expr(by_id(input_id)); wait(2)
    js("(()=>{const s=%s;if(s)s.scrollTop=0})()" % SC); wait(0.8)
    for _ in range(60):
        labs = js("(()=>{const c=%s;return c?[...c.querySelectorAll('[data-automation-id=menuItem]')].map(m=>%s):null})()" % (LC, LAB))
        if labs is None:
            break
        for w in wanted:
            if w in labs:
                m = "[...%s.querySelectorAll('[data-automation-id=menuItem]')].find(m=>%s===%s)" % (LC, LAB, json.dumps(w))
                radio = "(()=>{const c=%s;const m=c&&[...c.querySelectorAll('[data-automation-id=menuItem]')].find(m=>%s===%s);return m&&m.querySelector('input[type=radio]')})()" % (LC, LAB, json.dumps(w))
                if not js("!!(%s)" % radio):
                    press_key('Escape'); wait(0.5)
                    return None
                js("(%s).scrollIntoView({block:'center'})" % m); wait(0.5)
                click_expr(radio); wait(1.2)
                press_key('Escape'); wait(0.5)
                return w if w.lower() in [x.lower() for x in _wd_field_pills(input_id)] else None
        if js("(()=>{const s=%s;if(!s)return true;const e=s.scrollTop+s.clientHeight>=s.scrollHeight-2;s.scrollTop+=250;return e})()" % SC):
            break
        wait(0.5)
    press_key('Escape'); wait(0.5)
    return None


def wd_digits(expr, digits):
    """Enter date segments using real key events."""
    click_expr(expr); wait(0.2)
    for c in digits:
        press_key(c); wait(0.1)
    wait(0.4)


def wd_upload(path=None):
    upload("document.querySelector('[data-automation-id=file-upload-input-ref]')", path); wait(8)


def wd_next():
    """Advance one page. Refuse a Submit button because some tenants skip Review."""
    b = "document.querySelector('[data-automation-id=pageFooterNextButton]')"
    if re.search(r"submit", js("((b)=>b?b.innerText.trim():'')(%s)" % b) or "", re.I):
        return ["SUBMIT BUTTON: footer button is Submit (no Review step); re-read this page, then wd_submit()"]
    click_expr(b); wait(8)
    return wd_errors()


# --- rules-driven page fill (form_rules + profile answers) -------------------------------------------------

WD_SCAN = safe_fields(r"""(()=>{
 const vis=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0};
 const CTL='button[aria-haspopup=listbox],input[type=text],input:not([type]),textarea,input[type=radio],input[type=tel],input[type=email]';
 const labelOf=el=>{const f=el.id&&document.querySelector('label[for="'+CSS.escape(el.id)+'"]');if(f&&f.innerText.trim())return f.innerText.trim();
    let p=el;for(let k=0;k<8;k++){p=p.parentElement;if(!p)break;
    if([...p.querySelectorAll(CTL)].filter(vis).length>1&&!(el.type==='radio'))return '';
    const l=p.querySelector('legend,label');if(l&&l.innerText.trim())return l.innerText.trim()}return ''};
 const fid=el=>{const c=el.closest('[data-automation-id^=formField-]');return c?c.getAttribute('data-automation-id'):''};
 document.querySelectorAll('[data-wdq]').forEach(e=>e.removeAttribute('data-wdq'));
 const out=[];let n=0;
 for(const b of document.querySelectorAll('button[aria-haspopup=listbox]')){if(!vis(b))continue;
   const al=b.getAttribute('aria-label')||'';
   b.setAttribute('data-wdq',n);
   out.push({i:n++,kind:'listbox',label:labelOf(b)||al,value:b.innerText.trim(),req:/required/i.test(al),fid:fid(b),aid:b.id||b.getAttribute('data-automation-id')||''});}
 const groups={};
 for(const r of document.querySelectorAll('input[type=radio]')){if(!vis(r)&&!vis(r.parentElement))continue;(groups[r.name]=groups[r.name]||[]).push(r)}
 for(const [name,rs] of Object.entries(groups)){
   let lab='';const fs=rs[0].closest('fieldset');if(fs&&fs.querySelector('legend'))lab=fs.querySelector('legend').innerText;
   if(!lab){let p=rs[0];for(let k=0;k<8&&!lab;k++){p=p.parentElement;if(!p)break;if(rs.every(r=>p.contains(r))){const l=[...p.querySelectorAll('legend,label,p,span')].find(x=>!x.closest('label[for]')&&x.innerText.trim()&&!rs.some(r=>x.contains(r)));if(l)lab=l.innerText}}}
   if(rs.some(r=>sensitive(r,lab)))continue;
   const opts=rs.map(r=>{const l=document.querySelector('label[for="'+CSS.escape(r.id)+'"]');return (l?l.innerText:r.value||'').trim()});
   const ci=rs.findIndex(r=>r.checked);
   out.push({i:n++,kind:'radio',name,label:(lab||'').trim(),options:opts,value:ci>=0?opts[ci]:'',req:/\*/.test(lab||''),fid:fid(rs[0]),aid:name});}
 for(const t of document.querySelectorAll('input[type=text],input:not([type]),input[type=tel],input[type=email],textarea')){
   if(!vis(t)||t.type==='password'||t.type==='hidden'||t.type==='file'||t.type==='checkbox'||t.type==='radio')continue;
   if(/beecatcher|honeypot/i.test((t.getAttribute('data-automation-id')||'')+' '+t.id+' '+t.name)||t.closest('[aria-hidden=true]'))continue;  // bot traps: never fill
   if(t.closest('[data-automation-id*=dateSection],[data-automation-id*=multiselect],[data-automation-id*=searchBox]')||t.getAttribute('role')==='combobox')continue;
   const fl=t.id&&document.querySelector('label[for="'+CSS.escape(t.id)+'"]');
   if(sensitive(t,labelOf(t)))continue;
   t.setAttribute('data-wdq',n);
   out.push({i:n++,kind:t.tagName==='TEXTAREA'?'textarea':'text',label:((fl&&fl.innerText)||labelOf(t)).trim(),value:t.value,req:t.getAttribute('aria-required')==='true',fid:fid(t),aid:t.id||t.getAttribute('data-automation-id')||''});}
 return out})()""")

# My Information page: profile text boxes by label (Workday labels; the rules file holds the values)
WD_PROFILE = [(r"^(legal )?first name", "first_name"), (r"^(legal )?last name|^family name", "last_name"),
              (r"^address line 1", "address1"), (r"^address line 2", "address2"), (r"^city", "city"),
              (r"^postal code|^zip", "zip"), (r"^phone number", "phone"), (r"^email", "email")]


WD_ADDR_PRIVATE = ("address1", "address2", "zip")
WD_ADDR_LABEL = re.compile(r"address line|street|postal|\bzip", re.I)


def _wd_addr_mask(v):
    """A fill / clear read-back for an address field as it may be printed: the value itself never."""
    return v if (not v or not isinstance(v, str) or v == "dry run" or v.startswith("NO OPTION")) else "[address]"


def wd_capture(out_dir, tenant, tag, options=True):
    """Save a local structure snapshot for comparing forms. Values may include personal data."""
    import json as _json, time as _time
    step = js(r"(()=>{const t=document.body.innerText;const m=t.match(/current step (\d+) of (\d+)\s*\n?\s*([^\n]+)/);return m?[+m[1],+m[2],m[3].trim()]:[0,0,'?']})()")
    rows = wd_scan()
    if options:
        for r in rows:
            if r["kind"] == "listbox" and r["label"]:
                r["options"] = _wd_options(r)
    extra = js(r"""(()=>({
      headings:[...document.querySelectorAll('h2,h3,h4,legend')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.innerText.trim()).filter(Boolean).slice(0,40),
      checkboxes:[...document.querySelectorAll('input[type=checkbox]')].filter(i=>i.getBoundingClientRect().width>0||i.parentElement.getBoundingClientRect().width>0).map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;const c=i.closest('[data-automation-id^=formField-]');return {label:((l&&l.innerText)||'').trim().slice(0,200),checked:i.checked,fid:c?c.getAttribute('data-automation-id'):'',aid:i.id}}),
      dates:[...document.querySelectorAll('[data-automation-id*=dateSection]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.getAttribute('data-automation-id')),
      prompts:[...document.querySelectorAll('[data-automation-id*=multiselectInputContainer],[data-uxi-widget-type=selectinput]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>{const c=e.closest('[data-automation-id^=formField-]');return c?c.getAttribute('data-automation-id'):e.getAttribute('data-automation-id')}),
      files:[...document.querySelectorAll('input[type=file]')].map(e=>e.getAttribute('data-automation-id')||e.id),
      sections:[...document.querySelectorAll('[data-automation-id$=Section],[role=group][aria-labelledby]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.getAttribute('data-automation-id')||e.getAttribute('aria-labelledby')).slice(0,30),
      buttons:[...document.querySelectorAll('button')].filter(b=>b.getBoundingClientRect().width>0).map(b=>(b.getAttribute('data-automation-id')||'')+':'+b.innerText.trim().slice(0,40)).slice(0,30)}))()""")
    rec = {"tenant": tenant, "tag": tag, "time": _time.strftime("%Y-%m-%dT%H:%M:%S"), "url": page_info()["url"],
           "step": step, "fields": rows, **(extra or {})}
    os.makedirs(out_dir, exist_ok=True)
    name = "%s-%02d-%s-%s.json" % (tenant, step[0], re.sub(r"\W+", "_", step[2])[:30], tag)
    _json.dump(rec, open(os.path.join(out_dir, name), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return name, len(rows)


def wd_scan():
    """Every question on the current Workday page: [{i, kind listbox|radio|text|textarea, label, value, options?, req}].
    Elements are tagged data-wdq=i for _wd_fill. Password / file / date / multiselect-prompt inputs are skipped."""
    return js(WD_SCAN) or []


def _wd_clean(label):
    return re.sub(r"\s+", " ", re.sub(r"\*|\bRequired\b|select one", " ", label or "", flags=re.I)).strip()


def _wd_options(row):
    if row["kind"] == "radio":
        return row["options"]
    if row["kind"] != "listbox":
        return []
    b = "document.querySelector('[data-wdq=\"%d\"]')" % row["i"]
    opts = []
    for _ in range(2):
        click_expr(b); wait(1.2)
        opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []
        press_key('Escape'); wait(0.4)
        if len([o for o in opts if o.lower() != "select one"]) > 0:
            break
    return opts


def _wd_fill(row, ans):
    # Typing may rerender adjacent controls. Locate the control again.
    fresh = next((r for r in wd_scan() if r["kind"] == row["kind"] and _wd_clean(r["label"]) == _wd_clean(row["label"])
                  and r.get("name") == row.get("name")), None)
    if fresh is None:
        return 'NO OPTION (field gone: %s)' % _wd_clean(row["label"])[:50]
    row = fresh
    if row["kind"] == "listbox":
        b = "document.querySelector('[data-wdq=\"%d\"]')" % row["i"]
        o = "[...document.querySelectorAll('[role=option]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(ans)
        for _ in range(3):              # the menu sometimes closes on the first click
            if js("!!(%s)" % o):
                break
            click_expr(b); wait(1.2)
        if not js("!!(%s)" % o):
            press_key('Escape'); return 'NO OPTION %r' % ans
        click_expr(o); wait(1)
        return js("((%s)||{innerText:'(re-rendered)'}).innerText.trim()" % b)
    if row["kind"] == "radio":
        # issue #8: JSON-encode + CSS.escape radio group name in selector
        i = "[...document.querySelectorAll('input[type=radio][name=\"'+CSS.escape(%s)+'\"]')].find(r=>{const l=document.querySelector('label[for=\"'+CSS.escape(r.id)+'\"]');return l&&l.innerText.trim()===%s})" % (json.dumps(row["name"]), json.dumps(ans))
        js("(%s).scrollIntoView({block:'center'})" % i); wait(0.4)
        b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % i)
        click_at_xy(b["x"], b["y"]); wait(1)
        if not js("(%s).checked" % i):
            click_expr("document.querySelector('label[for=\"'+CSS.escape((%s).id)+'\"]')" % i); wait(1)
        return js("(%s).checked" % i)
    e = "document.querySelector('[data-wdq=\"%d\"]')" % row["i"]
    if js("(%s).value" % e) != ans:
        try:
            type_into(e, ans)
        except Exception as ex:
            return False if "mismatch" in str(ex) else 'NO OPTION (%s)' % str(ex)[:60]
    press_key('Tab'); wait(0.4)
    # typing re-renders the page and can drop the data-wdq tag: read back by a fresh scan
    back = next((r for r in wd_scan() if r["kind"] == row["kind"] and _wd_clean(r["label"]) == _wd_clean(row["label"])), None)
    return (back["value"] if back else "(re-rendered)")[:60]


def wd_source_linkedin():
    """Find the LinkedIn source option in a nested prompt."""
    # Focus by JS and clear the search text first (repeated tries piled up 'LinkedInLinkedIn...'); a search result
    # row is a menuItem whose radioBtn is what selects it (clicking the label text did nothing).
    inp = by_id("source--source")
    if js("(%s).tagName" % inp) == "BUTTON":
        for _ in range(3):
            click_expr(inp); wait(1.2)
            vis = "[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0)"
            o = "(%s.find(o=>/^(job ?board ?[-:] ?)?linkedin/i.test(o.innerText.trim()))||%s.find(o=>/^other$/i.test(o.innerText.trim())))" % (vis, vis)
            if js("!!(%s)" % o):
                click_expr(o); wait(1)
                break
            press_key('Escape'); wait(0.4)
        v = js("(%s).innerText.trim()" % inp)
        return [v] if re.match(r"(job ?board ?[-:] ?)?linkedin|other$", v or "", re.I) else None
    js("(()=>{const i=%s;i.focus();i.setSelectionRange(0,i.value.length)})()" % inp); wait(0.2)
    if js("(%s).value" % inp):
        press_key('Backspace'); wait(0.4)
    type_text("LinkedIn"); wait(0.4); press_key("Enter"); wait(2.5)
    b = js(r"""(()=>{const o=[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>/^(job ?board ?[-:] ?)?linkedin( job ?board| jobs)?$/i.test(o.innerText.trim()));
      if(!o)return null;const m=o.closest('[data-automation-id=menuItem]');const r=((m&&m.querySelector('[data-automation-id=radioBtn],input'))||o).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()""")
    if b:
        click_at_xy(b["x"], b["y"]); wait(1.5)
    js("(()=>{const i=%s;if(i.value){i.focus();i.setSelectionRange(0,i.value.length)}})()" % inp)
    if js("(%s).value" % inp):
        press_key('Backspace')
    press_key('Escape'); wait(0.6)
    pills = js("[...document.querySelectorAll('[data-automation-id=selectedItem]')].map(e=>e.innerText.trim())") or []
    return pills if any(re.search(r"linkedin", p, re.I) and not re.search(r"recruiter|referr", p, re.I) for p in pills) else None


WD_SOURCE_OTHER = [r"^other$", r"^job board: ?other$", r"^other job (board|site|posting)s?\b", r"^(online|internet)( job board| search)?$"]
WD_SOURCE_FALLBACK = [r"^career (website|site)$", r"careers? site$", r"^(corporate|company) (website|careers? site)$",
                      r"careers? (page|website|portal)$",
                      r"^job board$"]


# Avoid referral sources that imply a personal relationship.
WD_SOURCE_BAD = re.compile(r"employee|referr|recruiter|alumni|former|\binterns?(hip)?\b|campus|university|college|school|agency", re.I)
# a top-level group of job boards, opened when no top-level option fits ('Job Board' or 'Job Sites')
WD_SOURCE_GROUP = re.compile(r"^(online )?job ?(board|site|posting)s?\b", re.I)


def wd_source_choose(options, patterns=None, fallback=False):
    """Choose a source in preference order. Refuse unrelated options even if listed first."""
    pats = list(patterns or WD_SOURCE_OTHER) + (list(WD_SOURCE_FALLBACK) if fallback else [])
    for p in pats:
        for o in options or []:
            t = (o or "").strip()
            if t and re.search(p, t, re.I) and not WD_SOURCE_BAD.search(t):
                return o
    return None


def _wd_source_site_in_group(inp, bad, click_opt):
    """Open each top-level group named like an online source ('Online Source', 'Internet', 'Web') and click the
    first leaf that is the company's own site (WD_SOURCE_FALLBACK, or '<Company> Website'), scrolling the
    virtualised list. Never a leaf matching `bad`. Returns the leaf clicked, or None."""
    site = [re.compile(p, re.I) for p in WD_SOURCE_FALLBACK + [r"\bwebsite$"]]
    click_expr(inp); wait(1.5)
    top = js("[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []
    LC = "document.querySelector('[data-automation-id=activeListContainer]')"
    SC = "(()=>{let p=%s&&%s.querySelector('[data-automation-id=promptOption]');while(p&&!(p.scrollHeight>p.clientHeight+5&&getComputedStyle(p).overflowY!='visible'))p=p.parentElement;return p})()" % (LC, LC)
    for grp in [o for o in top if re.match(r"(online|internet|web)", o, re.I)]:
        click_expr("[...document.querySelectorAll('[data-automation-id=promptOption]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(grp)); wait(1.5)
        for _ in range(40):
            sub = js("[...((%s)||document).querySelectorAll('[data-automation-id=promptOption]')].map(o=>o.innerText.trim())" % LC) or []
            hit = next((o for p in site for o in sub if p.search(o) and not bad.search(o)), None)
            if hit:
                o = "[...document.querySelectorAll('[data-automation-id=promptOption]')].find(o=>o.innerText.trim()===%s)" % json.dumps(hit)
                js("(%s).scrollIntoView({block:'center'})" % o); wait(0.5)
                click_opt(hit)
                return hit
            if js("(()=>{const s=%s;if(!s)return true;const e=s.scrollTop+s.clientHeight>=s.scrollHeight-2;s.scrollTop+=200;return e})()" % SC):
                break
            wait(0.4)
        press_key('Escape'); wait(0.4); click_expr(inp); wait(1.5)
    press_key('Escape'); wait(0.4)
    return None


def wd_source(patterns=None, search=("Other", "Job Board", "Internet", "Online")):
    """Choose an appropriate non-LinkedIn source, including nested choices."""
    bad = WD_SOURCE_BAD
    inp = by_id("source--source")
    if not js("!!(%s)" % inp):
        return None
    if js("(%s).tagName" % inp) == "BUTTON":
        for _ in range(3):
            click_expr(inp); wait(1.2)
            opts = js("[...document.querySelectorAll('[role=option]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []
            hit = wd_source_choose(opts, patterns, fallback=not patterns)
            if hit:
                click_expr("[...document.querySelectorAll('[role=option]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(hit)); wait(1)
                break
            press_key('Escape'); wait(0.4)
        v = js("(%s).innerText.trim()" % inp)
        return None if not v or re.fullmatch(r"select one", v.strip(), re.I) else v
    box = "(%s).closest('[data-automation-id^=formField-]')" % inp
    pills_js = "[...(%s).querySelectorAll('[data-automation-id=selectedItem]')].map(e=>e.innerText.trim())" % box

    def drop_pills():
        # every pill charm in the field, e.g. 'Job Board: Linkedin' set before, or a pill nobody chose
        for _ in range(3):
            d = "[...(%s).querySelectorAll('[data-automation-id=DELETE_charm]')][0]" % box
            if not js("!!(%s)" % d):
                break
            click_expr(d); wait(1)
    drop_pills()
    chosen = []    # options this function clicked on purpose

    def ok_pill(p):
        n = " ".join((p or "").split())
        # a nested pill may show its group first ("Job Sites\nOther Job Site" -> "Job Sites Other Job Site")
        return any(n == c or re.search(r"[:>\-]\s*%s$" % re.escape(c), n) or
                   (n.endswith(" " + c) and WD_SOURCE_GROUP.fullmatch(n[:-len(c)].strip())) for c in chosen) or \
            wd_source_choose([n], patterns, fallback=not patterns) is not None

    def visible():
        return js("[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).map(o=>o.innerText.trim())") or []

    def click_opt(text):
        b = js(r"""(()=>{const o=[...document.querySelectorAll('[data-automation-id=promptOption]')].filter(o=>o.getBoundingClientRect().width>0).find(o=>o.innerText.trim()===%s);
          if(!o)return null;const m=o.closest('[data-automation-id=menuItem]');const r=((m&&m.querySelector('[data-automation-id=radioBtn],input'))||o).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()""" % json.dumps(text))
        if b:
            click_at_xy(b["x"], b["y"]); wait(1.5)
        return bool(b)
    # 1) browse the top level (and one nested level for a 'Job Board' group)
    click_expr(inp); wait(1.5)
    top = visible()
    hit = wd_source_choose(top, patterns)
    if not hit:
        grp = next((o for o in top if WD_SOURCE_GROUP.match(o.strip())), None)
        if grp:
            # a group row is a promptOption with a side charm; clicking its text opens it: scroll the active list until a pattern matches
            click_expr("[...document.querySelectorAll('[data-automation-id=promptOption]')].find(o=>o.getBoundingClientRect().width>0&&o.innerText.trim()===%s)" % json.dumps(grp)); wait(2)
            LC = "document.querySelector('[data-automation-id=activeListContainer]')"
            SC = "(()=>{let p=%s&&%s.querySelector('[data-automation-id=menuItem]');while(p&&!(p.scrollHeight>p.clientHeight+5&&getComputedStyle(p).overflowY!='visible'))p=p.parentElement;return p})()" % (LC, LC)
            for _ in range(40):
                sub = js("[...((%s)||document).querySelectorAll('[data-automation-id=promptOption]')].map(o=>o.innerText.trim())" % LC) or []
                hit = wd_source_choose(sub, patterns)
                if hit:
                    o = "[...document.querySelectorAll('[data-automation-id=promptOption]')].find(o=>o.innerText.trim()===%s)" % json.dumps(hit)
                    js("(%s).scrollIntoView({block:'center'})" % o); wait(0.6)
                    r = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % o)
                    click_at_xy(r["x"], r["y"]); wait(1.5)
                    chosen.append(" ".join(hit.split()))
                    hit = "__clicked__"
                    break
                if js("(()=>{const s=%s;if(!s)return true;const e=s.scrollTop+s.clientHeight>=s.scrollHeight-2;s.scrollTop+=250;return e})()" % SC):
                    break
                wait(0.4)
    if not hit and not patterns:
        # back to the top level (reopen) and take the fallback: the career site
        press_key('Escape'); wait(0.4)
        click_expr(inp); wait(1.5)
        top = visible()
        hit = wd_source_choose(top, WD_SOURCE_FALLBACK)
    if hit == "__clicked__":
        pass
    elif hit:
        click_opt(hit)
        chosen.append(" ".join(hit.split()))
        # a group: take its single child
        if not js("[...(%s).querySelectorAll('[data-automation-id=selectedItem]')].length" % box):
            kids = [o for o in visible() if not re.search(r"\(\+\d+\)$", o)]
            if len(kids) == 1 and not bad.search(kids[0]):
                click_opt(kids[0])
                chosen.append(" ".join(kids[0].split()))
            elif kids and all(bad.search(k) for k in kids):
                press_key('Escape'); wait(0.4)
                site = _wd_source_site_in_group(inp, bad, click_opt)
                if site:
                    chosen.append(" ".join(site.split()))
    else:
        # 2) search box
        for term in search:
            js("(()=>{const i=%s;i.focus();i.setSelectionRange(0,i.value.length)})()" % inp); wait(0.2)
            if js("(%s).value" % inp):
                press_key('Backspace'); wait(0.3)
            type_text(term); press_key("Enter"); wait(2.5)
            # Enter can select a single result by itself: keep it only when it is an option we would pick
            got = js(pills_js) or []
            if got:
                if all(ok_pill(p) for p in got):
                    chosen.extend(" ".join(p.split()) for p in got)
                    break
                drop_pills()
            res = visible()
            hit = wd_source_choose(res, patterns)
            if hit and click_opt(hit):
                chosen.append(" ".join(hit.split()))
                break
    js("(()=>{const i=%s;if(i.value){i.focus();i.setSelectionRange(0,i.value.length)}})()" % inp)
    if js("(%s).value" % inp):
        press_key('Backspace')
    press_key('Escape'); wait(0.6)
    v = js(pills_js) or []
    if any(not ok_pill(p) for p in v):
        drop_pills()
        return None
    return v or None


def _wd_clear(row):
    """Clear one field and verify the change after blur."""
    e = "document.getElementById(%s)" % json.dumps(row.get("aid") or "")
    if not js("!!(%s)" % e):
        return "NO OPTION (field gone)"
    if row["kind"] == "listbox":
        for _ in range(3):
            click_expr(e); wait(1.2)
            o = "[...document.querySelectorAll('[role=option]')].find(o=>o.getBoundingClientRect().width>0&&/^select one$/i.test(o.innerText.trim()))"
            if js("!!(%s)" % o):
                click_expr(o); wait(1)
                break
            press_key('Escape'); wait(0.4)
        return js("(%s).innerText.trim()" % e)
    js("(()=>{const t=%s;t.focus();t.select()})()" % e); wait(0.2)
    press_key("Delete"); wait(0.3); press_key("Tab"); wait(0.5)
    return js("(%s).value" % e)


def wd_autofill_page(company, on_linkedin=True, do=True, passes=3, keep=None):
    """Apply profile rules, rescan for dependent questions and report unresolved fields. Preserve keep_answers selections."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    rules = form_rules.load_rules()
    pro = dict(form_rules.job_profile(rules))
    addr = _profile.address(rules)
    pro.update(addr)
    addr_state = addr.get("state_name") or addr.get("state")

    def _state_override(label, kind, ans, src):
        if not re.match(r"^state$", label, re.I):
            return kind, ans, src
        if addr_state:
            return "auto", addr_state, "profile address"
        return "ask", None, "Missing state in the profile address"
    done, left, errs, seen = [], [], [], set()
    # "How Did You Hear About Us?" is a nested prompt (source--source), not a listbox: LinkedIn under its group
    if on_linkedin and js("!!document.getElementById('source--source')") and \
            not js("[...document.querySelectorAll('[data-automation-id=selectedItem]')].some(e=>/linkedin/i.test(e.innerText))") and \
            not re.match(r"linkedin|other$", (js("document.getElementById('source--source').innerText||''") or "").strip(), re.I):
        got = "dry run" if not do else wd_source_linkedin()
        (done if got else left).append(("auto" if got else "ask", "How Did You Hear About Us?", "LinkedIn", got))
    if not on_linkedin and js("!!document.getElementById('source--source')"):
        cur = " ".join(js("[...(document.getElementById('source--source').closest('[data-automation-id^=formField-]')||document).querySelectorAll('[data-automation-id=selectedItem]')].map(e=>e.innerText.trim())") or []) \
            + " " + (js("document.getElementById('source--source').innerText||''") or "")
        if not re.sub(r"(?i)select one", "", cur).strip() or re.search(r"linkedin", cur, re.I):
            got = "dry run" if not do else wd_source()
            (done if got else left).append(("auto" if got else "ask", "How Did You Hear About Us?", "Other / closest (not found on LinkedIn)", got))
    # "previously applied?" answered (or prefilled) Yes on this page: its follow-up ("When and where?") pauses with a
    # line from the job files to suggest (form_rules.applied_before_detail); the filler never types it
    applied_yes, ab_keys = False, set()
    _yes = lambda v: bool(re.match(r"\s*yes\b", v or "", re.I))
    _no = lambda v: bool(re.match(r"\s*no\b", v or "", re.I))
    for _ in range(passes):
        new = 0
        prev_key = None
        for row in wd_scan():
            label = _wd_clean(row["label"])
            key = (row["kind"], label, row.get("name"))
            # page row order: an "If yes ..." row right after the previously-applied question is its follow-up
            after_ab, prev_key = prev_key in ab_keys, key
            if key in seen or not label:
                continue
            seen.add(key); new += 1
            # Leave optional address fields blank even when prefilled.
            if (row.get("aid") or "").startswith("address--") and not row["req"]:
                v = (row["value"] or "").strip()
                if v and v.lower() != "select one":
                    r = _wd_clear(row) if do else "dry run"
                    if WD_ADDR_LABEL.search(label):
                        v, r = "[masked]", _wd_addr_mask(r)
                    done.append(("cleared optional", label, v[:40], r))
                continue
            prof = next((k for rx, k in WD_PROFILE if row["kind"] == "text" and re.search(rx, label, re.I)), None)
            if prof:
                if prof in ("address1", "address2", "city", "zip") and not addr.get(prof):
                    left.append(("ask", label, f"Missing {prof} in {_profile.FORM_ANSWERS}. Check CENTOIST_PROFILE."))
                    continue
                want = pro.get(prof)
                if prof == "address1" and pro.get("address2") and not js("!!document.querySelector('[data-automation-id=\"addressSection_addressLine2\"],[id$=\"addressLine2\"]')"):
                    want = "%s, %s" % (want, pro["address2"])     # no Address Line 2 on this form
                digits = lambda s: re.sub(r"\D", "", s or "")
                same = digits(row["value"])[-10:] == digits(want) if prof == "phone" else row["value"] == want
                if want and not same:
                    r = _wd_fill(row, want) if do else "dry run"
                    if prof in WD_ADDR_PRIVATE:
                        done.append(("profile", label, "[address]", _wd_addr_mask(r)))
                    else:
                        done.append(("profile", label, want, r))
                continue
            filled = row["value"] and row["value"].lower() not in ("select one", "")
            opts = [row["value"]] if (filled and row["kind"] == "listbox") else _wd_options(row) if row["kind"] in ("listbox", "radio") else []
            f = {"name": label, "label": label, "type": {"textarea": "textarea"}.get(row["kind"], "multi_value_single_select" if opts else "input_text"),
                 "required": bool(row["req"]), "options": opts, "group": "question"}
            kind, ans, src = form_rules.decide(f, rules, company, on_linkedin)
            if kind in ("ask", "skip") and opts:
                # Workday EEO labels can say nothing ("I believe that (Please select one):"); the options do
                # ("I am not a protected veteran"): retry with the option text appended to the label
                k2, a2, s2 = form_rules.decide(dict(f, label=label + " " + " ".join(opts)), rules, company, on_linkedin)
                if k2 == "auto":
                    kind, ans, src = k2, a2, s2
            if row["kind"] == "listbox":
                kind, ans, src = _state_override(label, kind, ans, src)
            ab = form_rules.is_applied_before(f, rules["rules"], company, on_linkedin)
            if ab:
                ab_keys.add(key)
            if filled:
                if kind == "auto" and ans == row["value"] and src != "only option":
                    applied_yes = applied_yes or (ab and _yes(ans))
                    continue                       # prefilled and consistent with the rules
                if keep and re.search(keep, label, re.I):
                    done.append(("kept", label[:80], row["value"], "user's answer (keep)"))
                    continue
                # a rule matched the question but not the prefilled value: look at the real options and fix it
                rule_hit = form_rules.profile_only(label) or any(form_rules._applies(r, f, company, on_linkedin) for r in rules["rules"])
                if row["kind"] == "listbox" and rule_hit:
                    f["options"] = _wd_options(row)
                    kind, ans, src = _state_override(label, *form_rules.decide(f, rules, company, on_linkedin))
                if ab and _yes(row["value"]):
                    applied_yes = True
                    if kind == "auto" and _no(ans):
                        # A prefilled prior application may predate the local record. Confirm before changing it.
                        if form_rules.applied_before_detail(company):
                            done.append(("kept", label[:80], row["value"], "prefilled Yes on 'previously applied?': on record"))
                        else:
                            left.append(("ask", label, "prefilled Yes, nothing on record: confirm or set No"))
                        continue
                if kind == "auto" and ans != row["value"]:
                    r = _wd_fill(row, ans) if do else "dry run"
                    # Pause if the replacement option did not stick.
                    bad = r is False or (isinstance(r, str) and r.startswith("NO OPTION"))
                    (errs if bad else done).append(("changed", label, "%s -> %s" % (row["value"], ans), r))
                elif rule_hit and kind != "auto":
                    left.append((kind, label, "prefilled: %s" % row["value"]))
                continue   # prefilled, no rule about it (Country, Phone Device Type): leave it
            if kind == "auto":
                r = _wd_fill(row, ans) if do else "dry run"
                (errs if r is False or (isinstance(r, str) and r.startswith("NO OPTION")) else done).append(("auto", label, ans, r))
                applied_yes = applied_yes or (ab and _yes(ans))
            elif kind not in ("skip", "profile"):
                if applied_yes and not ab and kind in ("ask", "essay") and form_rules.applied_followup(label, after_ab):
                    hint = form_rules.applied_before_detail(company)
                    left.append(("ask", label, "follow-up to the previously-applied Yes%s" % (
                        "; suggested from the job files: %s" % hint if hint else "")))
                    continue
                if kind == "ask" and row["kind"] == "listbox" and do and (addr_state or not re.match(r"^state$", label, re.I)):
                    k3, a3, _ = form_rules.decide(dict(f, type="input_text", options=[]), rules, company, on_linkedin)
                    if k3 == "auto" and a3 and wd_select(label, a3) == a3:
                        done.append(("auto", label, a3, "wd_select fallback"))
                        continue
                left.append((kind, label, "suggested: %s" % ans if ans else ""))
        if not new or not do:
            break
    eth = js("""[...document.querySelectorAll('input[type=checkbox]')].filter(i=>/ethnicit|race/i.test(i.id+' '+(i.name||''))).map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]');return [i.id,(l?l.innerText:'').trim(),i.checked]})""") or []
    if eth and not any(c for _, _, c in eth):
        f = {"name": "race", "label": "race / ethnicity", "type": "multi_value_single_select", "required": True,
             "options": [re.sub(r"\s*\(United States of America\)$", "", t) for _, t, _ in eth], "group": "question"}
        kind, ans, _ = form_rules.decide(f, rules, company, on_linkedin)
        if kind == "auto":
            cid = next(i for i, t, _ in eth if re.sub(r"\s*\(United States of America\)$", "", t) == ans)
            if do:
                # the list is a virtualised grid: scroll, let it settle, click the LABEL (a click on the box itself
                # after a short wait did not register); fall back to the box
                e = "document.getElementById(%s)" % json.dumps(cid)
                # issue #8: JSON-encode + CSS.escape checkbox id in selector
                lab = "document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')" % json.dumps(cid)
                for target in (lab, e):
                    js("(%s).scrollIntoView({block:'center'})" % target); wait(0.8)
                    b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+Math.min(10,r.width/2),y:r.y+r.height/2}})()" % target)
                    click_at_xy(b["x"], b["y"]); wait(1)
                    if js("(%s).checked" % e):
                        break
                done.append(("auto", "race / ethnicity (checkboxes)", ans, js("(%s).checked" % e)))
            else:
                done.append(("auto", "race / ethnicity (checkboxes)", ans, "dry run"))
    for gid, label in js(safe_fields(r"""[...document.querySelectorAll('input[id$=-dateSectionMonth-input]')].filter(e=>e.getBoundingClientRect().width>0&&!sensitive(e)&&!e.value).map(e=>{
          const g=e.id.replace(/-dateSectionMonth-input$/,'');let p=e,lab='';for(let k=0;k<8&&p;k++){p=p.parentElement;const l=p&&p.querySelector('label,legend');if(l&&l.innerText.trim()){lab=l.innerText.trim();break}}
          return [g,lab]}).filter(x=>!/^(education|workExperience|language)-/.test(x[0]))""")) or []:
        f = {"name": gid, "label": label.rstrip("*"), "type": "input_text", "required": label.endswith("*"), "options": [],
             "group": "question", "date": True}
        kind, ans, _ = form_rules.decide(f, rules, company, on_linkedin)
        if kind == "auto" and ans and re.fullmatch(r"\d{2}/\d{2}/\d{4}", ans):
            if do:
                m = "document.getElementById(%s)" % json.dumps(gid + "-dateSectionMonth-input")
                js("(%s).scrollIntoView({block:'center'})" % m); wait(0.3)
                wd_digits(m, ans.replace("/", "")); press_key("Tab"); wait(0.5)
                got = js("document.getElementById(%s).value" % json.dumps(gid + "-dateSectionYear-input"))
                done.append(("auto", label[:80], ans, got == ans[-4:]))
            else:
                done.append(("auto", label[:80], ans, "dry run"))
        elif f["required"]:
            left.append(("ask", label[:120], "date (MM/DD/YYYY)"))
    boxes = js("""[...document.querySelectorAll('input[type=checkbox]')].filter(i=>!i.checked&&(i.getBoundingClientRect().width>0||i.parentElement.getBoundingClientRect().width>0)).map(i=>{
        const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]')||i.closest('label')||i.parentElement;
        let s=i;for(let k=0;k<10&&s.parentElement;k++){s=s.parentElement;if((s.innerText||'').length>600)break}
        return [i.id,((l&&l.innerText)||'').trim(),(s.innerText||'').slice(0,4000)]}).filter(x=>x[1])""") or []
    may_tick = _profile.ats_terms_consent()
    for cid, full, section in boxes:
        # Use the entire label so later consent clauses cannot be missed.
        kind = form_rules.consent_kind(full, section)
        t = full[:160]
        if kind == "auto" and not may_tick:
            left.append(("consent", t, _profile.ATS_TERMS_HOLD))
            continue
        if kind == "auto" and do and cid:
            e = "document.getElementById(%s)" % json.dumps(cid)
            js("(%s).scrollIntoView({block:'center'})" % e); wait(0.4)
            click_expr(e); wait(0.8)
            if not js("(%s).checked" % e):
                click_expr("document.querySelector('label[for=\"'+CSS.escape(%s)+'\"]')||(%s)" % (json.dumps(cid), e)); wait(0.8)
            if js("(%s).checked" % e):
                done.append(("consent", t[:80], "ticked (ATS terms / privacy)"))
                continue
        if kind:
            left.append(("consent", t, "user ticks" if kind == "user" else "could not tick"))
    return {"done": done, "left": left, "errors": errs + wd_errors()}


def wd_errors():
    return js("[...document.querySelectorAll('[data-automation-id=errorMessage],[data-automation-id=inputAlert],[role=alert]')].map(e=>e.innerText.trim()).filter(Boolean).slice(0,10)")


def wd_state():
    print(page_info()['url'][:140])
    t = js("document.body.innerText")
    i = t.find('current step'); print(t[i:i+60].replace('\n', ' '))
    print('ERRORS:', wd_errors())
    rows = js(safe_fields(r"""(()=>{const out=[];
    document.querySelectorAll('input,textarea,button[aria-haspopup=listbox]').forEach(e=>{
      if(e.type==='password'||e.type==='hidden'||e.getBoundingClientRect().width===0)return;
      let lab='';const l=e.id&&document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(l)lab=l.innerText;
      if(!lab){let p=e;for(let k=0;k<6&&!lab;k++){p=p.parentElement;const q=p&&p.querySelector('label,legend');if(q)lab=q.innerText}}
      if(sensitive(e,lab))return;
      let v=e.tagName==='BUTTON'?e.innerText:(e.type==='radio'||e.type==='checkbox')?(e.checked?'[x]':'[ ]'):e.value;
      if(e.type==='radio'||e.type==='checkbox'){const ol=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');v+=' '+(ol?ol.innerText:'')}
      out.push((e.getAttribute('data-automation-id')||e.id||'').slice(0,40)+' | '+lab.replace(/\s+/g,' ').slice(0,90)+' | '+String(v).replace(/\s+/g,' ').slice(0,70))});
    return out})()"""))
    for r in rows:
        print('  ', r)
    pills = js("[...document.querySelectorAll('[data-automation-id=selectedItem]')].map(e=>e.innerText.trim())")
    if pills:
        print('  pills:', pills)



def wd_step():
    """(n, total, name) of the current application step, e.g. (4, 8, 'Application Questions 1 of 2'); (0, 0, page) on
    the job / start / sign-in pages."""
    if js("!!document.querySelector('input[type=password]')"):
        return (0, 0, "sign in")
    s = js(r"(()=>{const t=document.body.innerText;const m=t.match(/current step (\d+) of (\d+)\s*\n?\s*([^\n]+)/);return m?[+m[1],+m[2],m[3].trim()]:null})()")
    if s:
        if re.search(r"sign in|create account", s[2], re.I):
            return (0, 0, "sign in")
        return tuple(s)
    if js(r"[...document.querySelectorAll('a,button')].some(e=>/^autofill with resume$/i.test(e.innerText.trim())&&e.getBoundingClientRect().width>0)"):
        return (0, 0, "start")
    return (0, 0, "?")


def wd_audit_skills(track, md_path=None):
    """Remove 'Suggested' skill pills the track resume does not support (the parser adds e.g. Balanced Scorecards,
    Microsoft Excel, Writing). A pill stays when its name, its (ABBREVIATION), or all its longer words appear in the
    track resume markdown (or md_path: the tailored copy's .md beside the uploaded PDF). Returns the removed pill texts."""
    import sys as _sys
    if TOOLKIT not in _sys.path:
        _sys.path.insert(0, TOOLKIT)
    import form_rules
    deny = {s.lower() for s in form_rules.load_rules().get("skills_deny", [])}
    raw = _profile.require(md_path or _profile.resume_path(track, "md")).read_text(encoding="utf-8")
    text = re.sub(r"[*_\\]", "", raw.lower())
    text = text.replace("-", "")            # back-end / backend
    generic = {"development", "management", "architecture", "programming", "language", "engineering", "analysis",
               "systems", "system", "design", "skills", "services", "tools", "amazon", "apache", "microsoft", "google"}
    pills = js("[...document.querySelectorAll('[data-automation-id=formField-skills] [data-automation-id=selectedItem]')].map(e=>e.innerText.trim())") or []
    drop = []
    parts = re.split(r"(?im)^#\s*\**\s*education\s*\**\s*$", raw, maxsplit=1)
    if len(parts) == 2:
        edu_part = re.split(r"(?m)^#\s", parts[1], maxsplit=1)[0]
        clean = lambda s: re.sub(r"[*_\\]", "", s.lower()).replace("-", "")
        edu_t, rest_t = clean(edu_part), clean(parts[0] + parts[1][len(edu_part):])
        for p in pills:
            core = re.sub(r"\s*\([^)]*\)", "", p).strip().lower().replace("-", "")
            if "(suggested)" not in p.lower() and len(core) > 3 and core in edu_t and core not in rest_t:
                drop.append(p)
    for p in pills:
        if "(suggested)" not in p.lower():
            continue
        name = re.sub(r"\s*\(suggested\)\s*$", "", p, flags=re.I)
        core = re.sub(r"\s*\([^)]*\)", "", name).strip().lower()
        if core in deny or name.lower() in deny:
            drop.append(p); continue
        abbr = [a.lower() for a in re.findall(r"\(([^)]+)\)", name) if len(a) > 1]
        words = [w for w in re.split(r"\W+", core.replace("-", "")) if len(w) > 2 and w not in generic]
        # Match whole tokens to avoid finding short skill names inside unrelated words.
        tok = lambda s: re.search(r"(?<![a-z0-9+#.])%s%s(?![a-z0-9+#])" % (re.escape(s), "(?:e?s)?" if len(s) > 2 else ""), text)
        hit = tok(core.replace("-", "")) or any(re.search(r"\b%s\b" % re.escape(a), text) for a in abbr) \
            or (words and all(tok(w) for w in words))
        if not hit:
            drop.append(p)
    return wd_remove_pills(drop) if drop else []


# the decline option of a self-ID list ("I do not want to answer"); never "No, I do not have a disability"
WD_DECLINE = [r"^i do not want to answer|\bdo not wish\b|don'?t wish|prefer not|\bdecline\b|choose not|"
              r"not to (say|answer|disclose)"]


def wd_disability_choice(labels, eeo=None):
    """Index in `labels` of the Self Identify disability option to tick: form-answers.json eeo.disability_status
    patterns when set (None when none of them matches: the user picks), else the decline option. Never a default
    'No, I do not have a disability'."""
    import optmatch
    pats = [p for p in ((eeo or {}).get("disability_status") or []) if p]
    return optmatch.pick_option(labels, pats if pats else WD_DECLINE)


def wd_disability():
    """Self Identify: tick the disability option chosen by wd_disability_choice when nothing is ticked yet.
    Returns None (no disability boxes), True / False (ticked or not), or 'ask' (no configured option matched).
    Name and Date are the user's signature and are never typed here."""
    import form_rules
    boxes = js("""[...document.querySelectorAll('input[type=checkbox]')].map(i=>{const l=document.querySelector('label[for="'+CSS.escape(i.id)+'"]');
        return [i.id,(l&&l.innerText||'').trim(),i.checked]}).filter(x=>/disabilit|want to answer|wish to answer/i.test(x[1])||/disabil/i.test(x[0]))""") or []
    if not boxes:
        return None
    if any(c for _, _, c in boxes):
        return True
    try:
        eeo = form_rules.load_rules().get("eeo") or {}
    except FileNotFoundError:
        eeo = {}
    i = wd_disability_choice([lab for _, lab, _ in boxes], eeo)
    if i is None:
        return "ask"
    e = "document.getElementById(%s)" % json.dumps(boxes[i][0])
    js("(%s).scrollIntoView({block:'center'})" % e); wait(0.6)
    b = js("(()=>{const r=(%s).getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()" % e)
    click_at_xy(b["x"], b["y"]); wait(1)
    return js("(%s).checked" % e)


_MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
_RD_BAD = re.compile(r"[*#\\`]|\]\(|\[|<[a-z/]")


def _rd_plain(s):
    """One resume bullet (Google Docs Markdown) as plain text: [text](url) -> text, **bold** / *italic* markers
    dropped, backslash escapes undone (\\- -> -). Ordinary hyphens and slashes stay ('real-time', 'blue/green')."""
    s = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", s)
    s = s.replace("**", "")
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", s)
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!~&|<>])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def md_role_bullets(md):
    """[{title, company, start 'MM/YYYY', current, bullets[]}] for the PROFESSIONAL EXPERIENCE roles of a resume .md
    (`## **Title** \\- Company<TAB>*Mon YYYY \\- Present*` lines, `* ` bullets), bullets as plain text."""
    out, cur, in_exp, group = [], None, False, ""
    for line in md.splitlines():
        if line.startswith("# "):
            in_exp, cur, group = "EXPERIENCE" in line.upper(), None, ""
            continue
        if not in_exp:
            continue
        d = re.search(r"([A-Z][a-z]{2})[a-z]*\.? (\d{4})", line)
        if line.startswith("##") and not d:
            group, cur = _rd_plain(line.lstrip("#")), None
            continue
        if line.startswith("##") or (group and line.startswith("**") and d):
            head = _rd_plain(line.lstrip("#").split("\t")[0])
            title, _, company = head.partition(" - ")
            if not line.startswith("##"):
                title, company = head, group
            cur = {"title": title.strip(), "company": company.strip(),
                   "start": "%02d/%s" % (_MONTHS[d.group(1)], d.group(2)) if d and d.group(1) in _MONTHS else "",
                   "current": bool(re.search(r"Present", line)), "bullets": []}
            out.append(cur)
            continue
        if cur and re.match(r"\s*[*-] ", line):
            cur["bullets"].append(_rd_plain(re.sub(r"^\s*[*-] ", "", line)))
    return out


def wd_role_descriptions(md_path, do=True):
    """Rebuild role descriptions from the uploaded resume source, removing line wraps and Markdown."""
    roles = md_role_bullets(open(md_path, encoding="utf-8").read())
    panels = js(safe_fields(r"""[...document.querySelectorAll('[id$="--roleDescription"]')].map(t=>{
      const p=t.id.replace('--roleDescription','');
      const v=id=>{const e=document.getElementById(p+id);return e&&!sensitive(e)?(e.value||e.innerText||'').trim():''};
      const cw=document.getElementById(p+'--currentlyWorkHere');
      return {id:t.id, title:v('--jobTitle'), company:v('--companyName'), current:!!(cw&&cw.checked),
              sm:v('--startDate-dateSectionMonth-input'), sy:v('--startDate-dateSectionYear-input')}})""")) or []
    done, problems = [], []
    for p in panels:
        same_co = [r for r in roles if r["company"].lower() == p["company"].lower()]
        cand = [r for r in same_co if r["title"].lower() == p["title"].lower()]
        if not cand:
            cand = same_co
        if len(cand) > 1:
            cand = [r for r in cand if r["current"] == p["current"]] or cand
        if len(cand) > 1 and p["sm"] and p["sy"]:
            cand = [r for r in cand if r["start"] == "%02d/%s" % (int(p["sm"]), p["sy"])] or cand
        if len(cand) != 1 or not cand[0]["bullets"]:
            problems.append("Role Description: no unique resume role for %s / %s (%d matches); left as parsed"
                            % (p["title"], p["company"], len(cand)))
            continue
        text = "\n".join("• " + b for b in cand[0]["bullets"])
        bad = _RD_BAD.search(text)
        if bad:
            problems.append("Role Description for %s / %s still has markdown (%r); not typed" % (p["title"], p["company"], bad.group(0)))
            continue
        if not do:
            done.append((p["id"], cand[0]["start"], "dry run", len(text)))
            continue
        ok = wd_set_text(p["id"], text)
        (done if ok else problems).append((p["id"], cand[0]["start"], "set", len(text)) if ok else
                                          "Role Description for %s / %s did not stick" % (p["title"], p["company"]))
    return done, problems


def wd_run(company, track, on_linkedin=None, capture_dir=None, tenant=None, max_steps=10, keep=None, resume_path=None):
    """Drive the application page by page. Pause for unresolved fields, user actions and review."""
    if on_linkedin is None:
        raise ValueError("wd_run: pass on_linkedin= from the job file: jobfiles.found_on_linkedin(path)")
    pdf = resume_path or resume_pdf(track)
    pdf_name = os.path.basename(pdf)
    md_path = os.path.splitext(resume_path)[0] + ".md" if resume_path else None
    log = []
    tenant = tenant or page_info()["url"].split("//")[1].split(".")[0]
    for _ in range(max_steps):
        if "check_application_policy" in globals():
            check_application_policy()
        n, total, name = wd_step()
        low = name.lower()
        if low == "sign in":
            return {"step": name, "paused_for": ["user: sign in / create account (types the password)"], "log": log}
        if low == "start":
            click_expr(r"[...document.querySelectorAll('a,button')].find(e=>/^autofill with resume$/i.test(e.innerText.trim())&&e.getBoundingClientRect().width>0)"); wait(5)
            continue
        if low == "?":
            return {"step": name, "paused_for": ["unknown page: " + page_info()["url"][:100]], "log": log}
        if low.startswith("review"):
            return {"step": name, "paused_for": ["review: re-read the page, then wd_submit()"], "log": log}
        if capture_dir:
            wd_capture(capture_dir, tenant, "before", options=False)
        left = []
        if low.startswith("autofill with resume"):
            if pdf_name not in js("document.body.innerText"):
                wd_upload(pdf); log.append(("upload", pdf_name))
        elif low.startswith("my experience"):
            if pdf_name not in js("document.body.innerText"):
                wd_upload(pdf); log.append(("upload", pdf_name))
            log.append(("work", wd_fix_experience()))
            edu_rep = {}
            edu = wd_fix_education(report=edu_rep)
            log.append(("education", edu))
            left += [("error", x) for x in edu_rep.get("problems", [])]
            log.append(("locations cleared", wd_clear_parsed_locations()))
            req_loc = wd_fill_required_locations()
            if req_loc:
                log.append(("required locations", req_loc))
                left += [("ask", "Location (%s)" % c, "required work location; no city for this company in form-answers.json employment") for _, c, v in req_loc if v is None]
            log.append(("websites added", wd_add_websites()))
            log.append(("social linkedin", wd_social_linkedin()))
            log.append(("skills removed", wd_audit_skills(track, md_path or os.path.splitext(pdf)[0] + ".md")))
            # Role Descriptions from the uploaded resume's .md (the parser breaks bullets at the PDF's line wraps)
            src = md_path if md_path and os.path.exists(md_path) else os.path.splitext(pdf)[0] + ".md"
            if os.path.exists(src):
                rd_done, rd_problems = wd_role_descriptions(src)
                log.append(("role descriptions", rd_done))
                left += [("error", x) for x in rd_problems]
            else:
                left.append(("error", "Role Description: no .md beside %s; descriptions left as parsed" % pdf_name))
            # Other edits can rerender education panels. Check them again before advancing.
            left += [("error", x) for x in _wd_edu_readback(edu, edu_rep.get("parsed", {}))]
        elif low.startswith("self identify"):
            dis = wd_disability()
            log.append(("disability status", dis))
            if dis in ("ask", False):
                left.append(("ask", "Self Identify: disability status", "no option matched form-answers.json "
                             "eeo.disability_status (or the tick did not stick): the user picks"))
            if not js("(document.getElementById('selfIdentifiedDisabilityData--name')||{value:'x'}).value"):
                left.append(("signature", "Self Identify: Name + Date (user)"))
        else:   # My Information, Application Questions (1 of 2 ...), Voluntary Disclosures, anything else
            for _ in range(12):
                if js("document.querySelectorAll('[data-automation-id^=formField-]').length"):
                    break
                wait(1)
            r = wd_autofill_page(company, on_linkedin=on_linkedin, keep=keep)
            if not r["done"] and not r["left"] and low.startswith("my information"):
                wait(3); r = wd_autofill_page(company, on_linkedin=on_linkedin, keep=keep)
            log.append((name, r["done"]))
            left += [x for x in r["left"] if x[0] in ("ask", "essay", "consent", "confirm")]
            # Stale validation errors may disappear after saving. Unresolved answers still require a pause.
            left += [("error", "%s: %s -> %s" % (e[1], e[2], e[3])) for e in r["errors"] if isinstance(e, tuple)]
            if not r["done"]:
                left += [("error", e) for e in r["errors"] if isinstance(e, str) and not re.search(r"successfully uploaded", e, re.I)]
        if capture_dir:
            wd_capture(capture_dir, tenant, "after", options=False)
        if left:
            return {"step": name, "paused_for": left, "log": log}
        errs = [e for e in (wd_next() or []) if not re.search(r"successfully uploaded", e, re.I)]
        wait(2)
        if errs and low.startswith("my experience") and any(WD_GPA_ERR.search(e) for e in errs):
            log.append(("gpa required", wd_gpa_required()))
            errs = [e for e in (wd_next() or []) if not re.search(r"successfully uploaded", e, re.I)]
            wait(2)
        if errs and low.startswith("my experience") and any(WD_LOC_ERR.search(e) for e in errs):
            log.append(("required locations", wd_fill_required_locations(required_only=False)))
            errs = [e for e in (wd_next() or []) if not re.search(r"successfully uploaded", e, re.I)]
            wait(2)
        if errs and low.startswith("my experience") and any(WD_EDU_ERR.search(e) or WD_SKILLS_ERR.search(e) for e in errs):
            if any(WD_EDU_ERR.search(e) for e in errs):
                log.append(("education required", wd_edu_required([e for e in errs if WD_EDU_ERR.search(e)])))
            if any(WD_SKILLS_ERR.search(e) for e in errs):
                # skills come from the resume actually uploaded (the tailored .md, else the track base .md)
                src = md_path if md_path and os.path.exists(md_path) else os.path.splitext(pdf)[0] + ".md"
                log.append(("skills required", wd_skills_required(src) if os.path.exists(src) else ([], ["no .md beside " + pdf])))
            errs = [e for e in (wd_next() or []) if not re.search(r"successfully uploaded", e, re.I)]
            wait(2)
        if errs and low.startswith("my experience") and any(WD_GPA_ERR.search(e) for e in errs):
            log.append(("gpa required", wd_gpa_required()))
            errs = [e for e in (wd_next() or []) if not re.search(r"successfully uploaded", e, re.I)]
            wait(2)
        if errs:
            return {"step": name, "paused_for": [("error", e) for e in errs], "log": log}
        if wd_step()[2] == name:
            return {"step": name, "paused_for": ["did not advance past " + name], "log": log}
    return {"step": wd_step()[2], "paused_for": ["max_steps"], "log": log}


def for_you(paused):
    """wd_run's paused_for list as one message for the user, grouped: decisions (ask / confirm), boxes only they tick
    (consent / signature), essays, and blockers. Returns the lines ('FOR YOU:' first), [] when nothing is listed."""
    groups = {"Decide": [], "Tick yourself in the tab": [], "Essays to review": [], "Blockers": []}
    where = {"ask": "Decide", "confirm": "Decide", "consent": "Tick yourself in the tab",
             "signature": "Tick yourself in the tab", "essay": "Essays to review"}
    for p in paused or []:
        if isinstance(p, tuple):
            kind, label = p[0], re.sub(r"\s+", " ", str(p[1])).strip()
            note = re.sub(r"\s+", " ", str(p[2])).strip() if len(p) > 2 and p[2] else ""
            if len(label) > 160:
                label = label[:157] + "..."
            groups[where.get(kind, "Blockers")].append("- %s%s" % (label, " (%s)" % note[:220] if note else ""))
        else:
            groups["Blockers"].append("- %s" % p)
    out = []
    for g, items in groups.items():
        if items:
            out += ["  %s:" % g] + ["    " + i for i in items]
    return ["FOR YOU:"] + out if out else []


def wd_submit():
    """On Review only: click Submit and return the confirmation text, or what blocked it."""
    if js("(document.querySelector('[data-automation-id=pageFooterNextButton]')||{}).innerText") != "Submit":
        return "not on Review (footer button is not Submit)"
    submit_guard()
    click_expr("document.querySelector('[data-automation-id=pageFooterNextButton]')", strict=True); wait(8)
    errs = wd_errors(); wait(3)
    t = js("document.body.innerText") or ""
    i = t.find("Application Submitted")
    if i < 0:
        # Candidate Home may list the submission without a confirmation banner.
        wait(3)
        t = js("document.body.innerText") or ""
        i = t.find("Application Submitted")
        if i < 0 and "/login" in page_info()["url"]:
            # guest flow (Apply Manually without an account): Workday asks for the account only at Submit
            return "LOGIN: the user must sign in / create the account; then check Candidate Home for the application"
        if i < 0 and "/userHome" in page_info()["url"] and "My Applications" in t:
            j = t.find("Active (")
            return "Candidate Home: " + t[j:j + 220].replace("\n", " | ")
        if i < 0 and "Job_Application_ID=" in page_info()["url"]:
            d = js("[...document.querySelectorAll('[role=dialog]')].map(e=>e.innerText).join(' ')") or ""
            return "GUEST SUBMITTED (Job_Application_ID in url): " + (d or t)[:200].replace("\n", " ")
    return t[i:i + 200].replace("\n", " ") if i >= 0 else "NO CONFIRMATION; errors: %s" % errs


def wd_back_to(step_name, max_steps=8):
    """Wait for each step change when moving back. Recheck education after returning to My Experience."""
    bk = "document.querySelector('[data-automation-id=pageFooterBackButton]')"
    for _ in range(max_steps):
        st = wd_step()
        if st and st[2] == step_name:
            if step_name == "My Experience":
                print("wd_back_to: education rows now %s; a revisit can drop one (check against Review)" % (js(WD_EDU_STATE),))
            return st
        for _ in range(15):
            if js("!!(%s)" % bk):
                break
            wait(1)
        if not js("!!(%s)" % bk):
            break
        click_expr(bk)
        for _ in range(15):
            wait(1)
            if "Discard Application?" in (js("document.body.innerText") or ""):
                click_expr("document.querySelector('[data-automation-id=continueButton]')"); wait(1.5)
                print("wd_back_to: unsaved page; Workday offered 'Discard Application?'. Kept it (Continue). Save this page first.")
                return wd_step()
            if wd_step() != st:
                break
    return wd_step()


def wd_set_text(input_id, text):
    """Set a long field using the React native setter and dispatch input and change events."""
    js("""(()=>{const t=document.getElementById(%s);t.focus();const proto=t.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(proto,'value').set.call(t,%s);t.dispatchEvent(new Event('input',{bubbles:true}));
          t.dispatchEvent(new Event('change',{bubbles:true}));t.blur()})()""" % (json.dumps(input_id), json.dumps(text)))
    wait(0.8)
    return js("document.getElementById(%s).value" % json.dumps(input_id)) == text
