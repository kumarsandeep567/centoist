"""Rescore a track's active roles after a new resume version (CLAUDE.md -> Triage). No browser.

    python -I -X utf8 toolkit/cli/rescore.py list TRACK WORK/rescore [--scores 4,5] [--status found] [--split 2]
                 [--grep "java|terraform"] [--base REV]
        writes WORK/rescore/list-1.txt .. list-N.txt (job file paths, round-robin) and diff.txt (git diff of the
        track's .md resume: uncommitted or the last commit, or since REV with --base), and prints the counts.
        --grep keeps only roles whose Why / Gaps / JD match (what the new version changed)
    python -I -X utf8 toolkit/cli/rescore.py brief WORK/rescore/list-1.txt | jobs/A.md jobs/B.md ...
        per file: score / title / company / location, Why it matched, Gaps, and the JD's requirement lines
    python -I -X utf8 toolkit/cli/rescore.py apply WORK/rescore/results.json --version SHA --track TRACK [--dry]

Give each list to one fresh subagent with prompts/resume_rescore.md; it returns results JSON (format in that file).
`apply` is idempotent (a file already rescored for this version is skipped, so a failed run can be re-run):
for each changed row it adds a "Rescored <date> against <TRACK> resume <SHA>: old -> new. reason." block with the
bullet mappings under ## Why it matched, an optional line under ## Gaps, sets score:, and moves 6+ to ready_to_fill
through set_status.py. A row may also carry "resume": "<track>" to re-choose the track (run apply with --track/--version
of that resume). "duplicates" rows are set to skipped with a note naming the file kept.
"""
import datetime, glob, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import resume_eval as _rev
except Exception:   # brief still works without the keyword line
    _rev = None

PIPE = jobfiles.PIPELINE
import profile as _profile
SET_STATUS = os.path.join(PIPE, "toolkit", "cli", "set_status.py")
REQ = re.compile(r"\b(\d+\+?\s*(-|to|–)?\s*\d*\+?\s*years?|degree|PhD|clearance|citizen|new grad|graduat|Bachelor|Master|"
                 r"requir|must|qualif|proficien|experience (with|in)|familiar)", re.I)


def section(t, name):
    m = re.search(r"^## " + re.escape(name) + r"\s*\n(.*?)(?=^## |\Z)", t, re.M | re.S)
    return m.group(1).strip() if m else ""


def cmd_list(track, out, scores=("4", "5"), status="found", split=2, grep=None, base=None):
    files = []
    rx = re.compile(grep, re.I) if grep else None
    for p in jobfiles.paths(closed=False):   # jobs/ + jobs/parked/ (4-5 found roles live in parked/)
        fm = jobfiles.read(p)
        if _profile.job_track(fm) == track and fm.get("status") == status and fm.get("score") in scores:
            if rx:
                # --grep: only roles whose Why / Gaps / JD mention what the new version changed; the rest cannot move
                t = open(p, encoding="utf-8").read()
                if not (rx.search(section(t, "Gaps")) or rx.search(section(t, "Why it matched")) or rx.search(section(t, "Job description"))):
                    continue
            files.append(p.replace("\\", "/"))
    os.makedirs(out, exist_ok=True)
    for i in range(split):
        part = files[i::split]
        open(os.path.join(out, f"list-{i + 1}.txt"), "w", encoding="utf-8").write("\n".join(part) + "\n")
        print(f"list-{i + 1}.txt: {len(part)}")
    md = _profile.resume_path(track, "md")
    if md.is_file():
        rel = _profile.rel(md, _profile.PROFILE)
        git = lambda *c: subprocess.run(["git", "-C", _profile.PROFILE, *c], capture_output=True, text=True, encoding="utf-8").stdout
        if base:   # --base REV: everything since the version these roles were scored against
            d = git("diff", base, "--", rel)
        else:
            d = git("diff", "HEAD", "--", rel) or git("log", "-p", "-1", "--format=commit %h %s", "--", rel)   # uncommitted, else last commit
        open(os.path.join(out, "diff.txt"), "w", encoding="utf-8").write(d)
        print("diff.txt:", len(d.splitlines()), "lines of", rel)
    print(len(files), f"{track} files, status {status}, score in {','.join(scores)}")


