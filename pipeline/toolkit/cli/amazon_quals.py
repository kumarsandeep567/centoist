"""Amazon (amazon.jobs) postings: live or gone, and the years the BASIC qualifications ask for. No browser.

    python -I -X utf8 toolkit/cli/amazon_quals.py <job_id> [<job_id2> ...]
    python -I -X utf8 toolkit/cli/amazon_quals.py jobs/YYYY-MM-DD-amazon-*.md

Why: Amazon JDs scraped from boards often stop before the qualifications, and amazon.jobs/en/jobs/<id>.json
returns HTML. The public search API (`/en/search.json?base_query=<id>`) returns the posting with
basic_qualifications. Compare the minimum experience and internship exclusions with the profile.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0"}


def job_id(arg):
    if re.fullmatch(r"\d{6,9}", arg):
        return arg
    if os.path.exists(arg):
        m = re.search(r"amazon\.jobs/[a-z/-]*jobs/(\d+)", open(arg, encoding="utf-8").read())
        return m.group(1) if m else None
    return None


def lookup(jid):
    u = "https://www.amazon.jobs/en/search.json?" + urllib.parse.urlencode({"base_query": jid, "result_limit": 5})
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))
    return next((j for j in d.get("jobs", []) if str(j.get("id_icims")) == str(jid)), None)


def main(args):
    for a in args:
        jid = job_id(a)
        if not jid:
            print("?? no amazon.jobs id in", a)
            continue
        j = lookup(jid)
        if not j:
            print("%s GONE (not in search results)  %s" % (jid, a))
            continue
        basic = re.sub(r"<[^>]+>", " ", j.get("basic_qualifications") or "")
        # bullets are " - "-separated; "non-internship" has its own hyphen, so split on the spaced dash
        yrs = [(m.group(1), m.group(2)[:90]) for b in re.split(r"\s-\s", basic)
               for m in [re.search(r"(\d+)\+ years of (.+)", b.strip())] if m]
        nonint = next((y for y, what in yrs if "non-internship professional software development" in what), None)
        print("%s LIVE | %s | %s | posted %s | non-internship SWE: %s+ yrs" % (
            jid, j.get("title", "")[:70], j.get("normalized_location", ""), j.get("posted_date", ""), nonint or "?"))
        for y, what in yrs[:4]:
            print("     %s+ years of %s" % (y, what.strip()))


if __name__ == "__main__":
    main(sys.argv[1:])
