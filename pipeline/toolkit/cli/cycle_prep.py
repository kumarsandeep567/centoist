"""Watch-cycle board prep: merge watch.json + vc.json, prefilter, dedup across cycles, drop junk titles.

    python -I -X utf8 toolkit/cli/cycle_prep.py WORK --seen-root SCRATCH [--exclude DIR ...] [--junk-title REGEX ...] [--hours 48] [--cap 500]

Reads WORK/watch.json and WORK/vc.json (either may be missing), merges by normalized apply_url (keeping a row with a
JD when the other lacks it), runs board_prefilter.py's filter, drops rows whose key already appeared in any other
<seen-root>/*/{new,pf,all}.json (excluding WORK and any --exclude dirs), drops junk titles, and writes WORK/all.json,
WORK/pf.json, and WORK/new.json.
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board_prefilter  # noqa: E402
import boards_common  # noqa: E402

DEFAULT_JUNK_TITLES = []


def _norm_part(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def row_key(r):
    """Normalized apply_url key for dedup, reusing boards_common.posting_key / url_key."""
    u = (r.get("apply_url") or "").strip()
    if not u:
        return ""
    pk = boards_common.posting_key(u)
    if pk:
        return pk
    uk = boards_common.url_key(u)
    if not uk:
        return ""
    title = _norm_part(r.get("title"))
    company = _norm_part(r.get("company"))
    if title or company:
        return f"{uk}|{company}|{title}"
    return uk


def _has_jd(r):
    return bool((r.get("jd") or "").strip())


def _load_rows(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def merge_rows(watch_rows, vc_rows):
    """Merge watch and vc rows by normalized apply_url, keeping the row with a JD when one lacks it."""
    merged = []
    idx_by_key = {}
    dups = 0
    for r in list(watch_rows) + list(vc_rows):
        k = row_key(r)
        if not k:
            merged.append(r)
            continue
        if k not in idx_by_key:
            idx_by_key[k] = len(merged)
            merged.append(r)
        else:
            dups += 1
            i = idx_by_key[k]
            if not _has_jd(merged[i]) and _has_jd(r):
                merged[i] = r
    return merged, dups


SEEN_FILES = ("new.json", "pf.json", "all.json")


def collect_seen(seen_root, exclude_work, exclude=None):
    """Collect normalized apply_url keys from <seen_root>/*/{new,pf,all}.json except exclude_work and exclude."""
    if not seen_root:
        return set(), 0
    excluded = {os.path.realpath(exclude_work)}
    for d in (exclude or ()):
        excluded.add(os.path.realpath(d))
    seen = set()
    files = 0
    for fname in SEEN_FILES:
        for p in sorted(glob.glob(os.path.join(seen_root, "*", fname))):
            if os.path.realpath(os.path.dirname(p)) in excluded:
                continue
            files += 1
            for r in _load_rows(p):
                k = row_key(r)
                if k:
                    seen.add(k)
    return seen, files


def prep(work, seen_root=None, exclude=None, junk_titles=None, hours=48, cap=500, max_years=None, now=None):
    """Run all prep steps for WORK and return a summary dict of counts."""
    watch_rows = _load_rows(os.path.join(work, "watch.json"))
    vc_rows = _load_rows(os.path.join(work, "vc.json"))
    all_rows, merge_dups = merge_rows(watch_rows, vc_rows)

    now = now or datetime.datetime.now(datetime.timezone.utc)
    settings = boards_common._settings()
    if max_years is None:
        max_years = settings.get("max_years_asked")
    drop_senior = settings.get("drop_senior_titles", False)
    pf_rows, pf_dropped = [], {}
    for r in all_rows:
        why = board_prefilter.reason(r, now, hours, max_years, drop_senior)
        if why:
            pf_dropped[why] = pf_dropped.get(why, 0) + 1
        else:
            pf_rows.append(r)
    pf_rows.sort(key=board_prefilter.when, reverse=True)
    capped = max(0, len(pf_rows) - cap)
    pf_rows = pf_rows[:cap]

    seen_keys, seen_files = collect_seen(seen_root, work, exclude=exclude)
    unseen_rows = []
    seen_dropped = 0
    for r in pf_rows:
        k = row_key(r)
        if k and k in seen_keys:
            seen_dropped += 1
        else:
            unseen_rows.append(r)

    configured = settings.get("junk_titles") or DEFAULT_JUNK_TITLES
    patterns = [re.compile(rx, re.I) for rx in [*configured, *(junk_titles or ())]]
    new_rows = []
    junk_dropped = 0
    for r in unseen_rows:
        title = r.get("title") or ""
        if any(rx.search(title) for rx in patterns):
            junk_dropped += 1
            print("drop junk: %s | %s" % ((r.get("company") or ""), title))
        else:
            new_rows.append(r)

    os.makedirs(work, exist_ok=True)
    for name, rows in (("all.json", all_rows), ("pf.json", pf_rows), ("new.json", new_rows)):
        with open(os.path.join(work, name), "w", encoding="utf-8") as f:
            json.dump(rows, f)

    pf_drop_str = ", ".join("%s %d" % (k, v) for k, v in sorted(pf_dropped.items())) or "none"
    if capped:
        pf_drop_str += (", cap %d" % capped) if pf_dropped else ("cap %d" % capped)
    print("merge: watch %d + vc %d -> all %d (dups %d)" % (len(watch_rows), len(vc_rows), len(all_rows), merge_dups))
    print("prefilter: %d -> %d (dropped: %s)" % (len(all_rows), len(pf_rows), pf_drop_str))
    print("seen: %d -> %d (dropped %d from %d files)" % (len(pf_rows), len(unseen_rows), seen_dropped, seen_files))
    print("junk: %d -> %d (dropped %d)" % (len(unseen_rows), len(new_rows), junk_dropped))
    return {
        "watch": len(watch_rows),
        "vc": len(vc_rows),
        "all": len(all_rows),
        "merge_dups": merge_dups,
        "pf": len(pf_rows),
        "pf_dropped": pf_dropped,
        "capped": capped,
        "seen_files": seen_files,
        "seen_dropped": seen_dropped,
        "unseen": len(unseen_rows),
        "junk_dropped": junk_dropped,
        "new": len(new_rows),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("work", help="cycle work directory containing watch.json and/or vc.json")
    ap.add_argument("--seen-root", default=None, help="scratch dir whose */{new,pf,all}.json files count as already seen")
    ap.add_argument("--exclude", action="append", default=[], help="folder under --seen-root to exclude (repeatable)")
    ap.add_argument("--junk-title", action="extend", nargs="+", default=None,
                    help="extra regex(es) for junk titles to drop (added to junk_titles in settings.json)")
    ap.add_argument("--hours", type=float, default=48)
    ap.add_argument("--cap", type=int, default=500)
    ap.add_argument("--max-years", type=int)
    a = ap.parse_args(argv)
    prep(a.work, seen_root=a.seen_root, exclude=a.exclude, junk_titles=a.junk_title,
         hours=a.hours, cap=a.cap, max_years=a.max_years)


if __name__ == "__main__":
    main()
