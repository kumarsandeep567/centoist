# Test review: do the tests expect the user's rules?

Used by: the parent, for a read-only review of `toolkit/tests/`. Most tests were written by subagents after a bug hunt, and they assert what the code does. A test whose
expected value contradicts a rule protects the bug instead of catching it. This review finds those.

## Inputs (filled in by the parent)

- Test files: `{FILES}` (relative to `pipeline/`)
- Rules summary: `{RULES}` (the fixed answers and consent split, as the parent states them)

Repo: `{PIPELINE}` (use the repo `.venv` Python with `-I -X utf8`). The spec is `AGENTS.md`, the `modes/` and `ops/` files,
`toolkit/README.md` and the rules summary above. Where they disagree with a test, the test is wrong.

## Rules

- **Read-only.** Never edit, create, move or delete a file in the repo, never commit, never run anything that writes,
  never open a browser or send anything anywhere. Scratch files go in your own temp dir only.
- Never read or print `{ANSWERS_MD}`, `{FORM_ANSWERS}`, `{REFERENCES}*`, `.env`, cookies
  or tokens. Use the rules summary instead.
- You may run the suite (`python -I -X utf8 -m unittest discover -s toolkit/tests`) and
  `python -c` snippets that call pure functions on made-up input.

## What to look for (most damaging first)

1. **Wrong expectation.** An `assertEqual` / `assertTrue` whose expected value breaks a rule: for example, a consent the
   user must tick expected as `consent` (auto), a salary that does not follow the range rule, an experience-range
   option that exceeds the candidate's years, a trap box expected to be drafted, or a location answer that disagrees
   with the profile.
2. **Vacuous test.** It can never fail: asserts on a mock's own return value, wraps the check in `try/except`, checks
   only that no exception was raised where the answer matters, uses `assertIn` on a string that always contains the
   value, or its fixture makes the branch under test unreachable.
3. **Wrong input.** The fixture does not look like the real thing (a field dict missing keys the real form has, a rule
   list shape `decide` never receives), so the test passes on a path real forms never take.
4. **Stale.** It pins a rule the user has since changed (dates in the rules summary are the current ones).

## Report

At most 15 findings, most damaging first:

```
[wrong-expectation|vacuous|wrong-input|stale] tests/file.py:line test_name
  Expects: <what the test asserts>
  Rule: <the rule and where it is written (manual file and section, or "rules summary")>
  Proof: <a python -c showing the test still passes when the code is wrong, or the quoted rule line>
  Fix: <the corrected assertion>
```

Then `Checked, no problem found:` with the test classes you cleared. Do not pad the list.
