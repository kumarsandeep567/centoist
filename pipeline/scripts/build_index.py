"""Rebuild README.md (index of jobs/*.md; jobs/parked/ and jobs/closed/** only as counts), then jobs.db, then relink
the job file path mentions in the repo's markdown to each file's current folder (toolkit/cli/relink.py; fail-soft).
Status order: interviewing, submitted, ready_for_review, ready_to_fill, found; then score descending.

    python -I -X utf8 scripts/build_index.py
"""
import glob, os, re, subprocess, sys
root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "toolkit"))
import jobfiles  # noqa: E402


def md_cell(v):
    """A front matter value as one README table cell (#5): one line, and the characters that end a cell or open a link,
    code span or HTML tag escaped."""
    return re.sub(r"([\\|\[\]`<>])", r"\\\1", jobfiles.clean_val(v))


def md_link(label, url):
    """[label](url) for an http(s) url only (javascript:, data:, file: never become links), else the escaped text."""
    u = jobfiles.valid_http_url(url)
    if not u:
        return md_cell(url)
    return "[%s](%s)" % (md_cell(label), re.sub(r"[()|]", lambda m: "%%%02X" % ord(m.group()), u))


def file_link(label, rel):
    return "[%s](%s)" % (md_cell(label), re.sub(r"[ ()|<>]", lambda m: "%%%02X" % ord(m.group()), rel))


def rows(folder, sub=None):
    """Front matter of job files in root/folder (sub: a glob pattern below it, e.g. '*' for the month folders)."""
    out = []
    pat = os.path.join(root, folder, *( [sub] if sub else []), "*.md")
    for p in sorted(glob.glob(pat)):
        # jobfiles' reader handles '#' inside values (e.g. 'C#/.NET') and files without front matter
        meta = jobfiles.frontmatter(open(p, encoding="utf-8").read())
        if not meta:
            print("build_index: no front matter, skipped", p, file=sys.stderr)
            continue
        out.append(meta | {"file": os.path.relpath(p, root).replace("\\", "/")})
    return out


J = os.path.join
active, parked = rows("jobs"), rows(J("jobs", "parked"))
closed_applied = rows(J("jobs", "closed", "applied"))
closed_never = rows(J("jobs", "closed", "never-applied"), "*")
closed_flat = rows(J("jobs", "closed"))   # left by the old flat layout until toolkit/cli/relayout.py --write
order = ["interviewing", "submitted", "ready_for_review", "ready_to_fill", "deferred", "found", "rejected", "skipped"]
active.sort(key=lambda r: (order.index(r.get("status", "found")) if r.get("status") in order else 99, -(jobfiles.score_of(r) or 0)))
out = ["# Job pipeline index", "", "Generated from `jobs/*.md`. Do not hand-edit. Found roles scored under 6 are in "
       "`jobs/parked/`; finished roles are in `jobs/closed/applied/` (applications) and `jobs/closed/never-applied/YYYY-MM/` "
       "(skipped, stale), and every file is in `jobs.db` (`scripts/build_db.py`).", "",
       "| Company | Title | Score | Status | Resume | ATS | Applied | Link |", "|---|---|---|---|---|---|---|---|"]
for r in active:
    c = lambda k: md_cell(r.get(k, ""))
    out.append(f"| {c('company')} | {file_link(r.get('title', ''), r['file'])} | {c('score')} | {c('status')} | {c('resume')} | "
               f"{c('ats')} | {c('applied')} | {md_link('posting', r.get('url', ''))} |")


def count(rs):
    c = {}
    for r in rs: c[r.get("status", "")] = c.get(r.get("status", ""), 0) + 1
    return ", ".join(f"{k} {c[k]}" for k in order if k in c)


out += ["", "**Counts:** " + count(active), "", "**Parked** (`jobs/parked/`): " + (count(parked) or "none"), "",
        "**Closed, applied** (`jobs/closed/applied/`): " + (count(closed_applied) or "none"), "",
        "**Closed, never applied** (`jobs/closed/never-applied/`): " + (count(closed_never) or "none"), ""]
if closed_flat:
    out += ["**Closed, old flat folder** (`jobs/closed/`, run `toolkit/cli/relayout.py --write`): " + count(closed_flat), ""]
open(os.path.join(root, "README.md"), "w", encoding="utf-8", newline="\n").write("\n".join(out))
print("\n".join(out[-8:]))
subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(root, "scripts", "build_db.py")], check=False)
# keep `jobs/...` mentions in the repo's markdown pointing at each file's current folder. Fail-soft: a
# relink error never breaks the index. Another root (tests) relinks only inside that root.
try:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "toolkit", "cli"))
    import relink  # noqa: E402
    _real = os.path.normcase(os.path.abspath(root)) == os.path.normcase(os.path.abspath(jobfiles.PIPELINE))
    relink.run(write=True, quiet=True, repo=os.path.dirname(root) if _real else root, pipe=root)
except Exception as e:  # noqa: BLE001 (fail-soft by design)
    print("build_index: relink failed (index still rebuilt): %s: %s" % (type(e).__name__, e), file=sys.stderr)
