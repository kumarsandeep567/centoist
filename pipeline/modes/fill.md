# Application forms, sign-in, holds and submission
Read before opening a form, taking over a tab, approving or sending an application.

## Fill

Keep a person nearby. Before typing or uploading, check [Application limits](triage.md#application-limits)
and [Knockout checks](triage.md#knockout-checks), including repeat-company sign-off.
Check the [hold list](../AGENTS.md#hold-list) and use [the channel rules](discover.md#easy-apply-and-indeed-apply).
Read `modes/tailor.md` before resume or essay work.

Fill (and, in auto mode, submit when clean) only `status: ready_to_fill`, unless the user named a specific posting.
`toolkit/cli/apply_order.py` prints the queue in this order:

0. A file with a `priority:` field (the user's pick), newest first. Remove the field once the role is submitted or
   skipped.
1. `posted` within the last 24 hours, newest first
2. `posted` within the last week
3. everything else (a missing `posted` counts as older than a week; never invent a date to jump the queue)

Inside a tier, fewer LinkedIn applicants first (no count sorts as 50). Crowded roles are still filled. When a
LinkedIn Premium exact count is known and is above 200, `write_jobs.py` skips a 6-7 role and keeps an 8+ one, flagged
and filled last in its tier. **Reposts:** a LinkedIn role whose job page says "Reposted" and scores 6-7 is `skipped`
unless the employer's ATS publish time (or freehire first seen) puts the original posting within 7 days; 8+ reposts are
kept when the original posting is under 60 days old (`write_jobs.py` applies it).

**Backlog hygiene.** On the first cycle of the day, `toolkit/cli/stale.py expire --write` (`ready_to_fill` roles under
8 expire 14 days after `posted`), then `close_stale.py --write`. Before tailoring a resume, `stale.py alive JOB`: a GONE
posting is skipped. A Workday 403 prints `?`. Confirm that posting with `toolkit/run/wd_check.py` before acting.

### What you may type

| Source | Fill it |
|---|---|
| Resume, `answers.md`, `form-answers.json` or `experience/` | Name, email, phone, LinkedIn, website, city, education, work history, dates, titles, skills, tools, "have you used X" / years-of-X questions, AI-use questions |
| The profile address (`form-answers.json` `address`) | A **required** street address. Never write it into a job file, note, commit, terminal reply or message. Optional address fields stay blank: clear ATS prefills |
| The profile only (`answers.md` / `answers-private.md` / `form-answers.json`) | Work authorization, sponsorship, salary, start date, notice period, location / residence ("are you based in X?" is Yes only when X matches the profile's location), EEO, disability, veteran, gender, race, background check, "how did you hear about us", drug test, non-compete |
| Never | A password or SSN (the user enters passwords and gives an SSN to HR directly; post-apply tax-credit (WOTC) or identity forms asking for one are noted and left to the user). Sensitive fields (`input[type=password]`, `autocomplete="one-time-code"`, password / passcode / SSN / OTP / verification code) are never read, dumped or logged (`answers_log.py` skips them); the agent types a verification code only when the user gives it (or `gmail` consent lets it fetch it) for the application in progress. |
| Cover letter / "why us" / essays | Draft it (see [Essay drafts](tailor.md#essay-drafts)). Paste it into the form. Do not submit until the user reviews. |

If a required field is not covered, leave it blank and add it under "Open questions". Do not guess. Do not infer
sponsorship, salary, location or EEO from context.

**Knockout screening questions** ("Do you have N years of X?") answered No or borderline from the profile: stop and ask
the user before filling the rest of that form.

**Consent boxes.** The fill helpers tick ATS terms, privacy and data-processing consents (`greenhouse.gh_consents`,
`workday.wd_run`) only with the `ats_terms` consent (see [Consents](../AGENTS.md#consents)); without it they leave them for the user and
pause. E-signatures, attestations, background-check authorizations, arbitration agreements, SMS opt-ins and
demographic-data consent are always the user's.

**Salary.** Required salary questions are answered from the `salary` setting; with no `salary.minimum` they are held
for the user (Open questions), never guessed. Optional salary boxes stay blank.

**Start date.** Start-date fields come from the profile's start-date answer (`answers.md` / `form-answers.json`
`profile.start_date` and a start-date `rules` entry; the rule wins when both exist, and date pickers take only a date
value, never prose like "two weeks after an offer"); when the profile has none, leave the field blank and hold the form for the user
(Open questions), never inventing a default offset.

**Verification emails.** Only with the `gmail` consent, `toolkit/gmail.py` / `run/gmail.py` read one verification code
or link from Gmail in the job-search browser, for the application in progress. Never reply, forward or delete, and
never save a code or link. Without the consent, ask the user for the code.

### Sign-in portals (Workday, Oracle HCM, Taleo, and similar)

These are allowed, but only with the user present.

- Each Workday tenant needs its own candidate account. Pause at Create Account / Sign In, tell the user which tenant it
  is, and leave the tab waiting for them. They type the password and finish account creation.
- **Sensitive fields are never read, dumped, stored or logged**: every form reader skips `input[type=password]`,
  `autocomplete="one-time-code"`, and fields matching password / passcode / SSN / OTP / verification code, and
  `answers_log.py` never records them. Never type passwords or SSNs; the agent types a verification code only when the
  user gives it (or `gmail` consent lets it fetch it) for the application in progress.
- Before asking for an account (Workday) or an emailed code (Oracle HCM), run `toolkit/cli/wd_alive.py` (no browser),
  first without `--write`. Postings on these portals often vanish within a day. A Workday 403 prints `?`.
  Confirm that one posting with `URL=<posting URL> browser-harness < toolkit/run/wd_check.py` before acting.
  Keep `UNSURE` queued. Never bulk-check around a rate limit. `--write` skips only API results marked `GONE`.
- Work the sign-in queue the day it is found.
- While a sign-in or emailed code is pending, the tab waits for the user. Type nothing there. Keep the job
  `ready_to_fill`, add a Notes line with `toolkit/cli/jobnote.py` and continue other work until they sign in or skip.
- After the user is in, fill the form; submit it if it is clean (in hold mode, once the user approves it with
  `run/approve.py` on the form's tab). If they skip a tenant, note it and move on.
- Tasks a portal assigns after submit (an arbitration agreement to e-sign, a tax-credit form) are the user's.
- Some Workday tenants have **no Review step**: the last page's footer button is Submit. `wd_next()` refuses it. Read
  that page back to the user, then `wd_submit()` (hold mode: after `run/approve.py`). The approval follows the
  tab and the tenant's exact host, so the path changing between steps does not void it.

### Apply order

Last-24-hour postings first (newest first), then the rest of the past week, then anything older. Do not spend the fill
cap on older 6+ roles while a clean last-24h 6+ role is still unfilled.

### How to fill (and submit)

1. Open `apply_url` in one tab.
   - Short links and branded career sites: `toolkit/cli/ats_resolve.py JOBFILES --write` gives the real ATS url. A
     posting whose employer is on Workday but whose apply link is missing: `toolkit/cli/wd_find.py <tenant>.wd<N>
     "title words" --write JOBFILE`.
   - **Greenhouse and Ashby batches:** before opening any tab, run `toolkit/cli/form_prep.py JOBFILES --out
     WORK/plan.json` and ask the user its combined question list in one message (answers go into the plan with
     `toolkit/cli/plan_answer.py`). Then `run/greenhouse.py` / `run/ashby.py STEP=fill` fills each form in one call.
   - **Workday:** after the user signs in, `run/wd.py STEP=run` (`workday.wd_run`) drives every page and pauses whenever
     the user is needed (attestations, signatures, background / SMS consents, unknown questions) and at Review. Rerun it
     after they act, re-read Review (veteran status, degree and field of study, Skills), then `STEP=submit`. To go back,
     use `wd_back_to(step)`, never repeated Back clicks.
   - **Oracle HCM:** `run/oracle.py` (`open` -> the user ticks the gate's terms box -> `import` -> `run` -> `review` ->
     the user's go-ahead -> `submit` -> `code` with the emailed code the user reads out).
   - Other ATSs: the runner in `toolkit/run/` (Lever, SmartRecruiters, Taleo, Paycom, ClearCompany, ADP, JazzHR,
     Jobvite, Talemetry, amazon.jobs, Wellfound, LinkedIn Easy Apply with consent) or the helper module in `toolkit/`.
     Any unfamiliar ATS: `toolkit/run/peek.py` first. `ops/` has the per-ATS checklists.
   - A cover letter asked as a file: `toolkit/cli/cover_letter_pdf.py`, then attach from the path it prints and leave
     that file in place until the form is submitted.
2. Upload the chosen resume with an **absolute** path: the tailored copy, or a track's current PDF via
   `profile.resume_pdf(track)` (`resume_pdf(track)` in `toolkit/core.py`, or `TRACK=<name>` on step runners). Every
   toolkit upload copies that exact version to
   `resumes/archive/<sha>-<name>` and logs it; `set_status.py ... submitted` writes `resume_file` / `resume_sha`. Pass
   `--resume PATH` when no upload was logged (the user uploaded by hand). LinkedIn Easy Apply pre-selects the last
   resume used: upload with `ea_resume(path)` and submit with `ea_submit('<filename>')` so a wrong resume is refused.
3. Walk the form top to bottom. `fill_input` for text. Native `<select>`: set `.value` and dispatch `change`, or click
   the option. Custom comboboxes: click, type, click the matching option (`../interaction-skills/dropdowns.md`).
4. `Next` / `Continue` through steps. After each step, confirm the values stuck. Check values a portal pre-filled from
   an earlier application against the profile too: signed-in portals and browser autofill carry old answers.
5. On the last page, decide submit vs hold using [Submit or hold](../AGENTS.md#submit-or-hold).
6. **Submit path: the user's go-ahead (hold mode), then the pre-submit gate.** In hold mode (the default), a clean form
   is held as ready to send (step 7) and the user is asked. When they say to send it, with the finished form on screen
   run `toolkit/run/approve.py JOB=<file> WORDS="<their words>" SUB=<tab>`, which records their words for that job and that tab,
   then check the gate separately before sending on that tab. The send steps and explicit submit helpers check the approval before any click, and
   the click helpers and runner click steps check it when the classifier calls the control they are about to click final
   (`core.submit_guard`, called by the module submit helpers, by `submit_button(do=True)`, by the click helpers and by
   `run/_common.require_gate`); without one it refuses with one `SUBMIT HOLD:` line, and `FORCE=1` does not override it.
   In auto mode no approval is needed. Application submit and send runners (`run/ashby.py`, `run/greenhouse.py`,
   `run/lever.py`, `run/wellfound.py`, `run/wd.py`, `run/jazzhr.py`, `run/jobvite.py`, `run/amazon.py`, `run/ea.py`,
   `run/oracle.py`, `run/revolut.py`, `run/sr.py`, `run/talemetry.py`, `run/taleo.py`) rerun the gate on the live form
   and refuse on a FAIL; the runners built on `run/_common.require_gate` also need a gate pass logged since the page
   last loaded, unless `FORCE=1` is used. `FORCE=1` is the user's explicit override for the other FAILs
   (what counts is below); it never overrides `GATE:` (AI bar), `RESUME:` (missing or wrong resume) or `HOLD:`
   (unreleased hold). Even with an embedded gate call, run `toolkit/run/gate.py SUB=<tab> [JOB=]` as **its own command**, read the result,
   and submit only on `GATE PASS`. Never chain the gate and the Submit click in one command.
   The gate reads the live form and fails on, among others:
   - a work-authorization, sponsorship or residence answer the profile does not confirm;
   - a salary in a non-USD currency for a US role, or one that breaks the `salary` setting's rule for the posted band;
   - an email that differs from the profile; a filled honeypot or AI-trap box;
   - blank required fields; essay boxes that are empty, carry reviewer notes, lost their paragraph breaks, or more
     essay headings than parsed drafts;
   - no resume attached; resume wording rules; a tailored copy with lower keyword coverage than its base; banked JD
     skills left out without a `bank_skip:` reason;
   - a held file without `released:`, a score under 6, essays waiting for review, a suspected non-employer, a
     same-company re-application without `signoff:`;
   - Easy Apply when the employer's own posting is known, or the Easy Apply rules are not met.

   A FAIL is fixed in the form. When it is a decision (a deliberate answer, a location), ask the user which answer is
   right. "Just send it", "send anyway" or any request that does not name the answer is not an override: ask again.
   Send with `FORCE=1` only when they state the deliberate answer for that question on that form, and record their
   words in the job file. Every gate run logs the answers it read (`answers_log.py`,
   local `.form-log/`), and `set_status.py ... submitted` writes a redacted **Answers sent** block into the job file. On
   forms whose final page shows no answers (Taleo, Phenom, Easy Apply steps), record each page with
   `toolkit/cli/answers_sent.py JOB --add "Q|A" ...` before its Next; when `set_status.py` prints `NOTHING LOGGED`,
   record them and run `--write`.

   Then click Apply / Submit / Send. Wait for a confirmation ("application submitted", a thank-you page). Set
   `submitted` (this revokes the approval first), note the confirmation text, then **close that tab**
   (`close_work_tab()`). Many send runners (Greenhouse and Ashby among them) close it themselves on `confirmed`: then
   do not call it again, or it closes whatever tab is attached. Close tabs too for postings you skip or abandon
   mid-form, and for career pages you only opened to find the apply link. A tab stays open only while it is held for
   the user.
   When the user says they submitted a held tab themselves, read the confirmation first (`toolkit/run/tabs.py
   STEP=confirm SUB=a,b`) and only then mark it `submitted`.
7. **Hold path:** do not click submit. `set_status.py JOB ready_for_review "<note>" --hold "<what the user must do>"` (one line,
   single quotes inside: it is the line the user reads on the phone). Write leftover fields under "Open questions" and
   why you held it under Notes. Leave the tab open.
   Held tabs can reload and silently lose their fields. Before telling the user a held tab is ready, and whenever a
   field is unexpectedly blank, run `toolkit/run/audit.py` (read-only) and reread the
   form's values: the audit checks blanks, files, email and essays, not every answer. If any value was lost or changed, refill the whole form, not just the blank box. When
   both show nothing lost or changed, no refill is needed.

If the form will not advance because a required field is blank, set `ready_for_review` with the blocker in Notes and
move on. Do not guess the field just to submit.

## Guard matching

Before approving, verify the attached URL against the job. Redirects within the same domain and tenant
are fine. For a different domain without a recognized handoff ID, verify and save the destination in
the job's `form_url:`. A conflicting posting, a stronger match to another live job or another job's approval
on this tab blocks approval. Use a unique URL substring for `SUB=` and add `TAKE=1` for a child handoff.

**Submit mode** (`profile/settings.json` `"submit"`, checked in code by `toolkit/submit_policy.py`). The dedicated send
steps and the explicit submit helpers run the submit guard before any click. The runners' generic click steps and the
toolkit's click helpers ask one classifier (`submit_policy.final_action`) whether the element they are about to click
is a final action. Submit, Send application, Finish, Quick apply, Apply and save and Oracle's final Verify count.
Apply can submit an application form, including on review pages. It can also be final on a page with a filled field
or uploaded file. Navigation links, search forms and form fields pass. ADP's Electronic Signature step belongs to
the user. Talemetry's last Next is final. Generic helpers and runner steps refuse unreadable controls after one retry.
Send runners rerun the live gate. Run the gate separately before using a standalone helper. Never use raw browser
commands (`click_at_xy`, `js`, CDP), low-level non-button clicks or bare unlabeled clicks on unreadable controls
for a final action. They can bypass the guard.

How the guard matches an approval to the form on screen:

- The send must run in the tab the approval recorded. A closed, reopened or different tab is refused ("re-approve on
  the form's tab").
- The page's hostname must equal the recorded host exactly. Path changes on that host pass (Workday userHome, Oracle
  apply sections). A form that moves to another host needs a new approval there.
- Posting ids are read only from known positions: the Workday requisition, the segment after a posting marker such as
  `/job/`, known posting-id query keys (`gh_jid`, `jobId`, `ashby_jid`, ...) and the SmartRecruiters publication id.
  A conflicting posting ID or tenant change is refused. Explicit toolkit URL loads clear the tab's binding and
  discard the saved ready-to-send hold; the guard then says a navigation cleared the approval. Ask for fresh approval. Never reuse the user's earlier words.
  A reused tab can show another form on the same host. When the URL gives no comparable posting ID, verify the job.
- In hold mode without `JOB=`, the runner takes the tab's one usable approval. Auto mode looks up the posting. One run
  resolves the job once and uses it for the gate and every guard.
- The guard refuses a job whose status is already submitted or closed, a job file that is missing, empty or
  unreadable, and a page whose url or tab cannot be read.

**The guard cannot see the user's own navigation.** At send it checks the approval's age (24 hours), the job file's
status, the tab id, the host (and the tenant or pinned URL) and the posting ids the page shows. A tab the user
browsed elsewhere and back, or a page that reloaded and lost or changed values, can still pass: only toolkit URL
loads clear the binding. So before any send, run `toolkit/run/audit.py SUB=<tab>` and reread the live form. If the
approval expired, or anything was lost, changed or had to be refilled, revoke it (`toolkit/cli/approve.py --revoke
JOB`), fix the form, ask again and send only on words given after that reread. Never reuse earlier words.

Without a matching approval the click is refused with one `SUBMIT HOLD:` line. An approval is not a release: a form held
for essays or anything on the hold list also needs `release_hold.py` (see [Release and approve](../AGENTS.md#release-and-approve)), and the gate still runs before the click.

## Form handoff

For off-LinkedIn forms without accounts (Greenhouse, Lever, Ashby, JazzHR, Gem), the parent can work alongside
**one** fresh child agent with its own `BU_NAME` and a disjoint list of job files. Otherwise work solo and say so.
The child fills only through toolkit runners that read the profile internally. It never opens private files
directly. If a runner cannot fill a field, report the blocker to the parent and wait.
The child fills to the last page, hit-tests Submit with `submit_button(do=False)` without clicking and reports each
form as clean or blocked. Only the parent takes over, rereads the form, runs the gate and submits (in hold mode,
after the user's approval). Keep at most two form tabs open per agent.
`run/audit.py` and `run/gate.py` cannot attach to a tab another agent owns: take it over first with
`attach(sub, take=True)` in a snippet that execs `toolkit/core.py`.
