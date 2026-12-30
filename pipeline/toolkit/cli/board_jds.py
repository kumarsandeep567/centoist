"""Fill missing JDs in a vc.json / watch.json from the ATS APIs (no browser), before rows_md.

    python -I -X utf8 toolkit/cli/board_jds.py WORK/vc.json          # rewrites the file in place

Rows whose `jd` is empty and whose `apply_url` is
  - Workday  https://<t>.<wdN>.myworkdayjobs.com/[en-US/]<site>/job/<path>
             -> GET /wday/cxs/<t>/<site>/job/<path>: jobPostingInfo.jobDescription, startDate, postedOn
  - SmartRecruiters https://jobs.smartrecruiters.com/<Company>/<postingId>[-slug]
             -> GET api.smartrecruiters.com/v1/companies/<Company>/postings/<postingId>: jobAd.sections,
                releasedDate, applyUrl (the one-click form; open it rather than oneclick-ui/... without ?dcr_ci)
get `jd`, `ats_published` and (Workday) `posted_label`. Other rows are left for the browser.
"""
import html
import json
import re
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wd_http import wd_json  # noqa: E402

WD = re.compile(r"https://([^/]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/(job/[^?#]+)")
SR = re.compile(r"https://jobs\.smartrecruiters\.com/([^/]+)/(\d+)")


def get(u):
    if "myworkdayjobs.com" not in u:
        r = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        return json.load(net_guard.urlopen(r, timeout=30))
    return wd_json(u, timeout=30)


def strip(s):
    return re.sub(r"\n{3,}", "\n\n", html.unescape(re.sub(r"<[^>]+>", "\n", s or ""))).strip()


def fill(row):
    """Mutates row; returns a short status string."""
    u = row.get("apply_url") or row.get("url") or ""
    m = WD.match(u)
    if m:
        t, wd, site, path = m.groups()
        j = get("https://%s.%s.myworkdayjobs.com/wday/cxs/%s/%s/%s" % (t, wd, t, site, path))["jobPostingInfo"]
        row["jd"] = strip(j.get("jobDescription"))
        row["ats_published"] = row.get("ats_published") or j.get("startDate")
        row["posted_label"] = j.get("postedOn")
        return "workday %s" % j.get("postedOn")
    m = SR.match(u)
    if m:
        j = get("https://api.smartrecruiters.com/v1/companies/%s/postings/%s" % m.groups())
        secs = (j.get("jobAd") or {}).get("sections") or {}
        row["jd"] = "\n\n".join(strip(v.get("text")) for v in secs.values() if isinstance(v, dict) and v.get("text"))
        row["ats_published"] = row.get("ats_published") or j.get("releasedDate")
        row["sr_apply_url"] = j.get("applyUrl")
        return "smartrecruiters %s" % j.get("releasedDate")
    return None


def main(path):
    d = json.load(open(path, encoding="utf-8"))
    rows = d if isinstance(d, list) else list(d.values())
    n = 0
    for r in rows:
        if r.get("jd"):
            continue
        try:
            s = fill(r)
        except Exception as e:
            s = "FAIL %s" % str(e)[:100]
        if s:
            n += bool(r.get("jd"))
            print("%-32s %-60s jd %5d  %s" % ((r.get("company") or "")[:32], (r.get("title") or "")[:60], len(r.get("jd") or ""), s))
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    left = sum(1 for r in rows if not r.get("jd"))
    print("filled %d; %d rows still without a JD (browser)" % (n, left))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
