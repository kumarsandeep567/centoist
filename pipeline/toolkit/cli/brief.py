"""Build subagent delegation briefs from prompts/*.md without line-number edits.

    python -I -X utf8 toolkit/cli/brief.py KIND --work DIR [options] --out FILE

KIND is one of: triage-board, triage-li, pick, cap, employer, tailor, judge.
Reads the matching template in prompts/*.md, fills inputs by named placeholder or section,
adds the standard privacy tail, and writes the brief to --out (or stdout if --out is omitted).
Every brief starts with the untrusted-data policy (prompts/_untrusted.md, "## Policy") and ends with a reminder that
restates the task and the output (prompt_fence.reminder), after any posting text the brief carries (Centoist #9).
"""
import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import profile as _profile
import prompt_fence  # noqa: E402  untrusted-data preamble and closing reminder (#9)

JOB_PIPELINE_DIR = str(_profile.PIPELINE)
PROMPTS_DIR = os.path.join(JOB_PIPELINE_DIR, "prompts")

PRIVACY_TAIL = (
    f"Do NOT open {_profile.rel(_profile.ANSWERS_MD)}, {_profile.rel(_profile.ANSWERS_PRIVATE)}, "
    f"{_profile.rel(_profile.FORM_ANSWERS)} or {_profile.rel(_profile.REFERENCES)}*: they are private."
)

EMPLOYER_GROUP3_NOTE = (
    "Check citizenship, clearance and Public Trust requirements for each end client. "
    "Does the firm hire visa holders on W-2 (E-Verify)?"
)

KINDS = ("triage-board", "triage-li", "pick", "cap", "employer", "tailor", "judge")


def _posix(path):
    return path.replace("\\", "/")


def _read_prompt(name):
    path = os.path.join(PROMPTS_DIR, name)
    with open(path, encoding="utf-8") as fh:
        return _profile.render_prompt(fh.read())


def _after_heading(text, heading):
    marker = f"## {heading}"
    idx = text.find(marker)
    if idx < 0:
        raise ValueError(f"Heading {marker!r} not found in prompt template")
    rest = text[idx + len(marker):]
    return rest.lstrip("\r\n")