def cmd_brief(paths):
    for p in paths:
        t = open(p, encoding="utf-8").read()
        fm = jobfiles.frontmatter(t)
        print("#####", os.path.basename(p), "| score", fm.get("score"), "|", fm.get("title"), "|", fm.get("company"),
              "|", fm.get("location"), "| resume", fm.get("resume"), "| status", fm.get("status"))
        print("WHY:", section(t, "Why it matched")[:700].replace("\n", " "))
        print("GAPS:", section(t, "Gaps")[:700].replace("\n", " "))
        try:   # keyword match is part of scoring: the JD's required skills vs the track resume
            tr = _profile.job_track(fm)
            if tr and _rev:
                print("KEYWORDS:", _rev.keyword_summary(section(t, "Job description"), tracks=(tr,)) or "no lexicon skills")
        except Exception as e:
            print("KEYWORDS: unavailable", type(e).__name__)
        lines = [l.strip() for l in section(t, "Job description").split("\n") if l.strip() and REQ.search(l)]
        print("JD:", " || ".join(l[:220] for l in lines[:16]))
        print()


def cmd_apply(results, version, track, dry=False):
    R = json.load(open(results, encoding="utf-8-sig"))
    rows, dups = R.get("rows", R), R.get("duplicates", {})
    tag = f"Rescored {datetime.date.today().isoformat()} against {track} resume {version}"
    up, mid, same, done = [], [], 0, 0
    for base, r in rows.items():
        if base in ("rows", "duplicates"):
            continue
        path = jobfiles.find(base if base.endswith(".md") else base + ".md")
        t = open(path, encoding="utf-8").read()
        fm = jobfiles.frontmatter(t)
        old, new = fm.get("score"), int(r["score"])
        seen = f"against {track} resume {version}".lower() in t.lower()
        if r.get("resume") and r["resume"] != fm.get("resume") and not dry:
            jobfiles.set_fields(path, {"resume": r["resume"]})
            t = open(path, encoding="utf-8").read()
            if str(new) == old and not seen:
                same += 1
                t = t.replace("\n## Why it matched\n", f"\n## Why it matched\n\nResume re-chosen {datetime.date.today().isoformat()}: "
                              f"{fm.get('resume')} -> {r['resume']}, score unchanged at {new}. {r.get('reason', '').rstrip('.')}.\n", 1)
                jobfiles.write(path, t)
                continue
        if str(new) == old and not seen:
            same += 1
            continue
        if seen:   # applied on an earlier run: the file's score is the one that was written
            done += 1
            new = int(old)
        else:
            assert "\n## Why it matched\n" in t, f"{base}: no '## Why it matched' section"
            block = f"\n{tag}: {old} -> {new}. {r.get('reason', '').rstrip('.')}.\n" + "".join(f"- {m}\n" for m in r.get("maps") or [])
            t = t.replace("\n## Why it matched\n", "\n## Why it matched\n" + block, 1)
            if r.get("gap"):
                t = t.replace("\n## Gaps\n", "\n## Gaps\n- " + r["gap"] + "\n", 1)
            if not dry:
                jobfiles.write(path, t)
                jobfiles.set_fields(path, {"score": new})
                path = jobfiles.place(path)   # a found 6 rescored to 5 goes to parked/, a parked 5 at 6+ comes back
        (up if new >= 6 else mid).append((new, os.path.basename(path), old))
    for new, base, old in up:
        path = jobfiles.find(base)
        if dry or jobfiles.read(path).get("status") != "found":
            continue
        _status(path, "ready_to_fill", f"{datetime.date.today().isoformat()}: rescored {old} -> {new} against {track} resume {version}")
    for base, keep in dups.items():
        path = jobfiles.find(base if base.endswith(".md") else base + ".md")
        if not dry and jobfiles.read(path).get("status") != "skipped":
            _status(path, "skipped", f"{datetime.date.today().isoformat()}: duplicate of {keep}")
    print(f"{'DRY ' if dry else ''}{len(up)} at 6+ (ready_to_fill), {len(mid)} changed below 6, {same} unchanged, "
          f"{done} already done for {version}, {len(dups)} duplicates skipped")
    for new, base, old in sorted(up, reverse=True):
        print(f"  {old} -> {new}  {base}")


def _status(path, status, note):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", SET_STATUS, path, status, note], capture_output=True, text=True)
    if r.returncode:   # re-running apply retries it; set_status no longer duplicates its note
        print("STATUS FAILED", os.path.basename(path), (r.stdout + r.stderr)[-300:])


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if not a or a[0] not in ("list", "brief", "apply"):
        sys.exit(__doc__)
    if a[0] == "list":
        cmd_list(a[1], a[2], tuple(opt("--scores", "4,5").split(",")), opt("--status", "found"), int(opt("--split", "2")),
                 opt("--grep"), opt("--base"))
    elif a[0] == "brief":
        ps = a[1:]
        if len(ps) == 1 and ps[0].endswith(".txt"):
            ps = open(ps[0], encoding="utf-8-sig").read().split()
        cmd_brief(ps)
    else:
        cmd_apply(a[1], opt("--version"), opt("--track"), "--dry" in a)
