"""Discover software and AI postings on VC portfolio job boards (Sequoia, a16z), freehire.me and the Simplify new-grad
list and the YC job board. No browser.

    python -I -X utf8 toolkit/cli/vc_boards.py WORK/vc.json [--days 3] [--fh-days 1] [--sp-days 2]
        [--yc-days 3] [--source sequoia a16z freehire simplify yc] [--jd]

Writes a JSON list of new US postings whose title passes targets.md (skips anything already in jobs/ by url
or company + title) and prints one line per posting. --jd also fetches the full JD from the Greenhouse /
Lever / Ashby API when the apply url points at one (others need the browser).

- Sequoia (jobs.sequoiacap.com) is a Consider board: POST /api-boards/search-jobs with the page's CSRF token
  and cookie. Query keys that work: postedSince (ISO duration, "P1D"), locations, jobTypes, remoteOnly.
  Newest first; paged with meta.sequence. Each job carries minYearsExp when Consider parsed one.
- a16z (jobs.a16z.com) is a Next.js page; the first 25 matches of ?q=<word>&posted=<days>&locations=country:us
  are embedded in the page payload. Paging needs a server action, so a query over 25 is split by market, stage
  and US state.

- freehire (freehire.me, open-source aggregator of company ATS boards incl. Workday / iCIMS / Oracle): keyless
  GET /jobs/search, 600 requests/min, personal use. Filters by category, US, first seen by freehire within N days
  (open_within_days: a repost cannot reset it), optional profile filters and exclusions for
  evergreen, aggregator and staffing sources. Rows carry `reality` (fresh / stale, repost
  count). --jd takes the full JD from GET /jobs/{slug} when the ATS API has none.

- YC (www.ycombinator.com/jobs): the public role / city pages (no login), ~350 unique postings, not
  the whole Work at a Startup board. --jd reads the JD and JSON-LD datePosted from each job page.
- Simplify (github.com/SimplifyJobs/New-Grad-Positions): the listings.json behind the README, one
  GET from raw.githubusercontent.com. Active rows added in the last --sp-days, categories Software / AI/ML/Data /
  Quant, US locations only (its own location strings), citizenship restrictions checked against the profile. Entry-level and
  new-grad by construction; many rows are Workday / Oracle / iCIMS, which have no JD API (browser, or freehire).
- Dice (dice.com; not in the default --source list): `--source dice [--dice-days 1]`. Direct-employer, full-time rows with an external apply url (the employer's own ATS,
  unwrapped from Dice's tracking redirect); JD from the Dice job page when the ATS has no API. Needs DICE_API_KEY in
  pipeline/.env (see README section "Dice API key" and toolkit/run/dice_key.py).

Browser fallback (toolkit/vcboards.py): when a board fetch fails or a16z is still truncated, the last stderr line
says FALLBACK <board>; run that board's *_browser() helper and rerun with --from its JSON.
"""
import argparse
import functools
import glob
import http.cookiejar
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards_common import *  # noqa: F401,F403  filters, dedup, JD fetchers (shared with watch_boards.py)
import profile as _profile
from boards_common import _fh, _ashby_board, _compile_patterns, _settings  # underscore names are not exported by *


def sequoia(days):
    op = net_guard.opener(handlers=(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),))
    html = op.open(urllib.request.Request("https://jobs.sequoiacap.com/jobs", headers=UA), timeout=30).read().decode("utf-8")
    tok = re.search(r'"csrfToken":"([^"]+)"', html).group(1)
    out, seq = [], None
    while True:
        meta = {"size": 100}
        if seq:
            meta["sequence"] = seq
        body = {"meta": meta, "board": {"id": "sequoia-capital", "isParent": True},
                "query": {"postedSince": f"P{days}D", "locations": ["United States"]}}
        r = urllib.request.Request("https://jobs.sequoiacap.com/api-boards/search-jobs", data=json.dumps(body).encode(),
                                   method="POST", headers={**UA, "Content-Type": "application/json", "x-csrf-token": tok})
        d = json.load(op.open(r, timeout=30))
        for j in d["jobs"]:
            out.append(dict(source="sequoia", company=j["companyName"], title=j["title"], locations=j.get("locations") or [],
                            apply_url=j.get("applyUrl") or j.get("url"), posted=j.get("timeStamp"),
                            salary=_salary(j.get("salary")), min_years=j.get("minYearsExp")))
        seq = d.get("meta", {}).get("sequence")
        if not d["jobs"] or not seq or len(out) >= d.get("total", 0):
            print(f"sequoia: {d.get('total')} US postings in the last {days}d", file=sys.stderr)
            return out


