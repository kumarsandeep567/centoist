"""Poll the Greenhouse / Ashby / Lever boards of companies we already rate, and report postings that are new since the
last poll. No browser. Meant for the timed loop (every 30-60 min): a company's own board lists a role hours to days
before LinkedIn copies it, so this is how we apply early (LinkedIn roles quickly reach 100+ applicants).

    python -I -X utf8 toolkit/cli/watch_boards.py WORK/watch.json [--jd] [--hours 48] [--min-score 6] [--dry]
    python -I -X utf8 toolkit/cli/watch_boards.py --list          # the watchlist and when each board was last polled

Watchlist = every board token found in the url / apply_url of a jobs/ or jobs/closed/ file at a company where some
role scored >= --min-score, plus Greenhouse / Lever / Ashby rows of targets.md -> Companies. It grows by itself as
new job files are written.
A posting is reported while it was published in the last --hours and has no job file yet (jobs/ or jobs/closed/), so a
row that was not triaged comes back on the next poll; once write_board_jobs.py writes its file (any score) it stops.
State (pipeline/.watch-state.json, gitignored) only keeps each board's ids from the last poll: rows whose id is
new since then are marked NEW (first sighting), and --list shows when each board was polled.
Greenhouse lists only updated_at: it pre-filters the window, and --jd replaces it with first_published.
Output rows use the vc_boards.py format (source "watch"), so write_board_jobs.py turns the scored ones into job files.
Same title / US / agency filters and jobs/ dedup as vc_boards.py (boards_common.py). Ashby and Lever give the JD and
publish time inline; Greenhouse needs --jd for the JD.
"""
import argparse
import concurrent.futures
import datetime
import glob
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards_common import board_request, AGENCY, HERE, EXCLUDED_EMPLOYERS, UA, _settings, ckey, fetch_jd, known, norm, posting_key, title_ok, us_ok, _ms_iso  # noqa: E402

STATE = os.path.join(HERE, ".watch-state.json")
PAT = [("greenhouse", r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_app\?for=)?([A-Za-z0-9_-]+)"),
       ("greenhouse", r"greenhouse\.io/embed/job_app\?for=([A-Za-z0-9_-]+)"),
       ("ashby", r"jobs\.ashbyhq\.com/([^/?#\s\"]+)"),
       ("lever", r"jobs\.lever\.co/([^/?#\s\"]+)")]
SKIP_TOKENS = {"embed", "jobs", "v1", "job_app"}
# Boards to skip (404 / dead or noisy boards). Optional key in profile/settings.json (defaults to empty):
#   "dead_boards": ["ashby:example-dead-board"]
DEAD_BOARDS = set(_settings().get("dead_boards") or [])


def watchlist(min_score):
    boards = {}
    for p in glob.glob(os.path.join(HERE, "jobs", "**", "*.md"), recursive=True):
        t = open(p, encoding="utf-8").read()
        fm = t.split("---")[1] if t.startswith("---") else ""
        m = re.search(r"^score:\s*(\d+)", fm, re.M)
        sc = int(m.group(1)) if m else 0
        c = re.search(r"^company:\s*\"?(.*?)\"?\s*$", fm, re.M)
        urls = " ".join(re.findall(r"^(?:url|apply_url):\s*(\S+)", fm, re.M))
        for ats, rx in PAT:
            for tok in re.findall(rx, urls):
                if tok in SKIP_TOKENS:
                    continue
                b = boards.setdefault(f"{ats}:{urllib.parse.unquote(tok)}", {"company": c.group(1) if c else tok, "best": 0})
                b["best"] = max(b["best"], sc)
    tgt = os.path.join(HERE, "targets.md")
    if os.path.exists(tgt):
        for line in open(tgt, encoding="utf-8"):
            if line.startswith("|") and "http" in line:
                cells = [x.strip() for x in line.strip("|\n").split("|")]
                for ats, rx in PAT:
                    for tok in re.findall(rx, line):
                        boards.setdefault(f"{ats}:{urllib.parse.unquote(tok)}", {"company": cells[0], "best": 10})
    # boards found by discover_boards.py (freehire index / web search, verified live with a relevant US posting):
    # watched from day one, before any of their roles is scored
    disc = os.path.join(HERE, "boards-discovered.json")
    if os.path.exists(disc):
        for k, v in json.load(open(disc, encoding="utf-8")).items():
            boards.setdefault(k, {"company": v["company"], "best": 0, "discovered": True})
    return {k: v for k, v in boards.items() if (v["best"] >= min_score or v.get("discovered")) and k not in DEAD_BOARDS}


def _get(url):
    return json.load(board_request(urllib.request.Request(url, headers=UA), timeout=25))


