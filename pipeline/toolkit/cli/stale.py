"""Backlog hygiene: expire old queued roles and check a posting is still live before tailoring.

    python -I -X utf8 toolkit/cli/stale.py expire [--days 14] [--keep 8] [--write]
    python -I -X utf8 toolkit/cli/stale.py alive JOBFILE ... [--write]

expire: ready_to_fill roles scoring under --keep (default 8) whose posting is older than --days (default 14; age from
`posted`, else `found` when posted is blank) are listed; --write sets them to skipped ("expired"). 8+ roles stay, and so
does a file with a `keep:` field (the user asked to keep that role queued; the field says who and when).
alive: no browser. Greenhouse (boards-api job), Ashby (posting-api board list), Lever (postings API),
SmartRecruiters (postings API) and Workday / Oracle (wd_alive.py) give LIVE / GONE / ? (including ? for a Workday
403, which may be a block or rate limit). Anything else gets a plain GET of
the apply url (404 / 410 = GONE, otherwise "?": check it by hand). Run it on a job right before its tailored resume is
built; --write sets GONE files to skipped. LinkedIn and Wellfound require profile consent, including redirects.
"""
import argparse, datetime, json, os, re, subprocess, sys, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import net_guard  # noqa: E402
import jobfiles
import profile as _profile
from urllib.parse import urlsplit

UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


# plain job pages get an HTML Accept: ycombinator.com answers 404 to Accept: application/json on a live posting
PAGE = {"User-Agent": "Mozilla/5.0", "Accept": "text/html,application/xhtml+xml"}


class _ConsentHandler(urllib.request.BaseHandler):
    def http_request(self, req):
        host = (urlsplit(req.full_url).hostname or "").rstrip(".")
        if host in ("linkedin.com", "lnkd.in") or host.endswith((".linkedin.com", ".lnkd.in")):
            _profile.linkedin_consent()
        if host == "wellfound.com" or host.endswith(".wellfound.com"):
            _profile.wellfound_consent()
        if host == "dice.com" or host.endswith(".dice.com") or host == "job-search-api.svc.dhigroupinc.com":
            _profile.dice_consent()
        return req

    https_request = http_request


def get(url, headers=UA):
    try:
        op = net_guard.opener(handlers=(_ConsentHandler(),))
        with op.open(urllib.request.Request(url, headers=headers), timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:
        return "ERR %s" % str(e)[:50], b""


def fm_of(path):
    return jobfiles.frontmatter(open(path, encoding="utf-8").read())


def age_days(fm, now):
    for k in ("posted", "found"):
        v = str(fm.get(k) or "").strip().strip('"')
        if re.match(r"\d{4}-\d\d-\d\d", v):
            return (now - datetime.date.fromisoformat(v[:10])).days, k
    return None, None


def check(fm, path):
    """(portal, verdict, code)"""
    urls = [str(fm.get(k) or "") for k in ("apply_url", "url")]
    for u in urls:
        m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)(?:/jobs/|&token=)(\d+)", u)
        if m:
            st, _ = get("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s" % m.groups())
            return "greenhouse", "LIVE" if st == 200 else "GONE" if st == 404 else "?", st
        m = re.search(r"jobs\.ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", u)
        if m:
            st, body = get("https://api.ashbyhq.com/posting-api/job-board/%s" % m.group(1))
            if st != 200:
                return "ashby", "?", st
            ids = {j.get("id") for j in json.loads(body or b"{}").get("jobs", [])}
            if m.group(2) not in ids:
                return "ashby", "GONE", st
            # the API can keep listing a closed board's jobs while every page 404s, so the job page itself must answer too
            pst, _ = get("https://jobs.ashbyhq.com/%s/%s" % m.groups())
            return "ashby", "LIVE" if pst == 200 else "GONE" if pst == 404 else "?", pst
        m = re.search(r"jobs\.lever\.co/([^/?#]+)/([0-9a-f-]{36})", u)
        if m:
            st, _ = get("https://api.lever.co/v0/postings/%s/%s" % m.groups())
            return "lever", "LIVE" if st == 200 else "GONE" if st == 404 else "?", st
        m = re.search(r"jobs\.smartrecruiters\.com/([^/?#]+)/(\d+)", u)
        if m:
            st, body = get("https://api.smartrecruiters.com/v1/companies/%s/postings/%s" % m.groups())
            if st == 200:
                # an expired ad still answers 200 with "active": false (the apply link redirects to /expired)
                try:
                    active = json.loads(body or b"{}").get("active", True)
                except ValueError:
                    active = True
                return "smartrecruiters", "LIVE" if active else "GONE", st
            return "smartrecruiters", "GONE" if st == 404 else "?", st
        if re.search(r"myworkday(jobs|site)\.com|/hcmUI/CandidateExperience/", u):
            import wd_alive
            result = wd_alive.check(fm)
            return result[:3] if result else ("workday/oracle", "?", "-")
    u = next((x for x in urls if x.lower().startswith(("http://", "https://"))), None)
    if not u:
        return "linkedin", "?", "-"
    st, _ = get(u, PAGE)
    return "page", "GONE" if st in (404, 410) else "?", st


def set_skipped(path, note):
    subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(HERE, "set_status.py"), path, "skipped", note],
                   check=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["expire", "alive"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--keep", type=int, default=8, help="scores at or above this never expire")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    now = datetime.date.today()
    if a.cmd == "expire":
        n = 0
        for f in jobfiles.paths(closed=False):
            fm = fm_of(f)
            try:
                score = float(str(fm.get("score") or 0).strip('"'))
            except ValueError:
                score = 0
            if fm.get("status") != "ready_to_fill" or score >= a.keep:
                continue
            if str(fm.get("keep") or "").strip("\"' "):
                print("kept (%s)  %s" % (str(fm["keep"]).strip('"'), os.path.basename(f)))
                continue
            d, src = age_days(fm, now)
            if d is None or d <= a.days:
                continue
            n += 1
            print("%3d d (%s) score %g  %s | %s" % (d, src, score, os.path.basename(f), fm.get("company", "")))
            if a.write:
                set_skipped(f, "%s: expired, %d days since %s with no application (ready_to_fill "
                               "roles under %d expire after %d days)" % (now, d, src, a.keep, a.days))
        print("%d expired%s" % (n, "" if a.write else " (dry run; --write to skip them)"))
        return
    for f in a.files:
        f = jobfiles.find(f)
        portal, verdict, st = check(fm_of(f), f)
        print("%-4s %-15s %-5s %s" % (verdict, portal, st, os.path.basename(f)))
        if verdict == "GONE" and a.write:
            set_skipped(f, "%s: posting removed before we applied (stale.py alive: %s %s)" % (now, portal, st))


if __name__ == "__main__":
    main()