def _salary(s):
    if not s or not s.get("minValue"):
        return None
    return f"{s.get('currency', {}).get('value', '')} {s['minValue']:,}-{s.get('maxValue') or 0:,}/{s.get('period', {}).get('value', '')}"


def _a16z_page(params):
    url = "https://jobs.a16z.com/jobs?" + urllib.parse.urlencode(params, doseq=True)
    html = board_request(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8")
    flight = "".join(json.loads(p) for p in re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', html, re.S))
    i = flight.find('{"initialData":')
    return json.JSONDecoder().raw_decode(flight, i)[0]["initialData"] if i >= 0 else None


# facet in the payload -> URL param; a query over 25 results is split by these, in order, until each part fits
A16Z_SPLIT = [("markets", "markets"), ("funding_stages", "stages"), ("locations", "locations")]


def _a16z_jobs(params, depth=0):
    d = _a16z_page(params)
    if not d:
        print(f"a16z: no data for {params}", file=sys.stderr)
        return []
    if d["total"] <= len(d["jobs"]) or depth == len(A16Z_SPLIT):
        if d["total"] > len(d["jobs"]):
            print(f"a16z: {params} still truncated ({len(d['jobs'])} of {d['total']})", file=sys.stderr)
            FALLBACK.add("a16z")
        return d["jobs"]
    facet, param = A16Z_SPLIT[depth]
    vals = [f["value"] for f in d["facets"].get(facet, [])]
    if facet == "locations":  # US states only; the country filter is already on
        vals = [v for v in vals if v.startswith("admin1:us-")]
    out = []
    for v in vals:
        out += _a16z_jobs({**params, param: v}, depth + 1)
    return out


def a16z(days):
    out, seen = [], set()
    for q in A16Z_QUERIES:
        for j in _a16z_jobs({"q": q, "posted": days, "locations": "country:us"}):
            if j["id"] in seen:
                continue
            seen.add(j["id"])
            out.append(dict(source="a16z", company=j["company_name"], title=j["title"],
                            locations=j.get("locations") or [j.get("location") or ""], apply_url=j["apply_url"],
                            posted=j.get("posted_at"), salary=j.get("compensation_summary"), min_years=None))
    return out


def freehire(days, cap=2000):
    params = {"category": "software_engineering,backend,fullstack,ml_ai,ai_engineering", "countries": "us",
              "open_within_days": days, "reality_exclude": "likely-evergreen", **freehire_filters(),
              "source_exclude": FH_SKIP, "sort": "created_at", "order": "desc", "limit": 100}
    if FH_SOURCES:  # backfill sweep: only these ATSs (startup-heavy, JD API), and only rows freehire rates fresh
        params.update(source=FH_SOURCES, reality="fresh")
    out, off = [], 0
    while off < cap:
        d = _fh("/jobs/search", {**params, "offset": off})
        if off == 0:
            if d["meta"].get("ignored_params"):
                print(f"freehire: ignored params {d['meta']['ignored_params']}", file=sys.stderr)
            print(f"freehire: {d['meta']['total']} US postings first seen in the last {days}d", file=sys.stderr)
        for j in d["data"]:
            r = j.get("reality") or {}
            out.append(dict(source="freehire", company=j["company"], title=j["title"], locations=[j.get("location") or "US"],
                            apply_url=re.sub(r"[?&]utm_source=freehire\.me$", "", j.get("url") or j.get("apply_url") or ""), posted=j.get("posted_at"),
                            salary=None, min_years=None, first_seen=j.get("created_at"), fh_slug=j["public_slug"],
                            fh_source=j["source"], reality=f"{r.get('class')}, reposts {r.get('repost_count')}"))
        off += len(d["data"])
        if not d["data"] or off >= d["meta"]["total"]:
            break
    return out


# SimplifyJobs/New-Grad-Positions (GitHub, community-maintained, updated many times a day): the README table is
# generated from this JSON. date_posted is when the row was added to the list (epoch; ~30% are midnight = date only),
# not the employer's publish time; fetch_jd() gets that for Greenhouse / Lever / Ashby rows.
SIMPLIFY = "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json"
SP_CATS = {"Software", "Software Engineering", "AI/ML/Data", "Data Science, AI & Machine Learning", "Quant"}
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
             "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())


def _sp_us(loc):
    """Simplify writes 'Palo Alto, CA', 'Remote in USA', 'SF', 'NYC', but also 'Remote in UK' and 'London, UK'."""
    s = loc.strip()
    if re.fullmatch(r"(remote( in)? (the )?(usa?|united states)|united states|usa?|remote|sf|nyc|bay area)", s, re.I):
        return True
    m = re.search(r", ([A-Z]{2})$", s)
    return bool(m and m.group(1) in STATES)


def simplify(days):
    import time
    rows = json.load(board_request(urllib.request.Request(SIMPLIFY, headers=UA), timeout=60))
    since = time.time() - days * 86400
    restrict = _profile.citizen_restriction_applies()
    out, citizen = [], 0
    for j in rows:
        if not (j.get("active") and j.get("is_visible", True)) or j.get("date_posted", 0) < since:
            continue
        if j.get("category") not in SP_CATS:
            continue
        locs = [l for l in j.get("locations") or [] if _sp_us(l)]
        if not locs:
            continue
        if restrict and "citizenship" in (j.get("sponsorship") or "").lower():
            citizen += 1
            continue
        t = j["date_posted"]
        posted = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
        url = re.sub(r"[?&](utm_[a-z]+|ref)=Simplify\b", "", j["url"]).replace("?&", "?")
        out.append(dict(source="simplify", company=j["company_name"], title=j["title"], locations=locs, apply_url=url,
                        posted=posted, salary=None, min_years=None, first_seen=posted,
                        degrees=j.get("degrees") or None))
    print(f"simplify: {len(out)} active US rows added in the last {days}d (category ok; {citizen} citizenship-only dropped)",
          file=sys.stderr)
    return out


# Y Combinator public job board (www.ycombinator.com/jobs). Inertia pages embed `data-page` JSON:
# each role / city page lists ~40-50 postings (paging returns the same set), so we union the software-engineer and
# science pages over the US city pages. createdAt is relative ("about 8 hours", "6 days"); the job page carries the
# JD (markdown) and a JSON-LD datePosted. Applying needs a YC / Work at a Startup account (the user's), not an ATS.
YC = "https://www.ycombinator.com"
YC_PAGES = ["/jobs/role/software-engineer"] + [f"/jobs/role/software-engineer/{c}" for c in
            ("san-francisco", "new-york", "los-angeles", "seattle", "boston", "austin", "chicago", "remote")] + ["/jobs/role/science"]
YC_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}


def _yc_page(path):
    import html as h
    t = board_request(urllib.request.Request(YC + path, headers=YC_UA), timeout=30).read().decode("utf-8", "replace")
    m = re.search(r'data-page="([^"]+)"', t)
    return json.loads(h.unescape(m.group(1))) if m else None, t


def _yc_age(s):
    """'about 8 hours' -> 0, '1 day' / 'a day' -> 1, '6 days' -> 6, months / years -> 999."""
    s = (s or "").lower()
    if re.search(r"minute|hour|second", s):
        return 0
    m = re.search(r"(\d+|a|an) days?", s)
    return (1 if m.group(1) in ("a", "an") else int(m.group(1))) if m else 999


def yc(days):
    seen = {}
    for path in YC_PAGES:
        try:
            d, _ = _yc_page(path)
        except Exception as e:
            print(f"yc: {path} failed ({e!r})", file=sys.stderr)
            continue
        city = path.rsplit("/", 1)[-1].replace("-", " ") if path.count("/") == 4 else None
        for j in (d or {}).get("props", {}).get("jobPostings") or []:
            seen.setdefault(j["id"], (j, city))
    out = []
    limit = _profile.setting("max_years_asked")
    for j, city in seen.values():
        if _yc_age(j.get("createdAt")) > days:
            continue
        m = re.match(r"(\d+)\+", j.get("minExperience") or "")
        yrs = int(m.group(1)) if m else None
        if over_year_limit(yrs, limit):
            continue
        locs = [j.get("location") or ""]
        if city and not us_ok(locs):  # 'Los Angeles Office', 'New York City': the US city page vouches for it
            locs.append("Remote (US)" if city == "remote" else city.title())
        out.append(dict(source="yc", company=j["companyName"], title=j["title"], locations=locs, apply_url=YC + j["url"],
                        posted=None, salary=j.get("salaryRange") or None, min_years=yrs, yc_visa=j.get("visa"),
                        yc_batch=j.get("companyBatchName"), yc_age=j.get("createdAt")))
    print(f"yc: {len(seen)} postings on {len(YC_PAGES)} public pages; {len(out)} created in the last {days}d",
          file=sys.stderr)
    return out


def yc_jd(url):
    d, t = _yc_page(urllib.parse.urlparse(url).path)
    job = (d or {}).get("props", {}).get("job") or {}
    m = re.search(r'"datePosted"\s*:\s*"([^"]+)"', t)
    return job.get("description"), m and m.group(1)


# Dice (www.dice.com): DHI's search API behind dice.com, keyed by the public x-api-key its own
# frontend sends (DICE_API_KEY in pipeline/.env). Keep direct-hire, full-time posts
# with an external application URL (applicationDetail
# APPLY_TO_URL on the job page, unwrapped from recruitics-style redirects). Dice Easy Apply rows send the Dice
# profile to whoever posted; they are counted, never written.
DICE_API = "https://job-search-api.svc.dhigroupinc.com/v1/dice/jobs/search"
DICE_QUERIES = search_queries()   # settings.json "search_queries" (boards_common)
CLEARANCE = re.compile(r"clearance|\bTS/SCI\b|polygraph|top secret|\bsecret\b|public trust", re.I)
# Dice has no server-side seniority filter.
# III / 3 stays (mid-level at many large companies); "staff" excludes "Member of Technical Staff".
SENIOR = re.compile(r"\b(senior|sr|staff(?<!technical staff)|principal|distinguished|architect|lead|iv|v|level [4-9]|[4-9])\b", re.I)
# Optional key in profile/settings.json for Dice employers to skip (train-and-place, staffing shops, defaults to empty):
#   "dice_skip_employers": ["example staffing", "example training"]
DICE_SKIP = _compile_patterns(_settings().get("dice_skip_employers"))
DICE_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}


