"""Write jobs/*.md files from a scored list plus the LinkedIn discovery dumps. No browser.

    python -I -X utf8 toolkit/cli/write_jobs.py WORK SCORED.py --run "YYYY-MM-DD run 1" [--out jobs] [--dry]

WORK holds cards.json and jds.json from linkedin.search_cards / fetch_jds. SCORED.py defines
J = [dict(id=LINKEDIN_ID, company=..., title=..., ats=..., score=0-10, resume='<track>', why=..., gaps=...)].
Status follows modes/triage.md -> Triage: >=6 ready_to_fill, 3-5 found, <=2 skipped; a LinkedIn repost (job page "Reposted
N ago") scoring 6-7 is skipped unless the employer's ATS / freehire dates the original within 7 days (REPOST below). Skips existing company+title
(prints DUP; update that file instead), and any row whose employer posting (apply url) or LinkedIn id is already on
file under another title (prints DUP-POSTING). A NEAR-DUP of an applied role (submitted, interviewing, rejected) is
held as found (prints HELD-NEAR-DUP). Run scripts/posted.py backfill --cards WORK/cards.json --write after.
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import scored_io  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from applicants import fields as applicant_fields  # noqa: E402
from boards_common import fetch_jd, _fh, ckey  # noqa: E402

# Repost rule: a LinkedIn "Reposted" role is skipped unless its original posting is at most
# 7 days old (employer ATS publish time, else freehire first seen, which a repost cannot reset) or it scores 8+.
# The job page head carries the label (search cards say "Posted" even for reposts).
REPOST = re.compile(r"Reposted \d+ (?:minute|hour|day|week|month)s? ago")
REPOST_DAYS, REPOST_KEEP_SCORE = 7, 8
# Repost age cap: the 8+ exception holds only when the original posting is under REPOST_KEEP_MAX_DAYS old (or undated).
REPOST_KEEP_MAX_DAYS = 60
CROWDED_MAX, CROWDED_KEEP_SCORE = 200, 8   # LinkedIn Premium applicant count cap for 6-7 roles


def original_date(url):
    """(iso, source) of the first posting, or (None, None) when neither the ATS API nor freehire knows it."""
    if not url or "linkedin.com" in url:
        return None, None
    failed = []   # a network error must not read as "original date unknown" on a skip note
    try:
        pub = fetch_jd(url)[1]
        if pub:
            return str(pub), "ATS publish time"
    except Exception as e:
        failed.append("ATS %s" % type(e).__name__)
    try:
        hit = _fh("/jobs/find", {"url": url})["data"]
        if hit:
            fj = _fh("/jobs/" + hit["public_slug"])["data"]
            if fj.get("created_at"):
                return fj["created_at"], "freehire first seen"
    except Exception as e:
        failed.append("freehire %s" % type(e).__name__)
    if failed:
        print("original_date: lookup failed for %s (%s)" % (url, ", ".join(failed)), file=sys.stderr)
        return None, "lookup failed: " + ", ".join(failed)
    return None, None


def age_days(iso):
    try:
        t = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=datetime.timezone.utc)
        return (datetime.datetime.now(datetime.timezone.utc) - t).total_seconds() / 86400
    except (AttributeError, ValueError):
        return None

ap = argparse.ArgumentParser()
ap.add_argument("work")
ap.add_argument("scored")
ap.add_argument("--run", required=True, help="label for the Notes line, e.g. 'YYYY-MM-DD run 1'")
ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "jobs"))
ap.add_argument("--window", default="past 24h")
ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

d = json.load(open(os.path.join(a.work, "jds.json"), encoding="utf-8"))
cards = json.load(open(os.path.join(a.work, "cards.json"), encoding="utf-8"))
# a triage subagent wrote SCORED after reading raw postings: read it as data, never run it (#4)
try:
    J = scored_io.load(a.scored, "J")
except (scored_io.ScoredFileError, OSError) as e:
    print("ERROR: %s" % e, file=sys.stderr)
    sys.exit(2)
now = datetime.datetime.now().astimezone()
LI = "https://www.linkedin.com/jobs/view/{}/"
slug = lambda s: re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())


def apply_href(jid):
    for x in d[jid].get('ap', []):
        h = x.get('href') or ''
        if 'safety/go' in h:
            u = urllib.parse.parse_qs(urllib.parse.urlparse(h).query).get('url', [''])[0]
            if 'ashbyhq' in u or 'lever.co' in u:
                u = re.sub(r'[?&](utm_source|src|lever-source|gh_src|source)=.*$', '', u)
            return u
    return LI.format(jid)


def loc(jid):
    for l in cards.get(jid, {}).get('lines', []):
        if re.search(r'\((Remote|Hybrid|On-site)\)|, [A-Z]{2}$|United States', l):
            return l
    return ''


APPLIED_STATUS = {"submitted", "interviewing", "rejected"}

existing = []
for p in glob.glob(os.path.join(a.out, '**', '*.md'), recursive=True):  # closed/ too: never re-create a finished role
    with open(p, encoding='utf-8') as f:
        fm = jobfiles.frontmatter(f.read())
    if 'company' in fm and 'title' in fm:
        existing.append((fm['company'], fm['title'], os.path.basename(p), fm.get('apply_url', '').strip(),
                         fm.get('url', '').strip(), fm.get('status', '').strip().lower(),
                         fm.get('applied', '').strip(), fm.get('linkedin_id', '').strip()))


def posting_key(u):
    """The employer posting a url names, without tracking parameters (gh_src, utm_*, source=LinkedIn): two urls with
    different keys are different requisitions even when company + title match."""
    u = (u or '').strip().lower()
    if not u:
        return ''
    u = re.sub(r'^https?://(www\.)?', '', u)
    # a fragment is not part of the posting ('/job/<id>#apply'), unless the site routes by it ('careers/#/jobs/00001')
    u, _, frag = u.partition('#')
    if frag.startswith('/'):
        u = u.split('?')[0].rstrip('/') + frag + ('?' + u.split('?', 1)[1] if '?' in u else '')
    path, has_q, q = u.partition('?')
    # a LinkedIn url by its host only: '?utm_source=linkedin.com' on an ATS url must not blank the key
    lhost = path.split('/')[0].split(':')[0].rstrip('.')
    if lhost == 'linkedin.com' or lhost.endswith('.linkedin.com') or lhost == 'lnkd.in':
        return ''
    tracking = {
        'gh_src', 'source', 'src', 'ref', 'referrer',
        'lever-source', 'lever-origin', 'iis', 'iisn',
        'trk', 'refid', 'trackingid',
    }
    keep_names = {
        'pid', 'jobid', 'gh_jid', 'id',
        'job', 'jid', 'req', 'reqid', 'requisition', 'posting', 'jobreq', 'opportunityid',
        # posting-id query params across ATS vendors (Greenhouse embed token=, ADP r=, Paychex r_id=, jobcode=, showjob=)
        'token', 'r', 'r_id', 'jobcode', 'showjob', 'tj_id', 'rx_jobid', 'rpid',
    }
    clean_parts, keep = [], []
    for kv in (q.split('&') if q else ()):
        if not kv:
            continue
        k, eq, val = kv.partition('=')
        if k in tracking or k.startswith(('utm_', 'lever-')):
            continue
        clean_parts.append(kv)
        if eq and val and k in keep_names:
            keep.append(kv)
    q_clean = '&'.join(clean_parts)
    keep = sorted(dict.fromkeys(keep))
    host = path.split('/')[0]
    # Greenhouse job ids are global: boards. / job-boards.greenhouse.io and a company page's ?gh_jid= are one posting
    gh = re.search(r'(?:^|&)gh_jid=(\d+)', q_clean) or \
        (re.search(r'(?:^|&)token=(\d+)', q_clean) if 'greenhouse.io' in host else None)
    if gh:
        return 'gh#' + gh.group(1)
    # Ashby job ids are global too: a company page's ?ashby_jid= and jobs.ashbyhq.com/<board>/<id> are one posting
    ab = re.search(r'(?:^|&)ashby_jid=([0-9a-f-]{36})', q_clean) or \
        (re.match(r'jobs\.ashbyhq\.com/[^/]+/([0-9a-f-]{36})(?:/|$)', path) if 'ashbyhq' in host else None)
    if ab:
        return 'ashby#' + ab.group(1)
    # a long numeric posting id names the posting whatever the url shape (careers/apply?pid=N vs careers/job/N):
    # only the path and the kept id params supply it (unknown numeric params like trid= / cid= / fbclid= do not)
    search_str = path + ('?' + '&'.join(keep) if keep else '')
    ids = sorted(re.findall(r'(?<![0-9a-f])\d{7,}(?![0-9a-f])', search_str), key=len)
    if ids and 'greenhouse.io' in host:
        return 'gh#' + ids[-1]
    if ids and 'ashbyhq' not in host:
        return host + '#' + ids[-1]
    # JazzHR: <co>.applytojob.com/apply/<token>/<title slug>; the token is the posting, the slug follows the title
    jz = re.match(r'([^/]+\.applytojob\.com/apply/[a-z0-9]+)(?:/|$)', path)
    if jz:
        return jz.group(1)
    if 'myworkdayjobs' in host:   # /en-US/ or no locale: the same Workday posting
        path = re.sub(r'^([^/]+)/[a-z]{2}-[a-z]{2}/', r'\1/', path)
    return re.sub(r'/(apply|application)/?$', '', path.rstrip('/')) + ('?' + '&'.join(keep) if keep else '')


def has_posting_id(key):
    """True when a posting_key carries a positive posting identity (not a bare careers path)."""
    if not key:
        return False
    if re.match(r'^(?:gh#\d+|ashby#[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[^/#?]+#\d+)$', key, re.I):
        return True
    path, _, q = key.partition('?')
    if q and re.search(r'(?:^|&)(?:pid|jobid|gh_jid|id|job|jid|req|reqid|requisition|posting|jobreq|opportunityid|token|r|r_id|jobcode|showjob|tj_id|rx_jobid|rpid)=[^&]+', q, re.I):
        return True
    if '/' not in path:
        return False
    last = path.rstrip('/').rsplit('/', 1)[-1]
    if re.fullmatch(r'\d{5,}', last):
        return True
    if re.search(r'(?:^|[^0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?:$|[^0-9a-f])', last, re.I):
        return True
    if re.search(r'(?:(?:^|[_-])(?:jr|req|ref|rc|r)[_-]?\d{3,}(?:-\d+)*[a-z]?(?:-\d+)?|_\d{5,}[a-z]{0,2}(?:-\d+)?)$', last, re.I):
        return True
    # an opaque ATS token as the last segment (Jobvite /job/<token>, JazzHR /apply/job/<token>, Workable /j/<hex>,
    # Gem): 6+ letters and digits, both present, no hyphen, so a title slug never counts
    if re.fullmatch(r'(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{6,64}', last, re.I) and \
            not re.fullmatch(r'[a-z]+(?:19|20)\d\d', last):   # 'grad2026', 'fy2026' are landing pages
        return True
    # a numeric id right after a jobs segment, wherever it sits (iCIMS /jobs/<id>/job, Dayforce .../jobs/<id>), not a
    # year (/jobs/2026)
    if re.search(r'/(?:jobs?|j|openings?|postings?|requisitions?)/(?!(?:19|20)\d\d(?:/|$))\d{3,}(?:/|$)', path, re.I):
        return True
    return False


def posting_dup(key, files):
    """The first file on record whose apply_url or url names the same employer posting, whatever its title.
    Requires a positive posting identity so a bare careers path never causes cross-title DUP-POSTING."""
    if not has_posting_id(key):
        return None
    for p in files:
        if key in (posting_key(p[3]), posting_key(p[4])):
            return p
    return None


def linkedin_id_of(u):
    """LinkedIn job id from a linkedin.com job url (numeric or slug-id view path, or currentJobId), else ''."""
    u = (u or '').strip()
    m = re.search(r'linkedin\.com/jobs/view/(?:[^/?#\s]+-)?(\d+)(?:/|\?|#|$)', u, re.I) or \
        re.search(r'linkedin\.com/jobs/[^\s]*?[?&]currentJobId=(\d+)', u, re.I)
    return m.group(1) if m else ''


def linkedin_dup(lid, files):
    """The first file on record whose linkedin_id:, apply_url:, or url: matches this LinkedIn job id."""
    lid = str(lid or '').strip()
    if not lid:
        return None
    for p in files:
        if lid in (p[7], linkedin_id_of(p[3]), linkedin_id_of(p[4])):
            return p
    return None

def skip_reason(j):
    """Why a scored row cannot be written as is (#5), else ''. Its values go into the front matter, so the score,
    resume, ats and apply url must be what they claim to be."""
    if valid_score(j.get('score')) is None:
        return 'bad score %r' % (j.get('score'),)
    if not valid_resume(j.get('resume')):
        return 'bad resume %r' % (j.get('resume'),)
    if not valid_ats(j.get('ats')):
        return 'bad ats %r' % (j.get('ats'),)
    if str(j.get('id')) not in d:
        return 'id %r not in jds.json' % (j.get('id'),)
    if not valid_http_url(apply_href(str(j['id']))):
        return 'bad apply url %r' % (apply_href(str(j['id'])),)
    return ''


valid_score, valid_resume, valid_ats, valid_http_url = (jobfiles.valid_score, jobfiles.valid_resume, jobfiles.valid_ats,
                                                        jobfiles.valid_http_url)
skipped_invalid = 0
for j in J:
    why_not = skip_reason(j)
    if why_not:
        skipped_invalid += 1
        print('SKIP', j.get('id'), '|', jobfiles.clean_val(j.get('company'))[:60], '|', why_not[:120])
        continue
    # every posting / triage field that lands in the front matter or a one-line note is one clean line (#5)
    j = dict(j, id=str(j['id']), company=jobfiles.clean_val(j.get('company')), title=jobfiles.clean_val(j.get('title')),
             resume=jobfiles.clean_val(j['resume']), ats=jobfiles.clean_val(j['ats']))
    v = d[j['id']]
    jd = re.sub(r'^About the job\s*', '', v.get('jd', '').replace('\r', '')).strip()
    fn = os.path.join(a.out, "%s-%s-%s.md" % (now.date().isoformat(), slug(j['company']), slug(j['title'])[:60].strip('-')))
    status = 'ready_to_fill' if j['score'] >= 6 else ('skipped' if j['score'] <= 2 else 'found')
    url = valid_http_url(apply_href(j['id']))
    nk = posting_key(url)
    pd = posting_dup(nk, existing)
    if pd:
        print('DUP-POSTING', j['company'], '|', j['title'], '->', pd[2], '(same employer posting %s)' % nk); continue
    ld = linkedin_dup(j['id'], existing)
    if ld:
        print('DUP-POSTING', j['company'], '|', j['title'], '->', ld[2], '(same LinkedIn id %s)' % j['id']); continue
    same = [p for p in existing if ckey(p[0]) == ckey(j['company']) and norm(p[1]) == norm(j['title'])]
    # a duplicate is the same posting; a same-title file with a different employer posting is a new requisition
    dup = [p for p in same if not (nk and posting_key(p[3]) and posting_key(p[3]) != nk)]
    if dup:
        print('DUP', j['company'], '|', j['title'], '->', dup[0][2]); continue
    sametitle = ('\nSame company and title as %s, but a different posting (%s); check it is not a repost of that role.'
                 % (', '.join(p[2] for p in same), url)) if same else ''
    if same:
        print('NEW POSTING, same title as', ', '.join(p[2] for p in same), '|', j['company'], '|', j['title'])
        fn = fn[:-3] + '-' + (re.sub(r'\D', '', nk)[-8:] or re.sub(r'[^A-Za-z0-9_-]', '', str(j['id']))) + '.md'
    nd = jobfiles.near_dups(j['company'], j['title'], [p[:3] for p in existing], ckey)
    neardup = ('\nPossible duplicate (title differs by one word): %s. Check it before filling; skip if it is the same role.' % ', '.join(nd)) if nd else ''
    if nd:
        print('NEAR-DUP?', j['company'], '|', j['title'], '->', ', '.join(nd))
    # Same company + title at two locations in one batch: name the second by its location instead of colliding
    if (jobfiles.find(os.path.basename(fn), root=a.out) != os.path.basename(fn)
            or any(p[2] == os.path.basename(fn) for p in existing)):   # any folder under --out
        fn = fn[:-3] + '-' + slug(j.get('location') or j['id'])[:30].strip('-') + '.md'
    if not jobfiles.under_dir(fn, a.out):   # a posting id or slug never steers the file out of --out (#6)
        print('SKIP', j['id'], '|', j['company'], '| file name leaves --out:', os.path.basename(fn)); continue
    if os.path.exists(fn):
        print('EXISTS', fn); continue
    repost = ""
    m = REPOST.search(v.get('head') or '')
    if m and j['score'] >= 6:
        orig, src = original_date(url)
        age = age_days(orig) if orig else None
        what = f"original {orig[:10]} ({src}, {age:.0f} days)" if age is not None else \
            "original date unknown" + (f" ({src}; re-check before trusting this skip)" if src else "")
        if age is not None and age <= REPOST_DAYS:
            repost = f"\nLinkedIn '{m.group(0)}', {what}: fresh, kept."
        elif j['score'] >= REPOST_KEEP_SCORE and (age is None or age < REPOST_KEEP_MAX_DAYS):
            repost = f"\nLinkedIn '{m.group(0)}', {what}: kept (score {j['score']} >= {REPOST_KEEP_SCORE})."
        elif j['score'] >= REPOST_KEEP_SCORE:
            status = 'skipped'
            repost = (f"\nLinkedIn '{m.group(0)}', {what}: skipped by the repost age cap (the 8+ "
                      f"exception needs an original posting under {REPOST_KEEP_MAX_DAYS} days).")
        else:
            status = 'skipped'
            repost = (f"\nLinkedIn '{m.group(0)}', {what}: skipped by the repost rule (a repost needs "
                      f"an original posting within {REPOST_DAYS} days or a score of {REPOST_KEEP_SCORE}+).")
    af = applicant_fields(v.get('head'), v.get('seen_at', ''), v.get('premium'))
    # Crowding rule: above CROWDED_MAX applications (LinkedIn Premium's exact count), a 6-7 role is skipped;
    # 8+ stays, flagged, last in its tier.
    pa = af.get('applicants_premium')
    if pa is not None and pa > CROWDED_MAX and status == 'ready_to_fill':
        if j['score'] >= CROWDED_KEEP_SCORE:
            repost += f"\nCrowded: LinkedIn Premium shows {pa} applications (> {CROWDED_MAX}); kept (score {j['score']} >= {CROWDED_KEEP_SCORE}) but fill it last in its tier."
        else:
            status = 'skipped'
            repost += (f"\nCrowded: LinkedIn Premium shows {pa} applications (> {CROWDED_MAX}): skipped by the crowding rule "
                       f"(6-7 roles above {CROWDED_MAX} are skipped).")
    applied_nd = [p for p in existing if p[2] in nd and p[5] in APPLIED_STATUS] if nd else []
    if applied_nd and status == 'ready_to_fill':
        ref = max(applied_nd, key=lambda p: (p[6], p[2]))
        status = 'found'
        neardup = ('\nPossible duplicate of %s (applied %s): check the requisition before filling; '
                   'set ready_to_fill only if it is a different role.' % (ref[2], ref[6] or 'unknown'))
        print('HELD-NEAR-DUP', j['company'], '|', j['title'], '->', ref[2])
    al = "".join(f"\n{k}: {jobfiles._val(x)}" for k, x in af.items())
    hold = ""
    if jobfiles.bars_ai(jd):
        status = "ready_for_review"
        hold = "\nhold: " + json.dumps(jobfiles.AI_HOLD)
    fm = jobfiles.fm_val
    body = f"""---
company: {fm(j['company'])}
title: {fm(j['title'], quote=True)}
url: {fm(LI.format(j['id']))}
apply_url: {fm(url)}
linkedin_id: {fm(j['id'])}
ats: {fm(j['ats'])}
location: {fm(loc(j['id']), quote=True)}
found: {fm(now.isoformat(timespec="seconds"))}
posted:{al}
score: {fm(j['score'])}
resume: {fm(j['resume'])}
status: {fm(status)}{hold}
---

## Why it matched
{jobfiles.demote_jd(str(j['why']))}

## Gaps
{jobfiles.demote_jd(str(j['gaps']))}

## Open questions

## Notes
Found via LinkedIn search ({a.window}, {a.run}). LinkedIn job id {j['id']}.{repost}{neardup}{sametitle}

## Job description
{jobfiles.demote_jd(jd)}
"""
    if not a.dry:
        open(fn, 'w', encoding='utf-8', newline='\n').write(body)
        # every file goes where jobfiles.folder() puts it: skipped to closed/never-applied/, found < 6 to parked/.
        # Only when --out is the real jobs/: place() moves into jobfiles.JOBS, never into a test --out
        if os.path.normcase(os.path.dirname(os.path.abspath(fn))) == os.path.normcase(os.path.abspath(jobfiles.JOBS)):
            fn = jobfiles.place(fn)
    existing.append((j['company'], j['title'], os.path.basename(fn), url, LI.format(j['id']),
                     status, '', str(j['id']).strip()))
    print(status, j['score'], os.path.basename(fn), url[:70], "REPOST" + repost[:90] if repost else "")
if skipped_invalid:
    print("SKIPPED %d invalid row(s)" % skipped_invalid)
