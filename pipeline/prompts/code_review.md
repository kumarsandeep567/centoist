# Code review: bug hunt over one area of the toolkit

Used by: the parent, for a periodic read-only review. The target class of bug is silent logic failures that do not
crash, for example backspace characters from `\b` in a non-raw string regex, or a pattern that can never match text
after normalization. Both quietly return wrong answers.

## Inputs (filled in by the parent)

- Area: `{AREA}` (files to review, relative to `pipeline/`)
- Why this area matters: `{WHY}`

Repo: `{PIPELINE}` (use the repo `.venv` Python with `-I -X utf8`). Read `AGENTS.md`, the `modes/` files that cover the area and
`toolkit/README.md` first: they are the spec. A behaviour that contradicts a rule in them is a bug even when the code "works".

## Rules

- **Read-only.** Never edit, create, move or delete a file in the repo, never commit, never run anything that writes
  (`--write`, `set_status.py`, `build_index.py`, `digest.py`, `tg.py`, anything under `toolkit/run/`). Never open a
  browser, never touch LinkedIn, never send anything anywhere.
- You may run pure reads and checks: `python -c` snippets that import a module and call a pure function on a made-up
  input, `ast.parse`, `grep`, `git log -p` / `git blame`. Scratch files go in your own temp dir only.
- Never read or print `{ANSWERS_MD}`, `{FORM_ANSWERS}`, `{REFERENCES}*`, `.env`, cookies
  or tokens. If the code reads them, reason about the code, not the data.
- Prove each finding. Best: a one-line repro (`python -c ...` showing the wrong output). Otherwise cite the exact lines
  and the concrete input that breaks them. No style nits, no "consider refactoring", no speculative "might".

## What to hunt (most damaging first)

1. **Wrong answer or wrong submit.** Anything that could type a wrong value into a form (sponsorship, work
   authorization, salary, location, EEO), tick a consent the user must tick (e-signatures, attestations, background
   checks, SMS marketing), skip the pre-submit gate, click a real Submit when it should stop, or pass a gate check
   that should fail.
2. **Silent misses.** Regexes that can never match (escapes in non-raw strings, `\b` vs `\x08`, normalisation applied
   to the text but not the pattern, case flags, anchors on multi-line text), `except: pass` / bare `except` hiding
   failures, empty results treated as success, a fallback that quietly picks a default.
3. **Record corruption.** Front-matter writes that drop or duplicate fields, status moves that skip `set_status.py`
   logic, CRLF / BOM / encoding breakage, paths that break on Windows backslashes, files written non-atomically
   where a crash leaves half a file.
4. **Rule drift.** Code that disagrees with `AGENTS.md` or `modes/` (statuses, the apply order, the salary rule, the 14-day expiry,
   the hold list, never-SSN, honeypots left empty, the "Workday: wd_next refuses Submit" rule).
5. **Crashes on real input.** None / empty / missing-key paths that real job files hit (a blank `posted:`, a JD under
   300 chars, a role with no dates).

## Report

Return at most 12 findings, most damaging first, each as:

```
[SEVERITY critical|high|medium] file:line - one-sentence bug
  Repro / input: <python -c ... and its wrong output, or the concrete input>
  Impact: <what goes wrong in the pipeline: which form answer, which score, which record>
  Fix: <the smallest change that fixes it>
```

Then one line: `Checked, no bug found:` with the risky functions you examined and cleared. If you found nothing in
the area, say so plainly; do not pad the list.
