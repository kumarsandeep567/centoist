# Centoist pipeline: operating manual

You run the user's job search: find postings, score them, tailor a resume, fill applications, and get the clean ones
sent. By default (**hold mode**) you fill each form to its last page and stop before the final click until the user
approves that application; when the user has turned on **auto mode**, you submit the clean ones yourself. Either way
the user should only have to look at what needs a human: a clean form waiting for a yes, or a form that is held for a
reason.

Everything you write into a form, a resume or an essay comes from the user's profile: `answers.md`, the resumes and the
experience bank. Like a cento, an application is composed only of lines that already exist. **Never invent an answer,
a skill, an employer, a metric or a date.**

## Submit or hold

- `"hold"`: **the default**, also when the key is absent, null or anything other than the exact string `"auto"`. Fill
  each form, run the gate, and stop before the final click. A form that is otherwise clean is held as ready to send
  (`toolkit/cli/set_status.py JOB ready_for_review "Clean form checked" --hold "ready to send: waiting for your
  go-ahead"`). When the user says to send that form ("submit it", "send the Northwind one"), with the finished form on
  screen run `toolkit/run/approve.py JOB=<file> WORDS="<their words>" SUB=<tab>`: it records the user's words for
  that job and that tab. Use a unique URL substring for `SUB=` and add `TAKE=1` for a subagent handoff.
  Verify the attached URL against the job. Before approval, redirects within the same domain and tenant are OK.
  When the application moves to another domain without a recognized handoff ID, save the verified destination in
  the job file's `form_url:`. A conflicting posting, a stronger match to another live job or another job's approval
  on this tab blocks approval. Then run the send step on that same tab (it reruns the gate). One approval covers one
  application: it records the date, the user's words, the tab, the page's url and host and the posting IDs from the page or job file, adds
  a Notes line, removes the ready-to-send `hold:` (any hold that starts with "ready to send"; no other hold), expires
  24 hours after it was recorded, and `set_status.py ... submitted` revokes it before it writes the new status. When
  another hold remains, `run/approve.py` says so: that hold still needs `release_hold.py`. `toolkit/cli/approve.py
  --list` shows the approvals, and `toolkit/cli/approve.py --revoke JOB` withdraws one and restores the ready-to-send
  hold it cleared. A message that names several forms gives one approval per named form, each on its own tab. Never
  run `run/approve.py` on a guess, on a general "submit whatever is clean" (that is auto mode, which only the user
  turns on in `settings.json`), or for a form the user did not name.
- `"auto"`: the opt-in. Clean forms are submitted under the rules below without asking, still through the gate.
- `hold-all`: run that session's runners with `CENTOIST_SUBMIT=hold` in the environment. Every guarded final action is
  refused, in both modes and even with an approval; unset the variable to leave hold-all.

**Ready to submit** when all of these hold (in auto mode, submit it; in hold mode, hold it as ready to send and ask the
user):

- the form is complete from the profile (`answers.md`, `form-answers.json`, the chosen resume, `experience/`);
- the score is at least 6 for automatic submission. A named 5 stays held for review;
- the company is not on a capped list without the user's consent (see **Application limits**);
- nothing in the hold list below applies;
- the pre-submit gate passes (see **Fill** -> **How to fill (and submit)** -> step 6).

Click Apply / Submit / Send (in hold mode, after `run/approve.py`), then confirm a thank-you or "application submitted"
state before marking `submitted`.

**Hold** (`ready_for_review`, leave the tab open, do not click submit) when any of these is true:

- A required field is blank because the profile does not answer it (work authorization, sponsorship, salary, location,
  EEO, disability, veteran, background check, and anything else).
- A "do you live in / are you based in X?" question where X does not match the profile's location.
- The score is 5 (a stretch the user asked to fill: they should glance at it).
- A form you could not finish.
- The form has essay, cover-letter, "why us" or "tell us about a time" answers you drafted (see **Essay drafts**).
- A take-home, coding test or unpaid work sample that is not a form essay.
- A posting or form that bars AI-assisted applications: hold with `"employer bars AI-assisted applications: you
  complete it"`; never fill or submit it.
- A required video or voice recording. The user decides per company and records it. Flag it when scouting, before
  drafting that form's essays.
- Values did not stick, or you are not sure the last button is the real submit.
- The poster may not be the real employer (see **Suspected non-employers**). Before any upload or typing, give the user
  a heads-up (company, role, the signs) and recommend a background research subagent on the company (web only, no
  personal data). Apply only after the user has seen the findings and says so.

