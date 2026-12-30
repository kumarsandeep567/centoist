"""Resume markdown -> one-page PDF, rendered by headless Edge or Chrome (cover_letter_pdf.browser(); no browser
session, no LaTeX, no extra packages).

    python -I -X utf8 toolkit/cli/resume_pdf.py <resume.md> [--out PDF] [--size PT]
    (default size: 10 pt for every track; a per-track size comes from settings.json "resume_font_size")

Source format: the Markdown that Google Docs writes (File > Download > Markdown), and that Docs opens again
(File > Open, or Drive > Open with Google Docs), so one .md works both ways:
    # **Name**                      first H1: the name; the next paragraph is the contact line
    # **SECTION**                   later H1s: section headers with a rule
    ## **Title** \\- Company<TAB>*Date*            role / school line: text before the tab (or a run of 3+ spaces) left, after it right-aligned
    *Degree<TAB>Graduation date*            a plain line with a tab is a sub-line (italic when wrapped in *...*)
    * bullet                         bullets;  **Label**: a, b, c  skill lines;  \\- \\+ \\~ escapes as Docs writes them

Keep each title and date together in the text layer. Avoid zero-width characters and ligatures so
text extraction preserves keywords. Writes to the profile drafts directory unless --out is given.
Prints the page count and the parse checks from resume_eval.py.
"""
import argparse
import html
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from cover_letter_pdf import headless_pdf_args  # noqa: E402
import resume_eval as rev  # noqa: E402
import profile as _profile

HIDDEN = rev.HIDDEN


def _settings():
    return _profile.settings()


def _rules():
    return _settings().get("resume_rules") or {}


def default_size(md_path):
    """Return (size in points, below configured floor) for this resume filename."""
    sizes = _settings().get("resume_font_size") or {}
    floor = _rules().get("font_floor_pt") or 0
    name = os.path.basename(md_path).lower()
    for track, size in (sizes.items() if isinstance(sizes, dict) else []):
        try:
            if name == _profile.resume_filename(track, "md").lower() and 0 < float(size) < float("inf"):
                return str(size), float(size) < floor
        except (TypeError, ValueError):
            continue
    return "10", 10 < floor


CSS = """
@page { size: Letter; margin: 0.4in 0.45in 0.4in 0.45in; }
* { box-sizing: border-box; }
body { font-family: Calibri, Carlito, Arial, sans-serif; font-size: %(size)spt; line-height: 1.22; color: #000;
       margin: 0; font-variant-ligatures: none; font-feature-settings: "liga" 0, "clig" 0; }
.name { text-align: center; font-size: %(name)spt; font-weight: bold; margin: 0; }
.contact { text-align: center; font-size: %(small)spt; margin: 1pt 0 0 0; }
.contact a { color: inherit; text-decoration: none; }
a { color: #000; text-decoration: none; }  /* every link black, no underline */
h2 { font-size: %(head)spt; font-weight: bold; margin: 8pt 0 3pt 0; padding-bottom: 1pt; border-bottom: 0.75pt solid #000;
     text-transform: uppercase; }
.row { display: flex; justify-content: space-between; align-items: baseline; gap: 12pt; margin: 4pt 0 1pt 0; }
.row.sub { margin-top: 0; }
.row .r { white-space: nowrap; text-align: right; }
.nb { white-space: nowrap; }
ul { margin: 0; padding-left: 0; list-style: none; }
/* the bullet is a real text character (a CSS list marker is not in the PDF text layer, so parsers saw no bullets) */
li { margin: 0 0 1pt 0; padding-left: 13pt; text-indent: -9pt; text-align: justify; }
.bu { display: inline-block; width: 9pt; text-indent: 0; }
p.line { margin: 0 0 2pt 8pt; }
b { font-weight: bold; }
"""


