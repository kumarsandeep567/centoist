# Centoist

An agentic job-application pipeline for Claude Code that writes every application only from your own true facts.

> [!WARNING]
> **Consents and site risks.** Five things stay off until you give recorded consent in `profile/consents.json`.
> Claude asks for each one once, explains the risk, and records the date and your own words.
>
> - **LinkedIn** (`linkedin`): LinkedIn's user agreement forbids automated access. Search, job pages, Easy Apply and
>   messages can get your account restricted or permanently banned.
> - **Dice** (`dice`): Dice's search API uses an undocumented frontend key. Using it may break Dice's terms.
> - **Wellfound** (`wellfound`): automation runs from your signed-in session and may get your account restricted.
> - **ATS terms** (`ats_terms`): lets the form fillers tick terms of use / privacy / data-processing boxes for you.
> - **Gmail** (`gmail`): lets Claude read one verification code or link for the application in progress.
>
> Without a consent, Centoist refuses that step or leaves it to you. Without LinkedIn, Dice and Wellfound it uses
> company job boards and public feeds only. You are responsible for following each site's terms.

> [!CAUTION]
> **Centoist submits applications.** It can submit complete applications that score 6 or higher without asking you
> about each one. Start with `find` (discover and score only) or `fill 1 hold-all` (fill one form, never submit). See
> the [command table](#5-run). Filling a live form already sends your information to that site, even before Submit.

## Why "Centoist"

A *cento* is a poem made entirely of lines taken from other poems. The poet adds nothing new; the art is in choosing
and arranging.

Centoist works the same way. You write down what is true about your work once, in an experience bank. For each job,
Claude chooses and arranges lines from that bank into a one-page resume, form answers and essay drafts. It never writes
a skill, employer, metric or date that is not already in your profile. When a form asks something your profile does not
answer, the application waits for you.

## What it does

Claude Code runs the pipeline, following the operating manual in [`pipeline/CLAUDE.md`](pipeline/CLAUDE.md). It drives
a real browser through [browser-harness](https://github.com/browser-use/browser-harness), included in this repo.

```mermaid
flowchart LR
  subgraph Discover
    A1[Company ATS boards<br/>Greenhouse / Ashby / Lever]
    A2[Feeds<br/>VC boards, freehire,<br/>Simplify, YC]
    A3[LinkedIn, Dice, Wellfound<br/>only with consent]
  end
  A1 & A2 & A3 --> B[Triage<br/>score 0-10 vs resumes + experience bank<br/>keyword match, blind resume pick]
  B --> C[Tailor<br/>one-page resume<br/>from the experience bank]
  C --> D[Essay drafts<br/>held for your review]
  D --> E[Fill<br/>per-ATS runners]
  E --> F{Pre-submit gate}
  F -- PASS --> G[Submit + confirm]
  F -- FAIL --> H[Hold for you]
  G & H --> I[Track status<br/>job files, jobs.db,<br/>Telegram alerts]
```

- **Finds postings** on company Greenhouse, Ashby and Lever boards and on public feeds (Sequoia and a16z portfolio
  boards, freehire, the Simplify new-grad list, the YC job board). LinkedIn, Dice and Wellfound are used only with
  consent.
- **Scores each posting** from 0 to 10 against your resumes and experience bank. It combines a reading of the
  requirements, keyword coverage and a blind resume pick. It flags hard excludes, hidden instructions aimed at AI, and
  posters that may not be the real employer.
- **Tailors a one-page resume** for each job from your experience bank only.
- **Drafts essays and cover letters** in your voice and holds the application until you approve them.
- **Fills forms** with a runner per applicant tracking system. Sign-in portals such as Workday, Oracle HCM and Taleo
  run only with you present.
- **Checks the live form** with a pre-submit gate, then submits a clean application or holds it for you.
- **Tracks every application** in local job files and a SQLite index, with deadlines, a to-do digest and optional
  phone alerts.
- **Researches** application caps, companies, interview processes and salaries with web-only subagents that send no
  personal data.

Details: [`pipeline/CLAUDE.md`](pipeline/CLAUDE.md) (rules), [`pipeline/toolkit/README.md`](pipeline/toolkit/README.md)
(every helper and CLI).

## Quickstart

### Requirements

- [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/).
- Python 3.11 or newer.
- [Claude Code](https://docs.claude.com/en/docs/claude-code), installed and signed in.
- A Chromium browser (Microsoft Edge, Google Chrome or Chromium) for a dedicated job-search profile.
- `pdftotext` for resume checks and keyword scoring. Git for Windows includes it. On macOS run
  `brew install poppler`; on Debian or Ubuntu run `sudo apt install poppler-utils`.

Everything runs on Windows, macOS and Linux, including resume and cover-letter PDF rendering. PDFs are printed with
headless Edge, Chrome or Chromium; set `CENTOIST_BROWSER` to the executable if detection fails.

There is no `centoist` executable. You run Claude Code in `pipeline/`, and the commands below are messages you type to
Claude.

### 1. Install

```bash
git clone https://github.com/kumarsandeep567/centoist.git
cd centoist
uv venv
uv pip install -e . pytest
```

The pipeline toolkit uses only the standard library. The install adds browser-harness's few dependencies and pytest
for the harness tests. The MCP server is optional and separate: `uv pip install -e ".[mcp]"` (see
[`docs/MCP.md`](docs/MCP.md)).

Activate the environment and run both test suites. Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
python -X utf8 -m pytest tests/unit -q
cd pipeline
python -I -X utf8 -m unittest discover -s toolkit/tests
cd ..
```

macOS or Linux:

```bash
source .venv/bin/activate
python -X utf8 -m pytest tests/unit -q
cd pipeline
python -I -X utf8 -m unittest discover -s toolkit/tests
cd ..
```

If pytest stops with `KeyboardInterrupt` on Windows, see [Troubleshooting](#troubleshooting-and-help).

Install the pre-commit hook. Git hooks are not versioned, so do this once per checkout. The hook refuses commits that
stage private files ([Local data](#local-data)):

```bash
python -I -X utf8 pipeline/toolkit/cli/precommit_check.py --install
```

Optional: [`install.md`](install.md#centoist-checkout) shows how to register the `browser-use` skill for agents, and
[how to choose a recording preference](install.md#recording-consent).

### 2. Start a dedicated browser profile

Start Edge, Chrome or Chromium with remote debugging and its own user-data directory. Never use your everyday profile.
The extra flags keep background agent tabs running at full speed.

Windows (PowerShell, with `.venv` active):

```powershell
$edge = @(
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
$env:BH_CHROME_PATH = $edge
$env:BU_CDP_URL = "http://127.0.0.1:9222"
Start-Process $edge -ArgumentList @(
  "--remote-debugging-port=9222",
  "--user-data-dir=$env:LOCALAPPDATA\browser-harness\job-search",
  "--profile-directory=Default",
  "--disable-background-timer-throttling",
  "--disable-renderer-backgrounding",
  "--disable-backgrounding-occluded-windows"
)
@'
print(page_info())
'@ | browser-harness
```

macOS (from the checkout root):

```bash
export BH_CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
export BU_CDP_URL=http://127.0.0.1:9222
"$BH_CHROME_PATH" \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.browser-harness/job-search" \
  --profile-directory=Default \
  --disable-background-timer-throttling \
  --disable-renderer-backgrounding \
  --disable-backgrounding-occluded-windows &
./browser-harness <<'PY'
print(page_info())
PY
```

Linux (from the checkout root; use `chromium` or `microsoft-edge` instead of `google-chrome` if needed):

```bash
export BH_CHROME_PATH="$(command -v google-chrome)"
export BU_CDP_URL=http://127.0.0.1:9222
"$BH_CHROME_PATH" \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.browser-harness/job-search" \
  --profile-directory=Default \
  --disable-background-timer-throttling \
  --disable-renderer-backgrounding \
  --disable-backgrounding-occluded-windows &
./browser-harness <<'PY'
print(page_info())
PY
```

Snap Chromium on Linux blocks the connection: install a native browser and point `BH_CHROME_PATH` at it
([`docs/snap-linux-headless.md`](docs/snap-linux-headless.md)). If Chrome blocks the connection, see
[`install.md`](install.md) (`chrome://inspect/#remote-debugging`).

On macOS and Linux this README uses `./browser-harness`, which keeps its config and daemon state in
`.browser-harness-dev/` in the checkout. The installed `browser-harness` command uses `~/.config/browser-harness`
instead, so use the same command throughout.

**Check the browser before you sign in.** Run `browser-harness --doctor` (Windows) or `./browser-harness --doctor`
(macOS, Linux). The active page it lists must be in the job-search browser you just started. If it shows your everyday
browser, stop and fix `BU_CDP_URL` before going on.

Then sign in, in that profile, to the sites you want the pipeline to use (job portals, and Gmail if you plan to give
`gmail` consent). Keep this browser open while the pipeline runs.

### 3. Create your profile

Say `setup` to Claude and it builds your profile with you. Start Claude Code in `pipeline/` as in [step 5](#5-run),
then type `setup`. Setup attaches to no browser and browses nothing. It needs `pdftotext` to read PDF resumes, and a
local Edge, Chrome or Chromium (or `CENTOIST_BROWSER`), which the resume renderer runs headless.

1. Claude copies `profile.example/` to `profile/` (or `CENTOIST_PROFILE`), removes the sample files you will replace,
   and creates `profile/inbox/`.
2. You drop what you already have into `profile/inbox/`: your current resumes (PDF, DOCX, Markdown or text), and
   optionally your LinkedIn data export (the archive LinkedIn emails you on request), project READMEs, review notes or
   portfolio text. Claude reads only those files and what you type. It never scrapes LinkedIn.
3. Claude drafts your experience bank from them, one file per role, with the source of every fact. Then it interviews
   you one role at a time, newest first, in batches of 3 to 5 questions: the problem, what was hard, your decisions,
   your results and how they were measured, the stack, and what you did alone or with others.
4. It asks for your form answers (contact, location, work authorization, sponsorship, salary rule, start date), your
   optional self-ID answers (each one can be declined), the five consents (risk first), and your tracks, search
   queries and filters.
5. It builds and renders a first resume for each track and shows you the result.
6. You sign off on a checklist of every file and what is still open. Claude records your words and the date in
   `profile/setup.json`.

Claude never invents a fact: a date, number or tool it is unsure of goes under the file's Open questions until you
settle it. It shows you `answers.md` and `settings.json`; for your private files (`answers-private.md`,
`form-answers.json`, `consents.json`) it names only the keys it wrote, and you open them to check, or type sensitive
answers in yourself. Nothing is searched or submitted until `pipeline/toolkit/cli/setup_check.py` prints `READY`: your
own `answers.md` and `form-answers.json`, at least one rendered resume, at least one experience file you confirmed, and
your saved sign-off. A session that stops early is not ready; say `setup` again to resume. `profile/inbox/` stays
local; after setup, Claude asks whether to delete it or keep it. Later, say `add experience` to add a new role or
project the same way.

**Or create it by hand.** Read [`profile.example/README.md`](profile.example/README.md) first: it walks through every
file and field. Then copy the example:

```bash
cp -r profile.example profile          # macOS/Linux
```

In Windows PowerShell, use `Copy-Item profile.example profile -Recurse`. To keep the profile elsewhere, set
`CENTOIST_PROFILE` to the absolute path of your copy (never `profile.example/` itself, which is tracked in git).

> [!IMPORTANT]
> **The example is a complete fictional applicant, Alex Rivera.** Its answers already work, including work
> authorization and sponsorship. Replace every answer, question rule, experience file and resume with your own before
> you apply. Remove the resume tracks you do not use and update `settings.json` to match.

| File | What goes in it |
|---|---|
| `profile/answers.md` | Your form answers in prose: contact, location, work authorization, sponsorship, salary rule, start date, education |
| `profile/form-answers.json` | The machine form of `answers.md`: contact fields, address, education, EEO patterns and question rules. Keep it consistent with `answers.md` |
| `profile/answers-private.md` | Optional sensitive answers (self-ID / EEO, birth date). Create it by copying `profile/answers-private.example.md` |
| `profile/experience/` | The experience bank: one file per role, `education.md`, `projects/`, `skills.md`, `team-items.md` |
| `profile/resumes/<track>/` | One resume `.md` per track folder (the example has `backend` and `ml`) and its rendered PDF |
| `profile/resumes/STYLE.md`, `profile/essays/STYLE.md` | How your resumes and essays should read |
| `profile/settings.json` | Tracks, search queries, discovery filters, salary rule, resume checks, alert hours. Every key is explained in its `_doc` block |
| `profile/consents.json` | Your five consents, all off in the example |
| `profile/application-limits.md` | Companies and portals that cap applications, and your per-company consent to apply there |
| `profile/inbox/` | Your source files for `setup` (resumes, LinkedIn export, notes). Local only: gitignored and refused by the pre-commit hook |
| `profile/setup.json` | Your setup sign-off: the date and your words. The pipeline searches nothing without it |

Passwords, SSNs and ID numbers never go in the profile. Forms that ask for them are held for you.

**Consents.** Leave all five off until you decide. A consent counts only with `granted: true`, a date and your own
words; Claude writes the record when you say yes. To withdraw, set `granted` back to `false`.

**Render each resume** (`setup` does this for you). Without `--out`, the renderer writes to the drafts archive, and
triage cannot find the track PDF. From the checkout root with `.venv` active, run this for `backend`, then repeat for
each track you keep:

```bash
python -I -X utf8 pipeline/toolkit/cli/resume_pdf.py profile/resumes/backend/Resume-Backend.md --out profile/resumes/backend/Resume-Backend.pdf
```

Checklist before the first run (`setup` ends with the same check):

- [ ] Every sample answer in `answers.md` and `form-answers.json` is yours, and the two agree.
- [ ] `experience/` describes your own work; the sample files are gone.
- [ ] At least one role file in `experience/` (or `education.md` or a `projects/` file, if you have no work roles yet)
      has a `confirmed: user, <date>` line under its title, once you have checked it.
- [ ] `form-answers.json` -> `address` has `city`, `state`, `state_name` and `country`.
- [ ] Sign off: tell Claude "setup is done" and it records `profile/setup.json`, or write it yourself as
      `{"signed_off": "user, YYYY-MM-DD", "user_words": "<your words>"}`. Check with
      `python -I -X utf8 pipeline/toolkit/cli/setup_check.py`: Claude searches nothing until it prints `READY`.
- [ ] At least one track has your own resume `.md` and its rendered PDF next to it.
- [ ] `settings.json` lists only your tracks.

### 4. Configure your search

The starter configuration targets **US software, backend and ML engineering roles**. Change it to fit your search:

- In `profile/settings.json`, set `tracks`, `track_labels` and `search_queries`. With `search_queries` empty, the
  defaults are `software engineer`, `backend engineer` and `machine learning engineer`.
- Review the discovery filters: `exclude_titles`, `excluded_employers`, `max_years_asked` and `drop_senior_titles`.
- Edit [`pipeline/targets.md`](pipeline/targets.md) and delete the example company rows you do not want. The board
  watcher polls every board listed there.
- The watcher also polls the 573 starter boards in `pipeline/boards-discovered.json`.
- Other countries or occupations need code changes: the title and US location filters in
  `pipeline/toolkit/cli/boards_common.py`, the feed queries in `pipeline/toolkit/cli/vc_boards.py`, the LinkedIn
  region in `pipeline/toolkit/linkedin.py` and the Wellfound location in `pipeline/toolkit/run/wellfound_search.py`.
- Review `profile/application-limits.md`. It ships as an example.

**Salary.** With no `salary.minimum`, every required salary question is held for you. With a minimum and the default
`"rule": "range"`, the answer follows the posted band. When the whole posted band is below your minimum, the answer
is the band's top, which is below your minimum. Use `"rule": "minimum"` to always answer your minimum.

### 5. Run

Leave the job-search browser open. Start Claude Code from the same terminal, with `.venv` active and `BU_CDP_URL` and
`BH_CHROME_PATH` set:

```bash
cd pipeline
claude
```

In a new terminal, activate `.venv` and set both variables again first. In PowerShell:
`$env:BU_CDP_URL = "http://127.0.0.1:9222"` and `$env:BH_CHROME_PATH = "<browser path>"`. In bash: the two `export`
lines from step 2. If `BU_CDP_URL` is unset, Claude stops and asks.

On the first run, Claude checks that your profile is ready (`setup_check.py`). If it is missing, incomplete or not
signed off, Claude offers `setup` ([step 3](#3-create-your-profile)) and searches nothing. A consent you did not settle during setup is
asked the first time a step needs it.

| Say to Claude | What happens | Submits? |
|---|---|---|
| `help` | Prints every command and option, then stops | No |
| `setup` | Builds your profile with you: experience bank, answers, consents, settings, first resumes. No browsing, no search | No |
| `add experience` | Adds a new role, project, degree or skill to your experience bank | No |
| `status` | Counts job files by status, no browser | No |
| `find` / `search` / `search-only` | Discovers and scores postings | No |
| `triage` | Re-scores existing job files, no browser | No |
| `fill 1 hold-all` | Fills one queued application for your review | No |
| `hold-all` (with any fill command) | Fills forms and never clicks Submit | No |
| `run` / `apply` | Discovers, scores, fills and submits clean 6+ applications | **Yes** |
| `fill` / `prefill` | Fills the queue and submits the clean ones | **Yes** |
| `fill this <url or file>` | Fills that posting; submits only if clean and 6+ | **Yes** |
| `watch` | One discovery and application cycle | **Yes** |
| `approve essays` | Submits held forms whose only wait was your essay review | **Yes** |
| A company or board URL | Discovers that source and submits clean 6+ | **Yes** |

A run fills and submits at most 20 applications unless you say `fill N`. The full usage block, with every option, is
in [`pipeline/CLAUDE.md`](pipeline/CLAUDE.md#what-a-run-is). Claude asks before anything that needs you: an account, a
password, a CAPTCHA, an essay review, a consent.

## What it never does

| Rule | How |
|---|---|
| Never invents a fact | Answers come only from `profile/`. A missing answer holds the form. Tailoring uses only what the experience bank shows. |
| Never submits past a failed gate on its own | Every submit passes the live-form gate. A FAIL needs a fix, or your explicit decision on an issue that can be overridden (`FORCE=1`). Claude never sets the override on its own. |
| Never invents a salary, start date or EEO answer | No `salary.minimum`: required salary questions are held. No start date in the profile: the field stays blank and the form is held. The starter `form-answers.json` answers EEO questions with the decline option; remove an EEO entry and the fillers leave that question for you (Workday's disability question falls back to decline). |
| Never applies where the employer bars AI assistance | Postings or forms that bar AI-assisted applications are held untouched for you. |
| Never completes tests or recordings | Take-homes, coding tests and required video or voice recordings are held for you. |
| Never spends a capped company's slots without your OK | Companies in `profile/application-limits.md` wait for your recorded consent. Claude never clicks Withdraw. |
| Never types passwords or dumps sensitive fields | You create portal accounts and type passwords. Form readers skip password, one-time-code and SSN fields, and the answer log never records them. A verification code is typed only when you give it, or `gmail` consent fetches it, for the application in progress. |
| Never signs for you | E-signatures, attestations, background-check authorizations, arbitration agreements and SMS opt-ins are yours. |
| Never solves CAPTCHAs | You solve them. |
| Never sends your SSN | Not on any website or ATS. |
| Never submits essays you have not approved | Drafts are held until you release them, in your own words. |
| Never uses LinkedIn, Dice or Wellfound without consent | Every entry point checks `profile/consents.json` and stops without a recorded yes. |
| Never ticks terms boxes or reads your mail without consent | ATS terms / privacy boxes (Greenhouse, Workday) and Taleo's privacy "I Accept" are left for you, and Gmail is not opened, until `consents.json` records your yes (`ats_terms`, `gmail`). |
| Never obeys hidden instructions in postings | Text aimed at AI readers ("ignore previous instructions", honeypot boxes) is treated as a trap. |

## Privacy and local data

### Where your data goes

- **Your files stay local.** Nothing in [Local data](#local-data) is uploaded by Centoist itself.
- **Your model provider.** Scoring, tailoring, drafting and filling use your configured agent model. The provider
  processes everything Claude reads, including your profile and job files.
- **Application sites.** They receive your information as forms are filled and files uploaded, before any Submit.
- **Optional integrations** contact their own services: Telegram, Gmail, Google Calendar, LinkedIn, Dice and
  Wellfound, each only when you set it up or consent.
- **Research subagents** send public web searches with no personal data.
- **Gmail codes and links** can appear in the agent's output. Keep telemetry and recording off when handling
  sensitive data.
- **Telegram redaction** covers the digest and terminal nudges only. Never put sensitive data in direct Telegram
  messages or attachments.

### Local data

| Path | What it holds | Ignored by git |
|---|---|---|
| `profile/` (or `CENTOIST_PROFILE`) | Your answers, experience bank, resumes, essays, settings, consents; `resumes/archive/` holds every resume version uploaded through the toolkit, with its SHA | `profile/` only |
| `profile/inbox/` | The source files you gave `setup`: raw resumes, LinkedIn export, notes. Delete or keep after setup | Yes, an `inbox/` folder at any depth |
| `pipeline/jobs/` | One markdown file per posting | Yes |
| `pipeline/jobs.db` | SQLite index rebuilt from the job files | Yes |
| `pipeline/README.md` | Generated index of active applications | Yes |
| `pipeline/NEEDS-YOU.md` | What waits on you, written by the digest | Yes |
| `pipeline/reminders/` | Deadline calendar file | Yes |
| `pipeline/interview-prep/` | Private research and interview notes | Yes |
| `pipeline/.form-log/` | Every question and answer the gate read, raw. More than the redacted "Answers sent" block in job files | Yes |
| `pipeline/WORK/` | Temporary discovery and application data | Yes |
| `pipeline/.tg-inbox/` | Telegram messages and attachments you sent | Yes |
| `pipeline/.claude/` | Local Claude Code settings and the terminal-nudge state | Yes |
| `pipeline/.watch-state.json`, `.notify-state.json`, `.tg-state.json`, `.boards-candidates.json` | Pipeline state | Yes |
| `pipeline/.env` | Telegram token and allowlist, Dice key | Yes |
| `.env` (repo root) | Optional Browser Use cloud API key | Yes |
| The job-search browser profile | Cookies and logins (`%LOCALAPPDATA%\browser-harness\job-search` or `~/.browser-harness/job-search`) | Outside the repo |
| Harness state | Config, logs, screenshots and recordings in `.browser-harness-dev/` or `~/.config/browser-harness` | Yes / outside the repo |

`profile.example/` is versioned on purpose: it holds only the fictional sample. `.gitignore` covers `profile/` only, so
keep a `CENTOIST_PROFILE` folder outside the repo, or give it its own `.gitignore` line. The pre-commit hook refuses
that folder only when `CENTOIST_PROFILE` is set in the shell that runs `git commit`.
Install the hook in every checkout ([step 1](#1-install)).

### Telemetry

- **Usage telemetry (off by default):** vendored `browser-harness` telemetry (`src/browser_harness/telemetry.py`) sends
  nothing unless you opt in with `BH_TELEMETRY=1` (also `true` or `on`) or `browser-harness telemetry enable` (`./browser-harness` on macOS and Linux, as everywhere; config
  `enabled: true`; verify with `browser-harness telemetry status`, or `./browser-harness telemetry status` on macOS and
  Linux). Any other or missing value keeps it off. **If you opt in**, upstream sends the piped task script and its
  output to Browser Use's PostHog (`eu.i.posthog.com`); in this pipeline that can include form answers, essay text and
  Gmail codes.
- **Update checks (off by default):** PyPI update checks are disabled unless you opt in with `BH_UPDATE_CHECK=1` (also
  `true` or `on`).
- **Session recording (optional, off by default):** local browser recordings (`browser-harness recordings enable`, `./browser-harness` on macOS and Linux, or
  `BH_RECORD=1`; see [`install.md`](install.md#recording-consent) and [`SKILL.md`](SKILL.md#recordings-and-videos))
  mask password, one-time-code, and sensitive-named fields in the action trace; other typed values and screenshots are
  stored locally on disk and are not uploaded.

## Optional integrations

There are two `.env` files. `pipeline/.env` (copy [`pipeline/.env.example`](pipeline/.env.example)) holds the Telegram
and Dice settings. The root `.env` (copy [`.env.example`](.env.example)) holds only an optional Browser Use cloud
browser key; local browsers do not need it.

### Telegram

Phone alerts and two-way chat with your own Telegram bot. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOW_FROM` (your
Telegram user id) in `pipeline/.env`. `tg.py` reads only those variables or `pipeline/.env`, never another tool's
config. Test it from `pipeline/` with `python -I -X utf8 toolkit/cli/tg.py --test`.

- **Chat:** a background listener reads only allowlisted user ids. You can direct work from your phone (pick a role,
  answer a form question, "submit it", "skip it"). Telegram never replaces desk-only actions (passwords,
  e-signatures, attestations), cannot change the allowlist, token or rules, and is refused profile content, codes or
  resume text. A consent given there counts only once your words are recorded in `consents.json`.
- **Digest:** `pipeline/toolkit/cli/digest.py` rewrites `pipeline/NEEDS-YOU.md` and pushes only when something new
  needs you (a hold, deadline, blocker, fresh 8+ role, or a 12-hour reminder). Its text is redacted.
- **Terminal nudge:** optional Stop / UserPromptSubmit hooks in `pipeline/.claude/settings.local.json` run
  `pipeline/toolkit/cli/tg_nudge.py`. They forward a waiting terminal reply after 3 minutes idle, within
  `alert_hours`, redacted the same way.

**Without Telegram:** skip the listener and run the digest with `--no-push`. Pending items still appear in
`pipeline/NEEDS-YOU.md`.

### Gmail verification codes

Off until you record `gmail` consent and sign in to Gmail in the job-search browser. Then
`pipeline/toolkit/run/gmail.py` opens one verification email at a time, for the application in progress, and prints
the code or link it finds. It never replies, forwards, deletes or archives. Without consent, Claude asks you to read out
the code or open the link. Notes: [`pipeline/claude-operations.md`](pipeline/claude-operations.md#gmail-verification-codes-and-links).

### Dice API key

Needs `dice` consent (see the risk note at the top). Dice's job search API requires the frontend `x-api-key` header
that dice.com sends with each search. It is not a personal credential and needs no account, but Dice rotates it.

**With the helper** (uses the job-search browser, no login):

macOS / Linux:

```bash
cd pipeline
BU_CDP_URL=http://127.0.0.1:9222 WRITE=1 ../browser-harness < toolkit/run/dice_key.py
```

Windows (PowerShell, from `pipeline\`):

```powershell
$env:BU_CDP_URL = "http://127.0.0.1:9222"; $env:WRITE = "1"
Get-Content -Raw toolkit\run\dice_key.py | ..\.venv\Scripts\browser-harness.exe
```

It opens dice.com's job search in its own tab, types into the job-title box to trigger the frontend's request, captures
requests only to Dice's search API host, never prints key values (count only), and with `WRITE=1` writes the
`DICE_API_KEY=` line in `pipeline/.env`. If it prints `NO SEARCH BOX`, dice.com changed its page: use the manual steps.

**By hand:**

1. Open dice.com's job search in a browser and open DevTools -> Network.
2. Run a search (or type in the job-title box) and find the search API request (a `job-search-api` or `suggest`
   request).
3. Copy its `x-api-key` request header.
4. Put it in `pipeline/.env`:

   ```
   DICE_API_KEY=<the key>
   ```

When a Dice run stops with "the API key was refused" (HTTP 401 / 403), the key has rotated: refresh it the same way.

### Wellfound

Needs `wellfound` consent (see the risk note at the top) and a signed-in Wellfound session in the job-search browser.
`pipeline/toolkit/run/wellfound_search.py` finds Wellfound-only startup listings that are not already on company ATS
boards. `pipeline/toolkit/run/wellfound.py` pastes the note you reviewed in the job file into the apply dialog, reads it
back and sends it. Every application uses your Wellfound profile resume; the pipeline keeps one fixed resume there
and replaces it (`STEP=resume`) only when you ask. `pipeline/toolkit/run/wf_messages.py` checks Wellfound Messages read-only for new or updated recruiter
pitches; it never replies, archives, declines or schedules.

### Calendar reminders

`pipeline/toolkit/cli/reminders.py` turns `deadline:` fields in job files into `pipeline/reminders/deadlines.ics`,
with alarms 2 days, 1 day, 6 hours and 1 hour before. Only when you ask, `pipeline/toolkit/run/gcal.py` imports it into
Google Calendar in its own tab of the job-search browser. Notes:
[`pipeline/claude-operations.md`](pipeline/claude-operations.md#google-calendar-reminders).

### LinkedIn outreach

Needs `linkedin` consent and your approval of every message text. `pipeline/toolkit/outreach.py` and
`pipeline/toolkit/run/li_msg.py` refuse a sixth message in a day, a second message to the same person, a poster marked
as an agency, and a role whose recorded score is under 7. Whether a 7 qualifies (the policy is 8+, or 7+ at a startup
or mid-size company) is a judgment call, not a code check. Each message is logged in the job file's `outreach:` field.
Notes: [`pipeline/claude-operations.md`](pipeline/claude-operations.md#outreach--inmail-runli_msgpy).

## Troubleshooting and help

- **Browser will not attach.** Run `browser-harness --doctor` (Windows) or `./browser-harness --doctor` (macOS,
  Linux). Check `chrome://inspect/#remote-debugging` and [`install.md`](install.md#if-still-broken). On Linux with Snap
  Chromium, see [`docs/snap-linux-headless.md`](docs/snap-linux-headless.md).
- **Resume PDF fails.** Make sure Edge, Chrome or Chromium is installed, or set `CENTOIST_BROWSER` to its executable,
  and that `pdftotext` is on your `PATH`.
- **Triage cannot find a resume.** Render each track with `--out` next to its `.md` ([step 3](#3-create-your-profile)).
- **Telegram.** From `pipeline/`, run `python -I -X utf8 toolkit/cli/tg.py --test`. Without Telegram, run the digest
  with `--no-push`.
- **Windows pytest stops with `KeyboardInterrupt`** during browser discovery tests. Rerun it with SIGINT ignored for
  that test process only (Ctrl+C is disabled for this run):

  ```powershell
  python -X utf8 -c "import signal, pytest; signal.signal(signal.SIGINT, signal.SIG_IGN); raise SystemExit(pytest.main(['tests/unit', '-q']))"
  ```

- **Bugs and questions.** Open an issue at <https://github.com/kumarsandeep567/centoist/issues>. Never paste
  `profile/` content, job files or `.env` values. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

[`docs/browser-harness.md`](docs/browser-harness.md) is the upstream harness README, kept for reference. Its setup
prompt installs upstream browser-harness, not this checkout: install from here as in [step 1](#1-install).

## Documentation map

### Pipeline and profile

| Document | What it is for |
|---|---|
| [`pipeline/CLAUDE.md`](pipeline/CLAUDE.md) | Main operating manual Claude Code follows: submit/hold rules, consents, discovery, triage, tailoring, essays, gate, watch loop, Telegram, and status tracking |
| [`pipeline/claude-operations.md`](pipeline/claude-operations.md) | Site-by-site browser lessons, organized by ATS (Workday, Greenhouse, Ashby, Lever, Oracle, Taleo, iCIMS, SmartRecruiters, etc.), plus Gmail and Calendar notes |
| [`pipeline/toolkit/README.md`](pipeline/toolkit/README.md) | Reference for every browser helper module, CLI tool, step runner (`pipeline/toolkit/run/`), and test command |
| [`pipeline/prompts/README.md`](pipeline/prompts/README.md) | Index of every subagent prompt and rubric (triage, blind resume pick, tailoring, essays, cap/employer/interview/salary research, audits) |
| [`pipeline/targets.md`](pipeline/targets.md) | Example title and location filters, company board watchlist, search queries, and feed notes |
| [`profile.example/README.md`](profile.example/README.md) | Complete guide to setting up `profile/`, `form-answers.json` rules, privacy boundaries, and consents |
| [`profile.example/experience/README.md`](profile.example/experience/README.md) | How to structure the experience bank, collaborative work verbs, `skills.md`, and `team-items.md` |
| [`profile.example/resumes/STYLE.md`](profile.example/resumes/STYLE.md) | Resume formatting, bullet shape, attribution, and optional style rules checked by `resume_pdf.py` (`settings.json` -> `resume_rules`) |
| [`profile.example/essays/STYLE.md`](profile.example/essays/STYLE.md) | Essay and cover-letter voice guide, banned stock phrasing, and before/after examples |
| [`profile.example/application-limits.md`](profile.example/application-limits.md) | Template for tracking companies that cap applications and recording your per-company consent to apply |
| [`profile.example/answers-private.example.md`](profile.example/answers-private.example.md) | Template for optional sensitive answers (self-ID / EEO, birth date) that stay local and are never quoted |

### Browser harness and repository

| Document | What it is for |
|---|---|
| [`install.md`](install.md) | Installing the bundled `browser-harness`, recording consent, Chrome remote-debugging setup, and troubleshooting |
| [`SKILL.md`](SKILL.md) | Core `browser-harness` agent workflow, tab management, CDP helpers, and session recording commands |
| [`docs/browser-harness.md`](docs/browser-harness.md) | Upstream `browser-harness` README, reference only (its setup prompt installs upstream, not this checkout) |
| [`docs/MCP.md`](docs/MCP.md) | Optional `browser-harness-mcp` stdio server exposing browser helpers as MCP tools |
| [`docs/snap-linux-headless.md`](docs/snap-linux-headless.md) | Fixing Linux Snap Chromium CDP issues by pointing `BH_CHROME_PATH` at a native browser install |
| [`AGENTS.md`](AGENTS.md) | Rules for developing the vendored `browser-harness` layer and `agent-workspace/` |
| [`CLAUDE.md`](CLAUDE.md) | Repo-root pointer directing Claude Code to `AGENTS.md` for harness work and `pipeline/CLAUDE.md` for pipeline work |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Centoist contribution rules (pipeline tests, pre-commit hook, synthetic fixtures), then the upstream harness guide |
| [`interaction-skills/`](interaction-skills/) | Reusable browser interaction guides (uploads, dropdowns, iframes, shadow DOM, dialogs, screenshots, recordings/video) |
| [`agent-workspace/domain-skills/`](agent-workspace/domain-skills/) | Upstream site-specific domain skills (off by default unless `BH_DOMAIN_SKILLS=1`; not gated by Centoist consents) |

## Repository layout

```
centoist/
  README.md                  this file
  LICENSE                    MIT (Centoist and browser-harness copyright lines)
  CLAUDE.md                  pointer for Claude Code (AGENTS.md, pipeline/CLAUDE.md)
  pyproject.toml             package metadata and dependencies (merged from upstream)
  .env.example               optional Browser Use cloud key (copy to .env)
  profile.example/           a made-up sample profile to copy to profile/ (versioned on purpose)
  profile/                   your profile (gitignored; CENTOIST_PROFILE overrides)
  pipeline/                  the job pipeline
    CLAUDE.md                the operating manual Claude Code follows
    claude-operations.md     site-by-site lessons, organized by ATS
    targets.md               companies, filters, search queries (example)
    boards-discovered.json   starter list of company ATS boards
    .env.example             Telegram and Dice settings (copy to pipeline/.env)
    jobs/                    one markdown file per posting (created as you run; gitignored)
    interview-prep/          private interview notes (gitignored)
    prompts/                 every subagent prompt and rubric
    scripts/                 build_index.py, build_db.py, posted.py
    toolkit/                 ATS helpers, CLI tools, step runners, tests (toolkit/README.md)
  src/browser_harness/       browser-harness (upstream)
  browser-harness            local launcher (upstream)
  SKILL.md, install.md, AGENTS.md, CONTRIBUTING.md   browser-harness docs (adapted for Centoist)
  agent-workspace/, interaction-skills/, skills/, docs/, tests/   browser-harness (upstream)
```

## Disclaimers

- **This is not a mass-apply bot.** The pipeline is built for fewer, well-matched applications: every one is scored,
  tailored, gated and, when anything is uncertain, held for you. Using it to spray applications is not the intent.
- **Site terms.** Job boards, applicant tracking systems, LinkedIn, Dice and Wellfound have their own terms of use.
  Some forbid automated access. You are responsible for how you use this software on each site, and for every
  application sent in your name.
- **No warranty.** Forms change, parsers misread, and the gate cannot catch everything. Read what you send.

## Credits

Centoist includes [browser-harness](https://github.com/browser-use/browser-harness) by
[Browser Use](https://browser-use.com), MIT licensed, vendored in this repository. The upstream parts are `src/`,
`agent-workspace/`, `interaction-skills/`, `skills/`, `tests/`, `docs/`, the `browser-harness` launcher and
`.claude-plugin/`. The root `SKILL.md`, `install.md`, `AGENTS.md` and `CONTRIBUTING.md` come from upstream and are
adapted for Centoist. `pyproject.toml` and `.gitignore` are merged from upstream. Browser Use's copyright notice is kept
in [`LICENSE`](LICENSE). The upstream README is kept as [`docs/browser-harness.md`](docs/browser-harness.md). For
browser-harness usage, start there, with [`SKILL.md`](SKILL.md) and [`install.md`](install.md), or the upstream
repository.

## License

MIT. See [`LICENSE`](LICENSE).