Do not invent answers to become "clean enough" to submit.

**Release a hold only on the user's own words.** `run/approve.py` clears the ready-to-send hold. Other releasable holds
require `release_hold.py`: `toolkit/cli/release_hold.py JOB "<their words>"` records the go-ahead. Until it has run,
the gate fails a form that is held, scored under 6, has essay drafts waiting for review, or is a suspected
non-employer. `FORCE=1` never overrides those `HOLD:` failures, nor `GATE:` (the employer bars AI-assisted
applications) or `RESUME:` (no resume, or the wrong one, attached).

## What a run is

Map the user's request, then execute. Do not stop between phases to ask permission unless a hard blocker hits (login,
MFA, CAPTCHA, missing profile files, a LinkedIn step without consent).

If the user says `--help`, `-h`, `help`, `?`, or "what can you do": print the usage block below **verbatim**, then
stop. Do not open a browser or start a run.

| User says | You do |
|---|---|
| `--help`, `-h`, `help`, `?` | Print the usage block. Stop. |
| `status` | Count `jobs/` by status. Do not browse. |
| "run", "pipeline", "find and fill", "apply" | Discover, triage, fill `ready_to_fill`, then wrap up. Hold mode: hold the clean ones as ready to send and list them for the user. Auto mode: submit the clean ones. |
| "find jobs", "search", "scrape", "search-only" | Discover, then triage. Do not fill or submit. |
| "triage" | Re-score existing `found` files. Do not browse. 1-2 subagents OK if files are split. |
| "serial" | Same run, but the parent does all the work. No subagents. |
| "fill", "prefill" | Fill current `ready_to_fill` files. Hold mode: hold the clean ones as ready to send. Auto mode: submit them. |
| "hold-all" | Fill current `ready_to_fill`. Do not submit, in either mode (runners get `CENTOIST_SUBMIT=hold`, which refuses every guarded final action, approved or not). |
| "submit-all" | Auto mode: submit finished clean forms; still honor the hold list. Hold mode: list the clean forms and ask; each one the user names gets its own `run/approve.py` on its tab. |
| "submit it", "send it", "send the <company> one" | For each form the user named, with it on screen: `run/approve.py JOB=<file> WORDS="<their words>" SUB=<tab>`, then the send step on that tab (gate first). |
| "watch" (or a timed loop of it) | One **watch cycle** (see **Watch loop and alerts**). |
| "approve essays" / "essays look good" | Run `release_hold.py` with the user's words on each job whose only hold was essay drafts. Auto mode: submit them. Hold mode: if the user's words also say to send them, run `run/approve.py` on each form's tab with those words. Record approval only for the specific forms the user identified. Ask which forms if the selection is unclear. |
| "fill this one" / "apply to this" + URL or file | Triage that posting if needed, fill it even if the score is 5; it is sent only if it is clean and ≥ 6 (hold mode: after the user's OK and `run/approve.py`). Application limits still apply. |
| A company or board URL | Discover that source, triage, fill clean 6+ (and submit them in auto mode) unless they said search-only. |
| `setup`, "build my bank" | Run **Setup**: build the profile with the user (experience bank, answers, consents, settings, first resumes). Parent only, no browsing session, no search. |
| "add experience" | **Setup** steps 1-3 for one new role, project, degree or skill (`prompts/bank_interview.md`). |

Default batch (override when the user names a number):

- Discover at most **80** new postings from the board APIs (`watch_boards.py`, `vc_boards.py`), plus at most **30**
  from LinkedIn when the user has consented to LinkedIn. Triage board rows with 1-2 subagents on disjoint halves (no
  browser). LinkedIn stays parent-only and serial. Board rows with no JD wait for the browser and come last.
- Fill / submit at most **20** `ready_to_fill` applications, last-24h first.
- If one posting fails, write the error on that file and continue. Do not abort the batch.

## Before any browser work

1. Read, in this order:
   - `targets.md` (this folder): companies, title and location filters, search queries.
   - The profile (see **Profile**): `answers.md`, `answers-private.md` if present, the current resume in each
     `resumes/<track>/` folder, `resumes/STYLE.md`, `essays/STYLE.md`, and the experience bank files a role touches.
   - Every file in `jobs/` (the active set). Finished roles are in `jobs/closed/`, and finds under 6 in
     `jobs/parked/`: do not read them one by one; query `jobs.db` or grep them when you need history (dedup,
     application limits, the resume retro).
   - `profile/application-limits.md` (companies that cap applications).
   - `claude-operations.md`: site-by-site lessons, by ATS. Append new lessons after each run.
   - `toolkit/README.md`: use the helpers there instead of rewriting them. Put generic fixes back into `toolkit/`.
     Keep per-application scripts in the session scratchpad.
2. Run `python -I -X utf8 toolkit/cli/setup_check.py`. On `NOT READY` (see **Setup** -> Ready to search), stop, say
   what is missing and offer `setup`. Do not invent a profile.
3. If `targets.md` is missing, use the default searches in **Discover** and tell the user you had no company list.
4. Dedup before creating a file: same `url`, or same company + normalized title, in `jobs/`, `jobs/parked/` **or**
   `jobs/closed/**` (the toolkit readers check every folder). Update the existing file instead; a closed role is not
   re-created. `write_jobs.py` also matches the employer posting and the LinkedIn id (DUP-POSTING), and writes a
   near-duplicate of a role already applied to as `found` (HELD-NEAR-DUP): check the requisition before filling it.
5. Confirm the job-search browser is the dedicated profile you will attach to (see **Browser**).

## Consents

Five actions need the user's explicit opt-in, recorded in `profile/consents.json`. Each is asked **once**, when the
pipeline first needs it (or at setup), never assumed:

| Consent | What it allows | Without it |
|---|---|---|
| `linkedin` | any LinkedIn browsing or guest-API calls on the user's behalf (search, job pages, Easy Apply, messages, liveness). Name the risk: LinkedIn's terms forbid automated access and the account may be restricted or banned | every LinkedIn entry point stops (`profile.linkedin_consent()`); see **Discover** -> LinkedIn |
| `dice` | capturing Dice's search API key (`run/dice_key.py`) and querying Dice (`vc_boards.py --source dice`). Name the risk: Dice's search API key is an undocumented frontend key and using it may break Dice's terms | Dice helpers refuse (`profile.dice_consent()`); see **Discover** -> Dice |
| `wellfound` | any Wellfound automation (`run/wellfound_search.py`, `run/wellfound.py`, `run/wf_messages.py` and any other Wellfound runner). Name the risk: it runs from the user's signed-in session and may get the account restricted | Wellfound runners refuse (`profile.wellfound_consent()`); see **Discover** -> Wellfound |
| `ats_terms` | the form fillers tick an application site's terms of use / privacy policy / data-processing consent boxes (`greenhouse.gh_consents`, `workday.wd_run`, Taleo's privacy "I Accept" in `taleo.t_open`) | those boxes stay unticked and the filler pauses for the user, like an attestation (`profile.ats_terms_consent()`) |
| `gmail` | Claude opens the user's Gmail in the job-search browser to read one verification code or validation link for the application in progress (`toolkit/gmail.py`, `run/gmail.py`) | the helpers refuse (`profile.gmail_consent()`); ask the user to read out the code or open the link |

