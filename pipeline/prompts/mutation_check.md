# Mutation check: which rules does no test guard?

Used by: the parent. Break the answer-path code one
small change at a time, in a scratch copy, and run the suite. A change that leaves every test passing marks a rule no
test guards.

## Inputs (filled in by the parent)

- Target functions: `{TARGETS}`
- Scratch dir: `{SCRATCH}` (yours alone; create it)

Repo: `{PIPELINE}` (use the repo `.venv` Python with `-I -X utf8`; use that absolute interpreter from the scratch copy).

## Rules

- **Never edit the repo.** Copy `toolkit/` and `scripts/` (and nothing else) into the scratch dir, drop `__pycache__`,
  and mutate only the copy. Run the suite there:
  `<python> -I -X utf8 -m unittest discover -s <SCRATCH>/toolkit/tests`. Restore each file before the next mutation
  (keep a pristine copy to diff against). Delete the scratch dir at the end.
- Never read or print `{ANSWERS_MD}`, `{FORM_ANSWERS}`, `{REFERENCES}*`, `.env`.
  Never open a browser or send anything anywhere. Never commit.
- Make edits with a small Python script that does an exact `str.replace` once and asserts the old text was found.
  Never `sed` a regex or escape (it mangles `\b`); after each edit, `ast.parse` the file.
- About 30-40 mutants, one at a time. Good ones flip a rule: Yes <-> No on sponsorship / authorization, a salary bound
  off by one or the straddle value changed, `>=` <-> `>`, a consent word dropped from a regex (one alternative at a
  time), the trap / salary early returns removed, `days=14` -> `days=7`, a `return
  "ask"` turned into `return "auto"`, a gate `fails.append` turned into `warns.append`.

## Report

A table of every mutant: `file:function | the change | killed by <test> | SURVIVED`. Then, for each survivor, one
line: the rule it shows unguarded (the wording in AGENTS.md or modes/), and a one-paragraph test that would kill it (inputs and the
expected value). Do not write the test into the repo.
