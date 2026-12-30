# Centoist design

Centoist gives Claude Code browser agents a verified profile to draft from, a live form check and a per-application
approval step enabled by default. This page explains how the code does that in the job-application pipeline. For
setup and commands, see the [README](../README.md).

## Grounding

The agent writes only from the user's profile (`profile/`, or `CENTOIST_PROFILE`). Every path to user data goes
through [`pipeline/toolkit/profile.py`](../pipeline/toolkit/profile.py).

- **Form answers.** `answers.md` holds the answers in prose and `form-answers.json` holds them as rules. For each
  field, `form_rules.decide()` answers from the profile, asks the user to confirm, leaves a consent box to the user,
  treats the field as an essay, or asks. An unanswered required question pauses the application for review. Optional
  questions without a rule stay blank.
- **Experience bank.** `profile/experience/` has one file per role, plus education, projects and skills, each
  confirmed by the user. Tailored resumes and essay drafts use only what the bank, the resumes and `answers.md`
  contain. Collaborative items are used only once `team-items.md` marks them `cleared`.
- **Claimable view.** Blind scorers read a filtered copy of the bank that
  [`bank_view_check.py`](../pipeline/toolkit/cli/bank_view_check.py) checks for forbidden patterns and stale sources.
- **Ready to search.** [`setup_check.py`](../pipeline/toolkit/cli/setup_check.py) prints `READY` only after the user
  signs off on the profile.

## Consents

Risky steps stay off until `consents.json` records the user's yes, a date and their words. The LinkedIn, Dice,
Wellfound and Gmail entry points exit without it.

## Site-specific helpers and runners

Each applicant tracking system has a module in [`pipeline/toolkit/`](../pipeline/toolkit/README.md), and many have a
step runner in `pipeline/toolkit/run/` (`STEP=fill`, `STEP=send`).

- Form readers skip password, one-time-code and SSN fields. Sign-in portals pause for the user.
- `submit_policy.final_action` recognizes Submit, Send application, Finish, Quick apply, Apply and save and
  Oracle's final Verify. Apply can submit a form or be final on a page with a filled field or uploaded file.
  Navigation links and search forms pass. ADP's Electronic Signature step belongs to the user. Talemetry's last
  Next is final. Dedicated send steps guard before clicking. Generic click helpers and runner steps guard recognized
  final controls and refuse unreadable targets after one retry.
- Agents sharing one browser each own their tabs.

## The pre-submit gate

[`gate.py`](../pipeline/toolkit/gate.py) leaves the live form unchanged, checks the fields it can read (same-origin
iframes included) against the profile and the job file, logs answers locally and can record an employer AI
restriction in the job file. It prints `GATE PASS` or one line per FAIL and WARN. Application runners check the live
form before sending; some also require a recorded pass since the last navigation, unless `FORCE=1` is used. The
manual requires a separate gate check for standalone helpers.

A FAIL is fixed in the form. For a judgment call the user decides, and only then is the send step rerun with
`FORCE=1`. `FORCE=1` never overrides `GATE:` (the posting bars AI-assisted applications), `RESUME:` (a missing or wrong
resume) or `HOLD:` (an unreleased hold). Without an explicit job, the runner must resolve a job before sending.

## Holds and the submit setting

The gate fails a form that the job file marks as held, that scored under 6, that has essay drafts waiting for review,
or whose poster may not be the real employer. `run/approve.py` clears the ready-to-send hold. Other releasable holds
require `release_hold.py`.

The final click follows `"submit"` in `profile/settings.json`:

- `"hold"` is the default unless the value is exactly `"auto"`. With the finished form on screen,
  `run/approve.py SUB=<tab> JOB=<file> WORDS="<their words>"` records the user's words, job, tab, host and
  posting IDs in `profile/submit-approvals.json`. Save the verified destination in `form_url:` when a redirect changes
  tenant formats or domains without a recognized handoff ID. Scraped `apply_url:` cannot verify a redirect.
  A stronger match to another live job or another job's live approval on this tab blocks approval.
  Closed, submitted or unreadable jobs are refused. Writes are locked. Approvals expire after 24 hours.
  `set_status.py ... submitted` revokes approval before writing the status.
- `"auto"` is the opt-in: clean applications that score 6 or higher are submitted, still through the gate.

Either `hold-all.json` in the private profile or `CENTOIST_SUBMIT=hold` blocks every guarded final action, even with
an approval. The file persists across sessions until `hold-all off`. In hold mode without `JOB=`,
the runner uses the tab's one usable approval for the gate and every guard.

**Tradeoff.** Binding approval to the tab lets Workday move to candidate home and Oracle change sections.
A different tab, host or conflicting posting ID stops the send. Shared sites require matching tenants.
Recognized Paylocity, JazzHR, Talemetry, Greenhouse and Workable links can match by ID alone. For an unknown URL shape,
verify the company and posting, record the exact form URL as `form_url:` and approve again. This pins the URL
through send, including the query. A hash-route posting ID only ever refuses. The same rule applies when
SuccessFactors drops the company from a matching requisition.
Toolkit URL loads clear approval and discard the ready-to-send hold. The digest stops listing it as waiting.
Ask for fresh approval. Verify the job manually when no posting ID is comparable.

## Mistakes the gate catches

A portal pre-selects a sponsorship answer from an earlier application; a held tab reloads and an essay box loses its
paragraph breaks; a honeypot or an "are you an AI" box has a value. The gate checks authorization and residence
answers, essays against their drafts, trap fields, salary, the email, required blanks, the resume and the location.

## Limits

The gate reads only what the page shows, and parsers misread. It lowers the error rate but cannot remove it; the user
is still responsible for what is sent in their name.

Dedicated send steps and clicks recognized as final require approval by default. Raw browser commands
(`click_at_xy`, `js`, CDP), low-level clicks on non-buttons and bare unlabeled clicks on unreadable targets
can bypass the guard. The manual forbids these for final actions. The code sweep checks for a guard or a documented
exception. It cannot verify the live target. The page reader is tested on a
synthetic page.
