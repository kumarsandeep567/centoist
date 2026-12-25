"""Shared by vc_boards.py and watch_boards.py: title / US / agency filters, dedup against jobs/, ATS JD fetchers.

Title rules follow targets.md (INCLUDE / EXCLUDE); US() / NON_US() the Location rules; AGENCY drops recruiting
resellers. known() reads every jobs/**/*.md url and company + title. fetch_jd(url) returns (plain JD, ATS publish
time as ISO 8601) for Greenhouse / Lever / Ashby urls, else (None, None).
"""
import datetime
import functools
import glob
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile  # noqa: E402

UA = {"User-Agent": "Mozilla/5.0"}
HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _settings():
    if not hasattr(_profile, "PROFILE"):
        return {}
    p = _profile.PROFILE / "settings.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def _compile_patterns(items, base=None):
    parts = list(base or []) + [str(x) for x in (items or []) if x]
    return re.compile("|".join(parts), re.I) if parts else re.compile(r"(?!)")

def search_queries():
    """settings.json "search_queries" (profile.search_queries()); the built-in defaults when the toolkit's profile module
    is not importable (a bare copy of cli/ resolves the stdlib `profile` instead)."""
    fn = getattr(_profile, "search_queries", None)
    return fn() if fn else ["software engineer", "backend engineer", "machine learning engineer"]


# Generic engineering titles, plus every settings.json "search_queries" phrase.
INCLUDE_BASE = (r"software (development )?engineer|technical staff|\bsde\b|developer|backend|back-end|platform|infrastructure|full[- ]?stack"
                r"|machine learning|\bml\b|mlops|\bai\b|artificial intelligence|\bllm|gen ?ai|applied ai|research engineer"
                r"|founding engineer|product engineer")
INCLUDE = re.compile("|".join([INCLUDE_BASE] + [r"\b%s\b" % r"\s+".join(map(re.escape, q.split()))
                                                for q in search_queries()]), re.I)
EXCLUDE_BASE = (r"security(?![ -]clearance)|\bsoc\b|pentest|\bgrc\b|cyber|it support|helpdesk"
                r"|recruit|sales|account exec")
EXCLUDE = _compile_patterns(_settings().get("exclude_titles", []), base=[EXCLUDE_BASE])
# A named US place (no "remote"). Includes full state names and major city forms so locations like
# "Palo Alto, California", "Washington D.C.", "NYC", "Los Angeles Office" and "Chicago, New York City, London" pass.
#   US_NAMED (no 2-letter codes) decides whether a part naming a foreign place is still US: ", DE" in "Berlin, DE"
#   is Germany, not Delaware
US_NAMED = re.compile(
    r"united states|\bUSA?\b|\bU\.S\."
    r"|\b(alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois"
    r"|indiana|iowa|kansas|kentucky|louisiana|maryland|massachusetts|michigan|minnesota|mississippi|missouri"
    r"|montana|nebraska|nevada|new hampshire|new jersey|new mexico|north carolina|north dakota|ohio|oklahoma|oregon"
    r"|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington"
    r"|wisconsin|wyoming|district of columbia)\b"
    r"|new york|\bnyc\b|san francisco|seattle|boston|austin|chicago|los angeles|palo alto|santa clara|san jose"
    r"|mountain view|sunnyvale|cupertino|menlo park|redwood city|san mateo|san diego|denver|atlanta|dallas|houston"
    r"|miami|bay area|silicon valley|pittsburgh|philadelphia", re.I)
US_PLACE = re.compile(US_NAMED.pattern + r"|, (A[LKZR]|C[AOT]|D[EC]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]"
                      r"|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\b", re.I)
