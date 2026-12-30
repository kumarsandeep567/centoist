"""Release a held form after the user's go-ahead, so the pre-submit gate stops failing it on the hold list.

    python -I -X utf8 toolkit/cli/release_hold.py jobs/FILE.md "approved to submit"

Writes `released: "<the user's words>"`, removes `hold:`, marks every essay draft "approved by the user (<date>)"
instead of "waiting for review", and adds a Notes line. toolkit/gate.py hold_check FAILs a form that is held (`hold:`),
scored under 6, has essay drafts waiting for review, or is a suspected non-employer, until this has run. Run it only
on the user's own words, never on a guess.
"""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402


def release(path, words, today=None):
    if jobfiles.ai_hold(path):
        raise SystemExit("REFUSED: " + jobfiles.AI_HOLD)
    day = today or datetime.date.today().isoformat()
    t = open(path, encoding="utf-8").read()
    # edit only what comes before ## Job description: a fake ## Essay drafts in the posting is never touched (#7)
    pre_jd = jobfiles.head(t)
    jd_tail = t.replace("\r\n", "\n").replace("\r", "\n")[len(pre_jd):]
    head, sep, body = pre_jd.partition("\n---\n")
    head = re.sub(r"\nhold:[^\n]*", "", head)
    m = re.search(r"(?m)^## Essay drafts[ \t]*$", body)   # the heading line, not a quoted '> ## Essay drafts' (#7)
    if m:
        pre, rest = body[:m.end()], body[m.end():]
        sec, nl, after = rest.partition("\n## ")
        sec = re.sub(r"a?waiting (for |on )?(the )?(user'?s? )?review", "approved by the user (%s)" % day, sec, flags=re.I)
        body = pre + sec + nl + after
    note = "%s: released for submit on the user's go-ahead: %s" % (day, words)
    if note not in body and jd_tail:
        body = (body[:-1] if body.endswith("\n") else body) + "\n" + note + "\n\n"
    jobfiles.write(path, head + sep + body + jd_tail)
    jobfiles.set_fields(path, {"released": words})


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].strip():
        sys.exit(__doc__)
    p = jobfiles.find(sys.argv[1])
    release(p, sys.argv[2].strip())
    print("released:", os.path.relpath(p, jobfiles.PIPELINE).replace("\\", "/"))
