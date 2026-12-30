"""Move job files to the folder jobfiles.folder() names (modes/jobfiles.md -> Repo layout).

    python -I -X utf8 toolkit/cli/close_stale.py            list what would move (dry run)
    python -I -X utf8 toolkit/cli/close_stale.py --write    move them (git sees renames; commit with the run)

Moves every active file jobfiles.is_closed() calls closed: status rejected / skipped, `found` with a score under 6
and a `found` date over jobfiles.STALE_DAYS (30) days old, and `submitted` with outcome no_response (into
jobs/closed/applied/ or jobs/closed/never-applied/YYYY-MM/), and any other file not in its folder (a `found` file
scored under 6 goes to jobs/parked/). A submitted file
with no outcome jobfiles.NO_RESPONSE_DAYS (30) days after `applied` first gets outcome no_response (event dated
applied + 30; rejection inferred, reopened by any later email through set_status.py). Readers check
every folder (jobfiles.paths / find).
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402


def stale(today=None):
    return [p for p in jobfiles.paths(closed=False) if jobfiles.is_closed(jobfiles.read(p), today=today)]


def misplaced(today=None):
    """Every job file (any folder) that is not where jobfiles.folder() puts it: parked moves, files left flat in
    closed/ by the old layout, and the closed ones stale() lists."""
    out = []
    for p in jobfiles.paths():
        want = jobfiles.folder_path(jobfiles.folder(jobfiles.read(p), os.path.basename(p), today=today))
        if os.path.normcase(os.path.dirname(os.path.abspath(p))) != os.path.normcase(os.path.abspath(want)):
            out.append(p)
    return out


def _in_closed(p):
    return os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(os.path.abspath(jobfiles.CLOSED)) + os.sep)


def silent(today=None):
    """Submitted files with no reply NO_RESPONSE_DAYS after applied (to be marked no_response), in jobs/ or in
    closed/ (a submitted file left in closed/ with no outcome gets marked too)."""
    return [p for p in jobfiles.paths() if jobfiles.no_response_due(jobfiles.read(p), today=today)]


def undated(today=None):
    """Submitted files with no outcome whose applied date is blank or unreadable: never marked, so they are listed."""
    out = []
    for p in jobfiles.paths():
        fm = jobfiles.read(p)
        if fm.get("status") == "submitted" and not fm.get("outcome"):
            try:
                datetime.date.fromisoformat(str(fm.get("applied") or "")[:10])
            except ValueError:
                out.append(p)
    return out


def main(argv):
    quiet = silent()
    print("%d submitted file(s) with no reply %d+ days after applying%s" % (
        len(quiet), jobfiles.NO_RESPONSE_DAYS, ": marking outcome no_response" if "--write" in argv else " (--write marks them no_response)"))
    for p in undated():
        print("  NO APPLIED DATE (never marked; fix applied:): %s" % os.path.relpath(p, jobfiles.PIPELINE).replace("\\", "/"))
    if "--write" in argv:
        for p in quiet:
            jobfiles.mark_no_response(p)   # active ones move with stale() below; closed ones stay put
    ps = stale() if "--write" in argv else stale() + [p for p in quiet if not _in_closed(p)]
    for p in ps[:20]:
        fm = jobfiles.read(p)
        print("  %s | %s | score %s | found %s" % (os.path.basename(p)[:70], fm.get("status"), fm.get("score"),
                                                   str(fm.get("found") or "")[:10]))
    if len(ps) > 20:
        print("  ... and %d more" % (len(ps) - 20))
    # dry run: a silent file about to be marked no_response is not 'other' (it goes to closed/applied/ once marked)
    seen = {os.path.normcase(os.path.abspath(p)) for p in ps + ([] if "--write" in argv else quiet)}
    other = [p for p in misplaced() if os.path.normcase(os.path.abspath(p)) not in seen]
    if "--write" in argv:
        # count only real moves: place() leaves a file where it is when its name is already taken at the destination
        def _move(group):
            moved, left = 0, []
            for p in group:
                if jobfiles.place(p) != p:
                    moved += 1
                else:
                    left.append(p)
            return moved, left
        moved, left = _move(ps)
        print("moved %d file(s) to jobs/closed/" % moved)
        moved_o, left_o = _move(other)
        if other:
            print("moved %d other file(s) to their folder (jobs/parked/ and back, old flat closed/)" % moved_o)
        for p in left + left_o:
            print("  NOT MOVED (a file with that name is already at the destination): %s"
                  % os.path.relpath(p, jobfiles.PIPELINE).replace("\\", "/"))
        if left or left_o:
            print("%d file(s) not moved (name clash); resolve the duplicate by hand" % len(left + left_o))
    else:
        print("%d file(s) would move to jobs/closed/ (dry run; --write moves them)" % len(ps))
        if other:
            print("%d other file(s) would move to their folder (jobs/parked/ and back, old flat closed/)" % len(other))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
