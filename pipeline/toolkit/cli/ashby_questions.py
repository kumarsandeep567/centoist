"""Ashby application-form questions and the limit callout, no browser (the Ashby counterpart of gh_questions.py).

    python -I -X utf8 toolkit/cli/ashby_questions.py {board}:{job_id} [...]

Prints each field as REQ/opt | type | title | options | description, so holds (essays, consent buttons, questions
not in answers.md) are known before opening the form. Uses the public non-user GraphQL endpoint the job page itself
calls.
"""
import json, sys, urllib.request

Q = ("query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) "
     "{ jobPosting(organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) "
     "{ id title applicationLimitCalloutHtml applicationForm { sections { title fieldEntries { ... on FormFieldEntry { field isRequired descriptionHtml } } } } } }")

if len(sys.argv) < 2:
    sys.exit(__doc__)
for arg in sys.argv[1:]:
    board, jid = arg.split(":")
    body = json.dumps({"operationName": "ApiJobPosting", "variables": {"organizationHostedJobsPageName": board, "jobPostingId": jid},
                       "query": Q}).encode()
    req = urllib.request.Request("https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting", data=body,
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        d = json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as e:
        print("=====", arg, "ERR", e); continue
    if d.get("errors"):
        print("=====", arg, json.dumps(d["errors"])[:800]); continue
    jp = d["data"]["jobPosting"]
    if not jp:
        print("=====", arg, "not found (closed?)"); continue
    print("=====", board, jp["title"], "| limit:", jp.get("applicationLimitCalloutHtml"))
    for s in jp["applicationForm"]["sections"]:
        for fe in s["fieldEntries"]:
            f = fe.get("field") or {}
            opts = [o.get("label") for o in (f.get("selectableValues") or [])]
            print("REQ" if fe.get("isRequired") else "opt", "|", f.get("type"), "|", f.get("title"), "|", opts, "|",
                  (fe.get("descriptionHtml") or "")[:300])
