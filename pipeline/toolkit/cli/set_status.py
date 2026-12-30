"""Set a job file's status, append a note before ## Job description, and record the dated event.

    python -I -X utf8 toolkit/cli/set_status.py jobs/FILE.md submitted "YYYY-MM-DD: SUBMITTED ... confirmation text"
        [--date YYYY-MM-DD] [--event NAME] [--resume PATH] [--hold "one-line reason"] [--channel easy_apply|ats|...]

--date: when it happened (default today), e.g. the day the rejection email arrived.
--event: defaults to the status; use assessment / interview / offer / role_closed for what an `interviewing` or
`rejected` status means. Events set applied / outcome / outcome_at (see toolkit/jobfiles.py).
On `submitted` it also records the resume version sent (toolkit/resume_archive.py): --resume, else the upload
logged for this job's site in the last 12 hours, else the resume: field's current PDF.
On `submitted` it first removes the job's submit approval (run/approve.py; toolkit/submit_policy.py), before the
status is written, so no later step can leave a live approval on a sent form.
On `submitted` it also writes the job file's Answers sent block from toolkit/answers_log.py's log (the gate records
every form it reads; cli/answers_sent.py --add covers pages it cannot see).
The file then moves to the folder jobfiles.folder() names (rejected / skipped to jobs/closed/applied/ or
jobs/closed/never-applied/YYYY-MM/, interviewing back to jobs/); the new path is printed.
--channel: on `submitted`, how it was sent (easy_apply / ats / indeed / email / wellfound / yc); default: guessed
from ats / apply_url (jobfiles.channel). Written to channel:. When the file
still says ats: linkedin and apply_url is on a known ATS host (jobfiles.ats_from_url), ats: becomes that vendor,
unless the channel is easy_apply.
--hold: for ready_for_review, a one-line reason the user reads in NEEDS-YOU.md and the phone push (digest.py), e.g.
"essay draft: why Example Corp" or "emailed code needed". Any other status clears hold:.
"""
import datetime, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles
import resume_archive

args = sys.argv[1:]
opt = {}
for k in ("--resume", "--date", "--event", "--hold", "--channel"):
    if k in args:
        i = args.index(k); opt[k] = args[i + 1]; del args[i:i + 2]
fn, status, note = jobfiles.find(args[0]), jobfiles.clean_val(args[1]), args[2]
if status in ("ready_to_fill", "ready_for_review") and jobfiles.ai_hold(fn):
    if status == "ready_to_fill":
        raise SystemExit("REFUSED: " + jobfiles.AI_HOLD)
    opt["--hold"] = jobfiles.AI_HOLD
t = open(fn, encoding='utf-8').read()
if status == "rejected" and (opt.get("--event") or "rejected") == "rejected":
    # a rejection within 2 days is usually an automatic knockout on a form answer;
    # toolkit/cli/reject_report.py compares fast and slow ones
    _ap = re.search(r"^applied: *\"?(\d{4}-\d\d-\d\d)", t, re.M)
    if _ap:
        _d = (datetime.date.fromisoformat(opt.get("--date") or datetime.date.today().isoformat())
              - datetime.date.fromisoformat(_ap.group(1))).days
        _tag = "fast rejection: %d day%s after applying (likely a knockout answer)" % (_d, "" if _d == 1 else "s") \
            if _d <= 2 else "rejected %d days after applying" % _d
        note = note.rstrip() + " [" + _tag + "]"
        print("  " + _tag)
if status == "submitted":
    # the per-form submit approval (run/approve.py) covers one application: revoke it before `submitted` is written,
    # so a later failure here (resume archive, answer log, the move) never leaves a live approval behind
    import submit_policy
    if submit_policy.clear(fn) is not None:
        print("  submit approval: cleared")
# only the front matter's status line, and the value as one formatted line: no regex escapes, no line breaks (#5)
_head, _sep, _body = t.partition("\n---\n")
t = re.sub(r'^status: .*$', lambda m: 'status: %s' % jobfiles.fm_val(status), _head, count=1, flags=re.M) + _sep + _body
if note.rstrip() not in t:   # a retried call must not add the note twice
    t = t.replace('\n## Job description', note.rstrip() + '\n\n## Job description', 1)
jobfiles.write(fn, t)
if status == "ready_for_review" and opt.get("--hold"):
    jobfiles.set_fields(fn, {"hold": opt["--hold"]})  # set_fields quotes it
    # a new hold cancels an earlier release (cli/release_hold.py), so the gate checks the hold list again
    h = open(fn, encoding="utf-8").read()
    if re.search(r"^released: ", h.split("\n---", 1)[0], re.M):
        jobfiles.write(fn, re.sub(r"^released: .*\n", "", h, count=1, flags=re.M))
elif (status != "ready_for_review" and re.search(r"^hold: ", t.split("\n---", 1)[0], re.M)
      and jobfiles.frontmatter(t).get("hold") != jobfiles.AI_HOLD):
    h = open(fn, encoding="utf-8").read()
    jobfiles.write(fn, re.sub(r"^hold: .*\n", "", h, count=1, flags=re.M))
day = opt.get("--date") or datetime.date.today().isoformat()
event = opt.get("--event") or jobfiles.OUTCOME.get(status, status)
jobfiles.add_event(fn, day, event)
if status == "submitted" and ("--resume" in opt or "resume_sha:" not in t.split("\n---", 1)[0]):
    rec, ev = resume_archive.record_submit(fn, opt.get("--resume"))
    print("  resume:", rec["file"] if rec else "-", "|", ev)
if status == "submitted":
    # channel: how it was sent; --channel overrides the ats / apply_url guess
    _fm = jobfiles.read(fn)
    _ch = (opt.get("--channel") or jobfiles.channel(_fm)).lower()
    # Easy Apply files written with ats: other: check for an affirmative Easy Apply phrase in the submit note
    if not opt.get("--channel") and _ch == "ats" and jobfiles.note_says_easy_apply(note):
        _ch = "easy_apply"
    if not opt.get("--channel") and _ch == "ats" and "linkedin.com/jobs" in str(_fm.get("apply_url") or ""):
        print("  channel: apply_url is a LinkedIn posting but channel guessed 'ats'; rerun with --channel easy_apply if it went through Easy Apply")
    if _ch not in jobfiles.CHANNELS:
        print("  channel: unknown value %r (expected %s)" % (_ch, ", ".join(jobfiles.CHANNELS)))
    jobfiles.set_fields(fn, {"channel": _ch}, after="applied")
    print("  channel:", _ch)
    # ats: linkedin with the employer's ATS url in apply_url: name the vendor; unknown hosts and Easy Apply keep ats: linkedin
    if _ch != "easy_apply":
        _fix = jobfiles.fix_ats(fn)
        if _fix:
            print("  ats: %s -> %s (from apply_url host)" % _fix)
    # the answers-sent block from the gate / hand-recorded log (toolkit/answers_log.py)
    import answers_log
    if answers_log.write_block(fn):
        print("  answers sent: block written from .form-log/")
    else:
        print("  answers sent: NOTHING LOGGED (gate not run on this form?): record the answers with cli/answers_sent.py --add, then --write")
fn = jobfiles.place(fn)
print(os.path.relpath(fn, jobfiles.PIPELINE).replace("\\", "/"), status, "|", day, event)
