# Profile setup and dedicated browser launch
Read before setup, adding experience or launching the job-search browser.

## Setup

`setup` (also "build my bank") builds the user's profile with them: the experience bank, the answers, the consents,
the settings and the first resumes. `add experience` runs steps 1-3 later for one new role, project, degree or skill.
Setup is parent only, with no child agents (it is a conversation with the user), no network, and no attached browser or
browsing session. Two local tools are needed: `pdftotext` to read PDFs in the inbox, and a Chromium-family browser
executable (Edge, Chrome or Chromium, found automatically, or `CENTOIST_BROWSER`) that `resume_pdf.py` runs headless to
render the resumes in step 5. The drafting and interview rules are in `prompts/bank_interview.md`;
`toolkit/cli/setup_check.py` checks **Ready to search** and records the sign-off.

"Set up the pipeline" means this, not a run. The pipeline expects the repo `.venv`: if it is missing, give the user
the steps in [`install.md`](../../install.md#centoist-checkout) (`uv venv`, then `uv pip install -e .`) and run them
only with their OK; they need the network, so they come before setup.

Run it when the user asks, and offer it when the profile is missing or not ready to search (below). Never invent a
fact to finish faster: a gap stays open until the user fills it.

0. **Start or resume.** The profile folder is `profile/`, or `CENTOIST_PROFILE`. Refuse a `CENTOIST_PROFILE` that is
   `profile.example/` or inside it: that tree is tracked in git (`toolkit/profile.py` raises `ProfilePathError` too).
   - **First run** (the profile folder does not exist): copy `profile.example/` there, then remove the Alex Rivera
     sample files the user will replace:
     - `answers.md` and `form-answers.json` (step 4 writes them fresh, with the `profile.example/` files as templates);
     - every role, education and project file in `experience/` (keep `README.md`); in `skills.md` and `team-items.md`
       keep the intro and the table header or item format, and delete Alex's rows, items and Decisions log entries;
     - the sample track folders `resumes/backend/` and `resumes/ml/`.

     Keep `README.md`, `experience/README.md`, `resumes/STYLE.md`, `essays/STYLE.md`, `answers-private.example.md`,
     `consents.json` (all off), `settings.json` (step 4 sets its tracks) and `application-limits.md`. Then create
     `inbox/` in the profile folder.
   - **Only the examples** (the folder exists and holds nothing but unchanged `profile.example/` files): a first run
     too, but ask before removing any sample file, and do not copy over the folder. If the user added or changed
     anything, it is a Resume.
   - **Resume** (the profile exists): never overwrite or reset a file in it without asking. Run `setup_check.py`, read
     the existing bank (team items and their Decisions log included), tell the user what is done and what is open, and
     resume at the first incomplete step. New bank content is appended (`prompts/bank_interview.md`, step 2).
1. **Collect.** Ask the user to drop what they already have into `inbox/`: current resumes (PDF, DOCX, MD or TXT),
   optionally their LinkedIn data export (the archive LinkedIn emails on request; never scrape LinkedIn for it),
   project READMEs, performance-review notes, portfolio text. Read only the files in `inbox/` and what the user
   types. From a LinkedIn export, zipped, unzipped or as loose CSVs, read only the positions, education, skills,
   projects, certifications and publications CSVs: never messages, connections, invitations or the rest. PDF text comes
   from `pdftotext` (say what to install if it is missing), DOCX text from Python's standard library. A file that
   cannot be read is named plainly, never guessed at.
2. **Draft the bank** (`prompts/bank_interview.md`, step 2): one file per role (`experience/<company>-<role>.md`, with
   the start year when one company has two such roles), `education.md`, `projects/<slug>.md`, `skills.md`, in the
   template of `experience/README.md`. Every fact carries its source (`resume 2024`, `user, <date>`). Anything unclear
   or conflicting goes under that file's Open questions. Never invent a metric, tool, title, date or employer, and never
   upgrade wording beyond the source. Contact details stay out of the bank (step 4 puts them in `answers.md`). Role,
   project and education files never name a tool the user has not confirmed, a coursework-only tool, or one from an
   undecided or declined team item: the toolkit would count it as evidence.
3. **Interview** (`prompts/bank_interview.md`, step 3): one role at a time, newest first, 3 to 5 questions per
   message, each answer written into the file the same turn. Per project: the problem and why it mattered, what was
   hard, the decision and what was rejected, the result and how it was measured, the stack, the scale, who it was for,
   and what the user did alone and with others. Shared work goes to `team-items.md` as `undecided` until the user rules
   once (`cleared` with approved wording, or `declined`). Stop a role when the user says so and note the gaps. Then
   `skills.md` levels with evidence, education, and publications only if there are any. When the user confirms a
   file's summary, add `confirmed: user, <date>` under its title. A user with no work roles yet confirms
   `education.md` or a `projects/<slug>.md` file.
4. **The rest of the profile**, from direct questions, never inferred.

   **What to show.** For `answers.md` and `settings.json`, show the user what was written. For `answers-private.md`,
   `form-answers.json`, `consents.json` and any street address, report only the file path and which keys or sections
   were written or are still missing, and ask the user to open the file to check: never print their values (the
   [Profile](profile.md#profile) rules; terminal text can reach Telegram through the nudge). Offer to let the user type sensitive answers
   (self-ID, birth date, the street address) into the file themselves; then check only that the keys are filled.
   - `answers.md` (template: `profile.example/answers.md`): full name, email, phone, LinkedIn, location, work
     authorization, sponsorship (yes / no), U.S. citizenship, salary rule, start date, notice period, education, and
     the usual screening answers in the template's sections. An answer the user does not give stays "held for you".
   - `form-answers.json` (template: `profile.example/form-answers.json`): the same answers in the form the fillers
     read (`profile`, `employment`, `education`, `gpa`, `eeo`, `rules`), consistent with `answers.md`.
     - Always write `address` with `city`, `state`, `state_name` and `country` from the user's location;
       `address1`, `address2`, `county` and `zip` stay `""` unless the user gives them. `form_prep.py`, `scrutiny.py`,
       `ashby.py`, `successfactors.py` and `paylocity.py` read those keys: without them a filler stops or a "based in
       X?" question looks like a knockout.
     - Ask U.S. citizenship explicitly and write a citizenship rule next to the work-authorization and sponsorship
       rules: `profile.citizen_restriction_applies()` reads it.
     - Then run `setup_check.py`: it loads every rule and EEO pattern (`form_rules.load_rules()`), so a bad regex shows
       up now, not at the first fill, and it warns when the citizenship or sponsorship answer is missing.
   - Sensitive answers only in `answers-private.md`, copied from `answers-private.example.md`: self-ID / EEO, birth
     date, alternate email, a different legal name. Ask each EEO question; each one can be declined, and decline is the
     default. When the user answers one, change the matching `eeo` pattern in `form-answers.json`. Never assume one.
   - No SSN, password or other ID number in any profile file. A street address goes only in `form-answers.json` ->
     `address`, only when the user gives one, and is never repeated in terminal text.
   - `consents.json`: the five consents, each explained with its risk first and recorded only on the user's own clear
     yes, with the date and their words ([Consents](../AGENTS.md#consents)). A no or "later" leaves it off.
   - `settings.json`: `tracks` (one folder name per kind of role the user wants, e.g. `backend`), `track_labels` and
     `search_queries`. Then walk the off-by-default filters one at a time (`max_years_asked`, `drop_senior_titles`,
     `seniority`, `exclude_titles`, `excluded_employers`, and `salary` to match the salary rule in `answers.md`) and
     turn on only what the user asks for. Companies in `targets.md` (title / location filters, search queries and
     companies with a real board URL) are optional.
5. **First resumes.** For each track, write `resumes/<track>/<file>.md` (the name `settings.json` ->
   `resume_basename` gives; default `Resume-<LABEL>.md`) from the bank, following `resumes/STYLE.md`: the contact line
   from `answers.md`, the strongest entries for that kind of role, cleared team items only in their approved wording,
   Skills lines only from `skills.md` rows with a **Where**. Confirmed entries come first. A role the user chose not to
   be interviewed on may still appear, with only the facts its inbox sources show (never filled in); say so when
   showing the resume, and the user reviews those lines when they approve it. Render it next to the `.md` (from
   `pipeline/`; use the `CENTOIST_PROFILE` path when it is set):

   ```
   python -B -I -X utf8 toolkit/cli/resume_pdf.py ../profile/resumes/<track>/<file>.md --out ../profile/resumes/<track>/<file>.pdf
   ```

   Show the user the result: the page count, what was chosen for each role and what was left out, and any `STYLE:`
   line. Revise on request until they approve it.
6. **Sign-off.** Run `setup_check.py` and show a checklist, one line per file, with what is still open (its NOT READY
   lines, Open questions, answers held for the user, consents left off, tracks without a PDF). Ask whether setup is
   done. Only on the user's own yes, record it with their words verbatim:

   ```
   python -B -I -X utf8 toolkit/cli/setup_check.py --sign-off "<the user's words>"
   ```

   It writes `setup.json` in the profile (`{"signed_off": "user, <date>", "user_words": "..."}`) and refuses while
   anything else is missing. A session that stops before this step leaves the profile not ready.
7. **Inbox.** `inbox/` stays local: `.gitignore` ignores it at any depth and the pre-commit hook refuses it. After
   setup, ask whether to delete the source files or keep them for `add experience`, and do what the user says.

**Ready to search.** No discovery, triage, fill or submit until `toolkit/cli/setup_check.py` prints `READY`:

- `answers.md` and `form-answers.json` exist and hold no Alex Rivera sample values; `form-answers.json` parses, its
  patterns compile, and its `address` has `city`, `state`, `state_name` and `country`;
- at least one track has its resume `.md` and the rendered PDF next to it;
- at least one role file, `education.md` or `projects/<slug>.md` has a `confirmed: user, <date>` line;
- `setup.json` holds the user's sign-off.

The script cannot tell whether `answers.md` and `form-answers.json` agree: check that by reading them. If anything is
missing, stop, say what, and offer `setup`. A user who built the profile by hand signs off the same way: they say
"setup is done" (run `--sign-off` with their words once the rest is ready), or write `setup.json` themselves
in the shape above.

## Browser

Setup does not include this: it ends at sign-off with no browser. Launch separately, when a step needs the browser or
the user asks. Run the examples from `pipeline/` with the repo venv active.
Use `..\.venv\Scripts\Activate.ps1` in PowerShell or `. ../.venv/bin/activate` on POSIX.

The pipeline drives a real browser through browser-harness (repo root; `../SKILL.md`, `../install.md`). Use a
**dedicated job-search profile** with remote debugging, never the user's everyday browser profile. The user signs in to
the sites they use (job boards, Gmail for verification codes) in that profile once.

Launch it on a fixed port with its own `--user-data-dir`, then attach through `BU_CDP_URL`. Example (Windows,
PowerShell, Microsoft Edge; Chrome takes the same flags):

```powershell
$edge = @(
  "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

$profileDir = "$env:LOCALAPPDATA\browser-harness\job-search"
$env:BH_CHROME_PATH = $edge          # the variable is named CHROME_PATH; any Chromium binary works
$env:BU_CDP_URL = "http://127.0.0.1:9222"

Start-Process $edge -ArgumentList @(
  "--remote-debugging-port=9222",
  "--user-data-dir=$profileDir",
  "--profile-directory=Default",
  # every agent tab is a background tab; keep its timers at full speed
  "--disable-background-timer-throttling",
  "--disable-renderer-backgrounding",
  "--disable-backgrounding-occluded-windows"
)

@'
print(page_info())
'@ | browser-harness
```

macOS:

```bash
export BH_CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$BH_CHROME_PATH" \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.browser-harness/job-search" \
  --profile-directory=Default \
  --disable-background-timer-throttling \
  --disable-renderer-backgrounding \
  --disable-backgrounding-occluded-windows &
export BU_CDP_URL=http://127.0.0.1:9222
printf '%s\n' 'print(page_info())' | ../browser-harness
```

Linux (replace `google-chrome` with `chromium` or `microsoft-edge` if needed):

```bash
export BH_CHROME_PATH="$(command -v google-chrome)"
"$BH_CHROME_PATH" \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.browser-harness/job-search" \
  --profile-directory=Default \
  --disable-background-timer-throttling \
  --disable-renderer-backgrounding \
  --disable-backgrounding-occluded-windows &
export BU_CDP_URL=http://127.0.0.1:9222
printf '%s\n' 'print(page_info())' | ../browser-harness
```

The harness pre-imports `goto_url`, `js`, `fill_input`, `upload_file`, `click_at_xy`, `page_info`,
`http_get`, `wait_for_load` and `wait`. Use guarded toolkit helpers for all final actions.

For longer scripts use a saved file. Pipe `Get-Content -Raw script.py | browser-harness` in PowerShell
or use `../browser-harness < script.py` on POSIX.
