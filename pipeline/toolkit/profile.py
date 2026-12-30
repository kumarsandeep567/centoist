"""Paths shared by the pipeline, standalone CLIs and the harness REPL."""
import json
import os
import re
from pathlib import Path

PIPELINE = Path(__file__).resolve().parents[1]
ROOT = PIPELINE.parent
DEFAULT_PROFILE = ROOT / "profile"
EXAMPLE_PROFILE = ROOT / "profile.example"


class ProfilePathError(ValueError):
    """CENTOIST_PROFILE points into profile.example/, the sample profile tracked in git."""


def check_profile_path(path):
    """`path`, resolved; refused when it is profile.example/ or inside it (that tree is versioned, so the user's data
    would be committed with it)."""
    path = Path(path).expanduser().resolve()
    example = EXAMPLE_PROFILE.resolve()
    if path == example or example in path.parents:
        raise ProfilePathError(
            f"CENTOIST_PROFILE points at {path}, inside profile.example/: that is the sample profile tracked in git. "
            f"Copy it and point CENTOIST_PROFILE at your copy, or unset it to use {DEFAULT_PROFILE}.")
    return path


PROFILE = check_profile_path(os.environ.get("CENTOIST_PROFILE") or DEFAULT_PROFILE)
APPLICATION_LIMITS = PROFILE / "application-limits.md"
ANSWERS_MD = PROFILE / "answers.md"
ANSWERS_PRIVATE = PROFILE / "answers-private.md"
FORM_ANSWERS = PROFILE / "form-answers.json"
REFERENCES = PROFILE / "references"
EXPERIENCE = PROFILE / "experience"
RESUMES = PROFILE / "resumes"
RESUMES_ARCHIVE = RESUMES / "archive"
UPLOADS = RESUMES_ARCHIVE / "uploads.jsonl"
TAILORED = RESUMES_ARCHIVE / "tailored"
DRAFTS = RESUMES_ARCHIVE / "drafts"
COVER_LETTERS = RESUMES_ARCHIVE / "cover-letters"
ESSAYS = PROFILE / "essays"



def rel(path, start=PIPELINE):
    """Forward-slash paths for prompts, or relative to PROFILE for stored upload records."""
    try:
        return Path(os.path.relpath(path, start)).as_posix()
    except ValueError:  # Different Windows drives have no relative path.
        return Path(path).absolute().as_posix()


def at(path, root=None):
    """Rebase a profile path when an explicit profile root is supplied."""
    return Path(root) / path.relative_to(PROFILE) if root is not None else path


def require(path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}. Set CENTOIST_PROFILE to your profile directory.")
    return path


def form_answers(path=None):
    return json.loads(require(path or FORM_ANSWERS).read_text(encoding="utf-8"))


def yes_no(question):
    """An unambiguous profile answer to a positive question, or None if unknown."""
    try:
        rules = form_answers().get("rules", [])
    except FileNotFoundError:
        return None
    for rule in rules:
        if not rule.get("q") or rule.get("company") or rule.get("when") or not re.search(rule["q"], question, re.I):
            continue
        if rule.get("not") and re.search(rule["not"], question, re.I):
            continue
        if rule.get("kind") == "ask":
            return None
        answer = rule.get("text") or rule.get("a")
        if isinstance(answer, str):
            return {"yes": True, "no": False}.get(answer.strip().lower())
        choices = [v for v in ("Yes", "No") if any(re.search(rx, v, re.I) for rx in answer or [])]
        return choices[0] == "Yes" if len(choices) == 1 else None
    return None


def needs_sponsorship():
    return yes_no("Will you now or in the future require visa sponsorship?")


def citizen_restriction_applies():
    return needs_sponsorship() is True or yes_no("Are you a US citizen?") is False


def address(rules=None):
    """The same address for every job, from the configured profile."""
    data = form_answers() if rules is None else rules
    return {k: v for k, v in (data.get("address") or {}).items() if not k.startswith("_")}


def contact():
    """Contact fields for form helpers, read at fill time."""
    return dict(form_answers().get("profile", {}))


