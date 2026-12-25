# Contributing to Centoist

## Pipeline contributions (`pipeline/`, `profile.example/`)

- **Tests:** pipeline tests live under `pipeline/toolkit/tests/` and use Python's standard-library `unittest` (no
  browser, no network). Run them from `pipeline/` with the repo `.venv` active:

  ```bash
  python -I -X utf8 -m unittest discover -s toolkit/tests
  ```

  Add a regression test for every bug fix or behavior change.
- **Pre-commit hook:** install it from the repository root before committing so private files, bad `.py` syntax, and
  failing toolkit tests are caught automatically:

  ```bash
  python -I -X utf8 pipeline/toolkit/cli/precommit_check.py --install
  ```

- **No personal data in fixtures:** never put real personal data, private profile files, job files, tokens, or real
  candidate resumes in tests or `profile.example/`. Use synthetic data (such as the sample candidate Alex Rivera in
  `profile.example/` and `pipeline/toolkit/tests/profile_fixture.py`).

Harness changes (`src/browser_harness/`, `agent-workspace/`, `interaction-skills/`, `tests/`) follow the upstream
guide below.

---

# Contributing to Browser Harness

Pull requests and improvements are welcome. Bug fixes, documentation changes,
helper improvements, and focused domain skills are all useful.

## Development

From a checkout, use `./browser-harness` to run the current working tree without
activating a virtual environment or depending on the globally installed command:

```bash
./browser-harness <<'PY'
print(page_info())
PY
```

Agent-facing documentation should use `browser-harness`. The `./browser-harness`
launcher is only for testing a local checkout.

## Domain skills

Domain skills teach the agent selectors, flows, and edge cases it would otherwise
have to rediscover. Set `BH_DOMAIN_SKILLS=1` to enable them from the agent
workspace.

- Let the harness write skills while it works. Agent-generated skills reflect
  what actually works in the browser; do not hand-author them.
- Copy the generated `domain-skills/<site>/` folder into this repository's
  [`agent-workspace/domain-skills/`](agent-workspace/domain-skills/) examples.
- Keep contributions small and focused.
- Browse existing examples such as `github/`, `linkedin/`, and `amazon/` to see
  the expected shape.

If you are not sure where to start, open an issue and we will point you toward a
useful contribution.