US = re.compile(US_PLACE.pattern + r"|remote", re.I)
BARE_REMOTE = re.compile(r"(fully )?remote( - global| worldwide)?", re.I)
NON_US = re.compile(r"canada|toronto|london|united kingdom|\buk\b|india|bangalore|bengaluru|germany|berlin|paris|france"
                    r"|singapore|tokyo|japan|australia|sydney|brazil|mexico|ireland|dublin|poland|israel|tel aviv|taiwan"
                    # freehire countries=us still lets some non-US postings through
                    r"|china|beijing|shanghai|shenzhen|hong kong|korea|seoul|costa rica|argentina|colombia|chile|peru"
                    r"|philippines|vietnam|pakistan|spain|madrid|barcelona|netherlands|amsterdam|portugal|lisbon"
                    r"|romania|ukraine|switzerland|zurich|sweden|stockholm|denmark|nigeria|south africa|egypt|\blatam\b"
                    r"|croatia|slovenia|ljubljana|czech|prague|hungary|budapest|greece|athens|italy|milan|belgium"
                    r"|brussels|austria|vienna|finland|helsinki|norway|oslo|estonia|lithuania|latvia|serbia|bulgaria"
                    r"|montreal|vancouver, bc|ottawa|munich|cologne|hamburg|bucharest|gurugram|jaipur|hyderabad", re.I)
# A part that ends in a foreign country is foreign even when it names a US city first (e.g. "San Jose, Costa Rica"
# would otherwise pass because "san jose" is in US_NAMED). Countries only; a city at the end ("Chicago, New York City,
# London") still counts as a US multi-city list.
COUNTRY_TAIL = re.compile(
    r"(?:canada|united kingdom|uk|england|scotland|india|germany|france|singapore|japan|australia|brazil|mexico|ireland"
    r"|poland|israel|taiwan|china|hong kong|south korea|korea|costa rica|argentina|colombia|chile|peru|philippines"
    r"|vietnam|pakistan|spain|netherlands|portugal|romania|ukraine|switzerland|sweden|denmark|nigeria|south africa"
    r"|egypt|croatia|slovenia|czech republic|czechia|hungary|greece|italy|belgium|austria|finland|norway|estonia"
    r"|lithuania|latvia|serbia|bulgaria|guatemala|uruguay|panama|dominican republic)", re.I)


def is_foreign(part):
    tail = part.rsplit(",", 1)[-1].strip(" .")
    return bool(COUNTRY_TAIL.fullmatch(tail)) or bool(NON_US.search(part) and not US_NAMED.search(part))


# q matches any one word of the query ("ml engineer" returns every "engineer"), so query single words: the distinct
# words of the search_queries setting (title_ok narrows the results afterwards)
A16Z_QUERIES = list(dict.fromkeys(w.lower() for q in search_queries() for w in q.split()))

norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())
# Optional key in profile/settings.json mapping normalized alternate employer names to a canonical key:
#   "company_aliases": {"acmeweb": "acme", "acmecareers": "acme"}
CO_ALIAS = {str(k).lower(): str(v).lower() for k, v in (_settings().get("company_aliases") or {}).items()}
CO_SUFFIX = re.compile(r"(incorporated|inc|llc|ltd|limited|corporation|corp|company|co|group|technologies|technology"
                       r"|holdings|plc|privatelimited|usa|us|investment|investments)$")
# Trailing words dropped before norm() (e.g. 'Example LLP', 'Example Careers', 'Example AI', 'Example, PBC').
# Word-level only: stripping "ai" from the normalised string would turn a single-word "*AI" name into a prefix.
CO_TAIL_WORDS = re.compile(r"(?:[\s,]+(?:l\.?l\.?p\.?|l\.?p\.?|p\.?b\.?c\.?|ai|careers(?:\s+page)?|jobs))+\s*$", re.I)


def ckey(company):
    # drop a bracketed parent / alias (e.g. 'Example Corp (Parent Co)') so board and LinkedIn names dedup together
    company = re.sub(r"\s*\([^)]*\)", "", company or "").strip() or (company or "")
    short = CO_TAIL_WORDS.sub("", company)
    if len(norm(short)) >= 3:  # retain a short name when stripping the suffix leaves fewer than three characters
        company = short
    k = norm(company)
    for _ in range(3):
        k2 = CO_SUFFIX.sub("", k)
        if k2 == k or len(k2) < 3:
            break
        k = k2
    return CO_ALIAS.get(k, k)


def title_ok(t):
    return bool(INCLUDE.search(t)) and not EXCLUDE.search(t)