# Reader-friendly layout: ragged-right instead of justified text, more line and bullet spacing, roomier role and
# section gaps, a softer body black, letter-spaced section heads. Same fonts and text layer, so ATS parsing is unchanged.
CSS_FRIENDLY = """
@page { size: Letter; margin: 0.4in 0.5in 0.4in 0.5in; }
* { box-sizing: border-box; }
body { font-family: Calibri, Carlito, Arial, sans-serif; font-size: %(size)spt; line-height: 1.27; color: #1f1f1f;
       margin: 0; font-variant-ligatures: none; font-feature-settings: "liga" 0, "clig" 0; }
.name { text-align: center; font-size: %(name)spt; font-weight: bold; margin: 0; color: #000; }
.contact { text-align: center; font-size: %(small)spt; margin: 2pt 0 0 0; color: #333; }
.contact a { color: inherit; text-decoration: none; }
a { color: #000; text-decoration: none; }  /* every link black, no underline */
h2 { font-size: %(head)spt; font-weight: bold; margin: 10pt 0 3.5pt 0; padding-bottom: 1.5pt; border-bottom: 0.6pt solid #555;
     text-transform: uppercase; color: #000; }
.row { display: flex; justify-content: space-between; align-items: baseline; gap: 12pt; margin: 6pt 0 1.5pt 0; color: #000; }
.row.sub { margin-top: 0; }
.row .r { white-space: nowrap; text-align: right; }
.nb { white-space: nowrap; }
ul { margin: 0; padding-left: 0; list-style: none; }
li { margin: 0 0 2.2pt 0; padding-left: 13pt; text-indent: -9pt; text-align: left; }
.bu { display: inline-block; width: 9pt; text-indent: 0; color: #555; }
p.line { margin: 0 0 2.5pt 8pt; }
b { font-weight: bold; color: #000; }
"""
STYLES = {"classic": CSS, "friendly": CSS_FRIENDLY}


def style_lint(md):
    out, current = [], False
    rules = _rules()
    bold = rules.get("max_bold_per_bullet")
    semicolons = rules.get("max_semicolons")
    repeat = rules.get("max_same_opener")
    openers = {}
    for line in md.splitlines():
        if line.startswith("#") or (line.startswith("**") and re.search(r"(19|20)\d\d|Present", line)):
            current = "Present" in line if re.search(r"(19|20)\d\d|Present", line) else False
        m = re.match(r"^\s*[*\-+]\s+(.*)$", line)
        if not m or line.lstrip().startswith("**"):
            continue
        text = re.sub(r"\\(.)", r"\1", m.group(1)).strip()
        plain = text.replace("**", "")
        head = plain[:48] + "..."
        lim = rules.get("max_bullet_chars_current" if current else "max_bullet_chars")
        if lim is not None and len(plain) > lim:
            out.append("%d chars (max %d): %s" % (len(plain), lim, head))
        nb = text.count("**") // 2
        if bold is not None and nb > bold and not re.match(r"\*\*[^*]+\*\*:", text):
            out.append("%d bold phrases (max %d): %s" % (nb, bold, head))
        if semicolons is not None and plain.count(";") > semicolons:
            out.append("semicolon chain (split it or cut a clause): %s" % head)
        # No colons in bullets: "Built X: a, b, c" reads as a spec list; join the parts with
        # that / with / and. Times and ratios (12:30, 3:1) are not colons in this sense.
        if rules.get("no_colons") and re.search(r"(?<!\d):(?!\d)", plain):
            out.append("colon in a bullet (write it as one sentence: that / with / and): %s" % head)
        verb = re.match(r"[A-Za-z][A-Za-z-]*", plain)
        if repeat is not None and verb:
            openers.setdefault(verb.group(0).lower(), []).append(head)
    for v, heads in openers.items():
        if len(heads) > repeat:
            out.append("'%s' opens %d bullets (max %d; pick the verb that says what each one did): %s"
                       % (v.capitalize(), len(heads), repeat, " | ".join(h[:30] for h in heads)))
    return out


