"""Check recorded outreach for duplicates, daily limits, score and agency restrictions before sending."""
import datetime
import re

import jobfiles
import profile as _profile

DAILY_MAX = 5
_ENTRY = re.compile(r"(\d{4}-\d{2}-\d{2})\s+([^(,;]+?)\s*(?:\(|,|$)")


def sent(paths=None):
    """[(date, name, path)] for every outreach entry on record; the same file in jobs/ and closed/ counts once."""
    out, seen = [], set()
    for p in (paths if paths is not None else jobfiles.paths()):
        try:
            head = open(p, encoding="utf-8").read().split("\n---\n", 1)[0]
        except OSError:
            continue
        m = re.search(r"^outreach:\s*(.+)$", head, re.M)
        if not m:
            continue
        for part in m.group(1).strip().strip("\"'").split(";"):
            e = _ENTRY.match(part.strip())
            if e and (e.group(1), e.group(2).lower()) not in seen:
                seen.add((e.group(1), e.group(2).lower()))
                out.append((e.group(1), e.group(2).strip(), p))
    return out


def _norm(name):
    return " ".join(re.sub(r"[^a-z ]", " ", (name or "").lower()).split())


def check(name, job_text="", today=None, paths=None):
    """Refusal lines for a message to `name` (empty list = OK to send)."""
    _profile.linkedin_consent()
    today = today or datetime.date.today().isoformat()
    rows = sent(paths)
    out = []
    n_today = sum(1 for d, _, _ in rows if d == today)
    if n_today >= DAILY_MAX:
        out.append("OUTREACH: %d messages already sent today (at most %d a day)" % (n_today, DAILY_MAX))
    nm = _norm(name)
    prior = [(d, p) for d, who, p in rows if nm and _norm(who) == nm]
    if prior:
        out.append("OUTREACH: %s was already messaged on %s (never the same person twice)" % (name, prior[0][0]))
    own = jobfiles.head(job_text or "")   # stop before ## Job description (#7)
    sm = re.search(r"^score:\s*(\d+)", own, re.M)
    if sm and int(sm.group(1)) < 7:
        # Only send outreach for roles that warrant it, 8+ (7+ at startups / mid-size: a judgment call)
        out.append("OUTREACH: score %s (outreach only for 8+ roles, or 7+ at startups / mid-size)" % sm.group(1))
    gaps = jobfiles.section(own, "Gaps") or ""
    if re.search(r"suspected non-employer|staffing|recruit(ing|ment) agency|our client\b", gaps, re.I):
        out.append("OUTREACH: the job file marks this poster as a suspected non-employer / agency (never message an agency)")
    return out
