"""Write jobs/*.md from chosen rows of a vc_boards.py dump (Sequoia / a16z / freehire / Simplify / YC) or watch_boards.py. No browser.

    python -I -X utf8 toolkit/cli/write_board_jobs.py WORK/vc.json SCORED.py --run "YYYY-MM-DD run 1" [--dry]

SCORED.py defines B = [dict(i=ROW_INDEX_IN_VC_JSON, score=0-10, resume='<track>', why=..., gaps=...,
ats=optional override, location=optional override)]. Status follows modes/triage.md -> Triage: >=6 ready_to_fill,
3-5 found, <=2 skipped. Skips an existing company + title in jobs/ or jobs/closed/ (prints DUP), and a row whose
apply_url names a posting already on file (url / apply_url, boards_common.posting_key or a shared url id; prints DUP-URL).
Refuses a row whose company is a host / board label ("FIX COMPANY": set the employer name and rerun). Staffing rows
with a job_nbr are one vendor with many placements: deduped by url only, job_nbr in the file name.
posted = the ATS publish time when vc_boards.py found one, else the board's date; a midnight-UTC date is marked
"(date only)", because the board gave no time of day.
"""
import argparse
import datetime
import glob
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import scored_io  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boards_common import ckey, posting_key, url_ids  # noqa: E402

PIPE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = {"freehire": "freehire first seen", "a16z": "a16z board", "sequoia": "Sequoia board",
       "simplify": "Simplify new-grad list added", "yc": "YC job board",
       "watch": "company board (watch_boards.py)", "dice": "Dice first active",
       "amazon.jobs": "amazon.jobs posted_date", "wellfound": "Wellfound liveStartAt"}

ap = argparse.ArgumentParser()
ap.add_argument("vc")
ap.add_argument("scored")
ap.add_argument("--run", required=True, help="label for the Notes line, e.g. 'YYYY-MM-DD run 1'")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

rows = json.load(open(a.vc, encoding="utf-8"))
# a triage subagent wrote SCORED after reading raw postings: read it as data, never run it (#4)
try:
    B = scored_io.load(a.scored, "B")
except (scored_io.ScoredFileError, OSError) as e:
    print("ERROR: %s" % e, file=sys.stderr)
    sys.exit(2)
now = datetime.datetime.now().astimezone()
slug = lambda s: re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())

existing = []
# url dedup too: company + title alone lets a row for the same apply_url through under an alternate company name
url_seen, id_seen = {}, {}


def note_urls(urls, base):
    for u in urls:
        k = posting_key(u)
        if k:
            url_seen.setdefault(k, base)
            for i in url_ids(u):
                id_seen.setdefault(i, base)


def url_dup(urls):
    for u in urls:
        k = posting_key(u)
        if k and k in url_seen:
            return url_seen[k]
        for i in (url_ids(u) if k else ()):
            if i in id_seen:
                return id_seen[i]
    return None


for p in glob.glob(os.path.join(PIPE, "jobs", "**", "*.md"), recursive=True):
    # the front matter reader, not line regexes over the whole file: a quoted value reads back as itself and a
    # "company:" line inside a job description is never taken for the file's own (#5)
    fm = jobfiles.frontmatter(open(p, encoding="utf-8").read())
    if fm.get("company") and fm.get("title"):
        existing.append((fm["company"], fm["title"], os.path.basename(p)))
    note_urls([u for u in (fm.get("url"), fm.get("apply_url")) if jobfiles.valid_http_url(u)], os.path.basename(p))

# a host or board label in the company field ("example.wd1.myworkdayjobs.com/careers", "jobs.example.com",
# "example.fa.ocs.oraclecloud.com/CX"), not the employer; real names with a dot pass ("Example.ai", "Example.com LLC")
HOSTLIKE = re.compile(r"^\S+\.\S+/|\.jobs$|^\S+\.\S+\.(?:com|net|org|io|ai|co|us|jobs|sap|edu|gov)$"
                      r"|^(?:www|careers?|jobs|opportunities)[.-]\S*\.(?:com|net|org|io|ai|co|us|jobs)$"
                      r"|myworkdayjobs|oraclecloud|taleo\.net|icims\.com|successfactors|ultipro|catsone|gr8people|workgr8"
                      r"|jobs\.hr\.cloud\.sap", re.I)


