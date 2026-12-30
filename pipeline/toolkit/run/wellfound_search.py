# Wellfound direct search (pipe into browser-harness; parent only, serial, once a day in the watch cycle).
#   WORK=<dir> [HOURS=48] [PAGES=5] [ROLES=software-engineer,...] [JD=1]  -> WORK/wf.json (vc_boards.py row format)
#
# Wellfound role pages expose listings and timestamps in Apollo state. Fetch serially from the signed-in tab.
# Filters match vc_boards.py: boards_common title_ok / AGENCY / EXCLUDED_EMPLOYERS, a US location, dedup against jobs/ and
# jobs/closed/ (url, company + title, url ids). Apply the profile seniority and experience filters.
# Rows keep source "wellfound", ats "other" (Wellfound applications go through
# toolkit/run/wellfound.py) and ats_source (the listing's own ATS, e.g. Ashby, when Wellfound imported it).
# Wellfound-only filter (toolkit/cli/wf_filter.py): rows from 501+ person companies, companies whose
# board watch_boards already polls, listings Wellfound imported from an ATS, and roles also open on the company's own
# Greenhouse / Ashby / Lever board are dropped: those go through the company's own board. Boards found that way are
# written to WORK/wf_boards.txt for discover_boards.py add --via wellfound + verify --write. Applications use the
# profile resume (ops/discovery-sources.md -> Wellfound), so only roles it fits untailored are applied.
# Then: toolkit/cli/rows_md.py board WORK/wf.json WORK --name wf, triage, write_board_jobs.py WORK/wf.json SCORED.py.
import os, random, re, time
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
_profile.wellfound_consent()
if T + "/cli" not in _sys.path:
    _sys.path.insert(0, T + "/cli")
import datetime as _dt  # noqa: E402
from boards_common import AGENCY, EXCLUDED_EMPLOYERS, ckey, foreign_only, known, norm, over_year_limit, posting_key, title_ok, url_ids  # noqa: E402
import wf_filter  # noqa: E402

work = env("WORK", required=True)
_os.makedirs(work, exist_ok=True)
HOURS = float(env("HOURS", "48"))
PAGES = int(env("PAGES", "5"))
# Wellfound role slugs: ROLES, else one per settings.json "search_queries" entry ("backend engineer" -> backend-engineer)
ROLES = env("ROLES", ",".join(re.sub(r"[^a-z0-9]+", "-", q.lower()).strip("-")
                              for q in _profile.search_queries())).split(",")
max_years = _profile.setting("max_years_asked")
drop_senior = _profile.setting("drop_senior_titles", False)
SENIOR = _re.compile(r"\b(senior|sr\.?|staff(?<!technical staff)|principal|distinguished)\b", _re.I)
now = time.time()

open_tab("https://wellfound.com/jobs", "wellfound.com/jobs")
wait_for_load(); wait(3)


_refused = 0


def _nd(path):
    """__NEXT_DATA__ JSON of a same-origin Wellfound page, or None (non-200 / no data)."""
    global _refused
    if _refused >= 2:
        return None
    s = js("""(async()=>{const r=await fetch(%s,{credentials:'include'});if(r.status!==200)return 'STATUS '+r.status;
const h=await r.text();return (h.match(/<script id="__NEXT_DATA__"[^>]*>([\\s\\S]*?)<\\/script>/)||[])[1]||''})()"""
           % _json.dumps(path))
    time.sleep(3 + random.random() * 2)
    if s == "STATUS 429":
        _refused += 1
        if _refused == 2:
            print("Wellfound rate limited. Stopped for this run.")
    if not s or s.startswith("STATUS"):
        print("  ", path, s or "empty")
        return None
    return _json.loads(s)


def _state(nd):
    pp = (nd or {}).get("props", {}).get("pageProps", {})
    st = pp.get("apolloState") or {}
    return st.get("data", st)


def _jd_text(html):
    t = _re.sub(r"<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", html or "", flags=_re.I)
    t = _re.sub(r"<li[^>]*>", "- ", t, flags=_re.I)
    import html as _h
    t = _h.unescape(_re.sub(r"<[^>]+>", "", t))
    return _re.sub(r"\n{3,}", "\n\n", _re.sub(r"[ \t]+", " ", t)).strip()


