"""Apply order for the fill queue (modes/fill.md -> Fill).

    python -I -X utf8 toolkit/cli/apply_order.py [--limit N] [--all]

Lists `ready_to_fill` job files in the order they are filled:
  0. a `priority:` field (the user's pick), newest posted first
  1. posted within the last 24 hours
  2. posted within the last week
  3. everything else; a blank or unreadable `posted` counts as older than a week (never invent a date)
Inside tiers 1-3: a crowded role (LinkedIn Premium count over 200, kept only at 8+) goes last, then fewer LinkedIn
applicants first (no count sorts as 50), then newest posted first. A date-only board time (T00:00:00Z) is not "within
24 hours" (modes/discover.md -> Postings and freshness: it does not count toward 'posted in the last N hours'). --all also lists ready_for_review holds.
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402

CROWDED_MAX = 200
NO_COUNT = 50


def _posted(fm):
    s = str(fm.get("posted") or "").strip()
    if not s:
        return None, False
    try:
        d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    if d.tzinfo is None:
        d = d.replace(tzinfo=datetime.timezone.utc)
    # midnight with any offset is a date without a time of day ("T00:00:00Z" too)
    date_only = "T" not in s or bool(re.search(r"T00:00(:00(\.0+)?)?(Z|[+-]\d\d:?\d\d)?$", s))
    return d, date_only


def _int(v, default):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def tier(fm, now):
    if str(fm.get("priority") or "").strip():
        return 0
    d, date_only = _posted(fm)
    if d is None:
        return 3
    age = (now - d).total_seconds() / 3600.0
    if age <= 24 and not date_only:
        return 1
    if age <= 24 * 7:
        return 2
    return 3


def key(fm, now):
    t = tier(fm, now)
    d, _ = _posted(fm)
    newest = -(d.timestamp() if d else 0)
    if t == 0:
        return (0, 0, 0, newest)
    crowded = 1 if _int(fm.get("applicants_premium"), 0) > CROWDED_MAX else 0
    return (t, crowded, _int(fm.get("applicants"), NO_COUNT), newest)


def order(items, now=None):
    """items: [(path, front matter)]; returns them in fill order."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return sorted(items, key=lambda it: key(it[1], now))


def main(argv):
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    statuses = ("ready_to_fill", "ready_for_review") if "--all" in argv else ("ready_to_fill",)
    items = [(p, jobfiles.read(p)) for p in jobfiles.paths(closed=False)]
    items = [it for it in items if it[1].get("status") in statuses]
    now = datetime.datetime.now(datetime.timezone.utc)
    names = {0: "priority", 1: "last 24 h", 2: "last week", 3: "older / undated"}
    for n, (p, fm) in enumerate(order(items, now)[:limit], 1):
        print("%3d. [%s] %s | %s | score %s | posted %s | applicants %s%s" % (
            n, names[tier(fm, now)], fm.get("company"), fm.get("title"), fm.get("score"), str(fm.get("posted") or "-")[:16],
            fm.get("applicants") or "-", " | CROWDED" if _int(fm.get("applicants_premium"), 0) > CROWDED_MAX else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
