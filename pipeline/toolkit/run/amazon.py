# amazon.jobs step runner (pipe into browser-harness).
#   STEP=open    JID=<job id> [JOB=<file> to save form_url]: the apply page in its own tab (the user signs in when asked), then the page dump
#   STEP=page    JID=: step heading + selects / radios / text boxes (index, label, value)
#   STEP=set     JID= SEL='[[k|label_rx, "option"]]' RAD='[["NAME_PREFIX","Yes"]]' TXT='[[k|label_rx, "text"]]'
#                MULTI='[[k|label_rx, ["A","B"]]]' S2='[[idx, "text"]]' DATE='[[k|label_rx, "YYYY-MM-DD"]]'
#                MONTH='[[label_rx, YYYY, "Mon"]]': in that order, then the page dump
#   STEP=next    JID=: Continue / Save & continue (real click), then the dump
#   STEP=goto    JID= STEPNAME='Job-specific questions'
#   STEP=review  JID=: Review & submit, all answers expanded
#   STEP=resume  JID= RESUME=<tailored PDF> | TRACK=<name>: Review's Replace with that PDF, then the review
#   STEP=submit  JID=: Submit application (after the review was read and the user / rules allow it)
# The Acknowledgement, Identity verification (ID + selfie) and sign-in are the user's.
import os
exec(open((os.environ.get("TOOLKIT") or ("pipeline/toolkit" if os.path.isdir("pipeline/toolkit") else "toolkit")) + "/run/_common.py", encoding="utf-8").read())
load("amazon")
step = env("STEP", "page")
jid = env("JID", required=True)
sub = "applicant/jobs/" + jid

if step == "open":
    open_tab("https://www.amazon.jobs/en-US/applicant/jobs/%s/apply" % jid, sub)
    wait(3)
    form = page_url()
    if (_submit_policy.domain(_submit_policy._host(form) or "", "amazon.jobs")
            and _submit_policy._host(form) != "www.amazon.jobs"
            and jid in _submit_policy.posting_ids(form)):
        record_form_url(form.split("?")[0].split("#")[0])
else:
    attach(sub)
stub_dialogs()


def key(k):
    return int(k) if isinstance(k, int) or (isinstance(k, str) and k.isdigit()) else k


if step in ("set", "resume", "next"):
    check_application_policy()
if step == "set":
    for k, v in _json.loads(env("SEL", "[]")):
        print("select", k, "->", amz_select(key(k), v))
    for n, v in _json.loads(env("RAD", "[]")):
        print("radio", n, v, "->", amz_radio(n, v))
    for k, v in _json.loads(env("TXT", "[]")):
        try:
            print("text", k, "->", amz_text(key(k), v)[:80])
        except ValueError as ex:
            print("TEXT REFUSED", k, ex)
    for k, v in _json.loads(env("MULTI", "[]")):
        print("multi", k, "->", amz_multi(key(k), v))
    for i, v in _json.loads(env("S2", "[]")):
        print("select2", i, "->", amz_select2(int(i), v))
    for k, v in _json.loads(env("DATE", "[]")):
        print("date", k, "->", amz_date_keys(key(k), v))
    for rx, y, m in _json.loads(env("MONTH", "[]")):
        print("month", rx, "->", amz_month(rx, int(y), m))
elif step == "next":
    print("next ->", amz_continue())
elif step == "goto":
    # the progress list is navigation; STEPNAME="Submit application" would be the final click: gate + policy first
    check_click(env("STEPNAME", required=True), amz_step_expr(env("STEPNAME")))
    print("goto ->", amz_goto(env("STEPNAME")))
elif step == "review":
    print(amz_review())
elif step == "resume":
    print("resume ->", amz_replace_resume(env("RESUME") or track_pdf(env("TRACK", required=True))))
    print(amz_review())
elif step == "submit":
    require_gate()
    print("submit ->", amz_submit())

if step in ("open", "page", "set", "next", "goto"):
    print("STEP:", amz_step())
    f = amz_fields() or {}
    for s in f.get("selects", []):
        print("SELECT", s)
    for n, r in (f.get("radios") or {}).items():
        print("RADIO", n, r)
    for t in f.get("texts", []):
        print("TEXT", t)
