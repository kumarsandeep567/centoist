"""Find a posting on a company's Workday board by title words (CXS API, no browser, no account).

    python -I -X utf8 toolkit/cli/wd_find.py example.wd5 "AI Software Engineer" [--site ExternalCareerSite] [--write jobs/FILE.md]

For a LinkedIn find whose Apply button has no href or opens nothing. TENANT is '<company>.wd<N>' (example.wd5),
'<company>.wd<N>/<Site>' or a board
url (the site is taken from it). Without a site it tries the tenant's own name, then the usual site names. Prints
title | location | posted | apply url for the best matches (title words in order of overlap).
--write sets apply_url / ats: workday on the job file when exactly one posting's title matches the file's title.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wd_http import wd_json  # noqa: E402
import jobfiles  # noqa: E402

SITES = ["ExternalCareerSite", "External", "Careers", "careers", "External_Careers", "en-US", "Search", "jobs"]


# accepts company.wdN, company.wdN/Site, or a full board URL
TENANT_RX = re.compile(r"(?:https?://)?([a-z0-9-]+)\.(wd\d+)(?:\.myworkdayjobs\.com)?"
                       r"(?:/(?:[a-z]{2}-[A-Z]{2}/)?([^/?#]+))?(?:[/?#].*)?$", re.I)


def parse_tenant(s):
    """(company, wdN, site or None) from TENANT; exits with a message when it does not look like one."""
    m = TENANT_RX.match((s or "").strip())
    if not m:
        sys.exit("TENANT must look like company.wdN or company.wdN/Site (got %r)" % s)
    return m.group(1), m.group(2), m.group(3)


def site_names(company):
    """Site names to try without --site: the tenant's own name first, then common Workday site names."""
    out = []
    for s in [company, company.upper(), company.capitalize(), company + "_Careers", company + "Careers",
              company + "_External"] + SITES:
        if s not in out:
            out.append(s)
    return out


def cxs(tenant, site, text, limit=20):
    company, wd = tenant.split(".")
    url = "https://%s.%s.myworkdayjobs.com/wday/cxs/%s/%s/jobs" % (company, wd, company, site)
    body = json.dumps({"appliedFacets": {}, "limit": limit, "offset": 0, "searchText": text}).encode()
    return wd_json(url, body)


def words(s):
    return set(re.findall(r"[a-z0-9]+", (s or "").lower()))


def write_match(path, rows):
    """Write apply_url (and ats: workday) for the one posting whose title equals the job file's; the message to print.
    The url is built from the API's externalPath: it is written only as valid_http_url returns it (#5)."""
    with open(path, encoding="utf-8") as f:
        fm = jobfiles.frontmatter(f.read())
    want = re.sub(r"\s+", " ", str(fm.get("title") or "").strip('"')).lower()
    hits = [u for t, u in rows if re.sub(r"\s+", " ", t or "").lower() == want]
    if len(hits) != 1:
        return "--write: %d exact title matches for %r; not written" % (len(hits), want)
    url = jobfiles.valid_http_url(hits[0])
    if not url:
        return "--write: %r is not an http(s) url; not written" % hits[0]
    jobfiles.set_fields(path, {"apply_url": url, "ats": "workday"})
    return "wrote apply_url: " + url


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tenant")
    ap.add_argument("query")
    ap.add_argument("--site")
    ap.add_argument("--write")
    a = ap.parse_args()
    company, wd, url_site = parse_tenant(a.tenant)
    tenant = "%s.%s" % (company, wd)
    site_arg = a.site or url_site
    for site in ([site_arg] if site_arg else site_names(company)):
        try:
            d = cxs(tenant, site, a.query)
        except Exception as e:
            print("site %s: %s" % (site, str(e)[:80]), file=sys.stderr)
            continue
        posts = d.get("jobPostings") or []
        q = words(a.query)
        posts.sort(key=lambda p: -len(q & words(p.get("title"))))
        print("site %s: %s postings for %r" % (site, d.get("total"), a.query))
        rows = []
        for p in posts[:10]:
            u = "https://%s.%s.myworkdayjobs.com/en-US/%s%s" % (company, wd, site, p["externalPath"])
            rows.append((p.get("title"), u))
            print("  %s | %s | %s | %s" % (p.get("title"), p.get("locationsText"), p.get("postedOn"), u))
        if a.write:
            print(write_match(a.write, rows))
        return
    sys.exit("no Workday site answered for %s" % tenant)


if __name__ == "__main__":
    main()