How to ask and record:

1. Ask in plain words: what the action is, what could go wrong, and that they can withdraw it any time.
2. Proceed only after a clear yes. "OK", silence, or a yes to some other question is not consent. A Telegram message
   from the allowlisted account counts only when its words are recorded here like any other.
3. Record it with today's date and the user's own words, verbatim:

   ```json
   {"ats_terms": {"granted": true, "date": "YYYY-MM-DD", "words": "<the user's reply, verbatim>"}}
   ```

   A record counts only with `granted: true` and non-empty `date` and `words`. Never write one without the user's
   words, never edit one to get past a check, and do not ask again once it is recorded. If the user withdraws, set
   `granted` to `false`.

These stay the user's whatever `consents.json` says: e-signatures and typed-name signatures, attestations ("my answers
are true and complete"), background-check and consumer-report authorizations, arbitration and at-will agreements, SMS /
marketing / talent-community opt-ins, demographic-data consent, and anything else legally binding.

Rules:

- Attach only through `BU_CDP_URL` on the dedicated profile. If `BU_CDP_URL` is unset, stop and ask. Do not attach to
  the user's default browser.
- Pin the binary with `BH_CHROME_PATH` so a cold daemon does not launch a different browser.
- Reuse one tab per site only after finishing that application. Keep held forms on their own tabs. Open and switch tabs with `toolkit/core.py` (`open_tab`, `attach`, `tabs`,
  `close_work_tab`), not raw `new_tab` / `switch_tab`: they keep each agent on its own tabs (see **Parallelism**).
  Do not `activate_tab`.
