"""Resume and essay wording rules at drafting time (toolkit/content_lint.py; the gate runs the same rules at submit).

    python -I -X utf8 toolkit/cli/wording_lint.py resume <resume.md> --job jobs/FILE.md
    python -I -X utf8 toolkit/cli/wording_lint.py essay jobs/FILE.md        # every draft under ## Essay drafts

Exit 1 on failures. Without --job, JD-specific wording rules are skipped.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import content_lint as cl  # noqa: E402
import jobfiles  # noqa: E402
import profile as _profile


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resume")
    r.add_argument("md")
    r.add_argument("--job")
    e = sub.add_parser("essay")
    e.add_argument("job")
    a = ap.parse_args(argv)
    bad = 0
    jd = None
    if a.job:
        text = _profile.require(a.job).read_text(encoding="utf-8")
        jd = text.partition("## Job description")[2]
    if a.cmd == "resume":
        for x in cl.resume_lint(_profile.require(a.md).read_text(encoding="utf-8"), jd):
            print("RESUME TEXT:", x)
            bad += not x.startswith("WARN:")
    else:
        for prompt, body in jobfiles.essays(a.job):
            for x in cl.essay_lint(body, jd):
                print("ESSAY STYLE: %s in '%s'" % (x, prompt[:60]))
                bad += not x.startswith("WARN:")
    print("OK" if not bad else "%d flagged" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
