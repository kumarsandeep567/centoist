"""Write triage input files (rows.md) for 1-2 scoring subagents. No browser.

    python -I -X utf8 toolkit/cli/rows_md.py board WORK/vc.json WORK [--split 2] [--name V]
    python -I -X utf8 toolkit/cli/rows_md.py linkedin WORK/jds.json WORK [--split 2]

board:    vc.json / watch.json rows -> WORK/A/rows.md, WORK/B/rows.md ("======== ROW i=N ========", N = index in the
          JSON, so the subagent's scored.py `B = [dict(i=N, ...)]` feeds write_board_jobs.py directly).
          --name V writes WORK/V/rows.md (one file; implies --split 1).
linkedin: fetch_jds() output -> WORK/A/rows.md, WORK/B/rows.md ("======== ROW id=JOBID ========"; scored.py
          `J = [dict(id=..., company=..., title=..., ats=..., ...)]` for write_jobs.py).
HTML is stripped and each JD is cut at 9000 characters.
Each row carries a "keywords:" line: the JD's required skills matched word for word and by meaning against each
track's current resume (resume_eval.keyword_summary), which the triage subagent folds into the score
(modes/triage.md -> Triage -> Keyword match). A "flags:" line appears when the JD is citizen / green-card only (score 0)
or an agency posting for an unnamed client ("Our client is looking for...": Suspected non-employer).
Each JD sits in an untrusted fence (toolkit/prompt_fence.py, a new random marker per row), so a posting cannot end its
row, start another or add a flags: / keywords: line; the header fields are kept to one line, and the file ends with
prompt_fence.reminder() outside every fence (Centoist #9).
"""
import argparse
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile
import resume_eval  # noqa: E402  keyword line per row
import prompt_fence  # noqa: E402  fence each JD; one-line header fields (#9)
from boards_common import CITIZEN_ONLY, CLIENT_POSTER  # noqa: E402  "flags:" line per row

ap = argparse.ArgumentParser()
ap.add_argument("kind", choices=["board", "linkedin"])
ap.add_argument("src")
ap.add_argument("work")
ap.add_argument("--split", type=int, default=2)
ap.add_argument("--name", help="write one folder WORK/NAME/rows.md (implies --split 1)")
ap.add_argument("--max-jd", type=int, default=9000)
ap.add_argument("--no-keywords", action="store_true", help="skip the per-row keyword line")
a = ap.parse_args()


def kw(jd):
    if a.no_keywords or not jd:
        return ""
    try:
        line = resume_eval.keyword_summary(jd)
    except Exception as e:   # never block triage input on the keyword pass
        line = "unavailable (%s)" % type(e).__name__
    return "keywords: %s\n" % prompt_fence.sanitize_line(line) if line else ""


LOCATION_RULE = re.compile(r"(must|required to|need to|expected to) (be )?(currently )?(based|located|reside|live|residing|be local) (in|within|near)"
                           r"|candidates? (must|should) (be )?(based|located|reside) in|(must|need to) be (within commuting distance|local to)", re.I)