LOCATION = re.compile(r", [A-Z]{2}\b|\bUSA\b")


def header_lint(md):
    rules = _rules()
    out, name_done, contact = [], False, None
    for line in md.splitlines():
        if not line.strip():
            continue
        if line.startswith("# ") and not name_done:
            name_done = True
            continue
        if name_done and contact is None:
            contact = line
            if line.startswith("#"):
                contact = ""
        if line.startswith("## ") or (line.startswith("**") and re.search(r"(19|20)\d\d|Present", line)):
            plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"\\(.)", r"\1", line)).replace("*", "")
            m = LOCATION.search(plain)
            if rules.get("no_locations") and m:
                out.append("location on a role / school line (%r; no locations on resumes): %s" % (m.group(0), plain.strip()[:70]))
    req_domain = (_settings().get("required_contact_domain") or "").strip()
    if req_domain and (contact is None or req_domain not in contact):
        out.append("contact line has no %s (required by settings.json)" % req_domain)
    if not rules.get("clickable_contact_links"):
        return out
    bare = re.sub(r"\[[^\]]*\]\([^)]*\)", " ", contact or "")
    for m in re.finditer(r"(?:https?://)?(?:www\.)?(?:[\w-]+\.)+(?:com|dev|io|me|org|net)(?:/[\w./-]*)?|[\w.+-]+@[\w-]+\.[\w.]+",
                         re.sub(r"\\(.)", r"\1", bare)):
        out.append("contact link not clickable: %s (write it as [%s](https://...))" % (m.group(0), m.group(0)))
    return out


def unescape(s):
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!~&|<>])", r"\1", s)


# Headless Edge renders the page from file://, and the resume .md may have been edited by a child agent that read a
# hostile posting (Centoist #11). A link target becomes an href only for:
#   http(s) / mailto with no quote, whitespace, angle bracket, backtick, backslash or star (the bold / italic pass would
#   put a tag inside the attribute);
#   a bare host or host/path (github.com/acme, acme.dev), which gets https://;
#   tel: followed by a phone number.
SAFE_HREF = re.compile(r"(?:https?://|mailto:)[^\s\"'<>*`\\]+", re.I)
SAFE_HOST = re.compile(r"(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/[A-Za-z0-9._/-]*)?")
SAFE_TEL = re.compile(r"[Tt][Ee][Ll]:[+0-9 .()-]+")
# [text](target). A phone number may hold spaces and parentheses, which no other target may.
MD_LINK = re.compile(r"\[([^\]]+)\]\(([Tt][Ee][Ll]:(?:[+0-9 .-]|\([+0-9 .-]*\))+|[^)\s]+)\)")


def link(m):
    text, target = m.group(1), html.unescape(m.group(2))  # escaped together with the text: undo, check, escape again
    if SAFE_HOST.fullmatch(target):
        target = "https://" + target
    elif not (SAFE_HREF.fullmatch(target) or SAFE_TEL.fullmatch(target)):
        print("link target not allowed, rendered as plain text: %r" % target, file=sys.stderr)
        return text
    return '<a href="%s">%s</a>' % (html.escape(target, quote=True), text)


