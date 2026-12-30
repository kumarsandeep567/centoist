"""Add a dated note under a section (Notes or Gaps) of a job file without changing status.

    python -I -X utf8 toolkit/cli/jobnote.py jobs/FILE.md "text" [--section Notes|Gaps] [--date YYYY-MM-DD]

Refuses text containing a US street address, an email address, or a 10-digit phone number.
"""
import argparse
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobfiles

ALLOWED_SECTIONS = ("Notes", "Gaps")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_FORMATTED_PHONE_RE = re.compile(
    r"(?<!\d)(?:"
    r"(?:\+1[\s.-]?|1[\s.-])(?:\(\d{3}\)|\d{3})[\s.-]?\d{3}[\s.-]?\d{4}"
    r"|\(\d{3}\)[\s.-]?\d{3}[\s.-]?\d{4}"
    r"|\d{3}[\s.-]\d{3}[\s.-]\d{4}"
    r"|1\d{10}"
    r")(?!\d)"
)
_BARE_10_RE = re.compile(r"(?<!\d)\d{10}(?!\d)")
# the label must sit right before the number: "LinkedIn 449...", "LinkedIn job 449...", "job id 449..." ("job
# contact 5555550100" is a phone number, not an id); "Duplicate of job 449..." stays allowed
_LINKEDIN_JOB_CTX_RE = re.compile(r"(?:\blinkedin(?:\s+job)?(?:\s+id)?|\bjob(?:\s+id)?)\s*(?:[:#]\s*)?$", re.I)
_LINKEDIN_URL_PREFIX_RE = re.compile(r"linkedin\.com/\S*$", re.I)
# Abbreviated suffixes are rare in plain English, so they match in any case ("12 main st"). Whole-word suffixes are
# everyday words ("3 rounds in a row", "10 days on the road"), so they need the capitalised form a street name has:
# every word of the name capitalised (or a number like 5th) and the suffix capitalised.
_STREET_ABBR = r"St|Ave|Rd|Blvd|Dr|Ln|Ct|Pl|Cir|Pkwy|Ter|Trl|Hwy|Sq"
_STREET_WORD = (
    r"Street|Avenue|Road|Boulevard|Drive|Lane|Way|Court|Place|Circle|Parkway|Terrace|Trail|Highway|"
    r"Loop|Square|Pike|Row|Plaza"
)
_ADDRESS_ABBR_RE = re.compile(
    rf"(?<![\d:-])\b\d{{1,6}}\s+(?:[A-Za-z0-9'.-]+\s+){{1,4}}(?:{_STREET_ABBR})\.?(?=$|[^A-Za-z0-9])",
    re.I,
)
_ADDRESS_WORD_RE = re.compile(
    rf"(?<![\d:-])\b\d{{1,6}}\s+(?:(?:[A-Z][A-Za-z'.-]*|\d+[A-Za-z]*)\s+){{1,4}}(?:{_STREET_WORD}|{_STREET_WORD.upper()})\.?(?=$|[^A-Za-z0-9])"
)
_PO_BOX_RE = re.compile(r"\bP\.?\s*O\.?\s+Box\s+\d+\b", re.I)
# the street rules end at a space, comma, semicolon or the end, so "(12 Main St)" / "office (1 Market Square)" slipped
# past on the ")": the text inside each pair of parentheses is checked again on its own
_PAREN_RE = re.compile(r"\(([^()]*)\)")
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}\b")


def _is_linkedin_job_id(text, start):
    """Return True if a bare 10-digit number at `start` is named as a LinkedIn / job id or in a linkedin.com URL."""
    if _LINKEDIN_JOB_CTX_RE.search(text[max(0, start - 24):start]):
        return True
    if _LINKEDIN_URL_PREFIX_RE.search(text[:start]):
        return True
    return False


def _street(text):
    return bool(_ADDRESS_ABBR_RE.search(text) or _ADDRESS_WORD_RE.search(text) or _PO_BOX_RE.search(text))


def check_pii(text):
    """Return a list of PII kind labels found in `text` (empty if clean)."""
    hits = []
    if _EMAIL_RE.search(text):
        hits.append("email address")
    if _FORMATTED_PHONE_RE.search(text):
        hits.append("phone number")
    elif any(not _is_linkedin_job_id(text, m.start()) for m in _BARE_10_RE.finditer(text)):
        hits.append("bare 10-digit number (write as 'LinkedIn job <id>' if it is one)")
    if _street(text) or any(_street(m.group(1).strip()) for m in _PAREN_RE.finditer(text)):
        hits.append("US street address")
    return hits


def add_note(job_path, text, section="Notes", date=None):
    """Append a dated line under `## {section}` in `job_path` without touching frontmatter or status.

    Returns (resolved_path, added_line, changed_bool).
    """
    if section not in ALLOWED_SECTIONS:
        raise ValueError(f"unsupported section {section!r} (expected {', '.join(ALLOWED_SECTIONS)})")
    clean = text.strip()
    if not clean:
        raise ValueError("note text is empty")
    hits = check_pii(clean)
    if hits:
        raise ValueError(f"refused: text contains {', '.join(hits)}")

    path = job_path if os.path.exists(job_path) else jobfiles.find(job_path)
    if not os.path.exists(path):
        raise FileNotFoundError(f"job file not found: {job_path}")

    day = date or datetime.date.today().isoformat()
    line = clean if _DATE_PREFIX.match(clean) else f"{day}: {clean}"

    content = open(path, encoding="utf-8").read()
    # lines end at '\n' only, as for every job-file reader (#7): a U+2028 or form feed inside a line never starts one
    lines = (content[:-1] if content.endswith("\n") else content).split("\n")

    sec_re = re.compile(rf"^##\s+{re.escape(section)}\s*$")
    # our sections live above ## Job description: a heading inside the posting is never written into (#7)
    jd_at = next((i for i, ln in enumerate(lines) if re.fullmatch(r"## Job description[ \t]*", ln)), len(lines))
    start = None
    for i, ln in enumerate(lines[:jd_at] if section != "Job description" else lines):
        if sec_re.match(ln):
            start = i
            break
    if start is None:
        raise ValueError(f"section '## {section}' not found in {path}")

    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            end = i
            break

    # Trim trailing blank lines before the next heading so the new line sits cleanly in the section
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1

    # Idempotent: do not add the exact same line twice in this section
    if line in lines[start + 1:end]:
        return path, line, False

    new_lines = lines[:insert_at] + [line] + lines[insert_at:]
    trailing = "\n" if content.endswith("\n") else ""
    jobfiles.write(path, "\n".join(new_lines) + trailing)
    return path, line, True


def _build_parser():
    p = argparse.ArgumentParser(description="Add a dated line under ## Notes or ## Gaps of a job file.")
    p.add_argument("job", help="Job file path or basename.")
    p.add_argument("text", help="Note text to append (prefixed with date unless already dated).")
    p.add_argument("--section", choices=ALLOWED_SECTIONS, default="Notes", help="Target section (default: Notes).")
    p.add_argument("--date", default=datetime.date.today().isoformat(), help="Date prefix (default: today YYYY-MM-DD).")
    return p


def main(argv=None):
    args = _build_parser().parse_args(argv)
    try:
        path, line, changed = add_note(args.job, args.text, section=args.section, date=args.date)
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    status = "added" if changed else "already present"
    print(f"{status} under ## {args.section} in {os.path.basename(path)}")   # never echo the note text
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
