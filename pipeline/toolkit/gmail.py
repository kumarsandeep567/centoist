r"""Read a single verification email with user permission. Needs core.py.

Needs the gmail consent in the profile's consents.json (profile.gmail_consent()): without it gm_search and
gm_read_first refuse, and the caller asks the user for the code or link instead.

    load("gmail")
    rows = gm_search('from:<sender> newer_than:1h')       # opens its own Gmail tab; [(sender, subject, when), ...]
    body, links = gm_read_first()                         # opens the newest matching thread, reads its last message
    host = r"jobs\.example\.com"                         # the job's ATS / employer host, matched in full
    url = pick_link(links, r"verif|validat|activat|confirm", host, follow=True)
    gm_follow(url, host_rx=host)                          # opens the link in a NEW tab (never in a form tab)
    code = pick_code(body)                                # or the code, for code emails (Greenhouse: 8 chars)
    gm_close()                                            # close the Gmail tab

Rules (ops/services.md -> Gmail verification codes and links): search narrowly (sender + newer_than), open only the matching email, never
reply / forward / delete / archive / mark anything, never open unrelated mail, and never write a code or link to a file,
job file, note or commit. Account creation, passwords and e-signatures stay the user's; this only finishes a step the
user already started (an emailed code or a "verify your email" link).

The pure helpers (pick_code, pick_link, search_url) have unit tests in tests/test_gmail.py.
"""
import profile as _profile
import json as _json
import re as _re
import urllib.parse as _up

GM_SUB = "mail.google.com/mail"

# verification codes: a line that is only the code (Greenhouse 8 letters/digits; most others 4-8 digits)
CODE_LINE = _re.compile(r"^\s*([A-Za-z0-9]{4,10})\s*$")
_NOT_CODE = _re.compile(r"^(hello|hi|dear|thanks|thank|regards|team|sincerely|welcome|password|account|careers|"
                        r"verify|verification|code|your|email|click|here|button|link)$", _re.I)
CODE_SENTENCE = [
    _re.compile(r"^\s*([A-Za-z0-9]{4,10})\s+is\s+your\s+(?:(?:verification|security|one-time|one time|sign-in|login)\s+)?"
                r"(?:code|passcode|pin)\b", _re.I),
    _re.compile(r"\byour\s+(?:(?:verification|security|one-time|one time|sign-in|login)\s+)?(?:code|passcode|pin)\s+is\s*:?\s*"
                r"([A-Za-z0-9]{4,10})\b", _re.I),
    _re.compile(r"\b(?:using|use|enter)\s+(?:this|the\s+following)\s+(?:verification\s+)?code\s*:?\s*([A-Za-z0-9]{4,10})\b", _re.I)]


def search_url(query, account=None):
    """The Gmail search url for `query` in the given account."""
    account = account or _profile.contact().get("email")
    if not account:
        raise ValueError("Set profile.email in form-answers.json or specify the Gmail account.")
    return "https://mail.google.com/mail/u/?authuser=%s#search/%s" % (_up.quote(account), _up.quote(query, safe=""))


def pick_code(body, rx=None):
    """Return the last standalone code-shaped token containing a digit. An explicit regex overrides the default."""
    pat = _re.compile(rx) if rx else CODE_LINE
    hits, said = [], []
    for line in (body or "").splitlines():
        m = pat.match(line)
        if not m:
            if not rx:
                for s in CODE_SENTENCE:
                    ms = s.search(line)
                    if ms and _re.search(r"\d", ms.group(1)) and not _NOT_CODE.match(ms.group(1)):
                        said.append(ms.group(1))
                        break
            continue
        tok = m.group(1) if m.groups() else m.group(0).strip()
        if rx or (_re.search(r"\d", tok) and not _NOT_CODE.match(tok)):
            hits.append(tok)
    return hits[-1] if hits else said[-1] if said else None


def _follow_host(url, host_rx):
    """The hostname of a link that may be opened, else None (Centoist #10: the sender chose the link). It must be https,
    carry no user name, and its whole hostname must match `host_rx`, so a look-alike suffix or prefix fails."""
    if not host_rx or not host_rx.strip():
        raise ValueError("following a link requires HOST_RX for the expected https host")
    if not url or _re.search(r"[\s\\\x00-\x1f\x7f]", url):     # a browser reads these differently from urlsplit
        return None
    try:
        u = _up.urlsplit(url)
        host = u.hostname or ""
        if (u.scheme == "https" and u.username is None and u.password is None and u.port != 0
                and _re.fullmatch(r"[a-z0-9.-]+", host) and _re.fullmatch(host_rx, host, _re.I)):
            return host
    except ValueError:                                              # a malformed host or port
        pass
    return None


def pick_link(links, rx, host_rx=None, *, follow=False):
    """The first (text, href) link whose text or href matches `rx` (case-insensitive), optionally on a host matching
    `host_rx`. Unsubscribe / privacy / help links never count. follow=True, for a link that will be opened: `host_rx` is
    required and only links gm_follow() accepts count."""
    want = _re.compile(rx, _re.I)
    host = _re.compile(host_rx, _re.I) if host_rx else None
    skip = _re.compile(r"unsubscribe|privacy|terms|help|support|preferences|google\.com/(url|maps)", _re.I)
    for text, href in links or []:
        if not href or not href.startswith("http") or skip.search(text or "") or skip.search(href):
            continue
        if follow and not _follow_host(href, host_rx):
            continue
        if not follow and host and not host.search(_up.urlparse(href).netloc):
            continue
        if want.search(text or "") or want.search(href):
            return href
    return None


def gm_search(query, wait_s=6):
    """Open a Gmail tab on the search results for `query` and return the result rows (sender, subject, when).
    Only the list is read: no thread is opened. Refuses without the gmail consent."""
    _profile.gmail_consent()
    open_tab(search_url(query), GM_SUB, new=True)
    wait(wait_s)
    return js(r"""[...document.querySelectorAll('tr.zA')].slice(0,5).map(r=>[
        (r.querySelector('.yW span[email]')||r.querySelector('.yW')||{}).innerText||'',
        (r.querySelector('.bog')||{}).innerText||'',
        (r.querySelector('.xW span')||{}).innerText||''])""") or []


def gm_read_first(wait_s=4):
    """Open the newest thread in the results and return (body text, [(link text, href)]) of its LAST message."""
    _profile.gmail_consent()
    js("(()=>{const r=document.querySelector('tr.zA'); if(r) r.click();})()")
    wait(wait_s)
    out = js(r"""(() => {const b=[...document.querySelectorAll('div.a3s')]; const m=b[b.length-1]; if(!m) return null;
        return {body: m.innerText, links: [...m.querySelectorAll('a[href]')].map(a=>[(a.innerText||'').trim(), a.href])};})()""")
    if not out:
        return "", []
    return out["body"], [tuple(x) for x in out["links"]]


def gm_follow(url, wait_s=6, *, host_rx=None):
    """Open a validation link in its own new tab and return that page's url and first text (both untrusted). The link must
    be https on a hostname matching `host_rx` in full. The tab stays open (the site may continue the application there);
    close it with close_work_tab() when done."""
    host = _follow_host(url, host_rx)
    if not host:
        raise ValueError("refusing link: expected an https url whose hostname matches HOST_RX")
    open_tab(url, host, new=True)
    wait(wait_s)
    return page_info()["url"], (js("document.body ? document.body.innerText.slice(0, 600) : ''") or "")


def gm_close():
    """Close the Gmail tab this helper opened."""
    return close_work_tab(GM_SUB)
