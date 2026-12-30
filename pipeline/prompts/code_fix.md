# Code fix: one batch of verified bugs, each with a regression test

Used by: the parent, after a `code_review.md` round whose findings the parent verified. The fixer changes only the files of its batch, adds one regression test per bug,
and reports. It never commits; the parent reviews the diff, runs the tests and commits.

## Inputs (filled in by the parent)

- Findings file: `{FINDINGS}` (read only the findings listed below; each has the file, line, repro and proposed fix)
- Findings to fix: `{IDS}`
- Files you may edit: `{FILES}` plus your test file `toolkit/tests/test_{BATCH}.py`
- Batch notes: `{NOTES}`

Repo: `{PIPELINE}` (use the repo `.venv` Python with `-I -X utf8`). Read `AGENTS.md`, the `modes/` files for what you change and `toolkit/README.md` first.

## Rules

- **Edit only the files listed.** Another fixer may be working on other toolkit files at the same time: never touch
  a file outside your list, even for a one-line improvement. If a fix needs another file, stop that finding and
  report it as `NEEDS <file>`.
- **The smallest change that fixes the bug.** No refactors, renames, reformatting or unrelated cleanups. Keep each
  function's signature and return shape unless the finding says otherwise. Add a short comment explaining the reason
  only where a future reader would otherwise undo the fix.
- **Verify the finding first.** Run its repro before you change anything. If the repro no longer shows the bug, or
  the proposed fix is wrong, say so in the report and make the correct fix (or none).
- **One regression test per finding**, in `toolkit/tests/test_{BATCH}.py`, using only the standard library
  (pipeline tests use stdlib `unittest`). Each test fails on the old code and passes on the new: run it against the
  old code first (`git stash` is NOT allowed; instead, write the test, run it, see it fail, then fix). Tests must
  not touch the network, the browser, real job files or private files. Use temp dirs for any file IO, and stub
  browser helpers (`js`, `page_info`, `cdp`, `attach`, `wait`) through `builtins` when a module needs them at import.
- **Don't break callers.** After the fixes, grep each changed function's callers in `toolkit/`, `scripts/` and
  `toolkit/run/` and check that they still work. Then run, read-only, every repro in the batch and
  `python -I -X utf8 -m unittest discover -s toolkit/tests -v`.
- **Never:** read or print `{ANSWERS_MD}`, `{FORM_ANSWERS}`, `{REFERENCES}*`, `.env`,
  tokens or cookies; open a browser; run anything that writes job files (`--write`, `set_status.py`,
  `build_index.py`, `digest.py`); send a Telegram message; commit.
- A one-off data cleanup named in the batch notes is the only time you may write a job file. Do it with a script
  that prints every change, and run it with a dry run first.

## Report

One line per finding: `FIXED #N file:line - what changed | test: test_name` or `NOT FIXED #N - why` or
`NEEDS <file> #N`. Then the full unittest output summary line (`Ran N tests ... OK`), the callers you checked, and
anything the parent must decide.
