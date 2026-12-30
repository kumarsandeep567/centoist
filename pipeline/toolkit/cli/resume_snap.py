"""Resume archive: which exact resume each application used. No browser.

    python -I -X utf8 toolkit/cli/resume_snap.py snap [PATH ...]        # archive these (default: each track's current PDF)
    python -I -X utf8 toolkit/cli/resume_snap.py history [TRACK]        # versions per track, and the jobs that got each
    python -I -X utf8 toolkit/cli/resume_snap.py record jobs/FILE.md PATH  # set resume_file / resume_sha by hand
    python -I -X utf8 toolkit/cli/resume_snap.py backfill [--write]     # older applications with no resume_sha
    python -I -X utf8 toolkit/cli/resume_snap.py show jobs/FILE.md       # path of the archived copy that was sent

Backfill is exact only when the resume the job used was last modified before the job was found (so the file
on disk now is the one that was sent). Otherwise it writes resume_sha: unknown and says why.
"""
import datetime
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import resume_archive as ra
import profile as _profile
import jobfiles

JOBS = os.path.join(ra.PIPELINE, "jobs")
# statuses where a resume was actually sent (not ready_for_review: a held form may have a resume attached but was never submitted).
SENT = {"submitted", "interviewing", "rejected"}
SUBMIT_NOTE = re.compile(r"^(\d{4}-\d{2}-\d{2})\b[^\n]*?(?:\bSUBMITTED\b|\b[Ss]ubmitted (?:via|on|through|to|with)\b)", re.M)


def mtime(p):
    return datetime.datetime.fromtimestamp(os.path.getmtime(p)).astimezone()


def backfill(write):
    current = {t: ra.current(t) for t in _profile.tracks()}
    names = [os.path.basename(p) if p else _profile.resume_filename(t, "pdf") for t, p in current.items()]
    named_rx = re.compile("|".join(map(re.escape, names)) or r"(?!)")
    n = {}
    for f in sorted(glob.glob(os.path.join(JOBS, "**", "*.md"), recursive=True)):
        t = open(f, encoding="utf-8").read()
        fm = ra.frontmatter(t)
        if fm.get("status") not in SENT or fm.get("resume_sha"):
            continue
        notes = jobfiles.section(t, "Notes", to_end=True) or ""   # our heading line, above the JD (#7)
        named = named_rx.findall(notes)
        cur = current.get(_profile.job_track(fm))
        name = named[-1] if named else (os.path.basename(cur) if cur else None)
        how = "named in Notes" if named else f"resume: {fm.get('resume')}, not named in Notes"
        # earliest the upload can have happened: the recorded submit day (applied:, else a SUBMITTED note line;
        # not any line that merely mentions "submit"), else when the job was found
        found = datetime.datetime.fromisoformat(fm["found"]) if fm.get("found") else None
        sub = [fm["applied"]] if fm.get("applied") else [m.group(1) for m in SUBMIT_NOTE.finditer(notes)]
        since, what = found, "this job was found"
        if sub:
            day = datetime.datetime.fromisoformat(sub[0]).astimezone()
            if not found or day > found:
                since, what = day, f"the {sub[0]} submit day"
        path = next((p for p in [cur, *current.values()] if p and os.path.basename(p) == name), None)
        if not path or not os.path.exists(path):
            fields = {"resume_sha": "unknown", "resume_evidence": f"{how}; file {name} not on disk"}
        elif since and mtime(path) < since:
            rec = ra.snap(path)
            ev = f"{how}; {name} last changed {mtime(path):%Y-%m-%d %H:%M}, before {what}"
            fields = {"resume_file": rec["file"], "resume_sha": rec["sha"], "resume_evidence": ev}
        else:
            fields = {"resume_sha": "unknown",
                      "resume_evidence": f"{how}; {name} changed {mtime(path):%Y-%m-%d %H:%M}, after {what}"}
        key = (fields["resume_sha"] != "unknown", name)
        n[key] = n.get(key, 0) + 1
        print(f"{fields['resume_sha']:12} {os.path.basename(f)[:70]:70} {fields['resume_evidence'][:90]}")
        if write:
            ra.write_fields(f, fields)
    print("\nsummary:", {f"{'exact' if k[0] else 'unknown'} {k[1]}": v for k, v in n.items()})


def history(tracks):
    vers = [json.loads(l) for l in open(ra.VERSIONS, encoding="utf-8")] if os.path.exists(ra.VERSIONS) else []
    used = {}
    for f in glob.glob(os.path.join(JOBS, "**", "*.md"), recursive=True):
        sha = ra.frontmatter(open(f, encoding="utf-8").read()).get("resume_sha")
        used.setdefault(sha, []).append(os.path.basename(f))
    for t in tracks:
        cur = ra.current(t)
        cur_sha = ra.sha12(cur) if cur else None
        print(f"== {t}: current {_profile.rel(cur) if cur else '-'} ({cur_sha or '-'})")
        for v in sorted((v for v in vers if v.get("track") == t), key=lambda v: v["modified"]):
            jobs = used.get(v["sha"], [])
            mark = "*" if v["sha"] == cur_sha else " "
            print(f" {mark} {v['sha']}  modified {v['modified'][:16]}  {v['file']}  sent to {len(jobs)} jobs")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "snap":
        for p in a[1:] or [c for c in map(ra.current, _profile.tracks()) if c]:
            r = ra.snap(p)
            print(r["sha"], r["file"], "<-", r["source"])
    elif a[0] == "record":
        r = ra.snap(a[2])
        ra.write_fields(a[1], {"resume_file": r["file"], "resume_sha": r["sha"], "resume_evidence": "recorded by hand"})
        print(a[1], r["file"])
    elif a[0] == "history":
        history(a[1:] or _profile.tracks())
    elif a[0] == "backfill":
        backfill("--write" in a)
    elif a[0] == "show":
        fm = ra.frontmatter(open(a[1], encoding="utf-8").read())
        print(os.path.join(_profile.PROFILE, fm["resume_file"]) if fm.get("resume_file") else "no resume_file", "|",
              fm.get("resume_sha"), "|", fm.get("resume_evidence"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