def inline(s):
    s = HIDDEN.sub("", s).strip()
    s = s.replace("\\*", "\x00")                      # a literal star must not open bold / italic
    s = html.escape(unescape(s), quote=False)
    s = MD_LINK.sub(link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
    # a hyphenated word must not break at its hyphen: text extractors drop an end-of-line hyphen and join the halves
    # ('open-' + 'source' -> 'opensource'), which breaks literal keyword matching. Text only, never inside a tag.
    s = re.sub(r"(<[^>]+>)|([\w.+/@#&;]+(?:-[\w.+/@#&;]+)+)",
               lambda m: m.group(1) or '<span class="nb">%s</span>' % m.group(2), s)
    return s.replace("\x00", "*")


def split_row(text):
    """'**A\tB**' / '*A\tB*' / '**A** x\t *B*' -> (left_html, right_html)."""
    t = HIDDEN.sub("", text).strip()
    wrap = ""
    for w in ("**", "*"):
        if t.startswith(w) and t.endswith(w) and "\t" in t and t.count(w) == 2:
            wrap, t = w, t[len(w):-len(w)]
            break
    left, _, right = t.partition("\t")
    left, right = left.strip(), right.strip()
    if wrap:
        left, right = wrap + left + wrap, (wrap + right + wrap) if right else ""
    return inline(left), inline(right)


def to_html(md, size, style="classic"):
    lines = md.replace("\r\n", "\n").split("\n")
    out, ul, name_done, contact_done = [], False, False, False

    def close_ul():
        nonlocal ul
        if ul:
            out.append("</ul>")
            ul = False

    for raw in lines:
        # Docs writes a right tab stop either as a Tab or as a long run of spaces; both split
        line = re.sub(r"(?<=\S)[  ]{3,}(?=\S)", "\t", raw.rstrip())
        if not line.strip():
            continue
        if line.startswith("# "):
            close_ul()
            text = inline(line[2:]).replace("<b>", "").replace("</b>", "")
            if not name_done:
                out.append('<p class="name">%s</p>' % text)
                name_done = True
            else:
                contact_done = True
                out.append("<h2>%s</h2>" % text)
            continue
        if name_done and not contact_done:
            out.append('<p class="contact">%s</p>' % inline(line))
            contact_done = True
            continue
        if line.startswith("## "):
            close_ul()
            l, r = split_row(line[3:])
            out.append('<div class="row"><span class="l">%s</span><span class="r">%s</span></div>' % (l, r))
            continue
        m = re.match(r"^\s*[*\-+]\s+(.*)$", line)
        if m and not line.lstrip().startswith("**"):
            if not ul:
                out.append("<ul>")
                ul = True
            out.append('<li><span class="bu">•</span>%s</li>' % inline(m.group(1)))
            continue
        close_ul()
        # a tab splits left / right; a line that is all italic (*Degree*) is a sub-line under the row above
        if "\t" in line or re.match(r"^\*[^*].*[^*]\*$", line.strip()):
            l, r = split_row(line)
            out.append('<div class="row sub"><span class="l">%s</span><span class="r">%s</span></div>' % (l, r))
        else:
            out.append('<p class="line">%s</p>' % inline(line))
    close_ul()
    sz = float(size)
    css = STYLES[style] % {"size": sz, "name": round(sz * 1.45, 1), "small": round(sz * 0.88, 1), "head": round(sz * 1.12, 1)}
    # CSP (Centoist #11): the page needs only its inline <style> (installed fonts, no images), so nothing else loads
    return ('<!doctype html><html><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<style>%s</style></head><body>%s</body></html>') % (css, "\n".join(out))


def render(doc, out):
    tmp = tempfile.mkdtemp(prefix="resume-pdf-")
    page = os.path.join(tmp, "resume.html")
    open(page, "w", encoding="utf-8").write(doc)
    if os.path.exists(out):
        os.remove(out)
    try:
        subprocess.run(headless_pdf_args(os.path.join(tmp, "edge"), out, page),
                       check=False, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last = -1
        for _ in range(60):  # msedge can return before the child process has written the file
            size = os.path.getsize(out) if os.path.exists(out) else -1
            if size > 2000 and size == last:
                break
            last = size
            time.sleep(1)
        if not os.path.exists(out) or os.path.getsize(out) < 2000:
            raise SystemExit("PDF not written: " + out)
    finally:
        # clean up the temp Edge profile after rendering
        shutil.rmtree(tmp, ignore_errors=True)


def _load_bullet_floors():
    """Each entry is [role heading pattern, display name, minimum bullet count]."""
    raw = _rules().get("bullet_floors") or []
    return [(str(r[0]), str(r[1]), int(r[2])) for r in raw if isinstance(r, (list, tuple)) and len(r) == 3]


def bullet_counts(md):
    """{role name: bullets} for the PROFESSIONAL EXPERIENCE roles (## role lines, or bold sub-role lines under one ## heading)."""
    floors = _load_bullet_floors()
    out, cur, in_exp = {}, None, False
    for line in md.splitlines():
        if line.startswith("# "):
            in_exp = "EXPERIENCE" in line.upper(); cur = None; continue
        if not in_exp:
            continue
        if line.startswith("#") or (line.startswith("**") and re.search(r"(19|20)\d\d|Present", line)):
            cur = next((name for rx, name, _ in floors if re.search(rx, line)), None)
            if cur:
                out.setdefault(cur, 0)
            continue
        if cur and re.match(r"\s*[*-] ", line):
            out[cur] += 1
    return out


def bullet_floor_misses(md):
    """A role under its floor, or missing."""
    c = bullet_counts(md)
    return [("%s has %d bullet%s (minimum %d)" % (name, c[name], "" if c[name] == 1 else "s", n)) if name in c else
            ("%s not found: no role line matched (minimum %d bullets; keep every role, with its date)" % (name, n))
            for _, name, n in _load_bullet_floors() if c.get(name, -1) < n]


def tailoring_report(md):
    """For a copy under resumes/archive/tailored/: how many bullets differ from its track base (the base .md beside the
    track PDF). A copy that only touches the Skills line is not tailored (modes/tailor.md -> Experience bank and tailored
    resumes). Prints only; the user's call whether a JD truly needs no bullet change."""
    import difflib
    if _profile.TAILORED not in Path(md).resolve().parents:
        return []
    name = os.path.basename(md)
    trk = next((t for t in _profile.tracks() if _profile.resume_filename(t, "md") == name), None)
    if not trk:
        return []
    base = _profile.resume_path(trk, "md")
    if not base.is_file():
        return []

    def bullets(path):
        return [re.sub(r"[*\\]", "", l[2:]).strip() for l in path.read_text(encoding="utf-8").splitlines()
                if l.startswith("* ")]

    mine, other = bullets(Path(md)), bullets(base)
    n = sum(1 for x in mine if max((difflib.SequenceMatcher(None, x, y).ratio() for y in other), default=0) < 0.9)
    line = "tailoring: %d of %d bullets differ from %s" % (n, len(mine), _profile.rel(base))
    if n < 3:
        line += ("  <-- UNDER-TAILORED: map the JD's requirement lines to experience/ bullets (swap, cut, rewrite, "
                 "reorder); fewer than 3 changes only when the JD truly needs none (say why under Notes)")
    return [line]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("md")
    ap.add_argument("--out", help=f"PDF path (default {_profile.rel(_profile.DRAFTS)}/<md name>.pdf)")
    ap.add_argument("--size", default=None,
                    help="body font size in pt (default 10; a per-track "
                         "size comes from settings.json resume_font_size)")
    ap.add_argument("--below-floor", action="store_true",
                    help="allow a size below resume_rules.font_floor_pt")
    ap.add_argument("--baseline-rerender", action="store_true",
                    help="allow any size: only to re-render an old benchmark baseline at its original size, never a "
                         "resume that will be sent")
    ap.add_argument("--html", action="store_true", help="also keep the HTML next to the PDF")
    ap.add_argument("--style", default="friendly", choices=sorted(STYLES), help="layout (friendly: reader-friendly spacing)")
    ap.add_argument("--lines", action="store_true",
                    help="print every printed line (pdftotext -layout) with its length; near-empty bullet tails, the "
                         "cheapest cuts when a render runs over a page, are marked <-- short")
    a = ap.parse_args()
    if a.size is None:
        a.size, configured_below = default_size(a.md)   # a configured per-track size may sit under the floor
        a.below_floor = a.below_floor or configured_below
    floor = _rules().get("font_floor_pt")
    if not 0 < float(a.size) < float("inf"):
        ap.error("font size must be positive and finite")
    if floor is not None and float(a.size) < floor and not (a.baseline_rerender or a.below_floor):
        print("BELOW FONT FLOOR: --size %s < %s pt" % (a.size, floor))
        sys.exit(4)
    md = _profile.require(a.md).read_text(encoding="utf-8")
    out = os.path.abspath(a.out) if a.out else os.path.join(_profile.DRAFTS,
                                                            os.path.splitext(os.path.basename(a.md))[0] + ".pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    doc = to_html(md, a.size, a.style)
    if a.html:
        open(os.path.splitext(out)[0] + ".html", "w", encoding="utf-8").write(doc)
    render(doc, out)
    text = rev.resume_text(out)
    pages = text.count("\f") or 1
    if text.endswith("\f"):
        pages = max(1, text.count("\f"))
    hidden = len(HIDDEN.findall(text))
    print(out.replace("\\", "/"))
    print("pages: %d%s | size: %s pt | hidden characters: %d | words: %d" % (
        pages, "  <- over one page: cut words (see OVER ONE PAGE below)" if pages > 1 else "", a.size, hidden,
        len(text.split())))
    if a.lines:
        # a bullet whose last printed line holds a word or two costs a whole line: trimming that
        # many characters anywhere in the bullet pulls it up. Section heads and short education lines are not bullets.
        n = 0
        for l in rev.resume_text(out, layout=True).splitlines():
            s = " ".join(l.split())
            if not s:
                continue
            n += 1
            print("%3d %3dc %s%s" % (n, len(s), s[:105], "  <-- short" if len(s.split()) <= 5 else ""))
    rows = [l for l in text.splitlines() if re.search(r"(19|20)\d\d\s*$|Present\s*$", l)]
    print("title / date lines as an ATS extracts them:")
    for l in rows[:8]:
        print("   ", " ".join(l.split())[:110])
    misses = bullet_floor_misses(md)
    if counts := bullet_counts(md):
        print("bullets per role: %s" % ", ".join("%s %d" % (k, v) for k, v in counts.items()))
    for m in misses:
        print("BULLET FLOOR: %s; cut elsewhere (a bullet past another role's floor, a long clause, Projects)" % m)
    for w in style_lint(md):
        print("STYLE: " + w)
    if _profile.setting("project_style_checks", False):
        import content_lint
        for w in content_lint.projects_lint(md.splitlines()):
            print("PROJECTS: " + w)
    heads = header_lint(md)
    for w in heads:
        print("HEADER: " + w)
    for w in tailoring_report(a.md):
        print(w)
    if misses or heads:
        sys.exit(2)
    if pages > 1:
        # exit 3 so a size loop never takes an overflowing render for a fit; count overflow in printed lines past page 1
        words = len(text.split())
        over = sum(1 for l in rev.resume_text(out, layout=True).split("\f", 1)[-1].splitlines() if l.strip())
        print("OVER ONE PAGE: %d pages, %d words, %d printed line(s) past page 1. Trim short final lines first."
              % (pages, words, over))
        # list the cheapest cuts without needing --lines: a short line is a bullet's or Skills line's last printed line
        _heads = re.compile(r"^(PROFESSIONAL EXPERIENCE|SKILLS?|EDUCATION|PROJECTS)$|University|Master of|Bachelor of|"
                            r"(19|20)\d\d\s*$|Present\s*$")
        shorts = [" ".join(l.split()) for l in rev.resume_text(out, layout=True).splitlines()
                  if l.strip() and len(l.split()) <= 6 and not _heads.search(" ".join(l.split()))][1:]   # [0]: the name
        for sl in shorts[:8]:
            print("  short last line (%d chars to trim in its bullet): %s" % (len(sl) + 1, sl[:90]))
        sys.exit(3)


if __name__ == "__main__":
    main()