def over_year_limit(years, limit):
    """Keep postings with no stated minimum, including when the limit is zero."""
    if limit is None:
        return False
    try:
        return float(years) > limit
    except (TypeError, ValueError):
        return False


def freehire_filters():
    """Optional search parameters shared by posting and board discovery."""
    filters = {}
    seniority = _profile.setting("seniority")
    if seniority:
        filters.update(seniority=seniority, seniority_include_unspecified="true")
    limit = _profile.setting("max_years_asked")
    if limit is not None:
        filters.update(experience_years_max=limit, experience_include_unspecified="true")
    if _profile.citizen_restriction_applies():
        filters["requires_clearance"] = "false"
    return filters


def us_ok(locs):
    """A non-US place is let through only next to an explicit US place. A bare 'Remote' beside 'Berlin, DE' or
    'SG-Singapore' is that country's remote, not US-remote."""
    parts = [p.strip() for l in locs for p in re.split(r"[;|/]| or ", l or "") if p.strip()]
    foreign = [p for p in parts if is_foreign(p)]  # "Chicago, New York City, London" is US too
    rest = [p for p in parts if p not in foreign]
    if foreign:   # a bare "Remote" next to a foreign place is that country's remote
        rest = [p for p in rest if not BARE_REMOTE.fullmatch(p)]
    return bool(US.search(" | ".join(rest)))


def foreign_only(locs):
    """True when every location names a non-US place (for sources already filtered to the US server-side)."""
    parts = [p.strip() for l in locs for p in re.split(r"[;|/]| or ", l or "") if p.strip()]
    named = [p for p in parts if not BARE_REMOTE.fullmatch(p)]  # "Tel Aviv; Remote": the Remote is Israel's
    return bool(named) and all(is_foreign(p) for p in named)  # "Remote - UK" is foreign


def ats_of(url):
    for k in ("greenhouse", "lever", "ashby", "workday"):
        if k in url:
            return k
    return "greenhouse" if "gh_jid=" in url else "other"


# Job ids inside apply urls (UUIDs, 7+ digit numbers): the same posting shows up under different url shapes
# (SmartRecruiters with and without the title slug, a careers-site wrapper vs the ATS), so vc_boards.py also drops a
# row whose url shares an id with a filed job.
ID_RX = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d{7,}", re.I)
# url_key() keeps the query params that name the posting (POSTING_PARAMS) or its tenant (SCOPE_PARAMS) and drops
# tracking (utm_*, gh_src, src, ADP's constant ccId), so postings behind one careers page (?gh_jid=, ?ashby_jid=,
# ?pid=, ADP / Avature / Taleo jobId) don't collide. url_ids() reads ids from the path and POSTING_PARAMS only, so a
# tenant id (ADP cid, a UKG JobBoard uuid) or a tracking id (trid, gh_src, rs) never marks another posting as filed.
POSTING_PARAMS = {"gh_jid", "token", "ashby_jid", "jobid", "job_id", "jid", "pid", "id", "job", "req", "reqid", "req_id",
                  "requisitionid", "requisition_id", "opportunityid", "response_id", "jz", "rx_jobid", "rid", "r_id",
                  "brid", "showjob", "jobopeningid", "career_job_req_id", "jobseqno", "tj_id", "signup_job_id",
                  "jobcode", "jobreq", "vacancyno", "detail", "rpid", "postid", "tm_job", "folderid", "gni",
                  "postingid", "posting_id", "positionid", "vacancyid", "listingid"}
SCOPE_PARAMS = {"for", "cid", "partnerid", "siteid", "org", "cws", "company", "clientid", "compid", "clid", "sbdid",
                "b_id", "job_list_id", "tm_company"}


def _split(u):
    try:
        return urllib.parse.urlsplit((u or "").strip().strip("\"'"))
    except ValueError:
        return None


def url_key(u):
    """One posting url, normalised for dedup: lower-case scheme / host, no fragment, no trailing slash, and only the
    posting / tenant query params, sorted. A url with no such params gives the old stripped form."""
    s = _split(u)
    if s is None or not s.netloc:
        return (u or "").strip().rstrip("/").split("?")[0].split("#")[0]
    q = sorted((k, v) for k, v in urllib.parse.parse_qsl(s.query, keep_blank_values=True)
               if k.lower() in POSTING_PARAMS or k.lower() in SCOPE_PARAMS or ID_RX.fullmatch(k))
    base = (s.scheme.lower() + "://" + s.netloc.lower() + s.path).rstrip("/")
    return base + ("?" + urllib.parse.urlencode(q) if q else "")


