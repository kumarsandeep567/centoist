# Privacy audit: what leaves the machine?

Used by: the parent, for a read-only audit of the browser harness and the pipeline toolkit to find any code path that
sends data off the machine (analytics, telemetry, update checks, proxies, recordings, logs). Verify that vendored
`browser-harness` telemetry (`src/browser_harness/telemetry.py`) is off by default and sends nothing unless the user
explicitly opts in (`BH_TELEMETRY=1`/`true`/`on` or `browser-harness telemetry enable` / config `enabled: true`).

## Inputs (filled in by the parent)

- Scope: `{SCOPE}` (folders to read)
- Already known: `{KNOWN}` (findings the parent has, so you confirm them rather than rediscover them)

Repo root: `{ROOT}` (use the repo `.venv` Python with `-I -X utf8`). The harness is installed editable from
`src/browser_harness/`. The job pipeline is `pipeline/` (`toolkit/`, `scripts/`, `.claude/settings.local.json` hooks).

## Rules

- **Read-only.** Never edit, create, move or delete a file in the repo, never commit, never change a setting, never
  run a command that sends anything over the network (no curl, no `browser-harness` runs, no tool CLIs that fetch),
  never open a browser. Reading code with grep / sed / cat is the job. Scratch files go in your own temp dir only.
- Never read or print `{ANSWERS_MD}`, `{FORM_ANSWERS}`, `{REFERENCES}*`, `.env` files, cookies,
  tokens, other tools' config folders, browser profile data, or job-file contents beyond their frontmatter keys. When a finding
  involves a secret or a key, name the variable and file, never its value.
- Report what the code does, with file:line. Do not guess from names: trace the call to the network call.

## What to find

For every code path that sends data off the machine, or stores data where something else can read it:

1. **Destination**: host / service, and whether it is first-party to the user's task (the employer's ATS, LinkedIn,
   Telegram bot API for the user's own chat, Google Calendar) or a third party (analytics, vendor feedback, crash
   reporting, proxies, CDNs, update checks, cloud browsers).
2. **What is sent**: exact fields. Flag anything that can carry personal data: script text, page text, stdout, form
   values, URLs with queries, file contents, screenshots, recordings, the user's name / email / phone, resume text.
3. **When it fires**: on by default, opt-in, or only on a code path we use (say whether `pipeline/` calls it).
4. **How to turn it off**: env var, config, CLI command, or code change; and whether turning it off breaks anything.

Places to look in the harness (not a limit): `telemetry.py`, `run.py` (what it passes to telemetry), `admin.py` (update
checks against PyPI or GitHub, the banner cache), `auth.py` (cloud / API key flows), `daemon.py` (cloud browsers,
remote CDP, a fetch proxy), `helpers.py` (`http_get` and any proxy, captcha or cloud helpers), `recorder.py`,
`video.py`, `video_render.py` (recordings: where they are written, whether they upload, whether they are on by
default), `mcp_cli.py`, and the `browser-harness` launcher script at the repo root. Check what the launch flags (`pipeline/modes/setup.md` -> Browser)
leave on (remote debugging is bound to 127.0.0.1?).

In the pipeline: every `http_get` / `urllib` / `requests` call in `toolkit/` and `scripts/` (which hosts, what is
sent: plain job-board GETs are expected; anything that POSTs user data is a finding), `toolkit/cli/tg.py` and
`tg_nudge.py` (what text goes to Telegram, and the redaction), `digest.py`, the `.claude/settings.local.json` hooks,
and any third-party service in `freehire`, `dice`, `vc_boards`, `posted.py`. Also check where logs land (tab-owners.json,
uploads.jsonl, tg-nudge log.jsonl, recordings) and whether any is inside a git-tracked path that is not gitignored.

## Output

A table, most severe first: `severity (high / medium / low / ok) | what | file:line | destination | data sent | on by
default? | used by pipeline? | how to turn off`. Then one line per item you checked and found clean, so the
parent can see coverage. Under 600 words. No fixes applied: the parent decides with the user.