def poll(key):
    """[(id, title, locations, url, published_iso, jd_or_None)] for one board."""
    ats, tok = key.split(":", 1)
    q = urllib.parse.quote(tok)
    out = []
    if ats == "greenhouse":
        for j in _get(f"https://boards-api.greenhouse.io/v1/boards/{q}/jobs").get("jobs", []):
            loc = (j.get("location") or {}).get("name") or ""
            out.append((str(j["id"]), j["title"], [loc], j.get("absolute_url"),
                        j.get("first_published") or j.get("updated_at"), None))
    elif ats == "ashby":
        for j in _get(f"https://api.ashbyhq.com/posting-api/job-board/{q}?includeCompensation=true").get("jobs", []):
            if j.get("isListed") is False:
                continue
            locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
            if j.get("isRemote") and not any("remote" in l.lower() for l in locs):
                locs.append("Remote")
            out.append((j["id"], j["title"], locs, j.get("jobUrl") or f"https://jobs.ashbyhq.com/{tok}/{j['id']}",
                        j.get("publishedAt"), j.get("descriptionPlain")))
    elif ats == "lever":
        for j in _get(f"https://api.lever.co/v0/postings/{q}?mode=json"):
            cat = j.get("categories") or {}
            locs = [cat.get("location") or ""] + list(cat.get("allLocations") or [])
            jd = (j.get("descriptionPlain") or "") + "\n" + "\n".join(
                l["text"] + "\n" + re.sub(r"<[^>]+>", "\n", l["content"]) for l in j.get("lists", []))
            out.append((j["id"], j["text"], locs, j.get("hostedUrl"), _ms_iso(j.get("createdAt")), jd))
    return out


def _age_h(iso):
    try:
        t = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 3600
    except (AttributeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?")
    ap.add_argument("--jd", action="store_true", help="fetch Greenhouse JDs (Ashby / Lever come inline)")
    ap.add_argument("--hours", type=float, default=48, help="only postings published this recently")
    ap.add_argument("--min-score", type=int, default=0, help="watch boards whose best role scored this (default 0: every "
                    "board we have a job file on)")
    ap.add_argument("--dry", action="store_true", help="do not update the state file")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    wl = watchlist(a.min_score)
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    if a.list:
        for k, v in sorted(wl.items(), key=lambda kv: kv[1]["company"].lower()):
            s = state.get(k) or {}
            print(f"{v['company'][:30]:<30} {k:<45} best {v['best']:>2}  last poll {s.get('at', 'never')[:16]}  ids {len(s.get('ids', []))}")
        print(f"{len(wl)} boards", file=sys.stderr)
        return
    if not a.out:
        ap.error("give an output file (or --list)")
    urls, keys = known()
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    rows, failed, newstate = [], [], dict(state)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(poll, k): k for k in wl}
        for f in concurrent.futures.as_completed(futs):
            k = futs[f]
            try:
                jobs = f.result()
            except Exception as e:
                failed.append(f"{k} ({e})")
                continue
            prev = set((state.get(k) or {}).get("ids", []))
            for jid, title, locs, url, pub, jd in jobs:
                h = _age_h(pub)
                if h is None or h > a.hours:
                    continue
                company = wl[k]["company"]
                u = posting_key(url or "")  # keeps gh_jid / ashby_jid... (boards_common.url_key)
                if not title_ok(title) or not us_ok([l for l in locs if l]) or AGENCY.search(company) or EXCLUDED_EMPLOYERS.search(company):
                    continue
                if (u and u in urls) or ckey(company) + "|" + norm(title) in keys:
                    continue
                rows.append(dict(source="watch", company=company, title=title, locations=[l for l in locs if l],
                                 apply_url=url, posted=pub, ats_published=pub, salary=None, min_years=None,
                                 ats=k.split(":")[0], board=k, jd=jd, first_sighting=bool(prev) and jid not in prev))
            newstate[k] = {"at": now, "ids": sorted(j[0] for j in jobs)}
    if a.jd:
        for r in rows:
            if not r["jd"]:
                r["jd"], pub = fetch_jd(r["apply_url"] or "")
                if pub:  # Greenhouse: the job endpoint has first_published; the list only has updated_at
                    r["ats_published"] = r["posted"] = pub
        rows = [r for r in rows if (_age_h(r["posted"]) or 0) <= a.hours]
    rows.sort(key=lambda r: r["posted"] or "", reverse=True)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(rows, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if not a.dry:
        json.dump(newstate, open(STATE + ".tmp", "w", encoding="utf-8"), indent=0)
        os.replace(STATE + ".tmp", STATE)
    for r in rows:
        h = _age_h(r["posted"])
        age = f"{h:.0f}h ago" if h is not None else "?"
        print(f"{(r['posted'] or '')[:16]}  {age:>8}{' NEW' if r['first_sighting'] else '    '}  {r['ats']:<10} {r['company']} | {r['title']} | "
              f"{'; '.join(r['locations'])[:50]}{'  JD' if r.get('jd') else ''}")
    print(f"watch: {len(wl)} boards, {len(rows)} new postings -> {a.out}" + (f"; {len(failed)} failed" if failed else ""),
          file=sys.stderr)
    for x in failed:
        print("  failed", x, file=sys.stderr)


if __name__ == "__main__":
    main()
