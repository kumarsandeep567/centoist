"""Merge triage subagents' scored files into one, dropping duplicate / repeat rows. No browser.

    python -I -X utf8 toolkit/cli/merge_scored.py WORK/scored_li.py WORK/scored_liA.py WORK/scored_liB.py [--drop ID ...]
    python -I -X utf8 toolkit/cli/merge_scored.py WORK/scored_vc.py WORK/scored_vcA.py WORK/scored_vcB.py --var B

LinkedIn halves define J = [dict(id=...)] (write_jobs.py input); board halves define B = [dict(i=...)]
(write_board_jobs.py input). --drop takes LinkedIn ids (or board row indexes) to leave out: the same posting twice in
one batch (two cities for one req), a card that repeats a role already on file, or a row a subagent marked "Duplicate of".
Rows are de-duplicated by id / i (first file wins). Replaces the per-cycle scratchpad merge.py.
The parts are read as data by toolkit/scored_io.py (never executed) and OUT is written the same way (#4).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scored_io  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("parts", nargs="+")
    ap.add_argument("--var", default="J", help="J (LinkedIn, key id) or B (boards, key i)")
    ap.add_argument("--drop", nargs="*", default=[])
    a = ap.parse_args()
    key = "id" if a.var == "J" else "i"
    drop = {str(d) for d in a.drop}
    out, seen, dropped = [], set(), 0
    for p in a.parts:
        # triage subagents wrote these after reading raw postings: parse them as data, never run them (#4).
        # A part without the expected variable, or with rows missing the key, is refused rather than writing [] or
        # dropping rows
        try:
            rows = scored_io.load(p, a.var)
        except (scored_io.ScoredFileError, OSError) as e:
            print("ERROR: %s" % e, file=sys.stderr)
            return 2
        bad = [r for r in rows if r.get(key) is None]
        if bad:
            print("ERROR: %s: %d row(s) without %r, e.g. %r" % (p, len(bad), key, bad[0])[:300], file=sys.stderr)
            return 2
        for r in rows:
            k = str(r.get(key))
            if k in drop or k in seen:
                dropped += 1
                continue
            seen.add(k)
            out.append(r)
    scored_io.dump(out, a.var, a.out)
    print("%d rows -> %s (dropped %d)" % (len(out), a.out, dropped))


if __name__ == "__main__":
    sys.exit(main())
