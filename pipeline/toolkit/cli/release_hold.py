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
    head, sep, body = t.partition("\n---\n")
    head = re.sub(r"\nhold:[^\n]*", "", head)
    if "## Essay drafts" in body:
        pre, rest = body.split("## Essay drafts", 1)
        sec, nl, after = rest.partition("\n## ")
        sec = re.sub(r"a?waiting (for |on )?(the )?(user'?s? )?review", "approved by the user (%s)" % day, sec, flags=re.I)
        body = pre + "## Essay drafts" + sec + nl + after
    note = "%s: released for submit on the user's go-ahead: %s" % (day, words)
    if note not in body:
        body = body.replace("\n## Job description", "\n" + note + "\n\n## Job description", 1)
    jobfiles.write(path, head + sep + body)
    jobfiles.set_fields(path, {"released": words})


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].strip():
        sys.exit(__doc__)
    p = jobfiles.find(sys.argv[1])
    release(p, sys.argv[2].strip())
    print("released:", os.path.relpath(p, jobfiles.PIPELINE).replace("\\", "/"))
