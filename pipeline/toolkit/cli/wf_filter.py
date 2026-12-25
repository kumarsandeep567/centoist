"""Wellfound-only filter for toolkit/run/wellfound_search.py.

Wellfound sends one profile resume to every application, so it is best used for small firms that post nowhere else;
larger companies and roles already on a Greenhouse / Ashby / Lever board are reached directly via watch_boards,
freehire, or LinkedIn.

reason(row, watched) -> "" (keep) or why the row is dropped:
  big        company size 501+ (SIZE_501_1000, SIZE_1001_5000, SIZE_5000_PLUS)
  watched    the company's Greenhouse / Ashby / Lever board is on the watch_boards watchlist and lists this title
             (a board that fails to load, or lacks the title, keeps the row)
  imported   Wellfound imported the listing from Greenhouse / Ashby / Lever (atsSource), the ATSs watch_boards polls
             (a Workable / other import is not reached by watch_boards, so it is kept);
             "imported:<k>" when the board below is found too
  board:<k>  the same title is open on the company's Greenhouse / Ashby / Lever board under a guessed token (a title
             match, so another firm's board with the same name does not drop the row); <k> = "ats:token", for
             discover_boards.py add --via wellfound (then verify --write), so watch_boards polls it from then on and reports
             the dropped role itself (it reports postings from the last 48 h that have no job file)
A company we have job files on is NOT dropped for that alone: a Wellfound-only firm can have prior files too.
"""
import json
import re
import urllib.parse
import urllib.request

from boards_common import UA, ckey, norm

BIG = {"SIZE_501_1000", "SIZE_1001_5000", "SIZE_5000_PLUS"}
API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
}


def watched_companies(min_score=0):
    """{ckey(company): [watched board keys "ats:token"]}."""
    import watch_boards as wb
    out = {}
    for k, v in wb.watchlist(min_score).items():
        out.setdefault(ckey(v["company"]), []).append(k)
    return out


def tokens(company):
    """Board tokens a company is likely to use, longest name first: 'Example' -> example;
    'Acme Labs, Inc.' -> acmelabsinc, acme-labs-inc, acmelabs, acme-labs, acme."""
    name = re.sub(r"\s*\([^)]*\)", "", company or "").strip()
    stages = [name]
    for _ in range(3):  # 'Acme Labs, Inc.' -> 'Acme Labs' -> 'Acme'
        nxt = re.sub(r"(?i)[,.]?\s*\b(inc|llc|ltd|corp|corporation|co|company|technologies|technology|labs?|ai|hq)\b\.?$",
                     "", stages[-1]).strip()
        if not nxt or nxt == stages[-1]:
            break
        stages.append(nxt)
    out = []
    for st in stages:
        w = re.findall(r"[a-z0-9]+", st.lower())
        for t in ("".join(w), "-".join(w)):
            if t and t not in out:
                out.append(t)
    return out


def _has_title(ats, tok, title, get):
    try:
        d = get(API[ats].format(urllib.parse.quote(tok)))
    except Exception:
        return False
    jobs = d if isinstance(d, list) else (d or {}).get("jobs") or []
    want = norm(title)
    return any(norm(j.get("title") or j.get("text") or "") == want for j in jobs)


def _get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=10))


def own_board(company, title, get=_get):
    for tok in tokens(company):
        for ats in API:
            if _has_title(ats, tok, title, get):
                return f"{ats}:{tok}"
    return ""


def reason(row, watched, get=_get):
    """watched: watched_companies() ({ckey: [board keys]}); a plain set of ckeys (no boards known) drops every row of
    those companies as before."""
    if (row.get("company_size") or "") in BIG:
        return "big"
    ck = ckey(row.get("company"))
    if ck in watched:
        boards = watched.get(ck) if isinstance(watched, dict) else None
        # only drop when the title is on the watched board (watch_boards will report it); a watched company's
        # Wellfound-only role, or a board that fails to load, keeps the row
        if boards is None or any(_has_title(*bk.split(":", 1), row.get("title"), get) for bk in boards
                                 if bk.split(":", 1)[0] in API):
            return "watched"
    b = own_board(row.get("company"), row.get("title"), get)
    if re.search(r"greenhouse|ashby|lever", row.get("ats_source") or "", re.I):
        return "imported" + (":" + b if b else "")
    return "board:" + b if b else ""