def education():
    """Normalize profile education rows for ATS degree and major pickers."""
    for entry in form_answers().get("education", []):
        if not entry.get("school"):
            continue
        fields = entry.get("discipline") or []
        fields = [fields] if isinstance(fields, str) else fields
        if entry.get("major"):
            fields = [entry["major"], *fields]
        degree = entry.get("degree") or ""
        level = re.match(r"Master|Bachelor", degree, re.I)
        # the full degree name ("Master of Science"), or a bare level option ("Masters", "Master's Degree");
        # never another degree of the same level ("Master of Arts")
        rx = re.escape(degree) + r"(?!\w)"
        if level:
            rx += r"|" + level[0] + r"('?s)?( degree)?(?!\w| of\b)"
        yield dict(entry, fields=list(dict.fromkeys(fields)),
                   degree_rx="^(?:%s)" % rx if degree else "(?!)")


_DEGREE_LEVELS = ((4, "Doctor", r"doctor|ph\.?\s?d|\bd\.?phil|doctorate"), (3, "Master", r"master|\bm\.?s\.?c?\b|\bm\.?eng|\bmba\b"),
                  (2, "Bachelor", r"bachelor|\bb\.?s\.?c?\b|\bb\.?a\b|\bb\.?eng|\bb\.?tech"), (1, "Associate", r"associate"))


def degree_level(degree):
    """(rank, level word) for a degree name: Doctor 4, Master 3, Bachelor 2, Associate 1, anything else (0, "")."""
    for rank, word, rx in _DEGREE_LEVELS:
        if re.search(rx, degree or "", re.I):
            return rank, word
    return 0, ""


def highest_degree(entries):
    """The education entry with the highest degree level (the first listed wins a tie), or None."""
    entries = [e for e in entries or [] if isinstance(e, dict) and e.get("school")]
    return max(entries, key=lambda e: degree_level(e.get("degree"))[0], default=None) if entries else None


def omit_dates(entry):
    """settings.json "omit_bachelor_dates" (default false): leave a Bachelor's entry's dates blank on forms."""
    return bool(setting("omit_bachelor_dates", False)) and degree_level((entry or {}).get("degree"))[0] == 2


CONSENTS = PROFILE / "consents.json"


def settings():
    """profile/settings.json as a dict ({} when absent). Read on every call, so a test or an edit takes effect."""
    path = Path(PROFILE) / "settings.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")} if isinstance(data, dict) else {}


def setting(key, default=None):
    """One optional settings.json key; an empty value (null, "", [], {}) means the default."""
    value = settings().get(key)
    return default if value in (None, "", [], {}) else value


DEFAULT_SEARCH_QUERIES = ("software engineer", "backend engineer", "machine learning engineer")


def search_queries():
    """settings.json "search_queries": plain job-search query strings for LinkedIn, the board keyword lists, Dice,
    discover_boards and the Wellfound search. Unset or empty: DEFAULT_SEARCH_QUERIES."""
    value = setting("search_queries")
    if isinstance(value, str):
        value = [value]
    queries = [str(q).strip() for q in (value or []) if str(q).strip()]
    return list(dict.fromkeys(queries)) or list(DEFAULT_SEARCH_QUERIES)


def consent(name):
    """True only when consents.json records an explicit opt-in: granted is true and date and words are filled in."""
    try:
        record = json.loads(CONSENTS.read_text(encoding="utf-8"))[name]
        return record["granted"] is True and all(isinstance(record[k], str) and record[k].strip()
                                                 for k in ("date", "words"))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def linkedin_consent():
    """Refuse automated access unless the user explicitly opted in."""
    if consent("linkedin"):
        return True
    raise SystemExit(
        "LinkedIn terms forbid automated access. The account may be restricted or banned. "
        "Ask the user about this risk and record their explicit consent in "
        f"{CONSENTS} under linkedin with granted=true, date and their own words before continuing."
    )


def dice_consent():
    if consent("dice"):
        return True
    raise SystemExit(
        "Using Dice's undocumented frontend search key may violate its terms. Ask the user whether to "
        f"proceed and record their opt-in in {CONSENTS} under dice with granted=true, date and their own words."
    )


