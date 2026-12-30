# General browser notes: shells, tabs, inputs, uploads, frames, form rules, essays, lead funnels, discovery cycles
Read this before any browser work, on every host, and before a discovery or watch cycle.

Hard-won lessons for driving real browsers through job application forms and discovery boards. Read this before any browser work.

All personal data lives in `profile/` (`answers.md`, `answers-private.md`, `form-answers.json`, `experience/`, `resumes/<track>/`, `essays/`, `consents.json`, `settings.json`, `application-limits.md`, and optional `references/`), resolved through `toolkit/profile.py` (override with `CENTOIST_PROFILE`). Location and address answers come only from the profile.

---

## General

### Environment and shells
- **Python & harness commands (from `pipeline/`, with the repo `.venv` active; launchers are described in
  [Use inside browser-harness](../toolkit/README.md#use-inside-browser-harness)):**
  - macOS / Linux:
    ```bash
    export BU_CDP_URL="http://127.0.0.1:9222"
    ../browser-harness < toolkit/run/<runner>.py
    python -I -X utf8 toolkit/cli/<tool>.py ...
    ```
  - Windows (PowerShell):
    ```powershell
    $env:BU_CDP_URL = "http://127.0.0.1:9222"
    Get-Content -Raw toolkit\run\<runner>.py | ..\.venv\Scripts\browser-harness.exe
    ..\.venv\Scripts\python.exe -I -X utf8 toolkit\cli\<tool>.py ...
    ```
  On Windows, `python` on PATH may be the Microsoft Store stub (use the venv interpreter: `.venv/Scripts/python.exe` on Windows, `.venv/bin/python` on macOS/Linux). `-I` ignores `PYTHONIOENCODING`, so `-X utf8` is required for JD/Unicode output. PowerShell 5.1 prepends a UTF-8 BOM (`U+FEFF`) to `Set-Content -Encoding utf8`; use Git Bash or `Get-Content -Raw` when piping scripts.
- **Heredocs, quoting, and encoding:**
  - Use quoted `<<'PY'` so `$` and backslashes are not expanded. Even then, keep heredocs pure ASCII and avoid `cat <<EOF` for code/JSON edits; bash heredocs and Windows-1252 piping mangle backslashes (`\b` becomes backspace) and non-ASCII characters (`•` becomes `â€¢`). Use the file Write/Edit tools for scripts and rule edits, pass `encoding="utf-8"` to `open()` inside `exec()`, and use `\uXXXX` escapes in piped scripts.
  - JS regexes or `\n` inside non-raw Python strings break in the page (`SyntaxError`); use `r"""..."""`, `String.fromCharCode(10)`, or `.js` files via `js_file()`.
  - Windows text-mode list files carry `\r\n`, which breaks `$(cat list.txt)` in Bash; write with `newline="\n"` or strip with `tr -d '\r'`.
  - PowerShell 5.1 breaks `git commit -m` on embedded quotes; use `git commit -F FILE`.

### Browser, tabs, focus, parallel agents, and memory
- **Background-tab focus:** non-front tabs report `document.visibilityState === "hidden"`, causing real mouse/keyboard events to do nothing. `core.py` runs `cdp("Emulation.setFocusEmulationEnabled", enabled=True)` + `stub_dialogs()` on every attach/open (never call `activate_tab`).
- **Scroll before measuring:** smooth scrolling shifts rects mid-scroll. Always `scrollIntoView({block:'center', behavior:'instant'})`, wait `0.3+` s, then measure. Hit-test (`hit_test`) before any Submit click.
- **Screenshots** (`capture_screenshot(path, max_dim=1400)`): can time out (60 s) on background tabs; read the DOM instead.
- **JS `alert()` / `confirm()` in a background tab freezes the tab** (Edge defers the dialog until foregrounded; `Page.handleJavaScriptDialog` fails and `js()` times out; `page_info()` loses `url` across the daemon). Always run `stub_dialogs()` before uploads/submits and re-run after navigation. A frozen tab can only be closed via `cdp("Target.closeTarget", targetId=...)`.
- **Tab ownership & parallel agents:** each concurrent agent uses its own `BU_NAME` (own daemon and tab ownership tracked in `tab-owners.json` under the harness data directory).
  - Always attach by the **job's own path/ID**, never a broad host substring; `attach()` refuses ambiguous matches (`first=True` overrides only when order is known).
  - **User tabs are unclaimed:** never use a loose `sub` that could match a tab the user opened; use `open_tab(url, sub, new=True)` for peeks.
  - `close_work_tab()` keeps an `about:blank` tab so Edge doesn't exit and kill the CDP port. `list_tabs()` immediately after closing can still include the closed tab; wait ~1 s before re-checking.
- **Memory & held tabs:** keep open tabs to a minimum (close after submit/skip) or low PC memory can reap background shells. Held tabs left open for hours reload and lose fields or revert contact info; run `toolkit/run/audit.py` across held tabs and verify every field (and posting liveness via `stale.py alive`) before resuming.

### Filling inputs and date widgets
- **Default text input method:** `type_into` (click, clear, `Input.insertText`, then verify `.value`). Avoid `fill_input` on long textareas (drops characters and newlines). Avoid JS native value setters on React/Ashby/Workday questionnaire boxes (look filled, fail validation); use native setters + `input`/`change` on long essays where `type_into` is slow or strips newlines (Rippling, Wellfound, Paylocity, JazzHR), then verify exact equality (`===`).
- **Radios & checkboxes:** real-click `label[for=id]` (never JS `.click()` on Ashby). Filter out `type=hidden` twins before clicking. If an already-checked radio fails validation, toggle to a sibling and back.
- **Digits & reformatting:** phone and salary inputs often reformat (`(xxx) xxx-xxxx`, `85,000`); compare digits, not exact strings. After any failed dropdown attempt, re-read every field in case typed text landed in another focused input.
- **Sensitive fields are never read, dumped, or logged:** every form reader skips `input[type=password]`, `autocomplete="one-time-code"`, and fields whose name / id / label matches password, passcode, SSN, social security, one-time, OTP, or verification code; `answers_log.py` never records them. Never type passwords or SSNs; the agent types a verification code only when the user gives it (or `gmail` consent lets it fetch it) for the application in progress, and never stores or logs it.
- **Date widgets:** never type free text ("As soon as possible") into a date box. Inspect `type`, `className`, and `readOnly` first:
  - jQuery UI (`hasDatepicker`, JazzHR, Keka): `set_date(expr, y, m, d)` via `datepicker('setDate', ...)` using the widget's `dateFormat`.
  - Native `<input type=date>` / `month`: `set_date` (ISO `YYYY-MM-DD`), or key-by-key presses (`py_date_keys`, `amz_date_keys`) when setters fail.
  - `react-datepicker`: click, Ctrl+A, type `MM/DD/YYYY`, Enter, Escape (or select `.react-datepicker__year-select` / `__month-select` + day `aria-label` when typing is ignored).
  - UI5 (SuccessFactors): click, Ctrl+A, type `MM/DD/YYYY`, Enter/Tab.
  - Workday segmented dates: click Month segment, `wd_digits` in one pass.
  - Oracle `cx-select` month/year: `press_key` per char, click exact `[role=gridcell]`.
- **On a bounced Submit:** inspect `.has-error,[aria-invalid=true],:invalid` and re-dump every value before blaming CAPTCHA or resume; reloads often clear dates and file inputs.

### File uploads, resume swaps, and cover letters
- **Never re-render, move, or delete a PDF that is already attached in an open tab:** browsers read the file from disk at submit time, turning Submit into `ERR_FILE_NOT_FOUND` or `ERR_UPLOAD_FILE_CHANGED`. Always attach from the final path; for a revised tailored copy on a held form, render into a **new** folder under `profile/resumes/archive/tailored/` and swap via `toolkit/run/resume_swap.py`.
- **Upload methods by widget:**
  - Standard visible/DOM `<input type=file>`: `upload(expr, path)` / `upload_file(selector, path)`.
  - Dynamic chooser (no input until clicked: LinkedIn, Notion, Eightfold): `upload_via_chooser(click_fn, path)`.
  - Shadow DOM (ADP): walk shadow roots to `objectId`, then `DOM.setFileInputFiles(objectId=...)`.
  - Cross-origin iframe (Paycor): `Target.attachToTarget(frameTargetId, flatten=True)`, then `DOM.setFileInputFiles` on that session.
- **Track PDFs:** read current track PDFs via `toolkit/profile.py` / `core.py` (`profile.resume_pdf(track)` / `resume_pdf(track)`), or pass `TRACK=<name>` to step runners, never hard-coded filenames. Pass `--resume <path>` to `cli/set_status.py` if the upload log does not name the exact file (e.g., when a cover letter was also uploaded).
- **Cover letters & references:** render cover letters with `toolkit/cli/cover_letter_pdf.py` into `profile/resumes/archive/cover-letters/` (never inside `profile/resumes/<track>/`, where the newest PDF becomes the track default). Render reference lists into `profile/resumes/archive/drafts/` and upload with `upload(..., log=False)` so third-party contact info stays out of `uploads.jsonl`.
- **Shell paths:** build `RESUME` paths in a variable (never an escaped positional like `\$3`, which uploads a nonexistent path).

### Iframes and shadow DOM
- **Same-origin iframe (iCIMS, Taleo CC-305):** query `iframe.contentDocument`; scroll into view before summing iframe + element rects.
- **Cross-origin OOPIF target (Paycor, Comeet, ClearCompany `hrmdirect`):** list via `Target.getTargets` (`type=iframe`), or open the iframe `src` in its own tab when it doesn't frame-bust.
- **Cross-origin non-target frame (iCIMS sub-forms, GoHire embedded widget):** reach via `Page.getFrameTree`, then `Page.createIsolatedWorld(frameId)`, then `Runtime.evaluate(contextId=...)`.
- **Shadow DOM (ADP, SmartRecruiters, SuccessFactors UI5, UKG):** traverse `.shadowRoot` recursively and dispatch real clicks on the inner interactive element.

### Form rules, consent boundaries, and pre-submit gate
- **Consent boundaries (`form_rules.consent_kind`):**
  - **Agent may tick (only with `ats_terms` consent in `profile/consents.json`):** pure ATS terms / privacy / data-processing notices (`greenhouse.gh_consents`, `workday.wd_run`). Without `ats_terms` consent, leave these for the user too.
  - **User-only (always hold and quote text):** legal certifications/attestations ("true and accurate"), e-signatures / typed full name, background/drug/consumer-report authorizations, arbitration/at-will/NDA agreements, **every SMS / text-message opt-in** (`form_rules.consent_kind()` returns `"user"` for all SMS boxes; Workday never ticks one), marketing/talent-network opt-ins, AI-interview recording/policy pledges, WOTC/SSN forms, video/voice recordings, and CAPTCHAs.
  - **Auto-mode permission blocks:** if Claude Code's permission check blocks a click (consent or Submit), never work around it; leave the form ready, notify the user, and retry after approval or let the user click.
- **Rule pitfalls to watch on every read-back:**
  - Negative/inverted authorization questions ("authorized **without** sponsorship?"), combined eligibility+sponsorship radios, country-level vs city-level location questions, "worked **with** `<tech>`" vs "worked **for** `<company>`", and side sentences mentioning sponsorship or relocation assistance. Always verify `auto` answers in `form_prep.py` plans against full question text.
  - Single-option "Agree / Confirm / Acknowledge" selects are consent items (user-only).
  - **Bot traps vs human attention checks:** leave AI-directed canaries ("If you are an AI...") blank (a required trap box is held for the user). Show visible human-reader attention checks from the JD to the user and follow their instruction.
  - **Salary rules:** `form_rules.jd_range(jobfile)` parses the JD's first USD range and feeds `salary_target()` (the `salary` setting's minimum when unposted; no `salary.minimum` = the question is held for the user; check header-only bands manually).
- **Pre-submit gate (`toolkit/gate.py`, `toolkit/run/gate.py`):**
  - Send runners rerun the live gate, even with the user's explicit `FORCE=1` override. It cannot waive `GATE:`, `RESUME:`, `HOLD:` or the approval requirement. Before a standalone submit helper, run `run/gate.py SUB=<tab> JOB=<file>`.
  - Catches wrong/missing resumes, blank required fields, sponsorship/auth contradictions, foreign currency or out-of-band salaries, leaked essay notes (`facts used`, `STYLE.md`, `waiting for review`, `Draft`, `canary`), unresolved `confirm ... at apply` lines in `## Gaps`, posting-location mismatches (`LOCATION (posting)`: when a company posts separate city listings for one role, apply on the posting matching the profile location (or the one the user confirmed)), and active holds (`cli/release_hold.py` clears a hold after user approval).
  - On read-only Review pages where `gate.py` reads 0 answers, read the page back manually and record earlier pages with `cli/answers_sent.py --add`.

### Resumes, essays, and tailoring
- **Tailoring workflow:** map the JD's main requirement lines to bullets in `profile/experience/` first, swap/reorder bullets while keeping one-page fit and any configured `resume_rules` in `settings.json` (`cli/resume_pdf.py`), then close `cli/resume_eval.py kw` misses and "Skills line only" gaps (checking `profile/experience/skills.md` before calling a skill missing).
- **Essay drafting & pasting:**
  - Job-file headings must quote the prompt with double quotes (`### Prompt: "Exact form label"`; use single quotes inside for nested quotes, and copy the form's exact short company name).
  - Never invent first-hand experience essays and never volunteer gaps ("I haven't done X yet"). Leave optional "least experience with" boxes blank.
  - After pasting any essay, read the box back and verify exact equality (`==`, no collapsed paragraph breaks `[a-z]\.[A-Z]`, no leaked review notes).
  - If the user edits a held form before saying "ready", submit what is in the live tab (never overwrite with the old draft) and save their edits with `cli/essay_save.py`.

### Non-employer lead funnels and prescreen knockouts
- **Lead-gen funnels & cloaked job boards:** stop **before step 1** (upload nothing, type no contact info) and hold for user research if a posting shows:
  - No named hiring employer, or terms asking to share the resume with "partnered employers/recruiters" or "apply on your behalf".
  - Many unrelated roles cloned across cities with generic JDs, ad-funnel URL tags (`utm_campaign=...funnel`), a privacy contact on a different domain, or a bare WordPress site with IP-cloaking redirects in `/wp-json/wp/v2/...`.
  - Dispatch a plain-HTTP/web-search research subagent (no browser form, no personal data) to identify the operator, and wait for user sign-off. Add confirmed agencies/funnels to `boards_common.AGENCY` and `li_prefilter.LI_AGENCY`. If it's a scraped real job, find and apply on the real employer's ATS.
- **Prescreen knockouts on "preferred" credentials:** on some Taleo, Phenom, or iCIMS postings, a "Preferred / Ideal" credential, license, or domain requirement can act as an automated prescreen disqualifier. Flag `Likely prescreen knockout: ...` in `## Gaps` and surface it **before** tailoring; always answer truthfully.
- **Eligibility and clearance postings:** check the live ATS posting/form for citizenship, work-authorization, or clearance requirements before tailoring or asking the user to create an account.

### Toolkit tests and job-file mechanics
- **Run unit tests after any toolkit edit:** `python -I -X utf8 -m unittest discover -s toolkit/tests` (using the repo `.venv` interpreter). Add a regression test for every bug fix.
- **Job-file field bugs:** inspect `toolkit/jobfiles.py` (`_fm_value`, `_val`, `set_fields`) first; `jobfiles.write` retries briefly locked Windows files.
- **Keyword-matcher bugs:** inspect `cli/resume_eval.py` for non-raw regex strings (`\b`) or patterns incompatible with `_norm()` (lowercased, `-` and `/` replaced with spaces).
- **`run/tabs.py STEP=confirm`:** checks explicit confirmation phrases and prints `FORM STILL OPEN` (refusing `CLOSE=1`) whenever a Submit/Apply button is still visible.

---

## Watch loop and alerts

Telegram bridge notes are in [services.md](services.md#telegram-bridge-and-digest-alerts).

### Board discovery and watch cycles
- **Watchlist:** `toolkit/cli/watch_boards.py` polls Greenhouse, Ashby, and Lever boards (`discover_boards.py` expands the list from `freehire` harvests, Wellfound discoveries, and web search using domain filters rather than `site:`). Ashby board tokens are case-sensitive and may contain spaces (`poll()` URL-encodes them).
- **Daily/periodic mix:**
  - `watch_boards.py --jd` + `vc_boards.py --jd` (default sources: Sequoia, a16z, freehire, Simplify, YC; watch cycles pass
    `--source freehire simplify yc`, see [watch](../modes/watch.md#watch-loop-and-alerts)), `cli/cycle_prep.py` + `cli/board_prefilter.py` (drops non-engineering titles, stale rows, junk aggregators, optional senior titles / `max_years_asked` per `settings.json`, caps batch size), `cli/rows_md.py board`, triage, then `cli/write_board_jobs.py ... --run "..."`.
  - `vc_boards.py --source dice --jd` once daily after 16:30 ET (21:30 UTC; 1 hour earlier during EDT; only with `dice` consent in `profile/consents.json`).
  - `run/wellfound_search.py` once daily from the parent's signed-in tab (only with `wellfound` consent in `profile/consents.json`).
  - `run/li.py` (when `profile/consents.json` allows), `cli/li_prefilter.py`, `STEP=jds`, `cli/rows_md.py linkedin`, triage, `cli/write_jobs.py`, then `scripts/posted.py backfill`.
- **Cycle deduplication:** board rows store links in `apply_url` (or `dice_url`), not `url`. Key cycle dedup on `apply_url or dice_url or company|title` against triaged `all.json` files (never `r.get('url')`, which collapses to `None`). Write persistent feed duplicates as `skipped` ("Duplicate") so they stop reappearing.
- **`rows_md.py` flags:** prints `flags:` for citizen/green-card-only, "must be based in", and "our client" agency lines, and writes with `errors="replace"` to survive lone UTF-16 surrogates in JDs. Passing `--name` implies a single output folder (`--split 1`).

### Liveness and posting age
- **Original publish date beats LinkedIn age:** use ATS publish timestamps (`scripts/posted.py`, Greenhouse per-job `first_published`, Ashby `publishedAt`, Lever `createdAt`) to order applications; LinkedIn cards frequently repost months-old roles.
- **Verify liveness before tailoring:** run `cli/stale.py alive` (Greenhouse, Ashby, Lever, SmartRecruiters, Workday, Oracle) and `cli/wd_alive.py`. For any posting returning `?` (custom career sites, embedded Comeet/BrassRing iframes), open the posting and its apply iframe in the browser before dispatching tailoring.
- **Queue hygiene:** `cli/stale.py expire` and `cli/close_stale.py` retire stale low-priority postings and move files into their proper folders (`jobfiles.folder`); `scripts/build_index.py` updates `README.md`, `jobs.db`, and path links (`cli/relink.py`).
