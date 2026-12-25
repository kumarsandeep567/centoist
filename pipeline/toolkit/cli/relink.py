"""Rewrite job file path mentions in the repo's markdown to each file's current folder (job files move between
jobs/, jobs/parked/, jobs/closed/applied/ and jobs/closed/never-applied/YYYY-MM/, so a note that says
`jobs/closed/YYYY-MM-DD-example-swe.md` follows the file).

    python -I -X utf8 toolkit/cli/relink.py            dry run: per-file counts, total, names that resolve nowhere
    python -I -X utf8 toolkit/cli/relink.py --write    edit the files
    python -I -X utf8 toolkit/cli/relink.py --write --quiet   one summary line (scripts/build_index.py runs this)

A mention is `jobs/<name>.md`, `jobs/closed/<name>.md` or any of the current folders (a `pipeline/` or `../` prefix
stays as it is). Only the `jobs/...` part changes, and only when <name> is a job file that exists (jobfiles.index());
`jobs/FILE.md` placeholders and deleted files are left alone and listed. Line endings and everything else in the file
are kept byte for byte.

Scope (tracked or untracked-not-ignored *.md, from git ls-files): essays/, experience/, interview-prep/ (repo root and
pipeline/), pipeline/*.md except README.md (generated) and CLAUDE.md / AGENTS.md (instructions), and the job
files under pipeline/jobs/.
"""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles  # noqa: E402
import profile as _profile

PIPE = jobfiles.PIPELINE
REPO = os.path.dirname(PIPE)
SKIP_TOP = {"README.md", "CLAUDE.md", "AGENTS.md"}
# jobs/[closed/[applied/|never-applied/<month>/]|parked/]<name>.md, not preceded by a word char, '.' or '-'
# (amazon.jobs/..., my-jobs/...), and not followed by a word char, '-' or '.' + a word char (.mdx, .md-old, .md.bak)
MENTION = re.compile(r"(?<![\w.\-])jobs/(?:closed/(?:applied/|never-applied/(?:\d{4}-\d{2}|undated)/)?|parked/)?"
                     r"([A-Za-z0-9][\w.\-]*?\.md)(?![\w\-]|\.\w)")


def scope(repo=REPO, pipe=PIPE):
    """The markdown files relink edits, as absolute paths."""
    rel_pipe = os.path.relpath(pipe, repo).replace("\\", "/")
    rel_pipe = "" if rel_pipe == "." else rel_pipe + "/"
    dirs = ["interview-prep", rel_pipe + "interview-prep", rel_pipe + "jobs"]
    # Explicit alternate roots (e.g. a standalone index) stay confined to that tree.
    local = os.path.normcase(os.path.abspath(repo)) == os.path.normcase(REPO)
    if not local:
        dirs += [_profile.ESSAYS.name, _profile.EXPERIENCE.name]
    files = None
    try:
        r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md"],
                           cwd=repo, capture_output=True, timeout=60)
        if r.returncode == 0:
            files = [f for f in r.stdout.decode("utf-8", "replace").split("\0") if f]
    except (OSError, subprocess.SubprocessError):
        files = None
    if files is None:   # not a git checkout (tests, a copied tree): walk the same folders
        files = []
        for d in dirs:
            for base, _, names in os.walk(os.path.join(repo, d)):
                files += [os.path.relpath(os.path.join(base, n), repo).replace("\\", "/") for n in names if n.endswith(".md")]
        if os.path.isdir(pipe):
            files += [rel_pipe + n for n in os.listdir(pipe) if n.endswith(".md")]
    out = set()
    for f in files:
        f = f.replace("\\", "/")
        if not f.endswith(".md"):
            continue
        top = f[len(rel_pipe):] if f.startswith(rel_pipe) else None
        if top is not None and "/" not in top:
            if top in SKIP_TOP:
                continue
        elif not any(f.startswith(d + "/") for d in dirs):
            continue
        p = os.path.join(repo, *f.split("/"))
        if os.path.isfile(p):
            out.add(os.path.normpath(p))
    if local:
        # The real profile is gitignored and can also be outside the checkout.
        for folder in (_profile.ESSAYS, _profile.EXPERIENCE):
            out.update(str(p) for p in folder.rglob("*.md") if p.is_file())
    return sorted(out)


def rewrite(text, idx, jobs_dir):
    """(new text, mentions changed, unresolved names) for one file's text."""
    unresolved = set()
    n = 0

    def sub(m):
        nonlocal n
        name = m.group(1)
        p = idx.get(name)
        if not p:
            if name != "FILE.md":
                unresolved.add(name)
            return m.group(0)
        new = "jobs/" + os.path.relpath(p, jobs_dir).replace("\\", "/")
        if new != m.group(0):
            n += 1
        return new

    return MENTION.sub(sub, text), n, unresolved


def _write(path, text, tries=6):
    for i in range(tries):
        try:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.25 * (i + 1))


def run(write=False, quiet=False, repo=REPO, pipe=PIPE, out=print):
    """Relink every file in scope. Returns (files changed, mentions changed, unresolved names)."""
    jobs_dir = os.path.join(pipe, "jobs")
    idx = jobfiles.index(root=jobs_dir)
    files, total, unresolved = 0, 0, {}
    for p in scope(repo, pipe):
        try:
            with open(p, encoding="utf-8", newline="") as f:
                text = f.read()
        except (UnicodeDecodeError, OSError):
            continue
        if "jobs/" not in text:
            continue
        new, n, miss = rewrite(text, idx, jobs_dir)
        rel = _profile.rel(p, repo)
        for name in miss:
            unresolved.setdefault(name, rel)
        if n:
            files += 1
            total += n
            if not quiet:
                out("%4d  %s" % (n, rel))
            if write:
                _write(p, new)
    verb = "rewrote" if write else "would rewrite"
    out("relink: %s %d mention(s) in %d file(s); %d unresolved name(s)%s" % (
        verb, total, files, len(unresolved), "" if write else " (dry run; --write edits)"))
    if not quiet and unresolved:
        for name in sorted(unresolved)[:50]:
            out("  unresolved: %s  (first in %s)" % (name, unresolved[name]))
        if len(unresolved) > 50:
            out("  ... and %d more" % (len(unresolved) - 50))
    return files, total, unresolved


def main(argv):
    run(write="--write" in argv, quiet="--quiet" in argv)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
