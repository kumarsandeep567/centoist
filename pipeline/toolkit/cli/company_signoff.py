"""Same-company sign-off (modes/triage.md -> Knockout checks).

    python -I -X utf8 toolkit/cli/company_signoff.py JOBFILES...                list earlier applications at each job's company
    python -I -X utf8 toolkit/cli/company_signoff.py JOBFILE --signoff "apply"  record the user's sign-off

Run the listing before tailoring: a job with earlier applications at its company waits for the user (put the roles,
dates, status and resume in the batch message). --signoff writes `signoff: "<the user's words>"` and a Notes line; the
pre-submit gate (toolkit/gate.py) FAILs a form at a company with earlier applications until it is there. Run it only on
the user's own words.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import same_company  # noqa: E402


def signoff(path, words, today=None):
    day = today or datetime.date.today().isoformat()
    t = open(path, encoding="utf-8").read()
    note = "%s: same-company sign-off by the user: %s" % (day, words)
    if note not in t and "\n## Job description" in t:
        t = t.replace("\n## Job description", "\n" + note + "\n\n## Job description", 1)
        jobfiles.write(path, t)
    jobfiles.set_fields(path, {"signoff": words})


def main(argv):
    if not argv:
        sys.exit(__doc__)
    if "--signoff" in argv:
        i = argv.index("--signoff")
        words = argv[i + 1].strip() if i + 1 < len(argv) else ""
        files = argv[:i] + argv[i + 2:]
        if len(files) != 1 or not words:
            sys.exit(__doc__)
        p = jobfiles.find(files[0])
        signoff(p, words)
        print("signed off:", os.path.basename(p))
        return 0
    waiting = 0
    for f in argv:
        p = jobfiles.find(f)
        fm = jobfiles.read(p)
        company = str(fm.get("company") or "")
        prior = same_company.earlier(company, exclude=p)
        if not prior:
            print("== %s: no earlier application at %s" % (os.path.basename(p), company))
            continue
        done = same_company.signed_off(open(p, encoding="utf-8").read())
        waiting += not done
        print("== %s | %s | %s | score %s: %s" % (os.path.basename(p), company, fm.get("title"), fm.get("score"),
                                                 "SIGNED OFF" if done else "WAITING ON USER SIGN-OFF"))
        for r in prior:
            rf = jobfiles.read(jobfiles.find(r["file"]))
            print("   earlier: %s | %s %s | resume %s" % (r["title"][:70], r["status"] or "applied", r["applied"],
                                                          rf.get("resume") or "?"))
    return 1 if waiting else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