urls, keys = known()
known_ids = set().union(*[url_ids(u) for u in urls]) if urls else set()
seen, rows, stats = set(), [], {"listings": 0, "fresh": 0, "kept": 0}
for role in ROLES:
    for page in range(1, PAGES + 1):
        nd = _nd("/role/l/%s/united-states%s" % (role, "?page=%d" % page if page > 1 else ""))
        if not nd:
            break
        st = _state(nd)
        owner = {}
        for k, v in st.items():
            if k.startswith("StartupResult") or k.startswith("Startup:"):
                for ref in v.get("highlightedJobListings") or v.get("jobListings") or []:
                    owner[ref.get("__ref")] = v
        fresh_on_page = 0
        for k, v in st.items():
            if not k.startswith("JobListingSearchResult") or v.get("id") in seen:
                continue
            seen.add(v.get("id"))
            stats["listings"] += 1
            age_h = (now - v["liveStartAt"]) / 3600 if v.get("liveStartAt") else 1e9
            if age_h > HOURS:
                continue
            fresh_on_page += 1
            stats["fresh"] += 1
            co = owner.get(k) or {}
            company = (co.get("name") or "").strip()
            title = (v.get("title") or "").strip()
            locs = list(v.get("locationNames") or [])
            kind = ((v.get("remoteConfig") or {}).get("kind") or "").upper()
            if v.get("remote") or kind == "REMOTE":
                locs.append("Remote" + (" (%s)" % ", ".join(v["acceptedRemoteLocationNames"]) if v.get("acceptedRemoteLocationNames") else ""))
            yrs = v.get("yearsExperienceMin")
            url = "https://wellfound.com/jobs/%s-%s" % (v["id"], v.get("slug") or "")
            if (not company or not title_ok(title) or (drop_senior and SENIOR.search(title))
                    or over_year_limit(yrs, max_years)):
                continue
            if foreign_only(locs) or AGENCY.search(company) or EXCLUDED_EMPLOYERS.search(company):
                continue
            kk = ckey(company) + "|" + norm(title)
            if posting_key(url) in urls or kk in keys or (url_ids(url) & known_ids) or any(r["apply_url"] == url for r in rows):
                continue
            posted = _dt.datetime.fromtimestamp(v["liveStartAt"], _dt.timezone.utc).isoformat(timespec="seconds")
            rows.append(dict(source="wellfound", company=company, title=title, locations=locs or ["United States"],
                             apply_url=url, posted=posted, salary=v.get("compensation") or None, min_years=yrs,
                             ats="other", ats_published=None, ats_source=v.get("atsSource") or "",
                             company_size=co.get("companySize") or "", role_page=role, jd=None))
        print("%-34s page %d: %3d fresh (%d h)" % (role, page, fresh_on_page, HOURS))
        if fresh_on_page == 0 and page > 1:
            break

watched = wf_filter.watched_companies()
dropped, boards, keep = {}, [], []
for r in rows:
    why = wf_filter.reason(r, watched)
    if not why:
        keep.append(r)
        continue
    kind = why.split(":")[0]
    dropped.setdefault(kind, []).append("%s | %s" % (r["company"], r["title"]))
    if why.count(":") >= 2 and why.split(":", 1)[1] not in boards:
        boards.append(why.split(":", 1)[1])
for kind, items in dropped.items():
    print("dropped (%s, own-board channel): %d  %s" % (kind, len(items), "; ".join(items)[:300]))
rows = keep
open(_os.path.join(work, "wf_boards.txt"), "w", encoding="utf-8").write("\n".join(boards) + ("\n" if boards else ""))
if boards:
    print("boards to watch:", " ".join(boards), "-> discover_boards.py add %s --via wellfound; verify --write" % " ".join(boards))

if env("JD", "1") == "1":
    for r in rows:
        nd = _nd(r["apply_url"].replace("https://wellfound.com", ""))
        st = _state(nd) if nd else {}
        jl = next((v for k, v in st.items() if k.startswith("JobListing:") and v.get("description")), None)
        if jl:
            r["jd"] = _jd_text(jl["description"])
            if jl.get("liveStartAt"):
                r["posted"] = _dt.datetime.fromtimestamp(jl["liveStartAt"], _dt.timezone.utc).isoformat(timespec="seconds")
close_work_tab()

stats["kept"] = len(rows)
_json.dump(rows, open(_os.path.join(work, "wf.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wellfound: %(listings)d listings read, %(fresh)d in the window, %(kept)d new rows" % stats, "->", _os.path.join(work, "wf.json"))
for i, r in enumerate(rows):
    print("  [%d] %s | %s | %s | %s | %s%s" % (i, r["posted"][:16], r["company"], r["title"], "; ".join(r["locations"])[:40],
                                          r["salary"] or "", " | ATS " + r["ats_source"].split("::")[1] if r["ats_source"].count("::") >= 1 else ""))