def text(jd):
    jd = re.sub(r'<\s*(br|/p|/li|/h\d|/div)\s*/?>', '\n', jd or '', flags=re.I)
    jd = re.sub(r'<li[^>]*>', '- ', jd, flags=re.I)
    jd = html.unescape(re.sub(r'<[^>]+>', '', jd))
    return re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+', ' ', jd)).strip()


def skip_reason(b):
    """Why a scored board row cannot be written as is (#5), else ''. Board rows come straight from ATS / board APIs and
    scored rows from a subagent that read them; their values go into the front matter."""
    if b["i"] >= len(rows) or not isinstance(rows[b["i"]], dict):
        return "no row %d in the dump" % b["i"]
    r = rows[b["i"]]
    if not jobfiles.valid_http_url(r.get("apply_url")):
        return "bad apply_url %r" % (r.get("apply_url"),)
    if jobfiles.valid_score(b.get("score")) is None:
        return "bad score %r" % (b.get("score"),)
    if not jobfiles.valid_resume(b.get("resume")):
        return "bad resume %r" % (b.get("resume"),)
    if not jobfiles.valid_ats(b.get("ats") or r.get("ats")):
        return "bad ats %r" % (b.get("ats") or r.get("ats"),)
    return ""


cv = jobfiles.clean_val
skipped_invalid = 0
for b in B:
    why_not = skip_reason(b)
    if why_not:
        skipped_invalid += 1
        print(f"SKIP row {b['i']}: {why_not[:120]}")
        continue
    # every posting field that lands in the front matter or a one-line note is one clean line (#5)
    r = rows[b["i"]]
    r = dict(r, apply_url=jobfiles.valid_http_url(r["apply_url"]), url=jobfiles.valid_http_url(r.get("url")) or "",
             source=cv(r.get("source")), ats=cv(r.get("ats")), salary=cv(r.get("salary")), client=cv(r.get("client")),
             job_nbr=cv(r.get("job_nbr")))
    b = dict(b, resume=cv(b["resume"]), ats=cv(b.get("ats")))
    company, title = cv(r.get("company")), cv(r.get("title"))
    if HOSTLIKE.search(company):
        print(f"FIX COMPANY: row {b['i']} {company!r} | {title} | {r.get('apply_url')} (set the employer name and rerun)")
        continue
    placement = bool(r.get("job_nbr"))  # staffing vendor: one vendor, many clients
    nbr = ("-" + slug(str(r["job_nbr"]))) if placement else ""
    fn = os.path.join(PIPE, "jobs", f"{now.date().isoformat()}-{slug(company)}-{slug(title)[:60].strip('-')}{nbr}.md")
    hit = url_dup([r.get("apply_url") or "", r.get("url") or ""])
    if hit:
        print("DUP-URL", company, "|", title, "->", hit); continue
    dup = [] if placement else [p for p in existing if ckey(p[0]) == ckey(company) and norm(p[1]) == norm(title)]
    if dup:
        print("DUP", company, "|", title, "->", dup[0][2]); continue
    nd = [] if placement else jobfiles.near_dups(company, title, existing, ckey)
    neardup = ("\nPossible duplicate (title differs by one word): %s. Check it before filling; skip if it is the same role." % ", ".join(nd)) if nd else ""
    if nd:
        print("NEAR-DUP?", company, "|", title, "->", ", ".join(nd))
    # A same-named file already on disk (a 60-char slug collision, or one in closed/): name this one by its location
    # instead of overwriting it, as write_jobs.py does
    if jobfiles.find(os.path.basename(fn), root=os.path.join(PIPE, "jobs")) != os.path.basename(fn):   # any folder: jobs/, parked/, closed/**
        locs0 = b.get("location") or r.get("locations") or ""
        locs0 = locs0[0] if isinstance(locs0, list) and locs0 else locs0
        fn = fn[:-3] + "-" + (slug(str(locs0 or "")) or str(int(b["i"])))[:30].strip("-") + ".md"
    if not jobfiles.under_dir(fn, os.path.join(PIPE, "jobs")):   # never a file outside jobs/ (#6)
        print("SKIP row %s: file name leaves jobs/: %s" % (b["i"], os.path.basename(fn))); continue
    if os.path.exists(fn):
        print("EXISTS", fn); continue
    # same company + title twice in one batch: the second is a DUP of the first (it used to overwrite it)
    existing.append((company, title, os.path.basename(fn)))
    note_urls([r.get("apply_url") or "", r.get("url") or ""], os.path.basename(fn))
    status = 'ready_to_fill' if b['score'] >= 6 else ('skipped' if b['score'] <= 2 else 'found')
    pub = cv(r.get("ats_published") or r.get("posted") or "")
    src = SRC.get(r["source"], r["source"])
    if re.search(r'T00:00:00(\.0+)?(Z|\+00:00)?$', pub) or len(pub) <= 10:
        raw = f"{src} {pub[:10]} (date only)"
    elif r.get("ats_published"):
        raw = f"{r['ats']} publish time via {r['source']}"
    else:
        raw = f"{src} {pub}"
    locs = r.get("locations") or ""
    loc = b.get("location") or ("; ".join(map(str, locs)) if isinstance(locs, list) else locs)
    loc = cv("; ".join(loc) if isinstance(loc, list) else loc)
    salary = f" Salary: {r['salary']}." if r.get("salary") else ""
    salary += (f" Client: {r['client']}." if r.get("client") else "") + (f" Job Nbr: {r['job_nbr']}." if r.get("job_nbr") else "")
    hold = ""
    if jobfiles.bars_ai(text(r.get('jd'))):
        status = "ready_for_review"
        hold = "\nhold: " + json.dumps(jobfiles.AI_HOLD)
    fm = jobfiles.fm_val
    body = f"""---
company: {fm(company)}
title: {fm(title, quote=True)}
url: {fm(r['apply_url'])}
apply_url: {fm(r['apply_url'])}
ats: {fm(b.get('ats') or r['ats'])}
location: {fm(loc, quote=True)}
found: {fm(now.isoformat(timespec="seconds"))}
posted: {fm(pub)}
posted_raw: {fm(raw, quote=True)}
score: {fm(b['score'])}
resume: {fm(b['resume'])}
status: {fm(status)}{hold}
---

## Why it matched
{jobfiles.demote_jd(str(b['why']))}

## Gaps
{jobfiles.demote_jd(str(b['gaps']))}

## Open questions

## Notes
Found via {r['source']} ({ {'watch': 'toolkit/cli/watch_boards.py', 'wellfound': 'toolkit/run/wellfound_search.py'}.get(r['source'], 'toolkit/cli/vc_boards.py') }, {a.run}).{salary}{neardup}

## Job description
{jobfiles.demote_jd(text(r.get('jd')))}
"""
    if not a.dry:
        os.makedirs(os.path.dirname(os.path.abspath(fn)), exist_ok=True)
        open(fn, "w", encoding="utf-8", newline="\n").write(body)
        # every file goes where jobfiles.folder() puts it: skipped to closed/never-applied/, found < 6 to parked/
        if os.path.normcase(os.path.dirname(os.path.abspath(fn))) == os.path.normcase(os.path.abspath(jobfiles.JOBS)):
            fn = jobfiles.place(fn)
    print(status, b['score'], os.path.relpath(fn, os.path.join(PIPE, "jobs")))
if skipped_invalid:
    print("SKIPPED %d invalid row(s)" % skipped_invalid)
