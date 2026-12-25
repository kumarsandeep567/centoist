"""Resume and essay wording checks shared by the gate and drafting tools."""
import re
import profile as _profile


def _plain(line):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)      # link text only: a repo URL is not a word on the page
    return re.sub(r"\\(.)", r"\1", s).replace("*", "")


def only_when_asked(text, jd):
    if jd is None:
        return []
    out = []
    for rule in _profile.setting("resume_only_when_asked", []):
        rx = re.compile(rule["pattern"], re.I | re.M)
        if rx.search(text) and not rx.search(jd):
            out.append("%s appears in the application but the JD does not ask for it" % rule["label"])
    return out


def wording_warnings(text):
    return ["WARN: %s" % rule["say"] for rule in _profile.setting("wording_avoid", [])
            if re.search(rule["pattern"], text, re.I | re.M)]


def _resume_lines(lines):
    """Project subheadings belong to the same section until the next top-level heading."""
    projects = False
    for line in lines:
        if re.match(r"#\s", line):
            projects = bool(re.search(r"\bprojects\b", line, re.I))
        yield projects, line


def resume_lint(md, jd=None, company=""):
    """Skip job-specific checks when rendering a base resume."""
    lines = (md or "").splitlines()
    plain = [(projects, _plain(line)) for projects, line in _resume_lines(lines)]
    # A project's own stack is independent of the job description.
    outside = "\n".join(line for projects, line in plain if not projects)
    text = "\n".join(line for _, line in plain)
    return only_when_asked(outside, jd) + wording_warnings(text) + (
        projects_lint(lines) if _profile.setting("project_style_checks", False) else [])


def projects_lint(lines):
    """Projects section layout, run only when settings.json "project_style_checks" is true: '## **Name** \\-
    [View on GitHub](url)', Capital Case name, anchor text (never a bare URL), no year, then 2 to 4 bullets; never a
    lone bullet under the section title."""
    out, cur, counts = [], None, []
    for inside, line in _resume_lines(lines):
        if not inside or line.startswith("# "):
            cur = None
            continue
        if line.startswith("## "):
            name = re.match(r"##\s+\**([^*\\\[]+)", line)
            nm = name.group(1).strip() if name else line[3:].strip()
            if nm[:1].islower():
                out.append("project name not in Capital Case: %s" % nm)
            if re.search(r"(?<![(\[])https?://", line) or not re.search(r"\[[^\]]+\]\([^)]+\)", line):
                out.append("project line has no anchor link (write ## **Name** \\- [View on GitHub](url)): %s" % nm)
            if re.search(r"\b(19|20)\d\d\b", _plain(line)):
                out.append("year on a project line (no years on projects): %s" % nm)
            cur = [nm, 0]
            counts.append(cur)
        elif re.match(r"\s*[*\-+]\s+\S", line):
            if cur is None:
                out.append("a bullet under the Projects title with no project line above it (use the role layout)")
                cur = ["(no project line)", 0]
                counts.append(cur)
            cur[1] += 1
    for nm, n in counts:
        if not 2 <= n <= 4:
            out.append("project %s has %d bullet(s) (2 to 4)" % (nm, n))
    return out


def essay_banned():
    """settings.json "essay_banned_phrases" as [(regex, message)]: each entry a regex string (an invalid regex is matched
    as plain text) or {"pattern": regex, "say": message}. Empty (default): no phrase is banned."""
    out = []
    for item in _profile.setting("essay_banned_phrases", []):
        pattern, say = (item.get("pattern"), item.get("say")) if isinstance(item, dict) else (item, None)
        if not pattern:
            continue
        try:
            rx = re.compile(str(pattern), re.I)
        except re.error:
            rx = re.compile(re.escape(str(pattern)), re.I)
        out.append((rx, say or "banned phrase %r (settings.json essay_banned_phrases)" % str(pattern)))
    return out


def essay_lint(text, jd=None):
    """Problem lines for one essay answer."""
    t = (text or "").replace("’", "'")
    return only_when_asked(t, jd) + wording_warnings(t) + [what for rx, what in essay_banned() if rx.search(t)]