def _dice_key():
    if os.environ.get("DICE_API_KEY"):
        return os.environ["DICE_API_KEY"]
    try:
        with open(os.path.join(HERE, ".env"), encoding="utf-8") as fh:
            for line in fh:
                if line.strip().startswith("DICE_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    raise SystemExit("dice: DICE_API_KEY not set (pipeline/.env; see README section 'Dice API key' and "
                     "toolkit/run/dice_key.py)")


def _dice_search(q, window, key, max_pages=30):
    import time
    _profile.dice_consent()
    out = []
    for p in range(1, max_pages + 1):
        u = DICE_API + "?" + urllib.parse.urlencode({"q": q, "countryCode2": "US", "page": p, "pageSize": 100,
                                                     "filters.postedDate": window, "language": "en"})
        try:
            req = urllib.request.Request(u, headers={
                **DICE_UA, "Origin": "https://www.dice.com", "Referer": "https://www.dice.com/"})
            req.add_unredirected_header("x-api-key", key)
            d = json.load(board_request(req, timeout=30))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit(f"dice: HTTP {e.code}, the API key was refused (Dice rotates its frontend key). "
                                 "See README section 'Dice API key' and run toolkit/run/dice_key.py with WRITE=1, then rerun")
            raise
        out += d["data"]
        if p >= d["meta"]["pageCount"]:
            break
        time.sleep(0.3)
    else:
        print(f"dice: '{q}' capped at {max_pages} pages of {d['meta']['totalResults']}", file=sys.stderr)
    return out


def _unwrap(url):
    """Tracking redirects (jsv3.recruitics.com/redirect?rx_url=..., click.appcast.io ...?url=) carry the employer url
    as a query param; strip the rx_* / tm_* / utm_* / bid tracking from it."""
    for _ in range(3):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        inner = next((v[0] for k, v in q.items() if k.lower() in ("rx_url", "url", "u", "target", "dest", "redirect")
                      and v[0].startswith("http")), None)
        if not inner:  # ad.doubleclick.net/ddm/clk/...;...?https://employer/...: the target is unnamed
            m = re.search(r"[?;&](https?(?:://|%3A%2F%2F).+)$", url[8:], re.I)
            inner = m and urllib.parse.unquote(m.group(1))
        if not inner:
            break
        url = inner
    pr = urllib.parse.urlparse(url)
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(pr.query, keep_blank_values=True)
            if not re.match(r"(rx_|tm_|utm_|bid$|source$|src$|ref$|codes$)", k, re.I)]
    return urllib.parse.urlunparse(pr._replace(query=urllib.parse.urlencode(keep)))


