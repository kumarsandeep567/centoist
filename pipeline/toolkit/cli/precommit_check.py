"""Pre-commit safety check.

Refuses commits that stage private profile files, Python files with control characters or syntax errors, or broken
toolkit tests.

    python -I -X utf8 pipeline/toolkit/cli/precommit_check.py          (run by .git/hooks/pre-commit)
    python -I -X utf8 pipeline/toolkit/cli/precommit_check.py --install  (writes that hook)

Checks, on what is STAGED (the index, not the working tree):
  1. private paths (the root .gitignore's private list): profile/ (and CENTOIST_PROFILE when inside the repo); any
     form-answers.json, consents.json or answers-private.md outside profile.example/; references*,
     .form-log/, .env, resume-evals/, resumes/archive/drafts/; root-level answers.md, resumes/, essays/, experience/;
     your job files and pipeline state (pipeline/jobs/, jobs.db, the generated README.md / NEEDS-YOU.md, reminders/,
     WORK/, interview-prep/, the watch / notify / Telegram state files); .claude/settings.local.json and the tg-nudge state dir;
     any inbox/ folder at any depth, in any letter case (setup source files). profile.example/ is the synthetic example profile and is
     allowed, except an inbox/ inside it.
  2. every staged .py file: no control characters (\\x00-\\x08, \\x0b, \\x0c, \\x0e-\\x1f, \\x7f) and it parses (ast)
  3. when a pipeline .py file is staged: the toolkit test suite passes (run on the working tree)
Never bypass it with --no-verify; fix the cause.
"""
import ast
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile

ROOT = _profile.ROOT
PIPE = _profile.PIPELINE
PY = next((p for p in (os.path.join(ROOT, ".venv", "Scripts", "python.exe"), os.path.join(ROOT, ".venv", "bin", "python"))
           if os.path.exists(p)), sys.executable)

EXAMPLE = "profile.example/"   # the synthetic example profile: committed on purpose
INBOX = (r"(?i)(^|/)inbox/", "setup source files (resumes, LinkedIn export), local only")   # refused anywhere, the example too
PRIVATE = [
    INBOX,
    *(("^" + re.escape(_profile.rel(p, ROOT)) + "/", "local profile") for p in
      {_profile.DEFAULT_PROFILE, _profile.PROFILE} if ROOT in p.parents),
    (r"^profile/", "local profile"),
    (r"(^|/)form-answers\.json(\.[^/]*)?$", "form-answers.json is local only"),
    (r"(^|/)consents\.json$", "consents.json records the user's own consents, local only"),
    (r"(^|/)submit-approvals\.json(\.[^/]*)?$", "submit-approvals.json holds the user's per-form send approvals, local only"),
    (r"(^|/)answers-private\.md$", "answers-private.md holds the sensitive answers, local only"),
    (r"(^|/)\.form-log/", "the answers-sent log holds raw form answers (address, self-ID), local only"),
    (r"(^|/)references(\.md$|/)", "references hold third-party data, local only"),
    (r"(^|/)\.env$", ".env holds keys"),
    (r"(^|/)resume-evals/", "resume-evals/ is never committed"),
    (r"(^|/)resumes/archive/drafts/", "resumes/archive/drafts/ is scratch renders"),
    (r"^answers\.md$", "a root-level answers.md is your profile: keep it in profile/"),
    (r"^(resumes|essays|experience)/", "root-level profile data: keep it in profile/"),
    (r"^pipeline/jobs(/|\.db)", "your job files and their index stay local"),
    (r"^pipeline/(README|NEEDS-YOU)\.md$", "generated from your job files, local only"),
    (r"^pipeline/(reminders|WORK|interview-prep|\.tg-inbox)/", "pipeline state, local only"),
    (r"^pipeline/\.(watch-state|notify-state|tg-state|boards-candidates)\.json", "pipeline state, local only"),
    (r"(^|/)\.claude/settings\.local\.json$", "local Claude Code settings"),
    (r"(^|/)\.claude/tg-nudge/", "the Telegram nudge state and log"),
]
CTRL = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def check_paths(paths):
    """Problems for staged paths that must never be committed."""
    out = []
    for p in paths:
        q = p.replace("\\", "/")
        for rx, why in ([INBOX] if q.startswith(EXAMPLE) else PRIVATE):
            if re.search(rx, q):
                out.append("%s: %s (unstage it: git restore --staged %s)" % (p, why, p))
                break
    return out


def check_source(name, data):
    """Problems in one staged .py file's bytes: control characters, then a parse error."""
    out = []
    for m in CTRL.finditer(data):
        line = data.count(b"\n", 0, m.start()) + 1
        out.append("%s:%d: control character 0x%02x (a '\\b' or similar in a non-raw string?)" % (name, line, m.group(0)[0]))
        if len(out) >= 5:
            break
    try:
        ast.parse(data.decode("utf-8-sig"), filename=name)
    except SyntaxError as e:
        out.append("%s:%s: does not parse: %s" % (name, e.lineno, e.msg))
    except UnicodeDecodeError as e:
        out.append("%s: not UTF-8 (%s)" % (name, e))
    return out


def _git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, check=True).stdout


def staged():
    raw = _git("diff", "--cached", "--name-status", "-z", "--no-renames")
    parts = raw.decode("utf-8", "replace").split("\0")
    return [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]


def run_tests():
    # Centoist #13: git exports GIT_DIR, GIT_INDEX_FILE and the like to its hooks. A test that runs git in a temp repo
    # would inherit them and act on this checkout instead. staged() and _git() above keep the hook environment.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    r = subprocess.run([PY, "-I", "-X", "utf8", "-m", "unittest", "discover", "-s", "toolkit/tests"],
                       cwd=PIPE, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                       env=env)
    tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
    return r.returncode == 0, " | ".join(tail)


def install():
    hook = os.path.join(ROOT, ".git", "hooks", "pre-commit")
    if os.path.exists(hook) and "precommit_check.py" not in open(hook, encoding="utf-8", errors="replace").read():
        sys.exit("a different pre-commit hook exists at %s; not overwriting" % hook)
    with open(hook, "w", encoding="utf-8", newline="\n") as f:
        f.write('#!/bin/sh\n# pipeline safety check (toolkit/cli/precommit_check.py); do not bypass with --no-verify\n'
                'top="$(git rev-parse --show-toplevel)"\n'
                'py="$top/.venv/Scripts/python.exe"; [ -x "$py" ] || py="$top/.venv/bin/python"; '
                '[ -x "$py" ] || py=python3\n'
                'exec "$py" -I -X utf8 "$top/pipeline/toolkit/cli/precommit_check.py"\n')
    if os.name == "posix":
        os.chmod(hook, 0o755)
    print("installed", hook)


def main():
    if "--install" in sys.argv:
        return install()
    items = staged()
    problems = check_paths([p for _, p in items])
    pys = [p for s, p in items if s != "D" and p.endswith(".py")]
    for p in pys:
        problems += check_source(p, _git("show", ":" + p))
    if not problems and any(p.startswith(PIPE.name + "/") for p in pys):
        ok, tail = run_tests()
        if not ok:
            problems.append("toolkit tests fail: %s" % tail)
    if problems:
        print("pre-commit check REFUSED the commit:", file=sys.stderr)
        for x in problems:
            print("  - " + x, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
