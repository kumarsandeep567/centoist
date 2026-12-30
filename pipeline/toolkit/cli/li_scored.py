"""Convert LinkedIn triage B-list files (WORK/LI/*/scored.py) into a write_jobs.py J-list file. No browser.

    python -I -X utf8 toolkit/cli/li_scored.py WORK OUT.py [--drop ID ...]

Loads every WORK/LI/*/scored.py (sorted by path), merges them via merge_scored.py (first file wins; warns on a
repeated id with different scores), looks up title and company in WORK/jds.json, sets ats='linkedin', and writes
OUT.py with J = [...]. Every file is read as data by toolkit/scored_io.py, never executed (#4).
"""
import argparse
import glob
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scored_io  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import merge_scored  # noqa: E402


def _extract_title_company(entry):
    raw_title = (entry.get("title") or "").strip()
    parts = [p.strip() for p in raw_title.split(" | ")]
    if parts and parts[-1].lower() == "linkedin":
        parts = parts[:-1]
    if len(parts) >= 2:
        company = parts[-1]
        title = " | ".join(parts[:-1])
    else:
        title = parts[0] if parts else ""
        company = ""
    if not company:
        for line in (entry.get("head") or "").splitlines():
            line = line.strip()
            if line:
                company = line
                break
    return title, company


def _warn_score_conflicts(parts, drop):
    first = {}
    for p in parts:
        rows = scored_io.load(p, "B")   # data only, never executed (#4)
        for r in rows:
            if r.get("i") is None:
                continue
            k = str(r["i"])
            if k in drop:
                continue
            if k in first:
                if r.get("score") != first[k][0]:
                    print(
                        "WARNING: repeated id %s with different scores: %r (%s) vs %r (%s); keeping first"
                        % (k, first[k][0], first[k][1], r.get("score"), p)
                    )
            else:
                first[k] = (r.get("score"), p)


def convert(work, out_path, drop=()):
    parts = sorted(glob.glob(os.path.join(work, "LI", "*", "scored.py")))
    if not parts:
        print("ERROR: no WORK/LI/*/scored.py files found under %s" % work, file=sys.stderr)
        return 2

    drop_set = {str(d) for d in drop}
    try:
        _warn_score_conflicts(parts, drop_set)
    except (scored_io.ScoredFileError, OSError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        merged_path = os.path.join(tmp, "merged.py")
        argv = ["merge_scored.py", merged_path, *parts, "--var", "B"]
        if drop_set:
            argv += ["--drop", *sorted(drop_set)]
        old_argv = sys.argv
        try:
            sys.argv = argv
            rc = merge_scored.main()
        finally:
            sys.argv = old_argv
        if rc:
            return rc
        try:
            rows = scored_io.load(merged_path, "B")
        except (scored_io.ScoredFileError, OSError) as e:
            print("ERROR: %s" % e, file=sys.stderr)
            return 2

    jds = json.load(open(os.path.join(work, "jds.json"), encoding="utf-8"))
    out = []
    missing = 0
    for r in rows:
        jid = str(r["i"])
        if jid not in jds:
            print("MISSING FROM jds.json: %s (skipped)" % jid)
            missing += 1
            continue
        title, company = _extract_title_company(jds[jid])
        if not company:
            print("FIX COMPANY: %s %s" % (jid, title))
        row = {k: v for k, v in r.items() if k != "i"}
        row["id"] = jid
        row["company"] = company
        row["title"] = title
        row["ats"] = "linkedin"
        out.append(row)

    scored_io.dump(out, "J", out_path)
    print("%d rows -> %s (missing from jds.json: %d)" % (len(out), out_path, missing))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("out")
    ap.add_argument("--drop", nargs="*", default=[])
    a = ap.parse_args(argv)
    return convert(a.work, a.out, drop=a.drop)


if __name__ == "__main__":
    sys.exit(main())
