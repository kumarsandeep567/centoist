# Record the user's go-ahead to submit one form, bound to the tab it is on (pipe into browser-harness; submit hold mode,
# the default: toolkit/submit_policy.py).
#   JOB=jobs/FILE.md WORDS="<the user's own words>" SUB=<unique URL substring> [TAKE=1 for a subagent's tab]
# Run it with the finished form on screen, only on the user's own words ("submit it", "yes, send the Example Corp
# one"), never on a guess, and only for the form they named. It records the job, their words, the date (UTC), this
# tab's CDP target id, the page url and host, and the posting ids visible now (cli/approve.py has the details; --list
# and --revoke JOB live there). The send step then clicks only in this same tab, on this same host, on a page that
# shows no other posting, within 24 hours; set_status.py ... submitted spends the approval. Nothing is clicked here.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("approve_cli", os.path.join(T, "cli", "approve.py"))
_approve_cli = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_approve_cli)

sub = (env("SUB") or "").strip()
if not sub:
    raise SystemExit("REFUSED: select the finished form with SUB=<unique URL substring>")
try:
    selected = attach(sub, take=env("TAKE") == "1")
except Exception as e:
    raise SystemExit("REFUSED: cannot attach to the form's tab. Verify SUB= (%s)" % e)
path = job_path(env("JOB", required=True))
tab = tab_id()
if not tab:
    raise SystemExit("REFUSED: this tab's id could not be read; attach to the form's tab (SUB=) and approve again")
url = page_url()
if not url or sub not in url or tab_id() != tab or selected != tab:
    raise SystemExit("REFUSED: attached tab changed or does not match SUB=. Verify the finished form and retry")
record, notes = _approve_cli.approve(path, env("WORDS", required=True), tab, url)
for line in _approve_cli.report(path, record, notes):
    print(line)
