"""Pre-filter a large board batch (vc.json / watch.json from vc_boards.py / watch_boards.py) before triage, no browser.

    python -I -X utf8 toolkit/cli/board_prefilter.py WORK/vc.json WORK/vc_keep.json [--hours 48] [--cap 80] [-v]

Drops aggregator and stale rows. Optional profile filters limit senior titles and years of experience.
An explicit --max-years overrides the profile. Keeps the newest rows first, up to --cap.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from boards_common import over_year_limit  # noqa: E402
import profile as _profile  # noqa: E402

# "staff" but not "Member of Technical Staff"
SENIOR = re.compile(r"\b(senior|sr\.?|staff(?<!technical staff)|principal|lead|manager|director|head|architect|intern(ship)?|vp|"
                    r"distinguished|fellow|iii|iv|analyst|recruiter|sales|account|designer|superintendent|technician|"
                    r"specialist|administrator)\b", re.I)
AGGREGATORS = {"jobleads", "whatjobs", "hubstafftalent"}


def when(r):
    for k in ("ats_published", "posted", "first_seen"):
        v = r.get(k)
        if v and v != "None":
            try:
                x = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                return x if x.tzinfo else x.replace(tzinfo=datetime.timezone.utc)
            except ValueError:
                pass
    return None


def reason(r, now, hours, max_years=None, drop_senior=None):
    """None to keep the row, else why it is dropped."""
    if drop_senior is None:
        drop_senior = _profile.setting("drop_senior_titles", False)
    if drop_senior and SENIOR.search(r.get("title") or ""):
        return "title"
    if over_year_limit(r.get("min_years"), max_years):
        return "years"
    if r.get("fh_source") in AGGREGATORS:
        return "aggregator"
    x = when(r)
    if not x or (now - x).total_seconds() >= hours * 3600:
        return "age"
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--cap", type=int, default=80)
    ap.add_argument("--max-years", type=int, default=_profile.setting("max_years_asked"))
    ap.add_argument("-v", action="store_true", help="also list dropped rows with the reason")
    a = ap.parse_args()
    rows = json.load(open(a.src, encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc)
    kept, dropped = [], {}
    drop_senior = _profile.setting("drop_senior_titles", False)
    for r in rows:
        why = reason(r, now, a.hours, a.max_years, drop_senior)
        if why:
            dropped.setdefault(why, []).append(r)
        else:
            kept.append(r)
    kept.sort(key=when, reverse=True)
    kept = kept[:a.cap]
    json.dump(kept, open(a.dst, "w", encoding="utf-8"))
    print("%s: %d -> %d kept (dropped: %s)" % (a.src, len(rows), len(kept),
                                               ", ".join("%s %d" % (k, len(v)) for k, v in sorted(dropped.items()))))
    for r in kept:
        print("   %-24s | %-60s | %s" % ((r.get("company") or "")[:24], (r.get("title") or "")[:60],
                                         str(r.get("locations") or r.get("location") or "")[:40]))
    if a.v:
        for k, v in sorted(dropped.items()):
            for r in v:
                print("   drop %-10s %-24s | %s" % (k, (r.get("company") or "")[:24], (r.get("title") or "")[:60]))


if __name__ == "__main__":
    main()