def wellfound_consent():
    if consent("wellfound"):
        return True
    raise SystemExit(
        "Automating Wellfound from your signed-in session risks account restriction. Ask the user whether to "
        f"proceed and record their opt-in in {CONSENTS} under wellfound with granted=true, date and their own words."
    )


ATS_TERMS_HOLD = ("no ats_terms consent in consents.json: the user ticks ATS terms / privacy / data-processing boxes "
                  "(ask once and record it to let the fillers tick them)")


def ats_terms_consent():
    """May the fillers tick ATS terms / privacy / data-processing consent boxes? False: leave them for the user.
    Attestations, e-signatures and anything legally binding are the user's whatever this says."""
    return consent("ats_terms")


def gmail_consent():
    """Refuse to read the user's Gmail (verification codes, validation links) unless they opted in."""
    if consent("gmail"):
        return True
    raise SystemExit(
        "Reading Gmail needs the user's consent. Ask the user for the code or link instead, or ask whether "
        "Claude may read verification emails for the application in progress and record their consent in "
        f"{CONSENTS} under gmail with granted=true, date and their own words."
    )


def _check_track(track):
    if (not isinstance(track, str) or not track.strip() or track in (".", "..")
            or "/" in track or "\\" in track or Path(track).drive or track.lower() == "archive"):
        raise ValueError(f"Expected a resume folder name, got {track!r}")
    return track


def tracks():
    """Configured tracks in order, otherwise the resume folders (excluding the archive)."""
    names = setting("tracks")
    if names is None:
        if not RESUMES.is_dir():
            return []
        return sorted(p.name for p in RESUMES.iterdir() if p.is_dir() and p.name.lower() != "archive")
    if not isinstance(names, list):
        raise ValueError("settings.json tracks must be a list of resume folder names")
    return list(dict.fromkeys(_check_track(t) for t in names))


def title_track(title):
    """The first configured title match, or no preference."""
    for pattern, track in setting("track_title_rules", {}).items():
        if re.search(pattern, title or "", re.I):
            if track not in tracks():
                raise ValueError(f"Unknown track in track_title_rules: {track!r}")
            return track
    return None


def field_track(value):
    """Read a job's resume field, including a switch recorded as 'old -> new (reason)'."""
    name = str(value or "").strip().strip('"').rsplit("->", 1)[-1].strip()
    if "(" in name and name not in tracks():
        name = name.partition("(")[0].strip()
    return name or None


def job_track(fm):
    """Use the selected resume first. Only infer a missing selection from the title."""
    return field_track(fm.get("resume")) or title_track(fm.get("title"))


def blind_label(index):
    """Zero-based index to A, B, ..., Z, AA, AB, ... for shuffled resume comparisons."""
    label = ""
    while index >= 0:
        index, digit = divmod(index, 26)
        label = chr(ord("A") + digit) + label
        index -= 1
    return label


def track_label(track):
    return setting("track_labels", {}).get(track, track.upper())


def resume_filename(track, ext):
    stem = setting("resume_basename", "Resume-{TRACK}").replace("{TRACK}", track_label(track))
    name = f"{stem}.{ext.lstrip('.')}"
    if "/" in name or "\\" in name or Path(name).drive:
        raise ValueError(f"Expected a filename in settings.json, got {name!r}")
    return name


def resume_path(track, ext="pdf"):
    return RESUMES / _check_track(track) / resume_filename(track, ext)


def resume_pdf(track):
    """Current PDF as an absolute filename, preferring the configured name to the newest PDF."""
    if track not in tracks():
        raise ValueError(f"Unknown resume track {track!r}. Set TRACK to a folder in {RESUMES}.")
    path = resume_path(track)
    if not path.is_file():
        pdfs = (p for p in path.parent.glob("*") if p.is_file() and p.suffix.lower() == ".pdf")
        path = max(pdfs, key=lambda p: p.stat().st_mtime, default=path)
    return str(path)


# --- setup readiness (modes/setup.md -> Setup, Ready to search; cli/setup_check.py) ---------------------------------

