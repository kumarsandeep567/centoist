"""Every pointer into the manual still lands: "file.md -> Heading [-> Subheading]" references and #anchor links.

    python -B -I -X utf8 toolkit/tests/test_manual_refs.py    lists dead references as file:line

A heading in a reference ends at punctuation, a closing quote or bracket, or the word "section" or "steps".
It may drop the heading's trailing "(...)". Case and punctuation do not count.
Reads files from disk: no network, no git.
"""
import bisect
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TEXT = {".md", ".py", ".json", ".toml", ".txt", ".yml", ".yaml"}
SKIP_NAMES = {".git", "__pycache__", ".venv", "venv", "env", "node_modules", ".claude", "build", "dist", "inbox"}
# The user's private or generated files (see .gitignore): never read here.
SKIP_PATHS = {"profile", "essays", "experience", "resumes", "references", "resume-evals", "answers.md",
              "answers-private.md", "references.md", "pipeline/jobs", "pipeline/interview-prep", "pipeline/WORK",
              "pipeline/reminders", "pipeline/.form-log", "pipeline/.tg-inbox", "pipeline/README.md",
              "pipeline/NEEDS-YOU.md"}

ARROW = r"\s*(?:->|\u2192)\s*"
CLOSERS = r"[`\"'*)\]]"
# a .md path, then whatever closes its quoting or markdown link, then an arrow
REF = re.compile(r"(?<![\w.{}/-])([\w.{}/-]*\w\.md)(?:[`\"']|\]\([^)\s]*\))*" + ARROW)
MANUAL = re.compile(r"(?:^|/)(?:(?:AGENTS|CLAUDE|claude-operations)\.md|(?:modes|ops)/[^/]+\.md)$")
LINK = re.compile(r"\]\(([^)\s]*)#([^)\s]*)\)")


def files(repo):
    for path in sorted(repo.iterdir()):
        stack = [path]
        while stack:
            p = stack.pop()
            if p.name.lower() in SKIP_NAMES or p.relative_to(repo).as_posix() in SKIP_PATHS or p.is_symlink():
                continue
            if p.is_dir():
                stack.extend(sorted(p.iterdir(), reverse=True))
            elif p.suffix in TEXT and p.resolve() != Path(__file__).resolve():
                yield p


def unfenced(text):
    """(line number, line) of every markdown line outside a code fence."""
    fence = ""
    for number, line in enumerate(text.split("\n"), 1):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if fence:
            if mark and mark.group(1).startswith(fence):
                fence = ""
        elif mark:
            fence = mark.group(1)
        else:
            yield number, line


def headings(path):
    """(level, text) of every heading in a markdown file."""
    found = (re.match(r"(#{1,6}) +(.+)", line) for _, line in unfenced(path.read_text(encoding="utf-8")))
    return [(len(m.group(1)), m.group(2).strip()) for m in found if m]


def anchors(path):
    """The anchors GitHub gives the headings of a file; a repeated heading gets -1, -2."""
    seen, out = {}, set()
    for _, heading in headings(path):
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")
        out.add("%s-%d" % (slug, seen[slug]) if slug in seen else slug)
        seen[slug] = seen.get(slug, 0) + 1
    return out


def paragraphs(path, text):
    """(joined text, [(offset, line number)]) per paragraph, so a reference wrapped over two lines reads as one."""
    marker = r"^\s*#?\s*" if path.suffix == ".py" else r"^\s*>?\s*"
    joined, starts = "", []
    for number, line in enumerate(text.split("\n"), 1):
        body = re.sub(marker, "", line).rstrip()
        new_block = path.suffix == ".md" and re.match(r"\s*(#|\||[-*+] |\d+\. )", line)
        if joined and (not body or new_block):
            yield joined, starts
            joined, starts = "", []
        if body:
            joined += " " if joined else ""
            starts.append((len(joined), number))
            joined += body
    if joined:
        yield joined, starts


def names(heading):
    """The words of a heading, and of the heading without its trailing "(...)", as patterns."""
    for name in (heading, re.sub(r"\s*\([^()]*\)$", "", heading)):
        yield r"[^a-z0-9>]+".join(re.findall(r"[a-z0-9]+", name.lower()))


def chain_error(rest, heads):
    """What is wrong with the "Heading -> Subheading ..." that starts `rest`, or None."""
    scope = range(len(heads))
    while True:
        best, end = None, 0
        for i in scope:
            for words in names(heads[i][1]):
                m = re.match(r"[^a-z0-9>]*" + words + r"(?![a-z0-9])", rest, re.I)
                if m and m.end() > end:
                    best, end = i, m.end()
        if best is None:
            return "no %s %r" % ("heading" if len(scope) == len(heads) else "subheading there", rest[:50])
        tail = rest[end:]
        arrow = re.match(CLOSERS + "*" + ARROW, tail)
        if not arrow:
            if re.match(CLOSERS + r"|\s*(?:$|[.,;:(|])|\s+(?:sections?|steps?)\b", tail):
                return None
            return "heading is not followed by punctuation: %r" % rest[:50]
        rest = tail[arrow.end():]
        if re.match(r"steps? \d", rest):
            return None
        level = heads[best][0]
        scope = []
        for i in range(best + 1, len(heads)):
            if heads[i][0] <= level:
                break
            scope.append(i)