def dice_detail(url):
    """Job page -> (employer apply url or None, apply type, JD html, JSON-LD datePosted)."""
    import html as h
    _profile.dice_consent()
    t = board_request(urllib.request.Request(url, headers=DICE_UA), timeout=30).read().decode("utf-8", "replace")
    m = re.search(r'applicationDetail\\":\{\\"type\\":\\"([A-Z_]+)\\"(?:,\\"url\\":\\"(.*?)\\")?', t)
    kind, apply = (m.group(1), m.group(2)) if m else (None, None)
    if apply:
        apply = _unwrap(json.loads('"' + apply.replace('\\\\', '\\') + '"'))
    jd = posted = None
    for s in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', t, re.S):
        try:
            d = json.loads(s)
        except ValueError:
            continue
        if d.get("@type") == "JobPosting":
            jd, posted = h.unescape(d.get("description") or ""), d.get("datePosted")
    return apply, kind, jd, posted


def _ats_job_id(u):
    """Workday requisition suffix, a pid / jobid / gh_jid query param, else the last 4+ digit run."""
    p = urllib.parse.urlsplit(u)
    m = re.search(r"_([A-Za-z]*-?\d[\w-]*)$", p.path.rstrip("/").split("/")[-1])
    if m:
        return m.group(1)
    for k, v in urllib.parse.parse_qsl(p.query):
        if re.fullmatch(r"(pid|jobid|job|id|rid|jobcode|gh_jid)", k, re.I) and re.search(r"\d{3,}", v):
            return v
    m = re.findall(r"\d{4,}", p.path)
    return m[-1] if m else None


