"""Check for earlier applications and flag conflicting answers without choosing a new answer.

Used by toolkit/gate.py (FAIL / WARN) and cli/company_signoff.py (the triage / tailoring ask).
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "cli"))
import jobfiles  # noqa: E402

APPLIED = ("submitted", "interviewing", "rejected")


def _ckey(company):
    try:
        from boards_common import ckey
        return ckey(company or "")
    except Exception:
        return re.sub(r"[^a-z0-9]", "", (company or "").lower())


_ENTITY_OF = re.compile(r"^(?P<brand>[^()]+?)\s*\([^)]*\)\s+of\s+\S.*$", re.I)


def _keys(company):
    """(full key, brand key or None) for one company name; the brand key only for the entity shape."""
    c = (company or "").strip()
    m = _ENTITY_OF.match(c)
    return (_ckey(c), _ckey(m.group("brand")) if m else None)


def _same(a, b):
    """Compare full company keys and brand aliases while distinguishing different regional entities."""
    if not a[0] or not b[0]:
        return False
    return a[0] == b[0] or (bool(a[1]) and a[1] == b[0]) or (bool(b[1]) and b[1] == a[0])


_FM = {}   # path -> (mtime, front matter): a loop over many files reads each one once


def _fm(p):
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return {}
    hit = _FM.get(p)
    if hit and hit[0] == mt:
        return hit[1]
    fm = jobfiles.read(p)
    _FM[p] = (mt, fm)
    return fm


def earlier(company, exclude=None):
    ks = _keys(company)
    if not ks[0]:
        return []
    ex = os.path.basename(exclude) if exclude else None
    out = []
    for p in jobfiles.paths():
        if os.path.basename(p) == ex:
            continue
        fm = _fm(p)
        if not _same(_keys(str(fm.get("company") or "")), ks):
            continue
        st = str(fm.get("status") or "")
        applied = str(fm.get("applied") or "")[:10]
        if st in APPLIED or applied:
            out.append({"file": os.path.basename(p), "title": str(fm.get("title") or ""), "status": st, "applied": applied,
                        "ats": str(fm.get("ats") or "")})
    return sorted(out, key=lambda r: r["applied"])


# only wording that says the sign-off was GIVEN (the label "(same-company sign-off)" and "Awaiting
# same-company sign-off" in triage notes counted as given, so a pending application could pass prematurely)
_SIGNED = re.compile(r"same-company sign-?off (by the user|from the user|received|recorded)|signed off by the user"
                     r"|sign-?off given|\buser signed off\b|re-?appl\w* queued by the user"
                     r"|\buser (ok|okay|consent(ed)?|go-ahead)\b[^.\n]{0,40}\b(apply|here|role|too)", re.I)
# a match right after these words is a question or a wait, not a sign-off
# up to three words between the cue and the match ("waiting on the user's sign-off given ..."), inside the same clause:
# the look-back stops at a new line (\s+ alone would cross it) and at punctuation, which the token class already breaks on,
# so a finished wait ("Was waiting; user signed off", "Not yet tailored\nSigned off ...") does not cancel a later sign-off
_NEG_PRE = re.compile(r"\b(no|not|awaiting|await|waiting|wait|pending|before|needs?|without|ask|asked|asking|until|if|once)"
                      r"\s+([\w'\u2019-]+\s+){0,3}$", re.I)
_NEG_POST = re.compile(r"\s*(\?|(pending|needed|required|yet|asked|requested)\b)", re.I)


def _notes_and_head(text):
    head = jobfiles.head(text).partition("\n---\n")[0]
    notes = jobfiles.section(text, "Notes", to_end=True) or ""   # our heading line, never one in the JD (#7)
    return head, notes


def signed_off(text):
    head, notes = _notes_and_head(text)
    if re.search(r"^signoff:\s*\S", head, re.M):
        return True
    s = head + "\n" + notes
    for m in _SIGNED.finditer(s):
        win = s[max(0, m.start() - 40):m.start()]
        pre, post = re.split(r"[;:,.!\n]", win)[-1], s[m.end():m.end() + 20]
        # "not yet" / "has not" reach across commas ("Not yet, as of today, signed off by the user")
        hard = re.search(r"\b(not yet|has not|hasn't|have not|haven't|never)\b[^;.!\n]*\Z", win, re.I)    # \Z: $ also matches before a trailing \n
        if hard or _NEG_PRE.search(pre) or _NEG_POST.match(post) or _NEG_POST.search(m.group(0)):
            continue
        return True
    return False


def check(path, text, company):
    prior = earlier(company, exclude=path)
    if not prior or signed_off(text):
        return ""
    roles = "; ".join("%s (%s %s)" % (r["title"][:50], r["status"] or "applied", r["applied"]) for r in prior[:4])
    return ("SAME COMPANY: earlier application(s) at %s: %s; ask the user, then record it with cli/company_signoff.py "
            "JOB --signoff \"user, <date>: <their words>\"" % (company, roles))


_SPON_Q = re.compile(r"sponsor|h-?1b|visa", re.I)
_WITHOUT = re.compile(r"without (any |the need for |requiring |needing )?(current or future |now or in the future |future |"
                      r"further |any )?(employer |visa |company )?sponsor", re.I)
_NEED_A = re.compile(r"\b(require|need)s?\b[^.]{0,30}sponsor|\bwill need\b", re.I)
# "I don't require sponsorship", "I will not need sponsorship", "no sponsorship required" (the unguarded
# "require sponsorship" alternative read these as needing it)
_NOT_NEED_A = re.compile(r"(\bnot|n't|\bnever|\bno longer)\s+(\w+\s+)?(require|need)|\bno (visa )?sponsorship (is )?(required|needed)\b"
                         r"|\bwithout (any )?(visa )?sponsorship\b", re.I)


# only a question that asks whether sponsorship is needed ("authorized to work? We cannot sponsor visas." asks about
# authorization, and its Yes says nothing about sponsorship)
_ASKS = re.compile(r"\b(require|need)\w*\b[^?]{0,60}\bsponsor|\bsponsor\w*\b[^?]{0,40}\b(require|need)", re.I)


def needs_sponsorship(q, a):
    q, a = (q or "").strip(), (a or "").replace("\u2019", "'").strip()
    if not a or not (_ASKS.search(q) or _WITHOUT.search(q)):
        return None
    yes, no = re.match(r"yes\b", a, re.I), re.match(r"no\b", a, re.I)
    if _WITHOUT.search(q):      # "authorized to work without sponsorship?" Yes = not needed
        return False if yes else True if no else None
    if yes:
        return True
    if no:
        return False
    if _NOT_NEED_A.search(a):
        return False
    if _NEED_A.search(a):
        return True
    return None


def sponsorship_answers(text):
    # the block set_status writes at the end of our Notes: never text in the JD or in triage why / gaps (#7)
    t = jobfiles.section(text, "Notes", to_end=True)
    t = jobfiles.head(text) if t is None else t
    if "Answers sent" not in t:
        return []
    blk = t.split("Answers sent", 1)[1].split("\n## ", 1)[0]
    out = []
    for line in blk.splitlines():
        m = re.match(r"\s*[-*]\s*(.+?)\s*->\s*(.+)$", line)
        if m and _SPON_Q.search(m.group(1)):
            out.append((m.group(1), m.group(2)))
    return out


def sponsorship_mismatch(company, current, exclude=None, today=None):
    """current: True / False (this form says sponsorship is / is not needed), or None (nothing to compare)."""
    if current is None:
        return ""
    today = today or datetime.date.today()
    for r in earlier(company, exclude=exclude):
        try:
            d = datetime.date.fromisoformat(r["applied"])
        except ValueError:
            continue
        if (today - d).days > 60:
            continue
        t = open(jobfiles.find(r["file"]), encoding="utf-8").read()
        for q, a in sponsorship_answers(t):
            prev = needs_sponsorship(q, a)
            if prev is not None and prev != current:
                return ("SPONSORSHIP: this form says sponsorship is %sneeded; %s at %s (%s) said it is %sneeded ('%s -> %s'); "
                        "tell the user (same-company rule)" % ("" if current else "not ", r["title"][:50], company,
                                                              r["applied"], "" if prev else "not ", q[:70], a[:40]))
    return ""