def _load_lines(items, file_path):
    out = list(items or [])
    if file_path:
        with open(file_path, encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    out.append(s)
    return out


def _read_notes(notes, notes_file):
    if notes_file:
        with open(notes_file, encoding="utf-8") as fh:
            return fh.read().strip()
    return (notes or "").strip()


def _build_triage(kind, work, rows=None, scored=None, notes=None, part=None):
    raw = _read_prompt("triage.md")
    body = _after_heading(raw, "Prompt")

    base_dir = os.path.join(work, "LI", part) if (kind == "triage-li" and part) else work
    rows_path = _posix(rows or os.path.join(base_dir, "rows.md"))
    scored_path = _posix(scored or os.path.join(base_dir, "scored.py"))

    triage_summary = _profile.setting("triage_summary", "").strip()
    privacy_block = (
        f"and {_profile.rel(_profile.EXPERIENCE)}/ (skills.md and the role files) when a JD skill is not on a resume. "
        + PRIVACY_TAIL
        + (f" Candidate profile notes: {triage_summary}" if triage_summary else
           " Compare JD requirements against the candidate's resumes and experience bank.")
    )
    body = body.replace("{TRIAGE_PRIVACY}", privacy_block)

    if kind == "triage-board":
        rows_desc = (
            f"every row in {rows_path} "
            "(board rows from company ATS boards, freehire, Simplify and YC; blocks 'ROW i=N')."
        )
        id_desc = "i = the row number N as an int"
    else:
        rows_desc = f"every row in {rows_path} (LinkedIn rows, blocks 'ROW id=<LinkedIn id>')."
        id_desc = "i = the LinkedIn id as an int"
    batch_notes = notes or (
        "Rows were deduped against jobs/ already. Check each posting for signs of a staffing firm "
        "or an unnamed client and flag Suspected non-employer."
    )

    body = re.sub(r"\{ROWS:.*?\}", lambda _m: rows_desc, body, count=1, flags=re.DOTALL)
    body = re.sub(r"\{known duplicates.*?\}", lambda _m: batch_notes, body, count=1, flags=re.DOTALL)

    # the self-check parses the file as data (toolkit/cli/scored_check.py); it never runs it (#4)
    output_block = (
        "Output (check it with\n"
        f'`"{_posix(sys.executable)}" -I -X utf8 toolkit/cli/scored_check.py "{scored_path}" --var B` '
        "from pipeline; it must print OK):\n"
        f"- {scored_path}: `B = [dict(i=N, score=..., resume=..., why=..., gaps=...)]`, "
        f"{id_desc}, one entry per row, nothing else.\n"
        "Write only that file. Do not edit anything else, do not use git, the web or a browser.\n\n"
        "Reply with a short table (i, company, title, score, resume, one-phrase reason).\n"
    )
    out_idx = body.find("Output (check")
    if out_idx >= 0:
        body = body[:out_idx] + output_block
    else:
        body = body.rstrip() + "\n\n" + output_block
    return body


def _build_pick(work, results=None):
    # Verify template exists and is readable.
    _read_prompt("resume_pick.md")
    work_p = _posix(work)
    jp_p = _posix(JOB_PIPELINE_DIR)
    prompt_p = _posix(os.path.join(PROMPTS_DIR, "resume_pick.md"))
    results_p = _posix(results or os.path.join(work, "results", "pick.json"))
    labels = sorted((p.stem.removeprefix("resume-") for p in Path(work).glob("resume-*.txt")
                     if p.is_file() and re.fullmatch(r"resume-[A-Z]+", p.stem)), key=lambda s: (len(s), s))
    if not labels:
        tracks = [t for t in _profile.tracks() if any(_profile.resume_path(t, ext).is_file() for ext in ("md", "pdf"))]
        labels = [_profile.blind_label(i) for i in range(len(tracks))]
    files = ", ".join(f"resume-{label}.txt" for label in labels) or "the available resume-*.txt files"
    fits = "/".join(labels) or "each available resume"
    return (
        f"Blind resume pick for the job pipeline. Read the instructions in {prompt_p} and follow them exactly.\n"
        f"Your pick directory is {work_p}: read only {files} and jds/ (every J*.md) there.\n"
        f"Never open key.json, and never read anything under {jp_p}/jobs or any answers / address / references file. "
        f"{PRIVACY_TAIL}\n"
        f"Write the JSON list to {results_p}. Reply with one line per JD: id, fits {fits}, best.\n"
    )


def _build_cap(work, companies=None, results=None):
    raw = _read_prompt("cap_research.md")
    body = _after_heading(raw, "Prompt")

    results_p = _posix(results or os.path.join(work, "cap_results.md"))
    body = body.replace("edit no files.", "edit no files except the results file below.", 1)

    emp_note = (
        "For the roles marked EMP (found on Dice or LinkedIn, not on the employer site), also find whether the employer "
        "posts the same role on its own careers site / ATS, and give that URL only if you confirmed it (an ATS API hit "
        'or the careers page listing it). Say "not found" otherwise; never report a URL you did not see.'
    )

    items = companies or []
    numbered = "\n".join(
        c if re.match(r"^\d+\.\s", c) else f"{idx}. {c}"
        for idx, c in enumerate(items, 1)
    )
    replacement = f"{emp_note}\n\n{numbered}" if numbered else emp_note
    body = re.sub(r"\{COMPANIES:.*?\}", lambda _m: replacement, body, count=1, flags=re.DOTALL)

    return (
        body.rstrip()
        + f"\n\n{PRIVACY_TAIL}\n\n"
        + f"Also write your reply to {results_p}.\n"
    )


def _build_employer(work, postings=None, company=None, title=None, location=None,
                    jobfile=None, source=None, signs=None, group=None, notes=None, results=None):
    raw = _read_prompt("employer_check.md")
    body = _after_heading(raw, "Prompt")
    results_p = _posix(results or os.path.join(work, "emp_results.md"))

    needs_sponsorship = _profile.needs_sponsorship() is True
    if not needs_sponsorship:
        # The batch appendix includes its own conditional E-Verify research instruction.
        body = re.sub(r";\s*if the profile\s+says the user needs sponsorship,[^;]*E-Verify[^;]*;", ";", body)
    extra_notes = (notes or "").strip()
    if not extra_notes and group and needs_sponsorship and re.search(r"\bgroup\s*3\b", group, re.I):
        extra_notes = EMPLOYER_GROUP3_NOTE

    posting_list = postings or []
    if posting_list:
        header = (
            f"Check these {len(posting_list)} postings"
            + (f" ({group})" if group else "")
            + ", one findings block per posting:\n"
        )
        numbered = "\n".join(
            p if re.match(r"^\d+\.\s", p) else f"{idx}. {p}"
            for idx, p in enumerate(posting_list, 1)
        )
        block = header + numbered
        if extra_notes:
            block += f"\n{extra_notes}"
        if source:
            block += f"\nWhere it was found: {source}"
        if signs:
            block += f"\nSigns seen so far: {signs}"
        body = re.sub(
            r"Posting:.*?Signs seen so far: \{SIGNS\}",
            lambda _m: block,
            body,
            count=1,
            flags=re.DOTALL,
        )
    else:
        body = body.replace("{COMPANY}", company or "(unspecified)")
        body = body.replace("{TITLE}", title or "(unspecified)")
        body = body.replace("{LOCATION}", location or "(unspecified)")
        body = body.replace("{JOBFILE}", jobfile or "(unspecified)")
        body = re.sub(r"\{SOURCE:.*?\}", lambda _m: source or "(unspecified)", body, count=1)
        body = body.replace("{SIGNS}", signs or "(none)")
        if extra_notes:
            body = body.replace("\n\nFind out:", f"\n{extra_notes}\n\nFind out:", 1)

    return (
        body.rstrip()
        + f"\n\n{PRIVACY_TAIL}\n\n"
        + f"Also write your full reply to {results_p} (the only file you may write).\n"
    )


def _build_tailor(work, jobs=None, abroot=None, notes=None):
    body = _read_prompt("tailor_resume.md")
    ab_p = _posix(abroot or os.path.join(work, "ab"))
    files_str = ", ".join(jobs or [])
    notes_str = (notes or "").strip()
    if PRIVACY_TAIL not in notes_str:
        notes_str = (notes_str + " " if notes_str else "") + PRIVACY_TAIL

    body = body.replace("{FILES}", files_str)
    body = body.replace("{ABROOT}", ab_p)
    body = body.replace("{NOTES}", notes_str)
    return body


def _build_judge(work, folders=None):
    raw = _read_prompt("resume_pick.md")
    # Verify the "Two versions" section exists in prompts/resume_pick.md.
    _after_heading(raw, "Two versions (`cli/resume_ab.py`)")

    jp_p = _posix(JOB_PIPELINE_DIR)
    prompt_p = _posix(os.path.join(PROMPTS_DIR, "resume_pick.md"))
    folder_list = [_posix(f) for f in (folders or [work])]
    inputs_lines = "\n".join(f"- Folder: {f}" for f in folder_list)
    return (
        f'Blind A/B resume judge for the job pipeline. Read {prompt_p} and follow its "Two versions" section exactly.\n'
        "For each folder named in your task: read only resume-A.txt, resume-B.txt and jds/ inside it. "
        f"Never open key.json, never read anything under {jp_p}/jobs, {_profile.rel(_profile.RESUMES)} "
        f"or any answers / address / references file. {PRIVACY_TAIL}\n"
        "Write that folder's results/pick.json as the prompt says. "
        "Reply one line per folder: folder name, A fit, B fit, which wins and one short reason.\n\n"
        "## Inputs (filled in by the parent)\n\n"
        f"{inputs_lines}\n"
    )


def _untrusted_header():
    """The shared untrusted-data policy (prompts/_untrusted.md, under "## Policy"), first in every brief (#9)."""
    return _after_heading(_read_prompt("_untrusted.md"), "Policy").strip() + "\n\n"


def _closing(kind, work, kw):
    """(task, output) the closing reminder restates for each kind of brief (#9)."""
    if kind in ("triage-board", "triage-li"):
        base = os.path.join(work, "LI", kw["part"]) if (kind == "triage-li" and kw.get("part")) else work
        rows = _posix(kw.get("rows") or os.path.join(base, "rows.md"))
        scored = _posix(kw.get("scored") or os.path.join(base, "scored.py"))
        what = "board row" if kind == "triage-board" else "LinkedIn row"
        return (f"score every {what} in {rows} against the candidate's resumes and the Triage rules.",
                f"{scored} only, as `B = [dict(i=N, score=..., resume=..., why=..., gaps=...)]`, one entry per row, "
                "then a short table in your reply.")
    if kind == "pick":
        results = _posix(kw.get("results") or os.path.join(work, "results", "pick.json"))
        return (f"blind resume pick for every JD in {_posix(work)}/jds/, without opening key.json.",
                f"the JSON list in {results}, then one reply line per JD.")
    if kind == "cap":
        results = _posix(kw.get("results") or os.path.join(work, "cap_results.md"))
        return ("application-cap and employer-posting research for the listed companies (web and public ATS APIs "
                "only).", f"one line per company in your reply and in {results}.")
    if kind == "employer":
        results = _posix(kw.get("results") or os.path.join(work, "emp_results.md"))
        return ("check whether each listed posting comes from the real employer (web only).",
                f"one findings block per posting in your reply and in {results}, the only file you may write.")
    if kind == "tailor":
        abroot = _posix(kw.get("abroot") or os.path.join(work, "ab"))
        return ("build one tailored resume per listed job from the experience bank, as prompts/tailor_resume.md says.",
                f"the tailored copies, the blind A/B folders under {abroot}/, the Notes and Gaps updates, and one "
                "reply line per job.")
    folders = [_posix(f) for f in (kw.get("folders") or [work])]
    return ("blind A/B judge of resume-A.txt and resume-B.txt against jds/ in each listed folder, without opening "
            "key.json.",
            ("%s/results/pick.json" % folders[0] if len(folders) == 1 else "each folder's results/pick.json")
            + ", then one reply line per folder.")


def build_brief(kind, work, **kwargs):
    body = _build_body(kind, work, **kwargs)
    task, output = _closing(kind, work, kwargs)
    # the policy first and the task again last, after any posting text the brief carries (#9)
    return _untrusted_header() + body.rstrip() + "\n\n" + prompt_fence.reminder(task=task, output=output) + "\n"


def _build_body(kind, work, **kwargs):
    if kind in ("triage-board", "triage-li"):
        return _build_triage(
            kind,
            work,
            rows=kwargs.get("rows"),
            scored=kwargs.get("scored"),
            notes=kwargs.get("notes"),
            part=kwargs.get("part"),
        )
    if kind == "pick":
        return _build_pick(work, results=kwargs.get("results"))
    if kind == "cap":
        return _build_cap(work, companies=kwargs.get("companies"), results=kwargs.get("results"))
    if kind == "employer":
        return _build_employer(
            work,
            postings=kwargs.get("postings"),
            company=kwargs.get("company"),
            title=kwargs.get("title"),
            location=kwargs.get("location"),
            jobfile=kwargs.get("jobfile"),
            source=kwargs.get("source"),
            signs=kwargs.get("signs"),
            group=kwargs.get("group"),
            notes=kwargs.get("notes"),
            results=kwargs.get("results"),
        )
    if kind == "tailor":
        return _build_tailor(
            work,
            jobs=kwargs.get("jobs"),
            abroot=kwargs.get("abroot"),
            notes=kwargs.get("notes"),
        )
    if kind == "judge":
        return _build_judge(work, folders=kwargs.get("folders"))
    raise ValueError(f"Unknown brief kind: {kind!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generate a subagent delegation brief from prompts/*.md.")
    ap.add_argument("kind", choices=KINDS, help="Brief kind.")
    ap.add_argument("--work", required=True, help="Work directory for this task.")
    ap.add_argument("--out", help="Output markdown file path (prints to stdout if omitted).")
    # triage
    ap.add_argument("--rows", help="Override rows.md path (triage-board / triage-li).")
    ap.add_argument("--scored", help="Override scored.py path (triage-board / triage-li).")
    ap.add_argument("--part", help="LinkedIn split folder name, e.g. A or B (triage-li).")
    # shared notes
    ap.add_argument("--notes", help="Batch notes text (triage / employer / tailor).")
    ap.add_argument("--notes-file", help="Read batch notes from a file.")
    # cap
    ap.add_argument("--company", action="append", help="Company entry (repeatable for cap; single for employer).")
    ap.add_argument("--companies-file", help="File with one company line per entry (cap).")
    # employer
    ap.add_argument("--posting", action="append", help="Posting entry (repeatable for employer batch).")
    ap.add_argument("--postings-file", help="File with one posting line per entry (employer batch).")
    ap.add_argument("--group", help="Group label for employer batch (e.g. 'Group 3, IT staffing / consulting firms').")
    ap.add_argument("--title", help="Role title (single employer check).")
    ap.add_argument("--location", help="Role location (single employer check).")
    ap.add_argument("--jobfile", help="Job file path (single employer check).")
    ap.add_argument("--source", help="Where posting was found (employer check).")
    ap.add_argument("--signs", help="Signs seen so far (employer check).")
    # tailor
    ap.add_argument("--job", action="append", help="Job file path relative to pipeline/ (repeatable for tailor).")
    ap.add_argument("--abroot", help="Override A/B work root (tailor; defaults to WORK/ab).")
    # judge
    ap.add_argument("--folder", action="append", help="A/B job folder path (repeatable for judge; defaults to WORK).")
    # results override (pick / cap / employer)
    ap.add_argument("--results", help="Override results output path (pick / cap / employer).")

    args = ap.parse_args(argv)
    notes = _read_notes(args.notes, args.notes_file)
    companies = _load_lines(args.company, args.companies_file) if args.kind == "cap" else None
    postings = _load_lines(args.posting, args.postings_file) if args.kind == "employer" else None
    single_company = args.company[0] if (args.kind == "employer" and args.company) else None

    text = build_brief(
        args.kind,
        args.work,
        rows=args.rows,
        scored=args.scored,
        part=args.part,
        notes=notes,
        companies=companies,
        postings=postings,
        company=single_company,
        title=args.title,
        location=args.location,
        jobfile=args.jobfile,
        source=args.source,
        signs=args.signs,
        group=args.group,
        jobs=args.job,
        abroot=args.abroot,
        folders=args.folder,
        results=args.results,
    )

    if args.out:
        parent = os.path.dirname(os.path.abspath(args.out))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