def _ats_host(u):
    """Workday tenant (example.wd1.myworkdayjobs.com and wd3.myworkdaysite.com/recruiting/example -> example)."""
    h = urllib.parse.urlsplit(u).netloc.lower()
    m = re.search(r"/recruiting/([^/]+)/", u) if "myworkdaysite.com" in u else None
    return m.group(1) if m else h.split(".")[0] if "myworkdayjobs" in h else h


def fh_carries(url, title):
    """Is this ATS posting on freehire? /jobs/find, then (it misses Workday: freehire stores tenant urls with a
    location segment) a title / job-id search accepting the same ATS host with the same job id."""
    if _fh("/jobs/find", {"url": url})["data"]:
        return True
    jid, host = _ats_job_id(url), _ats_host(url)
    if not jid:
        return False
    for q in dict.fromkeys([title, jid]):
        for j in _fh("/jobs/search", {"q": q, "limit": 50}).get("data", []):
            fu = j["url"].replace("&amp;", "&")
            if _ats_host(fu) == host and jid.lower() in fu.lower():
                return True
    return False


def dice(days):
    import datetime as dt
    import time
    _profile.dice_consent()
    key = _dice_key()
    restrict = _profile.citizen_restriction_applies()
    drop_senior = _profile.setting("drop_senior_titles", False)
    window = "ONE" if days <= 1 else "THREE" if days <= 3 else "SEVEN"
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    seen = {}
    for q in DICE_QUERIES:
        for j in _dice_search(q, window, key):
            seen.setdefault(j["id"], j)
    _, keys = known()
    cand, drop = [], {"recruiter / third party": 0, "not full-time": 0, "title / location": 0, "senior": 0,
                      "clearance": 0, "already in jobs/": 0, "older than window": 0, "skip list": 0}
    for j in seen.values():
        et = j.get("employmentType") or ""
        locs = [(j.get("jobLocation") or {}).get("displayName") or ""] + (["Remote (US)"] if j.get("isRemote") else [])
        if (j.get("firstActiveDate") or "") < since:
            drop["older than window"] += 1
        elif j.get("employerType") != "Direct Hire" or "Third Party" in et:
            drop["recruiter / third party"] += 1
        elif "Full-time" not in et:
            drop["not full-time"] += 1
        elif not title_ok(j["title"]) or not us_ok(locs) or (AGENCY.search(j["companyName"]) or EXCLUDED_EMPLOYERS.search(j["companyName"])):
            drop["title / location"] += 1
        elif drop_senior and SENIOR.search(j["title"]):
            drop["senior"] += 1
        elif DICE_SKIP.search(j["companyName"]):
            drop["skip list"] += 1
        elif restrict and CLEARANCE.search(j.get("summary") or ""):
            drop["clearance"] += 1
        elif ckey(j["companyName"]) + "|" + norm(j["title"]) in keys:
            drop["already in jobs/"] += 1
        else:
            cand.append((j, locs))
    out, easy = [], []
    for j, locs in cand:
        try:
            apply, kind, jd, posted = dice_detail(j["detailsPageUrl"])
        except Exception as e:
            print(f"dice: job page failed {j['detailsPageUrl']}: {e!r}", file=sys.stderr)
            continue
        time.sleep(0.3)
        if not apply or "dice.com" in urllib.parse.urlparse(apply).netloc:
            easy.append(j["companyName"])
            continue
        if restrict and jd and CLEARANCE.search(re.sub(r"<[^>]+>", " ", jd)):
            drop["clearance"] += 1
            continue
        # gap-filler only: skip postings freehire already carries (freehire's own filters already judged them)
        try:
            if fh_carries(apply, j["title"]):
                drop["carried by freehire"] = drop.get("carried by freehire", 0) + 1
                continue
        except Exception as e:
            print(f"dice: freehire find failed {apply}: {e!r}", file=sys.stderr)
        out.append(dict(source="dice", company=j["companyName"], title=j["title"], locations=locs, apply_url=apply,
                        posted=j.get("firstActiveDate") or posted, first_seen=j.get("firstActiveDate"),
                        salary=j.get("salary") or None, min_years=None, dice_url=j["detailsPageUrl"], jd=jd,
                        dice_easy_apply=j.get("easyApply")))
    print(f"dice: {len(seen)} rows for {len(DICE_QUERIES)} queries ({window}); dropped {drop}; "
          f"{len(easy)} Easy-Apply-only skipped ({', '.join(sorted(set(easy))[:12])}); {len(out)} kept", file=sys.stderr)
    return out


ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--days", type=int, default=3, help="Sequoia indexes about a day late; 3 catches it up")
SOURCES = {"sequoia": sequoia, "a16z": a16z, "freehire": freehire, "simplify": simplify, "yc": yc, "dice": dice}
DEFAULT_SOURCES = ["sequoia", "a16z", "freehire", "simplify", "yc"]
ap.add_argument("--fh-days", type=int, default=1, help="freehire window")
ap.add_argument("--fh-sources", default="", help="backfill sweep, e.g. ashby,greenhouse,lever with --fh-days 30: "
                "older roles still open (what HN 'Who is hiring' would add); also keeps only freehire 'fresh' rows")