def url_ids(u):
    s = _split(u)
    if s is None:
        return set(ID_RX.findall((u or "").lower()))
    path = re.sub(r"(?i)/jobboard/[0-9a-f-]{36}", "/jobboard", s.path)  # UKG / UltiPro: the tenant's board, not the job
    vals = [v for k, v in urllib.parse.parse_qsl(s.query, keep_blank_values=True) if k.lower() in POSTING_PARAMS]
    vals += [k for k, _ in urllib.parse.parse_qsl(s.query, keep_blank_values=True) if ID_RX.fullmatch(k)]
    return set(_IDS_IN.findall(" ".join([s.netloc, path] + vals).lower()))


# digits inside a hex blob are not an id (e.g. a 32-char Paycom tenant token containing 7+ consecutive digits);
# a req id after a letter (Workday _R0000001, Phenom ...USR0000001EXTERNAL) still counts
_IDS_IN = re.compile(ID_RX.pattern.replace(r"|\d{7,}", r"|(?<![0-9a-f])\d{7,}|\d{7,}(?![0-9a-f])"), re.I)


def posting_key(u):
    """url_key(u), or "" for a url that names no posting: a board / careers root (no query, no id, at most one path
    segment: jobs.ashbyhq.com/example, boards.greenhouse.io/x, acme.com/careers). A board-root link in one JD must
    not mark every posting on that board as filed."""
    k = url_key(u)
    s = _split(k)
    if not k or s is None or ("?" not in k and not url_ids(k) and len([x for x in s.path.split("/") if x]) <= 1):
        return ""
    return k


def known():
    urls, keys = set(), set()
    for p in glob.glob(os.path.join(HERE, "jobs", "**", "*.md"), recursive=True):
        txt = open(p, encoding="utf-8").read()
        urls |= {posting_key(u.rstrip(".,;:")) for u in re.findall(r"https?://[^\s\"')]+", txt)}
        urls.discard("")
        c = re.search(r"^company:\s*\"?(.*?)\"?\s*$", txt, re.M)
        t = re.search(r"^title:\s*\"?(.*?)\"?\s*$", txt, re.M)
        if c and t:
            keys.add(ckey(c.group(1)) + "|" + norm(t.group(1)))
    return urls, keys


FREEHIRE = "https://freehire.me/api/v1"
# aggregators, staffing-agency ATSs and government boards: not the company's own posting, or not a fit
FH_SKIP = "whatjobs,builtin,himalayas,adzuna,startupjobs,usajobs,oorwin,manatal,recruiterflow,loxo,jobappnetwork"
# Generic staffing/recruiting keywords plus optional employer-specific patterns from profile/settings.json:
#   "agency_patterns": ["example staffing", "\\breseller\\b"]
AGENCY = _compile_patterns(_settings().get("agency_patterns"), base=[r"staffing", r"\brecruit(ing|ers)\b"])

# Employers to skip outright at discovery (e.g. employers known not to support the candidate's work authorization).
# Optional key in profile/settings.json (list of regex strings, defaults to empty / never matches):
#   "excluded_employers": ["\\bexample bank\\b"]
EXCLUDED_EMPLOYERS = _compile_patterns(_settings().get("excluded_employers"))

# JD wording that makes a role citizen / green-card only, or marks an agency posting for an unnamed client.
# rows_md.py prints matches on a "flags:" line: triage scores the first 0 and gives the second the non-employer
# heads-up.
CITIZEN_ONLY = re.compile(r"(must be|requires?|only)\W+(a\s+)?u\.?s\.?\s+citizens?(hip)?\s*(or|/|and)\s*(an?\s+)?"
                          r"(lpr|lawful permanent|permanent resident|green\s*card)"
                          r"|u\.?s\.? citizenship is required|must be an? u\.?s\.? citizen\b", re.I)
