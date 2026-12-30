"""LinkedIn applicant counts: parse the job page header and record it on job files. No browser (reads jds.json).

    python -I -X utf8 toolkit/cli/applicants.py WORK/jds.json [--write]

linkedin.fetch_jds() saves each page's header in `head`, e.g. "Springfield, IL · 2 hours ago · Over 100 people clicked
apply" or "· 48 minutes ago · 15 applicants". Two kinds:
- "N applicants" / "Over 100 applicants": Easy Apply, real applications that recruiters review inside LinkedIn.
- "N people clicked apply": an external Apply button; clicks, not finished applications on the company ATS.
"Over 100" is stored as 101. Job-file fields (set by write_jobs.py at discovery, or by this tool with --write):
    applicants: 101
    applicants_raw: "Over 100 people clicked apply (read 2000-01-01T12:00:00Z, posted 4 hours ago)"
Apply order (modes/fill.md -> Fill) uses `applicants` only as a tie-break inside the same freshness tier.
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402

RX = re.compile(r"(Over\s+)?(\d[\d,]*)\s+(applicants|people clicked apply)", re.I)
AGE = re.compile(r"((?:Re)?posted\s+)?(\d+\s+(?:minute|hour|day|week|month)s?\s+ago)", re.I)


def parse(head):
    """{'n': int, 'kind': 'applicants' | 'clicked', 'raw': str, 'age': str} or None."""
    m = RX.search(head or "")
    if not m:
        return None
    n = int(m.group(2).replace(",", "")) + (1 if m.group(1) else 0)
    a = AGE.search(head or "")
    return {"n": n, "kind": "clicked" if "clicked" in m.group(3).lower() else "applicants",
            "raw": m.group(0).strip(), "age": a.group(0).strip() if a else ""}


def fields(head, seen_at, premium=None):
    """applicants / applicants_raw. LinkedIn Premium's exact total (linkedin.premium_applicants)
    wins over the top card's capped "Over 100" label; applicants_premium keeps the exact figure for the crowding rule."""
    p = parse(head)
    out = {}
    if p:
        extra = ", ".join(x for x in (f"read {seen_at}" if seen_at else "", p["age"]) if x)
        # page text: one JSON-quoted line, so it cannot add front matter keys (#5)
        out = {"applicants": p["n"], "applicants_raw": jobfiles.fm_val(p["raw"] + (f" ({extra})" if extra else ""), quote=True)}
    if premium and premium.get("total") is not None:
        day = f", {premium['day']} in the past day" if premium.get("day") is not None else ""
        top = f"; top card: {p['raw']}" if p else ""
        out["applicants"] = premium["total"]
        out["applicants_premium"] = premium["total"]
        out["applicants_raw"] = jobfiles.fm_val(f"Premium: {premium['label']} {premium['total']} total{day}{top} (read {seen_at})",
                                                quote=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jds")
    ap.add_argument("--write", action="store_true", help="set applicants / applicants_raw on matching active job files")
    a = ap.parse_args()
    d = json.load(open(a.jds, encoding="utf-8"))
    by_id = {}
    for p in jobfiles.paths(closed=False):
        for jid in re.findall(r"linkedin\.com/jobs/view/(\d+)", open(p, encoding="utf-8").read()[:2000]):
            by_id.setdefault(jid, p)
    n = 0
    for jid, v in d.items():
        # pass the Premium block too (without it a refresh overwrote exact Premium totals with the capped
        # top-card "Over 100" label)
        f = fields(v.get("head"), v.get("seen_at", ""), v.get("premium"))
        tgt = by_id.get(jid)
        print(f"{jid}  {f.get('applicants_raw', 'no count on page'):<90} {os.path.basename(tgt) if tgt else '(no job file)'}")
        if a.write and f and tgt:
            jobfiles.set_fields(tgt, f, after="posted_raw" if "posted_raw:" in open(tgt, encoding="utf-8").read() else "posted")
            n += 1
    if a.write:
        print(f"{n} job files updated", file=sys.stderr)


if __name__ == "__main__":
    main()