ap.add_argument("--sp-days", type=int, default=2, help="Simplify window (date added to the list)")
ap.add_argument("--yc-days", type=int, default=3, help="YC window (createdAt on the public job board)")
ap.add_argument("--dice-days", type=int, default=1, help="Dice window (firstActiveDate)")
ap.add_argument("--source", nargs="+", default=DEFAULT_SOURCES, choices=list(SOURCES))
ap.add_argument("--jd", action="store_true")
ap.add_argument("--from", dest="files", nargs="+", default=[],
                help="rows from the browser fallback (vcboards.py); replaces the HTTP fetch for those sources")
a = ap.parse_args()
if "dice" in a.source:
    _profile.dice_consent()
FH_SOURCES = a.fh_sources

FALLBACK = set()
found = [r for f in a.files for r in json.load(open(f, encoding="utf-8"))]
for src in a.source:
    if any(r["source"] == src for r in found):
        continue
    try:
        found += SOURCES[src]({"freehire": a.fh_days, "simplify": a.sp_days, "yc": a.yc_days, "dice": a.dice_days}.get(src, a.days))
    except Exception as e:
        print(f"{src}: fetch failed ({e!r})", file=sys.stderr)
        if getattr(e, "code", None) == 429:
            FALLBACK.discard(src)
        elif src in ("a16z", "sequoia"):
            FALLBACK.add(src)