SETUP = PROFILE / "setup.json"
SAMPLE_MARKERS = ("Alex Rivera", "alex.rivera@example.com")   # the fictional sample in profile.example/
CONFIRMED_RX = re.compile(r"^confirmed: user, \d{4}-\d{2}-\d{2}\b", re.M)
SIGNED_OFF_RX = re.compile(r"^user, \d{4}-\d{2}-\d{2}$")
BANK_META = {"readme.md", "skills.md", "team-items.md", "claimable-view.md"}
ADDRESS_KEYS = ("city", "state", "state_name", "country")


def confirmed_entries():
    """Bank files the user confirmed: role files, education.md and projects/*.md with a `confirmed: user, <date>` line
    (a new graduate with no work roles may confirm education.md or a project file)."""
    if not EXPERIENCE.is_dir():
        return []
    files = [p for p in EXPERIENCE.glob("*.md") if p.name.lower() not in BANK_META]
    files += list((EXPERIENCE / "projects").glob("*.md"))
    return sorted(p for p in files if p.is_file() and CONFIRMED_RX.search(p.read_text(encoding="utf-8", errors="replace")))


def setup_signoff():
    """The saved setup sign-off ({"signed_off": "user, YYYY-MM-DD", "user_words": "..."}), or None when absent or
    incomplete. Written only on the user's own yes (cli/setup_check.py --sign-off)."""
    try:
        record = json.loads(SETUP.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    signed, words = record.get("signed_off"), record.get("user_words")
    if isinstance(signed, str) and SIGNED_OFF_RX.match(signed.strip()) and isinstance(words, str) and words.strip():
        return record
    return None


def setup_missing(signoff=True):
    """What still stops discovery, triage, fill and submit ([] = ready to search). With signoff=False, everything but
    the sign-off itself (the sign-off is refused until the rest holds)."""
    out = []
    for path in (ANSWERS_MD, FORM_ANSWERS):
        if not path.is_file():
            out.append(f"{path.name} is missing")
        elif any(m.lower() in path.read_text(encoding="utf-8", errors="replace").lower() for m in SAMPLE_MARKERS):
            out.append(f"{path.name} still holds the Alex Rivera sample")
    if FORM_ANSWERS.is_file():
        try:
            data = form_answers()
        except ValueError as e:
            out.append(f"form-answers.json does not parse: {e}")
        else:
            addr = address(data) if isinstance(data, dict) else {}
            gaps = [k for k in ADDRESS_KEYS if not str(addr.get(k) or "").strip()]
            if gaps:
                out.append("form-answers.json address lacks " + ", ".join(gaps))
    try:
        rendered = [t for t in tracks() if resume_path(t, "md").is_file() and resume_path(t, "pdf").is_file()]
    except ValueError as e:
        rendered = []
        out.append(f"settings.json: {e}")
    if not rendered:
        out.append("no track has its resume .md and the rendered PDF next to it")
    if not confirmed_entries():
        out.append("no experience file has a 'confirmed: user, <date>' line")
    if signoff and not setup_signoff():
        out.append(f"no setup sign-off in {SETUP.name}")
    return out


def render_prompt(text):
    """Expand profile placeholders without interpreting a template's other braces."""
    paths = {"EXPERIENCE": EXPERIENCE, "TAILORED": TAILORED, "RESUMES": RESUMES, "ESSAYS": ESSAYS,
             "ANSWERS_MD": ANSWERS_MD, "ANSWERS_PRIVATE": ANSWERS_PRIVATE,
             "FORM_ANSWERS": FORM_ANSWERS, "REFERENCES": REFERENCES}
    paths.update({f"{track.upper()}_MD": resume_path(track, "md") for track in tracks()})
    # Repo-level audits can run outside the pipeline, so use absolute paths there.
    for key, path in paths.items():
        value = path.as_posix() if "{ROOT}" in text else rel(path)
        text = text.replace("{" + key + "}", value)
    return text.replace("{PIPELINE}", PIPELINE.as_posix()).replace("{ROOT}", ROOT.as_posix())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Expand profile paths in a standalone prompt.")
    parser.add_argument("prompt", type=Path)
    print(render_prompt(parser.parse_args().prompt.read_text(encoding="utf-8")), end="")
