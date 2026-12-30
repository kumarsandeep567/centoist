"""Which queued sign-in postings (Workday, Oracle HCM) are still live? No browser, no account.

    python -I -X utf8 toolkit/cli/wd_alive.py [JOBFILE ...] [--write]

Default: every jobs/*.md with status ready_to_fill / ready_for_review whose url or apply_url is
- a Workday posting ({tenant}.wdN.myworkdayjobs.com/... or wdN.myworkdaysite.com/recruiting/{tenant}/...), checked
  through the public CXS job API (https://{tenant}.wdN.myworkdayjobs.com/wday/cxs/{tenant}/{site}/job/...):
  200 = LIVE, 404 / 410 = GONE, 403 = ? (possibly blocked, confirm one posting with run/wd_check.py).
- an Oracle Cloud HCM posting ({host}/hcmUI/CandidateExperience/{lang}/sites/{site}/job/{id}), checked through
  recruitingCEJobRequisitionDetails (finder ById): one item = LIVE, none = GONE. Oracle also gives the posting's
  ExternalPostedEndDate, printed as "closes <date>".
Run it before asking the user to create an account or request an emailed code. --write sets GONE files to skipped
with set_status.py.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wd_http import wd_request  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(os.path.dirname(HERE))
UA = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}


def front(path):
    t = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---", t, re.S)
    out = {}
    for line in (m.group(1).split("\n") if m else []):   # \n only, as in jobfiles.frontmatter (#5)
        k, _, v = line.partition(":")
        out[k.strip()] = v.strip().strip('"')
    return out


def workday_parts(url):
    """(tenant, wdN, site, job path) of a Workday posting url, else None."""
    u = url.split("?")[0].rstrip("/")
    # strip trailing /apply paths (.../job/<slug>/apply, .../apply/autofillWithResume) which return 406 on CXS
    u = re.sub(r"/apply(?:/.*)?$", "", u)
    m = re.match(r"https://([^./]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/(job/.+)$", u)
    if m:
        return m.groups()
    m = re.match(r"https://(wd\d+)\.myworkdaysite\.com/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/([^/]+)/([^/]+)/(job/.+)$", u)
    if m:
        wd, t, site, path = m.groups()
        return t, wd, site, path
    return None


def workday_api(url):
    p = workday_parts(url)
    if p:
        t, wd, site, path = p
        return "https://%s.%s.myworkdayjobs.com/wday/cxs/%s/%s/%s" % (t, wd, t, site, path)
    return None


def site_flag(fm):
    """A note when the posting's career site looks restricted or internal (e.g. redeployment or restricted portals),
    else ''. Workday urls are judged by their site segment."""
    u = str(fm.get("apply_url") or fm.get("url") or "")
    p = workday_parts(u)
    site = p[2] if p else "/".join((u.split(".com/", 1) + [""])[1].split("/")[:2])
    if re.search(r"redeploy|internal|employee|restricted|alumni|rif\b|campus_only", site, re.I):
        return "SITE LOOKS NON-PUBLIC (%s): find the public posting before asking for an account" % site
    return ""


def oracle_api(url):
    m = re.match(r"https://([^/]+)/hcmUI/CandidateExperience/[^/]+/sites/([^/]+)/job/(\d+)", url)
    if not m:
        return None
    host, site, jid = m.groups()
    finder = 'ById;Id="%s",siteNumber=%s' % (jid, site)
    return "https://%s/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=%s" % (
        host, urllib.parse.quote(finder, safe=";=,"))


def get(api):
    try:
        if "myworkdayjobs.com" in api:
            return wd_request(api)
        with net_guard.urlopen(urllib.request.Request(api, headers=UA), timeout=20) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception as e:  # network
        return "ERR %s" % str(e)[:60], b""


def check(fm):
    """(portal, verdict, code, note)"""
    for k in ("apply_url", "url"):
        u = fm.get(k) or ""
        api = workday_api(u)
        if api:
            st, _ = get(api)
            if st == 403:
                return "workday", "?", st, "403 may be a block or rate limit. Confirm one posting with run/wd_check.py."
            return "workday", ("LIVE" if st == 200 else "GONE" if st in (404, 410) else "?"), st, ""
        api = oracle_api(u)
        if api:
            st, body = get(api)
            if st != 200:
                return "oracle", "?", st, ""
            items = json.loads(body or b"{}").get("items", [])
            if not items:
                return "oracle", "GONE", st, "no requisition"
            end = items[0].get("ExternalPostedEndDate")
            note = ""
            if end:
                e = datetime.datetime.fromisoformat(end.replace("Z", "+00:00"))
                left = e - datetime.datetime.now(datetime.timezone.utc)
                note = "closes %s (%s)" % (e.astimezone().strftime("%a %b %d %H:%M"),
                                          "%.0f h left" % (left.total_seconds() / 3600) if left.total_seconds() > 0 else "PAST")
                if left.total_seconds() <= 0:
                    return "oracle", "GONE", st, note
            return "oracle", "LIVE", st, note
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--write", action="store_true", help="set GONE postings to skipped")
    a = ap.parse_args()
    files = a.files or sorted(glob.glob(os.path.join(PIPE, "jobs", "*.md")))   # ready_to_fill / ready_for_review live only in jobs/ (parked/ is found < 6)
    for f in files:
        fm = front(f)
        if not a.files and fm.get("status") not in ("ready_to_fill", "ready_for_review"):
            continue
        r = check(fm)
        if not r:
            continue
        portal, verdict, st, note = r
        # a career site meant for one group: find the public copy before any account
        flag = site_flag(fm)
        if flag:
            note = (note + " " if note else "") + flag
        print("%-4s %-7s %-4s %s | %s %s" % (verdict, portal, st, os.path.basename(f), fm.get("company", ""), note))
        if verdict == "GONE" and a.write:
            subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(HERE, "set_status.py"), f, "skipped",
                            "%s posting removed before we applied (wd_alive.py: %s %s)" % (portal, st, note)], check=False)


if __name__ == "__main__":
    main()