urls, keys = known()
known_ids = set().union(*[url_ids(x) for x in urls]) if urls else set()
rows, dup = [], set()
limit = _profile.setting("max_years_asked")
for j in found:
    if over_year_limit(j.get("min_years"), limit):
        continue
    k = ckey(j["company"]) + "|" + norm(j["title"])
    # posting_key keeps gh_jid / token / ashby_jid / jobId..., "" for a board root (boards_common.url_key)
    u = posting_key(j["apply_url"] or "")
    # freehire is already filtered to countries=us server-side; its raw location strings ("Arlington, Virginia",
    # "Ohio - Columbus", "Cupertino") may omit ", XX", so only an explicitly foreign-only location drops a freehire row
    loc_ok = (not foreign_only(j["locations"]) and not NON_US.search(j["title"])) if j["source"] == "freehire" \
        else us_ok(j["locations"])
    if not title_ok(j["title"]) or not loc_ok or (AGENCY.search(j["company"]) or EXCLUDED_EMPLOYERS.search(j["company"])) or k in dup or (u and u in dup):
        continue
    if FH_GO.match(j["apply_url"] or ""):   # freehire go-link: resolve it before the url dedup
        j["apply_url"] = fh_resolve(j["apply_url"])
        u = posting_key(j["apply_url"])
        if u and u in dup:
            continue
    dup |= {k, u} - {""}
    if (u and u in urls) or k in keys or (url_ids(j["apply_url"] or "") & known_ids):
        continue
    j["ats"] = ats_of(j["apply_url"] or "")
    rows.append(j)
if a.jd:
    for j in rows:
        if j["source"] == "yc":
            try:
                j["jd"], j["ats_published"] = yc_jd(j["apply_url"])
                j["posted"] = j["ats_published"]
            except Exception as e:
                print(f"yc jd failed {j['apply_url']}: {e}", file=sys.stderr)
                j["jd"], j["ats_published"] = None, None
            continue
        own = j.get("jd")  # Dice carries the JD from its job page; the ATS API copy wins when there is one
        j["jd"], j["ats_published"] = fetch_jd(j["apply_url"] or "")
        if not j["jd"] and not j.get("fh_slug") and j["source"] != "freehire":
            # Workday / Oracle / iCIMS rows (most of Simplify) have no JD API; freehire often carries the same url
            try:
                hit = _fh("/jobs/find", {"url": j["apply_url"]})["data"]
                if hit:
                    fj = _fh("/jobs/" + hit["public_slug"])["data"]
                    r = fj.get("reality") or {}
                    j.update(fh_slug=hit["public_slug"], fh_source=fj.get("source"), jd=fj.get("description"),
                             reality=f"{r.get('class')}, reposts {r.get('repost_count')}, freehire first seen {(fj.get('created_at') or '')[:10]}")
                    if not j.get("ats_published") and fj.get("posted_at"):
                        j["ats_published"] = fj["posted_at"]
            except Exception as e:
                print(f"freehire lookup failed {j['apply_url']}: {e}", file=sys.stderr)
        if not j["jd"] and j.get("fh_slug"):
            try:
                j["jd"] = _fh("/jobs/" + j["fh_slug"])["data"].get("description")
            except Exception as e:
                print(f"freehire jd failed {j['fh_slug']}: {e}", file=sys.stderr)
        j["jd"] = j["jd"] or own
rows.sort(key=lambda j: j["posted"] or "", reverse=True)
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
json.dump(rows, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
for j in rows:
    yrs = f" {j['min_years']}y+" if j.get("min_years") else ""
    yrs += f" [{j['fh_source']}; {j['reality']}]" if j.get("reality") else ""
    yrs += f" [YC {j['yc_batch']}; {j['yc_visa']}; {j['yc_age']}]" if j.get("yc_batch") else ""
    print(f"{(j['posted'] or '')[:16]}  {j['source']:<7} {j['ats']:<10} {j['company']} | {j['title']} | "
          f"{'; '.join(j['locations'])[:60]}{yrs}{'  JD' if j.get('jd') else ''}")
print(f"{len(rows)} new postings -> {a.out}", file=sys.stderr)
for src in sorted(FALLBACK):
    print(f"FALLBACK {src}: run {src}_browser(WORK/{src}.json, days={a.days}) from toolkit/vcboards.py, then rerun with "
          f"--from WORK/{src}.json", file=sys.stderr)
