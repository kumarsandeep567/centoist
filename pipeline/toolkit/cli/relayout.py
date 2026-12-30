"""Move every job file to the folder jobfiles.folder() names.

    python -I -X utf8 toolkit/cli/relayout.py            dry run: counts per destination and a sample
    python -I -X utf8 toolkit/cli/relayout.py --write    move them (git mv for tracked files, a plain move otherwise)

jobs/                               active (ready_to_fill, ready_for_review, submitted, interviewing, deferred, found 6+)
jobs/parked/                        found scored under 6, not closed yet
jobs/closed/applied/                closed files that went out (applied: date, rejected, submitted + no_response)
jobs/closed/never-applied/YYYY-MM/  closed, never applied (skipped, stale found); YYYY-MM = the file name's date prefix

Idempotent: a second run moves nothing. File contents are never edited; run toolkit/cli/relink.py afterwards (or
scripts/build_index.py, which runs it) so path mentions follow the files.
"""
import collections
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402

CHUNK = 150   # paths per git mv call (Windows command lines stop near 32k characters)


def rel(p):
    return os.path.relpath(p, os.path.dirname(jobfiles.JOBS)).replace("\\", "/")


def plan(today=None):
    """[(src, dst_dir)] for every file not in its folder, plus [(path, error)] for files that could not be placed."""
    moves, errors = [], []
    for p in jobfiles.paths():
        try:
            want = jobfiles.folder_path(jobfiles.folder(jobfiles.read(p), os.path.basename(p), today=today))
        except (ValueError, OSError) as e:   # an unreadable found: date, a file that vanished
            errors.append((p, "%s: %s" % (type(e).__name__, e)))
            continue
        if os.path.normcase(os.path.dirname(os.path.abspath(p))) != os.path.normcase(os.path.abspath(want)):
            moves.append((p, want))
    return moves, errors


def tracked(jobs):
    """Absolute normcased paths git tracks under jobs/ (empty when jobs/ is not in a git checkout)."""
    try:
        r = subprocess.run(["git", "ls-files", "-z", "--", "."], cwd=jobs, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return set()
    if r.returncode:
        return set()
    return {os.path.normcase(os.path.abspath(os.path.join(jobs, f)))
            for f in r.stdout.decode("utf-8", "replace").split("\0") if f}


def move(moves, out=print):
    """Do the moves. Returns (moved, skipped because the destination name already exists)."""
    jobs = jobfiles.JOBS
    git = tracked(jobs)
    by_dst = collections.defaultdict(list)
    clash = []
    planned = set()   # destinations taken earlier in this run: two same-named sources bound for one folder
    for src, dst in moves:
        target = os.path.normcase(os.path.abspath(os.path.join(dst, os.path.basename(src))))
        if target in planned or os.path.exists(os.path.join(dst, os.path.basename(src))):
            clash.append(src)
            continue
        planned.add(target)
        by_dst[dst].append(src)
    n = 0
    for dst, srcs in sorted(by_dst.items()):
        os.makedirs(dst, exist_ok=True)
        tr = [s for s in srcs if os.path.normcase(os.path.abspath(s)) in git]
        for i in range(0, len(tr), CHUNK):
            part = tr[i:i + CHUNK]
            r = subprocess.run(["git", "mv", "-k", "--"] + [os.path.relpath(s, jobs) for s in part] + [os.path.relpath(dst, jobs)],
                               cwd=jobs, capture_output=True, text=True)
            if r.returncode:
                out("git mv failed (%s); moving that chunk without git" % r.stderr.strip()[:200])
            for s in part:   # -k skips what git cannot move; move any leftover by hand
                if os.path.exists(s):
                    os.replace(s, os.path.join(dst, os.path.basename(s)))
            n += len(part)
        for s in srcs:
            if os.path.normcase(os.path.abspath(s)) not in git:
                os.replace(s, os.path.join(dst, os.path.basename(s)))
                n += 1
    for s in clash:
        out("  NOT MOVED (a file with that name is already there): %s" % rel(s))
    return n, len(clash)


def summary(moves, out=print, sample=3):
    groups = collections.Counter()
    months = collections.Counter()
    ex = collections.defaultdict(list)
    for src, dst in moves:
        d = rel(dst)
        g = d.rsplit("/", 1)[0] if "/never-applied/" in d else d
        groups[g] += 1
        if g != d:
            months[d] += 1
        if len(ex[g]) < sample:
            ex[g].append("%s -> %s/" % (rel(src), d))
    for g, c in sorted(groups.items()):
        out("%5d -> %s/" % (c, g))
        for e in ex[g]:
            out("        e.g. %s" % e)
    if months:
        out("never-applied month folders: " + ", ".join("%s %d" % (m.rsplit("/", 1)[1], c) for m, c in sorted(months.items())))
    return groups


def main(argv, out=print):
    moves, errors = plan()
    total = len(jobfiles.paths())
    out("%d job file(s); %d not in their folder" % (total, len(moves)))
    summary(moves, out)
    for p, e in errors:
        out("  ERROR (left where it is): %s  %s" % (rel(p), e))
    if "--write" in argv:
        n, clash = move(moves, out)
        out("moved %d file(s)%s; run toolkit/cli/relink.py --write (or scripts/build_index.py) next" % (
            n, ", %d left (name clash)" % clash if clash else ""))
    else:
        out("dry run: --write moves them")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
