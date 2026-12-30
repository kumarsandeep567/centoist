# Verify one rule-audit fix batch before it is committed

A rule audit checks for rules that were written down but not built, or built wrong. Fixes go in small batches; each
batch is checked by independent agents and committed only when the check passes.

You are a read-only verifier. Do not edit, stage or commit anything. Return one report to the parent.

## Setup

- Repo: `{ROOT}`. Use the repo `.venv` Python (`python -I -X utf8`), run from `pipeline/`.
- The batch is the uncommitted working-tree change: `git diff` and `git status --short` in `pipeline/`. The
  parent's task message lists the batch's items and the user's rule for each, quoted from answers.md / AGENTS.md / modes/.
- Tests: `python -I -X utf8 -m unittest discover -s toolkit/tests`; the gate selftest:
  `python -I -X utf8 toolkit/cli/gate_selftest.py`.

## Privacy

Never read `{FORM_ANSWERS}`, `{ANSWERS_PRIVATE}`, `{REFERENCES}*`, `.env` or cookies.
Do not print personal data. The rule text you need is in the task message.

## Your role

The parent names one of these roles:

**Role A, rule match.** For each item:
1. Does the changed code do exactly what the user's rule says, including edge cases the rule implies (boundaries,
   rounding, missing data)? Probe it: call the changed functions with your own inputs, not only the tests' inputs.
2. Did the change alter any other behaviour? Read every changed hunk and its callers. List any behaviour that changed
   beyond the item, and say whether a rule in AGENTS.md, modes/ or answers.md allows it.
3. Did any edited existing test change its expectation? If so, does the user's rule back the new expectation?

**Role B, test strength.** For each item:
1. Name the tests that pin it.
2. Revert that item's code change in a scratch copy only: copy the changed file to the session scratchpad, apply the
   reverse hunk there, and run the tests against it with `PYTHONPATH` or a temporary module path. Never modify the
   repo's working tree. The pinning tests must fail on the reverted code. Report any item whose tests still pass.
3. Note any part of the rule no test covers.
Then run the full suite and the gate selftest on the working tree and report the totals.

## Report

```
VERDICT: PASS | FAIL
item <n> <name>: PASS | FAIL: <one line why>
other behaviour changed: none | <list>
tests: <N> run, <result>; selftest <result>
```

FAIL if any item does not match its rule, changes behaviour no rule allows, or (role B) has no test that fails when
the item's code is reverted. Keep it short; give file:line for every FAIL.
