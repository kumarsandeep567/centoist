"""Find company Greenhouse / Ashby / Lever boards we do not poll yet, so watch_boards.py sees their postings within the
hour instead of 1-3 days later through freehire / LinkedIn.

    python -I -X utf8 toolkit/cli/discover_boards.py harvest [--days 60]      candidates from freehire's index (no browser)
    python -I -X utf8 toolkit/cli/discover_boards.py add ats:token ...        candidates from elsewhere (web search)
    python -I -X utf8 toolkit/cli/discover_boards.py verify [--write]         poll each candidate once; keep the live ones
    python -I -X utf8 toolkit/cli/discover_boards.py list

harvest: every Greenhouse / Ashby / Lever board token behind freehire rows that pass our own discovery filters (US,
  software and AI categories, profile filters) over the last --days. Google indexes new posting
  pages hours to days late and its "past 24 h" filter is crawl time, so search engines are for finding boards, not
  postings; freehire's index is the same list without scraping.
verify: a board stays when its API answers and it lists at least one US posting whose title passes title_ok, and its
  company is not an agency / EXCLUDED_EMPLOYERS / skipped employer. --write stores the result in pipeline/boards-discovered.json
  (tracked: company names and public board tokens only), which watch_boards.py adds to its watchlist.
"""
import argparse
import concurrent.futures
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards_common import AGENCY, FH_SKIP, HERE, freehire_filters, EXCLUDED_EMPLOYERS, _compile_patterns, _fh, _settings, title_ok, us_ok  # noqa: E402
import watch_boards as wb  # noqa: E402

FILE = os.path.join(HERE, "boards-discovered.json")
CAND = os.path.join(HERE, ".boards-candidates.json")  # gitignored scratch between harvest / add and verify
# Optional key in profile/settings.json for boards to skip during discovery (e.g. clearance-heavy contractors):
#   "board_skip_patterns": ["federal", "clearance"]
SKIP = _compile_patterns(_settings().get("board_skip_patterns"))


def load(p, default):
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else default


def board_of(url):
    for ats, rx in wb.PAT:
        m = re.search(rx, url or "")
        if m and m.group(1) not in wb.SKIP_TOKENS:
            return f"{ats}:{m.group(1)}"


def harvest(days):
    params = {"category": "software_engineering,backend,fullstack,ml_ai,ai_engineering", "countries": "us",
              "open_within_days": days, **freehire_filters(),
              "source": "greenhouse,ashby,lever", "source_exclude": FH_SKIP, "sort": "created_at", "order": "desc",
              "limit": 100}
    cands, off, total = load(CAND, {}), 0, None
    while True:
        d = _fh("/jobs/search", {**params, "offset": off})
        total = d["meta"]["total"] if total is None else total
        for j in d["data"]:
            b = board_of(j.get("url"))
            if b:
                c = cands.setdefault(b, {"company": j["company"], "via": "freehire", "rows": 0})
                c["rows"] += 1
        off += len(d["data"])
        if not d["data"] or off >= total or off >= 20000:
            break
    json.dump(cands, open(CAND, "w", encoding="utf-8"), indent=0)
    print(f"freehire: {total} rows over {days} d -> {len(cands)} candidate boards", file=sys.stderr)


def check(key):
    jobs = wb.poll(key)
    rel = [j for j in jobs if title_ok(j[1]) and us_ok([l for l in j[2] if l])]
    return len(jobs), len(rel), (rel[0][1] if rel else "")


def verify(write):
    cands = load(CAND, {})
    have = set(wb.watchlist(0)) | set(load(FILE, {}))
    todo = {k: v for k, v in cands.items() if k not in have and k not in wb.DEAD_BOARDS
            and not AGENCY.search(v["company"]) and not EXCLUDED_EMPLOYERS.search(v["company"]) and not SKIP.search(v["company"] + " " + k)}
    keep, dead, empty = {}, 0, 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(check, k): k for k in todo}
        for f in concurrent.futures.as_completed(futs):
            k = futs[f]
            try:
                n, r, eg = f.result()
            except Exception:
                dead += 1
                continue
            if not r:
                empty += 1
                continue
            keep[k] = {"company": todo[k]["company"], "via": todo[k]["via"], "relevant_open": r, "open": n, "example": eg,
                       "added": datetime.date.today().isoformat()}
    print(f"{len(todo)} new candidates: {len(keep)} live with a relevant US posting, {empty} with none, {dead} dead or unreachable (not written; retried next verify)")
    for k, v in sorted(keep.items(), key=lambda kv: -kv[1]["relevant_open"])[:40]:
        print(f"  {v['company'][:28]:<28} {k:<40} relevant {v['relevant_open']:>3} / {v['open']:<4} e.g. {v['example'][:50]}")
    if write:
        cur = load(FILE, {})
        cur.update(keep)
        json.dump(dict(sorted(cur.items())), open(FILE, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"boards-discovered.json: {len(cur)} boards")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("harvest"); p.add_argument("--days", type=int, default=60)
    p = sp.add_parser("add"); p.add_argument("keys", nargs="+"); p.add_argument("--via", default="web search")
    p = sp.add_parser("verify"); p.add_argument("--write", action="store_true")
    sp.add_parser("list")
    a = ap.parse_args()
    if a.cmd == "harvest":
        harvest(a.days)
    elif a.cmd == "add":
        c = load(CAND, {})
        for k in a.keys:
            k, _, name = k.partition("=")
            c.setdefault(k, {"company": name or k.split(":", 1)[1], "via": a.via, "rows": 0})
        json.dump(c, open(CAND, "w", encoding="utf-8"), indent=0)
        print(f"{len(a.keys)} added; {len(c)} candidates")
    elif a.cmd == "verify":
        verify(a.write)
    else:
        for k, v in sorted(load(FILE, {}).items()):
            print(f"{v['company'][:30]:<30} {k:<42} via {v['via']:<10} added {v['added']}")
