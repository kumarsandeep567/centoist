"""How much was each sent resume actually tailored? Bullets that differ from the track base as it stood that day.

    python -I -X utf8 toolkit/cli/tailor_audit.py [--since YYYY-MM-DD] [--until YYYY-MM-DD] [-v]

For every application in jobs.db (submitted / interviewing / rejected) since --since, it finds the tailored .md behind
the uploaded PDF (uploads.jsonl source), compares its bullets with the track base .md committed on or before the apply
date (the current base if no history is available), and counts bullets that differ (similarity < 0.9). Prints a
per-day table and, with -v, one line per application. No browser.

Run it in a weekly retro and after any change to the tailoring rules (modes/tailor.md -> Experience bank and tailored
resumes); resume_pdf.py prints the same count for one copy at render time. Base drift caveat: a day on which the
track base itself was rewritten shows inflated counts.
"""
import argparse
import collections
import difflib
import json
import os
import re
import sqlite3
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import profile as _profile
import jobfiles

BASES = {_profile.resume_filename(t, "md"): _profile.resume_path(t, "md") for t in _profile.tracks()}


def bullets(text):
    return [re.sub(r"[*\\]", "", l[2:]).strip() for l in text.splitlines() if l.startswith("* ")]


_cache = {}


def base_text(rel, day):
    key = (rel, day)
    if key not in _cache:
        # A local profile may have its own history. Otherwise compare to the current base.
        relpath = _profile.rel(rel, _profile.PROFILE)
        h = ""
        # day and relpath come from job files; only a plain date and a clean in-profile path reach git (#6)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day)) and jobfiles.valid_git_relpath(relpath):
            h = subprocess.run(["git", "-C", _profile.PROFILE, "log", "-1", "--format=%H",
                                "--before=%s 23:59" % day, "--", relpath], capture_output=True, text=True).stdout.strip()
            h = h if re.fullmatch(r"[0-9a-f]{40,64}", h) else ""
        _cache[key] = subprocess.run(["git", "-C", _profile.PROFILE, "show", "%s:./%s" % (h, relpath)],
                                     capture_output=True, text=True, encoding="utf-8").stdout if h else (
                                         rel.read_text(encoding="utf-8") if rel.is_file() else "")
    return _cache[key]


def changed(mine, other):
    return sum(1 for x in mine if max((difflib.SequenceMatcher(None, x, y).ratio() for y in other), default=0) < 0.9)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", default="")
    ap.add_argument("--until", default="9999-12-31")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    src = {}
    for line in _profile.require(_profile.UPLOADS).read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
            src[d["sha"]] = d.get("source", "")
        except (ValueError, KeyError):
            pass
    db = sqlite3.connect(os.path.join(PIPE, "jobs.db"))
    rows = db.execute("select company, title, applied, resume_file from jobs where status in "
                      "('submitted','interviewing','rejected') and applied >= ? and applied <= ? order by applied",
                      (a.since, a.until)).fetchall()
    byday = collections.defaultdict(collections.Counter)
    lines = []
    for co, ti, day, rf in rows:
        m = re.search(r"([0-9a-f]{12})-", rf or "")
        s = src.get(m.group(1), "") if m else ""
        md = (_profile.PROFILE / s).with_suffix(".md") if s.endswith(".pdf") else None
        if not md or _profile.TAILORED not in md.parents or not md.is_file():
            byday[day]["no tailored copy"] += 1
            lines.append((day, co, ti, "no tailored copy logged"))
            continue
        mine = bullets(open(md, encoding="utf-8").read())
        base = BASES.get(md.name)
        other = bullets(base_text(base, day)) if base else []
        best = changed(mine, other) if other else None
        if best is None:
            byday[day]["no base that day"] += 1
            continue
        k = "0 changed" if best == 0 else ("1-2 changed" if best <= 2 else "3+ changed")
        byday[day][k] += 1
        lines.append((day, co, ti, "%d of %d bullets changed" % (best, len(mine))))
    cols = ["0 changed", "1-2 changed", "3+ changed", "no tailored copy", "no base that day"]
    print("%-10s " % "applied" + " ".join("%-16s" % c for c in cols))
    tot = collections.Counter()
    for day in sorted(byday):
        tot.update(byday[day])
        print("%-10s " % day + " ".join("%-16d" % byday[day][c] for c in cols))
    print("%-10s " % "total" + " ".join("%-16d" % tot[c] for c in cols))
    if a.v:
        for day, co, ti, what in lines:
            print("  %s  %-28s %-45s %s" % (day, co[:28], ti[:45], what))


if __name__ == "__main__":
    main()
