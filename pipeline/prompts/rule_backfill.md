# Rule backfill: which of the user's standing rules are written down but not built into code

Finds standing rules documented in markdown that are not yet encoded in code or form-answers.json.

You are a read-only auditor. Do not edit any file. Return one report to the parent.

## Setup

- Repo: `{ROOT}` (use the repo `.venv` Python with `-I -X utf8`).
- Code to search: `pipeline/toolkit/` (helpers, `cli/`, `run/`, `tests/`), `pipeline/scripts/`.
- Form-answer rules: the profile-free dump the parent names in your task (`rules` from the local
  `{FORM_ANSWERS}`). That dump is the machine side of answers.md: a rule there counts as encoded.
- Your sources: the parent gives you a disjoint list. Read only those.

## Privacy

- Never read `{FORM_ANSWERS}`, `{ANSWERS_PRIVATE}`, `{REFERENCES}*`, `.env` or cookies directly.
  Use the dump.
- Never copy a street address, phone, email, birth date, ID number or EEO / self-ID answer into the report. Name the
  rule ("EEO answers", "home address entry") instead.

## What counts as a rule

A standing instruction from the user that should change what the pipeline does every time, for example:

- a form answer (e.g., a skill-years rule or start-date rule)
- a scoring or triage rule (e.g., applying a documented score cap or flag)
- a gate check (e.g., failing when the contact email differs from the profile)
- a resume or essay format rule (e.g., the one-page limit or any configured `resume_rules` check)
- a discovery, filter or apply-order rule (e.g., ordering newest postings first)

Skip:

- one-off decisions for a single company or application (unless worded as "from now on")
- history notes, superseded rules, and "the user decides per role" items with no fixed answer

## For each rule, decide

- `encoded`: code or the form-rules dump does it. Name the place (`file.py: function` or the dump rule's `src` / `q`).
- `partial`: some of it is coded and some is not. Say which part is missing (e.g., triage checks it, but the form
  filler does not).
- `not encoded`: only text. Say where it would belong (which file / function / form-rules entry).
- `behavior`: an instruction for Claude itself that code cannot enforce (ask the user before X, tone of a message,
  never push). List these briefly at the end; they are not gaps.

Then the test: name the test that pins it (`tests/test_x.py: TestClass.test_name`), or `none`. Search `toolkit/tests/`
for the rule's keywords, dates and quotes.

Also flag **contradictions**: two sources that disagree (two files giving conflicting defaults for the same field),
or code that does the opposite of a rule.

Check the code; do not trust a md file's claim that a tool "encodes" a rule. Open the function and confirm it.

## Report format

One markdown report, most important first:

1. `## Contradictions` (each: the two sources with file:line, what each says, which is newer)
2. `## Not encoded` (table: rule | source file:line, date | where it belongs | why it matters, one line)
3. `## Partial` (table: rule | source | coded part (where) | missing part)
4. `## Encoded, no test` (table: rule | source | code location)
5. `## Encoded and tested` (count only, plus a short list of rule names)
6. `## Behavior rules` (names only, one line each)

Keep each cell short. Quote the user's words only when they settle what the rule means.
