"""Rebuild jobs.db (SQLite, gitignored) from every job file (jobs/, jobs/parked/, jobs/closed/applied/,
jobs/closed/never-applied/YYYY-MM/: jobfiles.paths()). The markdown files stay the source of truth; this is a throwaway
index for queries. build_index.py runs it.

    python -I -X utf8 scripts/build_db.py
    sqlite3 jobs.db "select track, count(*), sum(outcome='rejected') from apps group by track"

Tables: jobs (one row per file: frontmatter + track + folder + sections), events (file, day, event).
folder is the file's folder relative to pipeline/: jobs, jobs/parked, jobs/closed/applied,
jobs/closed/never-applied/YYYY-MM (test "folder like 'jobs/closed%'" for every finished file).
View apps: applications sent, with days_to_outcome and days_posted_to_applied.
"""
import os
import re
import sqlite3
import sys

PIPELINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PIPELINE, "toolkit"))
sys.path.insert(0, os.path.join(PIPELINE, "toolkit", "cli"))
import jobfiles
from resume_eval import track

DB = os.path.join(PIPELINE, "jobs.db")
COLS = ["company", "title", "url", "apply_url", "ats", "location", "found", "posted", "posted_raw", "applicants", "score", "resume",
        "resume_file", "resume_sha", "resume_evidence", "resume_check", "status", "applied", "outcome", "outcome_at", "events",
        "keyword_check"]   # keyword_check: reject_report.py's kw column. Other front-matter keys are kept in the file, not here
SECTIONS = {"why": "Why it matched", "gaps": "Gaps", "open_questions": "Open questions", "essays": "Essay drafts",
            "notes": "Notes", "jd": "Job description"}


def section(text, name):
    src = text if name == "Job description" else jobfiles.head(text)   # our sections only above the JD (#7)
    m = re.search(rf"\n## {re.escape(name)}\n(.*?)(?=\n## |\Z)", src, re.S)
    return m.group(1).strip() if m else ""


def main():
    tmp = DB + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript(f"""
        create table jobs (file text primary key, folder text, track text, {", ".join(c + (" integer" if c in ("score", "applicants") else " text") for c in COLS)},
                           channel text, {", ".join(s + " text" for s in SECTIONS)});
        create table events (file text, day text, event text);
        create view apps as
            -- no_response is inferred at applied + 30, not a reply: no days_to_outcome for it
            select *, case when outcome = 'no_response' then null
                           else julianday(outcome_at) - julianday(applied) end as days_to_outcome,
                   julianday(applied) - julianday(substr(posted, 1, 10)) as days_posted_to_applied
            from jobs where applied is not null and applied != '';
    """)
    n = 0
    for p in jobfiles.paths():
        text = open(p, encoding="utf-8").read()
        fm = jobfiles.frontmatter(text)
        f = os.path.basename(p)
        try:
            score = int(fm.get("score") or 0)
        except ValueError:
            score = None
        row = [f, os.path.relpath(os.path.dirname(p), PIPELINE).replace("\\", "/"), track(fm.get("title"), fm.get("resume"))]
        row += [score if c == "score" else (fm.get(c) or None) for c in COLS]
        row += [jobfiles.channel(fm)]   # channel: explicit field, else derived from ats / apply_url
        row += [section(text, s) for s in SECTIONS.values()]
        db.execute(f"insert into jobs values ({','.join('?' * len(row))})", row)
        db.executemany("insert into events values (?,?,?)", [(f, d, e) for d, e in jobfiles.events(fm)])
        n += 1
    db.commit()
    db.close()
    os.replace(tmp, DB)
    print(f"jobs.db: {n} job files")


if __name__ == "__main__":
    main()