def flags(jd, company=""):
    """'flags:' line: citizen / green-card-only wording (score 0) and agency wording for an unnamed client
    (Suspected non-employer heads-up), each with the matched phrase in context."""
    out = []
    checks = []
    if _profile.citizen_restriction_applies():
        checks.append(("CITIZEN-OR-GREEN-CARD ONLY (score 0)", CITIZEN_ONLY))
    checks.extend([("AGENCY POSTING FOR AN UNNAMED CLIENT (Suspected non-employer)", CLIENT_POSTER),
                   ("LOCATION REQUIREMENT", LOCATION_RULE)])
    for name, rx in checks:
        m = rx.search(jd or "")
        if m:
            out.append('%s: "...%s..."' % (name, " ".join(jd[max(0, m.start() - 40):m.end() + 40].split())))
    # a region or state restriction in the JD: flag it so triage records it and fill holds if profile location differs
    try:
        import location_hint as _lh
        h = _lh.hint(jd or "")
        bits = [n for n, _ in h["regions"]] + (["states " + ", ".join(h["states"][:8])] if h["states"] else [])
        if bits:
            out.append("REGION / STATE LIST: " + "; ".join(bits))
    except ImportError:
        pass
    # Bank authorization requirements do not affect the score.
    try:
        import bank_hint as _bh
        bk = _bh.flag(company or "", jd or "")
        if bk:
            out.append(bk)
    except ImportError:
        pass
    # culture red flags, company-specific heads-ups, and JDs asking for links to the applicant's own writing
    try:
        import heads_up as _hu
        out.extend(x for x in [_hu.culture(jd or "")] + _hu.company_rules(company or "", jd or "") + [_hu.writing_jd(jd or "")] if x)
    except ImportError:
        pass
    # low-code automation-platform JDs (shadow flag, never a score change)
    try:
        import lowcode_hint as _lc
        lc = _lc.flag(jd or "")
        if lc:
            out.append(lc)
    except ImportError:
        pass
    # each flag quotes the JD: one line, no fence lines (#9)
    return "flags: %s\n" % " | ".join(prompt_fence.sanitize_line(x) for x in out) if out else ""


def clean(s):
    s = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", s or "", flags=re.I)
    s = re.sub(r"<li[^>]*>", "- ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


_s = prompt_fence.sanitize_line   # a header field from the posting, kept to one line (#9)


def jd_fence(jd):
    return prompt_fence.fence(clean(jd)[:a.max_jd], "POSTING")


data = json.load(open(a.src, encoding="utf-8"))
if a.kind == "board":
    keys = list(range(len(data)))

    def block(i):
        r = data[i]
        return ("======== ROW i=%d ========\nsource: %s\ncompany: %s\ntitle: %s\nlocations: %s\nats: %s\nposted: %s\n"
                "salary: %s\nmin_years: %s\nfreshness: %s\n%s--- JD ---\n%s\n"
                % (i, _s(r.get("source")), _s(r.get("company")), _s(r.get("title")),
                   _s("; ".join(r.get("locations") or [])), _s(r.get("ats")), _s(r.get("ats_published") or r.get("posted")),
                   _s(r.get("salary")), _s(r.get("min_years")), _s(r.get("reality")),
                   flags(clean(r.get("jd")), r.get("company") or "") + kw(clean(r.get("jd"))), jd_fence(r.get("jd"))))
else:
    keys = list(data)

    def block(k):
        v = data[k]
        return ("======== ROW id=%s ========\ntitle line: %s\nheader: %s\napply: %s\n%s--- JD ---\n%s\n"
                % (_s(k), _s(v.get("title")), _s((v.get("head") or "")[:400]), _s(v.get("ap")),
                   flags(clean(v.get("jd")), v.get("company") or (v.get("head") or "")[:200]) + kw(clean(v.get("jd"))),
                   jd_fence(v.get("jd"))))

n = 1 if a.name else max(1, a.split)   # --name means one folder
size = (len(keys) + n - 1) // n if keys else 0
names = [a.name or "A"] if n == 1 else [chr(ord("A") + k) for k in range(n)]
for k, name in enumerate(names):
    part = keys[k * size:(k + 1) * size]
    d = os.path.join(a.work, name)
    os.makedirs(d, exist_ok=True)
    # errors="replace": lone surrogates from LinkedIn emoji would otherwise fail the write
    # the reminder goes after the last row, outside every fence (#9)
    body = "\n".join(block(x) for x in part)
    open(os.path.join(d, "rows.md"), "w", encoding="utf-8", errors="replace").write(
        (body + "\n" if body else "") + prompt_fence.reminder() + "\n")
    print("%s/rows.md: %d rows (%s)" % (d, len(part), "%s..%s" % (part[0], part[-1]) if part else "empty"))
