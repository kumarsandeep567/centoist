"""List and revoke the user's per-form submit approvals (submit hold mode, the default; toolkit/submit_policy.py).

    python -I -X utf8 toolkit/cli/approve.py --list
    python -I -X utf8 toolkit/cli/approve.py --revoke jobs/FILE.md

An approval is recorded with the finished form on screen, by the step runner, so it is bound to that tab:

    JOB=jobs/FILE.md WORDS="<the user's own words>" SUB=<unique-url-substring> [TAKE=1] browser-harness < toolkit/run/approve.py

Run it only on the user's own words ("submit it", "yes, send the Example Corp one"), never on a guess, and only for
the form they named. The record in profile/submit-approvals.json holds the date, their words, the tab's CDP target id,
the page URL and host at approval and posting IDs from the page or job file. It covers that one application on that one tab,
is valid for 24 hours, and set_status.py ... submitted removes it. The submit policy (core.submit_guard: the module
submit helpers, the click helpers' final-action check, run/_common.require_gate) refuses a final click on any other
tab, on another host, or on a page that shows another posting; hold-all (CENTOIST_SUBMIT=hold) refuses even with it.

Approving also adds a dated Notes line with the user's words, and removes the job's `hold:` when it is the
ready-to-send hold (it starts with "ready to send", any case: submit_policy.READY_HOLD is the hold a clean form gets in
hold mode); the approval is that hold's release. It releases no other hold: a form held for essays or anything on the
hold list still needs cli/release_hold.py, and the runner says so instead of a bare "approved". A live approval
for another job on the same tab blocks approval. --revoke removes the approval and puts back the ready-to-send hold it cleared.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import submit_policy  # noqa: E402

CLOSED_STATUSES = submit_policy.CLOSED_STATUSES
HOW = "with the finished form on screen, run " + submit_policy.APPROVE_CMD


def approve(path, words, tab, url):
    """Record the user's go-ahead for the job at path, on the tab with this CDP target id, showing url. Returns
    (record, notes). One-line SystemExit refusals."""
    if not os.path.isfile(path):
        raise SystemExit("REFUSED: no job file %s" % path)
    if not str(words or "").strip():
        raise SystemExit("REFUSED: the user's own words are required")
    why = submit_policy.job_problem(path)
    if why:
        raise SystemExit("REFUSED: %s. An approval is for a form that has not been sent" % why)
    try:
        if jobfiles.ai_hold(path):
            raise SystemExit("REFUSED: " + jobfiles.AI_HOLD)
        fm = jobfiles.read(path)
        source, pinned = submit_policy.approval_match(fm, url)
        submit_policy.check_other_jobs(path, fm, url)
    except (OSError, ValueError) as e:
        raise SystemExit("REFUSED: %s" % e)
    hold = str(fm.get("hold") or "").strip()
    ready = submit_policy.is_ready_hold(hold)
    try:
        record = submit_policy.approve(path, words, tab, url, cleared_hold=hold if ready else None,
                                       source_url=source, pinned=pinned)
    except ValueError as e:
        raise SystemExit("REFUSED: %s" % e)
    _note(path, "approved to send on the user's go-ahead: %s" % record["words"], record["date"][:10],
          drop_hold=ready)
    return record, []


def remaining_hold(path):
    """The job's hold: after approve() (the ready-to-send hold is gone by then), or ''."""
    try:
        h = str(jobfiles.read(path).get("hold") or "").strip()
    except (OSError, UnicodeError):
        return ""
    return "" if submit_policy.is_ready_hold(h) else h


def _note(path, note, day, drop_hold=False, put_hold=None):
    """A dated Notes line; drop `hold:` (the ready-to-send one) or put one back."""
    text = open(path, encoding="utf-8").read()
    head, sep, body = text.partition("\n---\n")
    if drop_hold:
        head = re.sub(r"\nhold:[^\n]*", "", head, count=1)
    line = "%s: %s" % (day, note)
    if line not in body:
        body = (body.replace("\n## Job description", "\n" + line + "\n\n## Job description", 1)
                if "\n## Job description" in body else body.rstrip("\n") + "\n\n" + line + "\n")
    jobfiles.write(path, head + sep + body)
    if put_hold:
        jobfiles.set_fields(path, {"hold": put_hold})


def revoke(job):
    """Remove the approval; restore the ready-to-send hold it cleared when the form is still held for review."""
    rec = submit_policy.clear(job)
    if rec is None:
        return "no approval for %s" % os.path.basename(job)
    path = rec.get("path") if rec.get("path") and os.path.isfile(rec["path"]) else jobfiles.find(job)
    out = "revoked %s" % os.path.basename(job)
    if path and os.path.isfile(path):
        try:
            fm = jobfiles.read(path)
        except (OSError, UnicodeError):
            return out + ". Job file unreadable, could not restore its hold"
        restore = rec.get("cleared_hold") if (str(fm.get("status") or "").strip() == "ready_for_review"
                                              and not str(fm.get("hold") or "").strip()) else None
        day = str(submit_policy._now().date())
        _note(path, "submit approval revoked", day, put_hold=restore)
        if restore:
            out += "; hold restored: %s" % restore
    return out


def report(path, record, notes):
    """The lines the runner prints after approve()."""
    out = list(notes)
    left = remaining_hold(path)
    if left:
        out.append("approval recorded, but %s is still held: %s. It cannot be sent until that hold is released "
                   "(cli/release_hold.py on the user's words)." % (os.path.basename(path), left))
    else:
        out.append("approved: %s for %dh from %s | tab %s on %s" % (
            os.path.basename(path), submit_policy.APPROVAL_HOURS, record["date"], record["tab"][:12], record["host"]))
    if record.get("pinned") is True:
        out.append("pinned to this exact form URL: the send must be on it, and any change to the URL (query included) "
                   "needs a new approval")
    m = submit_policy.mode()
    if m == "auto":
        out.append("note: settings.json says \"submit\": \"auto\"; the approval is recorded but not needed")
    elif m == "hold-all":
        out.append("note: hold-all is on (%s=hold): nothing is submitted until it is off" % submit_policy.ENV)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", nargs="?")
    ap.add_argument("words", nargs="?")
    ap.add_argument("--list", action="store_true", help="print current approvals")
    ap.add_argument("--revoke", metavar="JOB", help="remove one job's approval (and restore its ready-to-send hold)")
    a = ap.parse_args(argv)
    if a.list:
        data = submit_policy.load()
        if not data:
            print("no approvals (submit mode: %s)" % submit_policy.mode())
        for name, rec in sorted(data.items()):
            state = submit_policy.problem(rec) or "valid"
            print("%s | %s | %s | tab %s on %s | %s" % (name, rec.get("date"), state, str(rec.get("tab") or "?")[:12],
                                                       rec.get("host") or "?", str(rec.get("words") or "")[:60]))
        return 0
    if a.revoke:
        print(revoke(a.revoke))
        return 0
    print("REFUSED: an approval is bound to the form's tab, so it is not recorded from here; " + HOW)
    return 2


if __name__ == "__main__":
    sys.exit(main())
