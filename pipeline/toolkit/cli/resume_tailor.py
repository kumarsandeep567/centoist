"""Tailored-resume .md edits, without hand-editing long lines.

    python -I -X utf8 toolkit/cli/resume_tailor.py apply SRC.md DST_DIR REPS.json
        copy a track resume .md into DST_DIR (resumes/archive/tailored/<date>-<company>/, same filename) and apply
        REPS.json, a list of [old, new] exact replacements; each old must occur exactly once (else nothing is written).
        Prints the character count of each bullet.
    python -I -X utf8 toolkit/cli/resume_tailor.py carry OLD_BASE NEW_BASE TAILORED.md ... [--dry]
        a track base changed (OLD_BASE -> NEW_BASE; either may be git:REV:resumes/<track>/X.md): copy every changed
        line into each tailored copy where that line still appears unchanged, and list the lines the copy had already
        reworded (those need a hand edit).

Then render with resume_pdf.py MD --out PDF (its default size: 10 pt, or the track's resume_font_size setting; one page,
optional bullet floors) and check resume_eval.py kw JOB --resume PDF: the
tailored literal coverage must not drop below the base's.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import profile as _profile
import jobfiles


def read(arg):
    if arg.startswith("git:"):
        rev, rel = jobfiles.git_spec(arg)
        return subprocess.run(["git", "-C", _profile.PROFILE, "show", "%s:./%s" % (rev, rel)], capture_output=True, check=True).stdout.decode("utf-8")
    return _profile.require(arg).read_text(encoding="utf-8")


def bullet_lengths(text):
    for line in text.splitlines():
        if line.startswith("* "):
            plain = re.sub(r"\*\*|\\", "", line[2:]).strip()
            print("%4d %s" % (len(plain), plain[:90]))


def cmd_apply(a):
    t = read(a.src).replace("\r\n", "\n")
    reps = json.load(open(a.reps, encoding="utf-8"))
    bad = [(old[:70], t.count(old)) for old, _ in reps if t.count(old) != 1]
    if bad:
        sys.exit("not exactly once (nothing written): %s" % bad)
    for old, new in reps:
        t = t.replace(old, new)
    os.makedirs(a.dst_dir, exist_ok=True)
    out = os.path.join(a.dst_dir, os.path.basename(a.src.split(":")[-1]))
    open(out, "w", encoding="utf-8", newline="\r\n").write(t)
    print(out)
    bullet_lengths(t)


def cmd_carry(a):
    ob = read(a.old_base).replace("\r\n", "\n").split("\n")
    nb = read(a.new_base).replace("\r\n", "\n").split("\n")
    pairs = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ob, nb).get_opcodes():
        if op != "equal":
            pairs += list(zip(ob[i1:i2], nb[j1:j2]))
    for f in a.tailored:
        t = open(f, encoding="utf-8").read().replace("\r\n", "\n")
        lines = t.split("\n")
        print("==", f)
        for old, new in pairs:
            if old in lines:
                t = t.replace(old, new, 1)
                lines = t.split("\n")
                print("  carried:", old[:80])
            elif new in lines:
                print("  already carried:", new[:80])
            else:
                print("  REWORDED IN COPY (edit by hand):", old[:80], "\n      base now:", new[:80])
        if not a.dry:
            open(f, "w", encoding="utf-8", newline="\r\n").write(t)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("apply"); p.add_argument("src"); p.add_argument("dst_dir"); p.add_argument("reps")
    p = sp.add_parser("carry"); p.add_argument("old_base"); p.add_argument("new_base"); p.add_argument("tailored", nargs="+")
    p.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    (cmd_apply if a.cmd == "apply" else cmd_carry)(a)


if __name__ == "__main__":
    main()