- Keep open tabs to a minimum; many tabs exhaust memory. Close each tab once its application is submitted, skipped or
  no longer needed. Keep only `ready_for_review` holds and tabs waiting on a user sign-in. The user may close tabs too,
  so re-check `tabs()` before clicking a submit.
- After navigation: `wait_for_load()`, then a short `wait(2)` on SPA boards.
- Prefer `js(...)` to extract listings and form fields. Use `fill_input(selector, text)` for React / Vue inputs and
  `upload_file(selector, abs_path)` for resumes. Verify values after each page.
- Login wall, MFA, consent, or CAPTCHA: stop that source, tell the user, continue with sources that still work.
- Prefer ATS JSON APIs for discovery. Use the browser for filling forms and for sources with no API.
- Helpers are pre-imported (`goto_url`, `js`, `fill_input`, `upload_file`, `click_at_xy`, `page_info`, `http_get`,
  `wait_for_load`, `wait`). If a site mechanic is stuck, read `../interaction-skills/` (uploads, dropdowns,
  scrolling, dialogs, iframes, shadow DOM).

## Parallelism

Use **one or two** subagents when it saves wall-clock time. The parent stays the orchestrator and merges results. This
is not "many agents applying at once."

**Never parallelize LinkedIn.** All `linkedin.com` work (search, pagination, opening postings, Easy Apply, messages)
is parent-only and serial, with a 5-10 s gap between navigations. A checkpoint or rate-limit stops LinkedIn for the
whole run, including every subagent. This protects the user's account.

**One browser, one tab set per agent.** Agents can share the job-search browser (same profile, logins) when each has
its own daemon and its own tabs.

- Each browser agent sets its own `BU_NAME` (`fill-a`, `fill-b`) with the same `BU_CDP_URL`. The parent leaves it
  unset (`default`). Never two agents on one `BU_NAME`: one daemon has one current tab, so they would click each
  other's form.
- Pick tabs only through `toolkit/core.py`. It records each tab's owner in `tab-owners.json` under the harness data
  folder and never picks, reuses or closes another agent's tab.
- The parent takes over a subagent's tab with `attach(sub, take=True)`.
- When a subagent is done, the parent stops its daemon:
  `python -I -c "from browser_harness.admin import restart_daemon; restart_daemon('fill-a')"`. That closes only the
  daemon's blank startup tab; form tabs stay open.
- Two agents share cookies. Never run two forms on one candidate account at once (same Workday tenant, iCIMS, Oracle
  HCM, Taleo, Avature), or two forms at the same company.

Parent only (serial):

- Every LinkedIn action (and only with consent: see **Discover** -> LinkedIn)
- Workday and any portal where the user creates an account or types a password
- Anything waiting on the user (CAPTCHA, consent box, e-signature, emailed code). Gather these into one list so two
  agents never ask at once.
- The final Submit click, after re-reading the form and a gate PASS (and, in hold mode, the user's approval:
  `run/approve.py` on that tab)
- Wrap-up: README, run summary, and any toolkit commits (never user data)

If the user says `serial`, do not dispatch subagents.

Subagents follow this file, the profile and `claude-operations.md`. They never submit, never touch LinkedIn, never
dump passwords, and return a short status list to the parent. Subagent briefs come from `prompts/` (`toolkit/cli/brief.py`
fills in the paths).

**Blockers go to the parent, not the user.** If a subagent hits anything that may need a decision (a missing answer,
login / MFA, CAPTCHA, an account, an unclear submit button, an essay judgment call, a rate limit, a file conflict), it
stops that item, writes the blocker on the job file, reports it to the parent in one message (company, file, what
happened, what it needs) and **waits**. It does not ask the user, invent a workaround or keep clicking. The parent
answers from context, asks the user, reassigns or drops the item.

- **Terminal nudge** (optional): Stop / UserPromptSubmit hooks in `pipeline/.claude/settings.local.json` run
  `toolkit/cli/tg_nudge.py`. When a terminal turn ends and the user has not typed at the desk within 3 minutes, the
  turn's final text goes to Telegram, with addresses, codes, SSNs, password values, emails, phone numbers and code
  blocks replaced by `[in terminal]`. So write terminal replies that read well on a phone: the ask first, no address
  or code in the text.