# "our client is / has / seeks ..." only: "our client experience / deployments / datasets" are employers talking about
# their own customers.
CLIENT_POSTER = re.compile(r"\b(our|my) client,?\s+(is|are|has|have|seeks|is seeking|is looking|is hiring|needs|wants|"
                           r"builds|operates|provides|offers|specializes)\b|on behalf of (our|a) client|\bclient of ours\b"
                           r"|\b(we are|we're) (hiring|recruiting|partnering) (for|with) (a|an|our) client\b", re.I)


_refusals = {}
_refusal_lock = threading.Lock()


def board_request(request, timeout=30):
    """Stop further requests to a repeatedly rate-limited board for this process."""
    host = urllib.parse.urlsplit(request.full_url).hostname
    with _refusal_lock:
        if _refusals.get(host, 0) >= 2:
            raise urllib.error.HTTPError(request.full_url, 429, "Stopped for this run", {}, None)
    try:
        return urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            with _refusal_lock:
                _refusals[host] = _refusals.get(host, 0) + 1
        raise


_fh_stopped = False


def _fh(path, params=None):
    """429 (600 req/min shared rate limit) waits for Retry-After or 15 / 30 / 45 s, three times."""
    import time
    global _fh_stopped
    url = FREEHIRE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    if _fh_stopped:
        raise urllib.error.HTTPError(url, 429, "Freehire stopped for this run", {}, None)
    for i in range(4):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            if i == 3:
                _fh_stopped = True
                raise
            time.sleep(min(60, int(e.headers.get("Retry-After") or 0) or 15 * (i + 1)))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


FH_GO = re.compile(r"^https?://(www\.)?freehire\.me/api/v1/go/")


def fh_resolve(url):
    """freehire's go-link -> the employer's posting url (when the API returns a freehire.me/api/v1/go/<slug> 302
    instead of the direct ATS link). One request, redirects not followed; on any failure the go-link is returned
    unchanged (it still opens the posting in a browser)."""
    if _fh_stopped or not url or not FH_GO.match(url):
        return url
    op = urllib.request.build_opener(_NoRedirect)
    try:
        op.open(urllib.request.Request(url, headers=UA, method="HEAD"), timeout=20)
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") if 300 <= e.code < 400 else None
        if loc:
            return re.sub(r"[?&]utm_source=freehire\.me$", "", loc)
    except Exception:
        pass
    return url


def _ms_iso(ms):
    """Lever createdAt is epoch milliseconds; job files want ISO 8601 UTC."""
    if isinstance(ms, (int, float)):
        return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ms


@functools.lru_cache(maxsize=None)
def _ashby_board(board):
    return json.load(board_request(urllib.request.Request(
        f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(board)}?includeCompensation=true", headers=UA), timeout=30))


def fetch_jd(url):
    """Plain-text JD from the ATS public API, or None."""
    try:
        m = re.search(r"jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})", url)
        if m:
            d = _ashby_board(urllib.parse.unquote(m.group(1)))
            j = next((x for x in d["jobs"] if x["id"] == m.group(2)), None)
            return j and (j.get("descriptionPlain") or j.get("descriptionHtml")), j and j.get("publishedAt")
        m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([^/?]+)/jobs/(\d+)", url)
        if m:
            d = json.load(board_request(urllib.request.Request(
                f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}", headers=UA), timeout=30))
            import html as h
            return re.sub(r"<[^>]+>", "\n", h.unescape(d.get("content", ""))), d.get("first_published") or d.get("updated_at")
        m = re.search(r"jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})", url)
        if m:
            d = json.load(board_request(urllib.request.Request(
                f"https://api.lever.co/v0/postings/{m.group(1)}/{m.group(2)}", headers=UA), timeout=30))
            return d.get("descriptionPlain", "") + "\n" + "\n".join(
                l["text"] + "\n" + re.sub(r"<[^>]+>", "\n", l["content"]) for l in d.get("lists", [])), _ms_iso(d.get("createdAt"))
    except Exception as e:
        print(f"jd fetch failed {url}: {e}", file=sys.stderr)
    return None, None
