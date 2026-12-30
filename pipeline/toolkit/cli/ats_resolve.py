"""Resolve a job file's apply link to the real ATS form (no browser).

    python -I -X utf8 toolkit/cli/ats_resolve.py jobs/FILE.md [jobs/FILE2.md ...] [--write]

Handles what form_prep / wd_alive cannot read directly:
  - Greenhouse short links `grnh.se/<code>`: follows the redirect; a job-boards.greenhouse.io/<token>/jobs/<id> target
    gives the token, a company careers page with `gh_jid=<id>` gets its token by probing boards-api with the
    company slug guesses. Prints `FILE@greenhouse/<token>/<id>` for form_prep.
  - Branded Workday career sites: `workday_branded_sites` in `profile/settings.json` maps the host to the
    `[tenant, wdN, site]` triple; the req id from the url is searched on the CXS API, giving the real job path and
    posted age.
  - SmartRecruiters postings: the one-click apply url from the posting API.
--write sets apply_url (and ats) in the job file. Stdlib only.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import net_guard  # noqa: E402
import profile as _profile  # noqa: E402
import jobfiles  # noqa: E402
from wd_http import wd_headers, tally, wd_json, stopped  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _load_wd_sites():
    # Optional key in profile/settings.json:
    #   "workday_branded_sites": {"careers.example.com": ["tenant", "wd5", "Careers"]}
    if not hasattr(_profile, "PROFILE"):
        return {}
    p = _profile.PROFILE / "settings.json"
    if not p.is_file():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8")).get("workday_branded_sites") or {}
    return {k: tuple(v) for k, v in raw.items() if isinstance(v, (list, tuple)) and len(v) == 3}


WD_SITES = _load_wd_sites()


def req(u, data=None):
    wd = "myworkdayjobs.com" in u
    if wd and stopped():
        raise urllib.error.HTTPError(u, 429, "Workday stopped for this run", None, None)
    h = wd_headers(u, json_body=True) if wd else {"User-Agent": "Mozilla/5.0", "Accept": "application/json",
                                                 "Content-Type": "application/json"}
    try:
        resp = net_guard.urlopen(urllib.request.Request(u, data=data, headers=h), timeout=30)
    except urllib.error.HTTPError as e:
        if wd:
            tally(e.code)
        raise
    if wd:
        tally(resp.status)
    return resp


def final_url(u):
    try:
        return req(u).geturl()
    except Exception as e:
        return getattr(e, "url", None) or u


def field(text, name):
    return str(jobfiles.frontmatter(text).get(name) or "").strip()   # the front matter only, never the JD (#5)


def write_resolved(path, new, ats=None):
    """Write the resolved apply_url (and ats) through jobfiles.set_fields, only for an http(s) url and an ats word (#5).
    The url came from redirects and ATS APIs: never a raw re.sub into the file."""
    url, word = jobfiles.valid_http_url(new), jobfiles.valid_ats(ats) if ats else None
    if not url or (ats and not word):
        return False
    jobfiles.set_fields(path, dict({"apply_url": url}, **({"ats": word} if word else {})))
    return True


def greenhouse(u, company):
    f = final_url(u)
    m = re.search(r"greenhouse\.io/(?:embed/job_app\?for=)?([\w-]+)/jobs/(\d+)", f)
    if m:
        return m.group(1), m.group(2), f
    m = re.search(r"gh_jid=(\d+)", f)
    if not m:
        return None, None, f
    jid = m.group(1)
    slug = re.sub(r"[^a-z0-9]", "", company.lower())
    host = re.sub(r"^www\.", "", re.sub(r"^https?://([^/]+).*", r"\1", f)).split(".")[0]
    for tok in dict.fromkeys([slug, host, company.lower().replace(" ", "-"), company.lower().split()[0]]):
        try:
            if req("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s" % (tok, jid)).status == 200:
                return tok, jid, f
        except Exception:
            pass
    return None, jid, f


def workday_branded(u):
    host = re.sub(r"^https?://([^/]+).*", r"\1", u)
    if host not in WD_SITES:
        return None
    t, wd, site = WD_SITES[host]
    m = re.search(r"/jobs/([A-Za-z]-?\d+|R\d+)", u, re.I) or re.search(r"\b(R-?\d{5,})\b", u, re.I)
    if not m:
        return None
    rid = m.group(1).upper()
    body = json.dumps({"appliedFacets": {}, "limit": 5, "offset": 0, "searchText": rid}).encode()
    j = wd_json("https://%s.%s.myworkdayjobs.com/wday/cxs/%s/%s/jobs" % (t, wd, t, site), body)
    for p in j.get("jobPostings") or []:
        if rid in (p.get("bulletFields") or []) or rid in p.get("externalPath", "").upper():
            return "https://%s.%s.myworkdayjobs.com/%s%s" % (t, wd, site, p["externalPath"]), p.get("postedOn")
    return None


def smartrecruiters(u):
    m = re.match(r"https://jobs\.smartrecruiters\.com/([^/]+)/(\d+)", u)
    if not m:
        return None
    j = json.load(req("https://api.smartrecruiters.com/v1/companies/%s/postings/%s" % m.groups()))
    return j.get("applyUrl"), j.get("releasedDate")


def main(files, write):
    for path in files:
        text = open(path, encoding="utf-8").read()
        u = field(text, "apply_url") or field(text, "url")
        company = field(text, "company")
        new, ats, note = None, None, ""
        try:
            if "grnh.se/" in u or "gh_jid=" in u:
                tok, jid, f = greenhouse(u, company)
                if tok:
                    new, ats = "https://job-boards.greenhouse.io/%s/jobs/%s" % (tok, jid), "greenhouse"
                    note = "form_prep arg: %s@greenhouse/%s/%s" % (path, tok, jid)
                else:
                    note = "greenhouse id %s, token not found (redirect %s)" % (jid, f[:90])
            elif workday_branded(u):
                new, posted = workday_branded(u); ats = "workday"; note = "workday %s" % posted
            elif smartrecruiters(u):
                new, rel = smartrecruiters(u); note = "smartrecruiters released %s (open this url)" % rel
            else:
                note = "nothing to resolve"
        except Exception as e:
            note = "FAIL %s" % str(e)[:120]
        print("%s\n   %s -> %s | %s" % (os.path.basename(path), u[:90], new or "-", note))
        if write and new and new != u:
            print("   written" if write_resolved(path, new, ats) else "   NOT written: %r is not an http(s) url" % new)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    if not args:
        sys.exit(__doc__)
    main(args, "--write" in sys.argv)
