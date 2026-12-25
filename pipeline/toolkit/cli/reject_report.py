"""Fast vs slow rejections. A rejection within --fast days (default 2) of applying is
usually an automatic knockout on a form answer, not a person reading the resume; this compares fast rejections with
slow ones and with applications still open, across what we know about each application. No browser.

    python -I -X utf8 toolkit/cli/reject_report.py [--fast 2] [--since YYYY-MM-DD] [--list]

Run monthly (first watch cycle of the month) and whenever 5+ new rejections arrive; set_status.py prints
"fast rejection" on each new one. Read the over-represented rows as leads (location type, ATS, track, score,
crowding), then open those job files' Notes for the actual answers given. Needs jobs.db (build_index.py).
"""
import argparse, collections, datetime, os, re, sqlite3, sys

PIPE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PIPE, "toolkit"))
import lowcode_hint  # noqa: E402  shadow low-code flag


def loc_kind(loc):
    l = (loc or "").lower()
    if "remote" in l and "hybrid" not in l:
        return "remote"
    if "hybrid" in l:
        return "hybrid"
    if re.search(r"on-?site", l):
        return "on-site"
    if re.search(r"united states|^us$|usa", l):
        return "US (unspecified)"
    return "city (unspecified)"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast", type=int, default=2)
    ap.add_argument("--since", default="", help="applied on/after YYYY-MM-DD (default: all)")
    ap.add_argument("--list", action="store_true", help="also list the fast rejections")
    a = ap.parse_args()
    c = sqlite3.connect(os.path.join(PIPE, "jobs.db"))
    cols = [r[1] for r in c.execute("pragma table_info(jobs)")]
    kwcol = "keyword_check" if "keyword_check" in cols else "null"
    jdcol = "jd" if "jd" in cols else "null"
    rows = c.execute("select file, company, title, ats, track, score, location, applicants, applied, "
                     "outcome, outcome_at, %s, %s from jobs where applied is not null and applied != '' and applied >= ?" % (kwcol, jdcol), (a.since,)).fetchall()
    today = datetime.date.today()
    groups = collections.defaultdict(list)
    for r in rows:
        f, co, ti, ats, track, score, loc, appl, applied, outcome, oat, kw, jd = r
        if outcome == "rejected" and oat:
            d = (datetime.date.fromisoformat(oat[:10]) - datetime.date.fromisoformat(applied[:10])).days
            g = "fast" if d <= a.fast else "slow"
        elif not outcome and (today - datetime.date.fromisoformat(applied[:10])).days > 14:
            g = "open 14d+"
        elif outcome == "no_response":   # silent 30+ days, rejection inferred
            g = "no reply 30d"
        elif outcome in ("assessment", "interview", "offer"):
            g = "progressed"
        else:
            continue
        groups[g].append(dict(file=f, company=co, title=ti, ats=ats or "-", track=track or "-",
                              score=str(score or "-"), loc=loc_kind(loc), crowd="100+ applicants" if (appl or 0) > 100 else "<=100 / unknown",
                              kw="LOW" if (kw or "").startswith("LOW") else "ok/unknown",
                              lowcode="low-code flag" if lowcode_hint.flag(jd) else "none"))
    order = ["fast", "slow", "progressed", "open 14d+", "no reply 30d"]
    print("applied since %s: %s" % (a.since or "start", ", ".join("%s %d" % (g, len(groups[g])) for g in order)))
    for key in ("loc", "ats", "track", "score", "crowd", "kw", "lowcode"):
        vals = collections.Counter(x[key] for g in order for x in groups[g])
        print("\n== by %s (share of each group)" % key)
        print("%-22s" % "" + "".join("%12s" % g for g in order))
        for v, _ in vals.most_common(8):
            cells = []
            for g in order:
                n = sum(1 for x in groups[g] if x[key] == v)
                cells.append("%5d %4.0f%%" % (n, 100.0 * n / len(groups[g])) if groups[g] else "%12s" % "-")
            print("%-22s" % str(v)[:22] + "".join("%12s" % s for s in cells))
    if a.list:
        print("\n== fast rejections")
        for x in groups["fast"]:
            print("  %s | %s | %s | %s | %s" % (x["company"], x["title"][:40], x["ats"], x["loc"], x["file"]))


if __name__ == "__main__":
    main()
