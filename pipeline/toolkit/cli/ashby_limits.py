"""Print distinct Ashby applicationLimitCalloutHtml values per board (read-only public endpoints).

Args: board  (checks up to N postings)  or  board:jobId  (checks that posting only).
"""
import json
import sys
import time
import urllib.error
import urllib.request

N = 25
Q = ("query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) "
     "{ jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) "
     "{ id title applicationLimitCalloutHtml } }")


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)


def post(board, jid):
    body = json.dumps({"operationName": "ApiJobPosting",
                       "variables": {"organizationHostedJobsPageName": board, "jobPostingId": jid},
                       "query": Q}).encode()
    for attempt in range(6):
        req = urllib.request.Request("https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting", data=body,
                                     headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                time.sleep(1.5)
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            if attempt == 5:
                raise SystemExit("Ashby rate limited. Stopped for this run.")
            time.sleep(10 * (attempt + 1))


for arg in sys.argv[1:]:
    board, _, one = arg.partition(":")
    if one:
        ids = [one]
        total = 1
    else:
        try:
            jobs = get(f"https://api.ashbyhq.com/posting-api/job-board/{board}").get("jobs", [])
        except Exception as e:  # noqa: BLE001
            print(f"== {board}: listing error {e}", flush=True)
            continue
        ids = [j["id"] for j in jobs[:N]]
        total = len(jobs)
    seen = {}
    errs = 0
    for jid in ids:
        try:
            jp = (post(board, jid).get("data") or {}).get("jobPosting") or {}
        except Exception as e:  # noqa: BLE001
            errs += 1
            continue
        seen.setdefault(jp.get("applicationLimitCalloutHtml"), []).append(jp.get("title"))
    print(f"== {arg}: {total} postings, checked {len(ids) - errs}, errors {errs}", flush=True)
    for c, titles in seen.items():
        print(f"   [{len(titles)}] e.g. {titles[:3]} -> {c}", flush=True)