def references(repo, path, text):
    """(line number, target file or None, path as written, text after the arrow) of each reference."""
    for joined, starts in paragraphs(path, text):
        for m in REF.finditer(joined):
            written, rest = m.group(1), joined[m.end():]
            manual = MANUAL.search(written)
            # other .md files: only a capitalised or quoted target is a heading, not the next step of a workflow
            if "{" in written or not (manual or re.match(r"[`'*]*[\"A-Z]", rest)):
                continue
            bases = (path.parent, repo / "pipeline", repo, repo / "profile.example")
            target = next((b / written for b in bases if (b / written).is_file()), None)
            line = starts[bisect.bisect_right([o for o, _ in starts], m.start()) - 1][1]
            yield line, target, written, rest


def dead(repo):
    """(dead references and anchor links as "file:line: problem", number of each checked)."""
    bad, checked = [], 0
    for path in files(repo):
        where = path.relative_to(repo).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for line, target, written, rest in references(repo, path, text):
            checked += 1
            error = chain_error(rest, headings(target)) if target else "no such file"
            if error:
                bad.append("%s:%d: %s: %s" % (where, line, written, error))
        if path.suffix != ".md":
            continue
        for line, body in unfenced(text):
            for link, anchor in LINK.findall(body):
                if "://" in link or (link and not link.endswith(".md")):
                    continue
                checked += 1
                target = path.parent / link if link else path
                if not target.is_file():
                    bad.append("%s:%d: %s: no such file" % (where, line, link))
                elif anchor not in anchors(target):
                    bad.append("%s:%d: %s#%s: dead anchor" % (where, line, link, anchor))
    return bad, checked


def main():
    bad, checked = dead(REPO)
    print("\n".join(bad + ["%d checked, %d dead" % (checked, len(bad))]))
    return 1 if bad else 0


BAKERY = """# Bakery
## Ovens (gas, electric)
### Preheat
## Glaze
```
## Hidden in a fence
```
## Glaze
"""


class Repository(unittest.TestCase):
    def test_every_manual_reference_resolves(self):
        bad, checked = dead(REPO)
        self.assertEqual(bad, [])
        self.assertGreater(checked, 60)     # a checker that finds nothing proves nothing


class Checker(unittest.TestCase):
    def check(self, note, name="notes.md"):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "pipeline" / "modes").mkdir(parents=True)
            (repo / "pipeline" / "toolkit").mkdir()
            (repo / "pipeline" / "modes" / "bake.md").write_text(BAKERY, encoding="utf-8")
            (repo / "pipeline" / "CLAUDE.md").write_text("## Claude Code only\n", encoding="utf-8")
            (repo / "pipeline" / "toolkit" / name).write_text(note, encoding="utf-8")
            return dead(repo)

    def assertDead(self, note, problem, line=1, name="notes.md"):
        bad, _ = self.check(note, name)
        self.assertEqual(len(bad), 1, "%r: %s" % (note, bad))
        self.assertIn(problem, bad[0])
        self.assertIn(":%d: " % line, bad[0])

    def test_good_references_pass(self):
        note = "\n".join([
            "See modes/bake.md -> Ovens (gas, electric) -> Preheat.",
            'See `../modes/bake.md` -> "Glaze" (steps 1-3).',
            "See [`bake`](../modes/bake.md) and [`modes/bake.md`](../modes/bake.md) -> ovens GAS electric, steps 2-4.",
            "See modes/bake.md -> Ovens (gas, electric) -> step 6.",
            "See modes/bake.md -> Ovens -> Preheat.",
            "Wrapped: (modes/bake.md -> Ovens (gas,",
            "electric) -> Preheat), CLAUDE.md -> Claude Code only.",
            "[Preheat](../modes/bake.md#preheat) [again](../modes/bake.md#glaze-1) [web](https://example.com/a.md#x)",
            "A workflow, not a reference: `triage.md` -> `merge.py`.",
        ])
        bad, checked = self.check(note)
        self.assertEqual(bad, [])
        self.assertEqual(checked, 9)

    def test_python_comment_wrapped_over_two_lines(self):
        self.assertEqual(self.check("# see modes/bake.md ->\n# Glaze; then stop\n", "x.py"), ([], 1))
        self.assertDead("x = 1\n# see modes/bake.md ->\n# Frosting\n", "no heading", 2, "x.py")

    def test_missing_file(self):
        self.assertDead("\nSee modes/proof.md -> Glaze.", "no such file", 2)

    def test_missing_heading(self):
        self.assertDead("See modes/bake.md -> Frosting.", "no heading")
        self.assertDead("See modes/bake.md -> Hidden in a fence.", "no heading")
        self.assertDead("See modes/bake.md -> Glazed buns.", "no heading")
        self.assertDead("See modes/bake.md -> Glaze them.", "not followed by punctuation")

    def test_wrong_parent(self):
        self.assertDead("See modes/bake.md -> Glaze -> Preheat.", "no subheading there")

    def test_rule_that_moved_out_of_claude_md(self):
        self.assertDead("See CLAUDE.md -> Ovens.", "no heading")

    def test_dead_anchor(self):
        self.assertDead("[x](../modes/bake.md#frosting)", "dead anchor")
        self.assertDead("[x](../modes/proof.md#glaze)", "no such file")


if __name__ == "__main__":
    sys.exit(main())
