# toolkit

The code behind the pipeline: browser helpers per ATS, command-line tools that need no browser, and step runners piped
into browser-harness. The rules for when to use each one are in `../AGENTS.md` and `../modes/`; site lessons behind
them are in `../ops/`. Answers always come from the profile (`profile/`, see `profile.py`), never from here.

Paths below are relative to `pipeline/`. `WORK` is a scratch directory (the session scratchpad): discovery dumps and
per-application scripts never go in the repo.

## Profile access (`profile.py`)

Every path to user data goes through `profile.py`. The profile is `profile/` at the repo root, or `CENTOIST_PROFILE`.
A `CENTOIST_PROFILE` that is `profile.example/` or inside it is refused at import (`ProfilePathError`): that tree is
the versioned sample.

| Name | What |
|---|---|
| `PROFILE`, `ANSWERS_MD`, `ANSWERS_PRIVATE`, `FORM_ANSWERS`, `APPLICATION_LIMITS`, `EXPERIENCE`, `RESUMES`, `RESUMES_ARCHIVE`, `TAILORED`, `DRAFTS`, `COVER_LETTERS`, `ESSAYS`, `UPLOADS` | profile paths (`APPLICATION_LIMITS` = `profile/application-limits.md`) |
| `tracks()`, `title_track(title)`, `track_label(track)` | user-defined track folders from `settings.json` `tracks` (or subfolders under `profile/resumes/` excluding `archive`, e.g. `backend`, `ml`); optional title-to-track mapping via `track_title_rules`; display labels via `track_labels` (defaults to uppercase folder name) |
| `form_answers()` | `form-answers.json` as a dict (raises with a hint when the profile is missing) |
| `contact()`, `address()`, `education()` | contact fields, the street address, education rows normalized for degree / major pickers |
| `needs_sponsorship()`, `citizen_restriction_applies()` | True / False / None from the profile's sponsorship / citizenship answers; drives work-auth / visa-status / citizen-only / clearance / bank flags |
| `resume_filename(track, ext)`, `resume_path(track, ext)`, `resume_pdf(track)` | `resumes/<track>/<basename>.<ext>`; basename from `settings.json` `resume_basename` (default `Resume-{TRACK}`); `resume_pdf(track)` returns the track's current PDF path |
| `settings()`, `setting(key, default)` | `settings.json` without `_` keys (incl. `tracks`, `track_title_rules`, `search_queries`, `max_years_asked`, `seniority`, `drop_senior_titles`, `resume_rules`, `project_style_checks`, `python_years_from_total`, `omit_bachelor_dates`, `timezone`, `resume_only_when_asked`, `wording_avoid`, `essay_banned_phrases`, `junk_titles`); an empty value means the default |
| `consent(name)` | True only when `consents.json` holds `{name: {"granted": true, "date": "...", "words": "..."}}` |
| `linkedin_consent()` | exits unless the `linkedin` consent is recorded; called by every LinkedIn entry point and guest-API check |
| `dice_consent()` | exits unless the `dice` consent is recorded; called by `run/dice_key.py` and `vc_boards.py --source dice` |
| `wellfound_consent()` | exits unless the `wellfound` consent is recorded; called by `run/wellfound_search.py`, `run/wellfound.py`, `run/wf_messages.py` and any other Wellfound runner |
| `ats_terms_consent()` | the `ats_terms` consent: may the fillers tick ATS terms / privacy / data-processing boxes (`gh_consents`, `wd_autofill_page`)? Without it they leave them for the user |
| `gmail_consent()` | exits unless the `gmail` consent is recorded (ask the user for the code instead); `gmail.gm_search` / `gm_read_first` and `run/gmail.py` call it |
| `setup_missing(signoff=True)`, `setup_signoff()`, `confirmed_entries()`, `SETUP` | what still stops the pipeline from searching (modes/setup.md -> Setup, Ready to search), `[]` when ready; the saved sign-off in `setup.json`; the bank files with a `confirmed: user, <date>` line |
| `submit_policy.py` (beside it) | **Hold by default.** `guard(page_url, job, tab)` requires an approval under 24 hours old for an open, readable job on the same tab and exact host. Conflicting posting IDs and tenant changes are refused. In hold mode without `JOB=`, `infer` uses the tab's one usable approval. Auto mode (`"submit": "auto"`) needs no approval and still refuses closed jobs. Either `hold-all.json` in the private profile (even unreadable or malformed) or `CENTOIST_SUBMIT=hold` blocks every guarded final action. `final_action` recognizes Submit, Send application, Finish, Quick apply, Apply and save, Oracle's final Verify and Talemetry's last Next. Apply can submit a form or be final on a page with a filled field or uploaded file. Navigation links and search forms pass. ADP's Electronic Signature step belongs to the user. |
| `render_prompt(text)` | expands `{EXPERIENCE}`, `{RESUMES}`, `{ESSAYS}`, `{ANSWERS_MD}`, and `{<TRACK>_MD}` for each configured track in `../prompts/*.md` |

## Use inside browser-harness

Set `T`, exec `core.py`, then `load()` the site modules you need. From `pipeline/`:

```bash
export BU_CDP_URL=http://127.0.0.1:9222
../browser-harness <<'PY'
T = "toolkit"
exec(open(T + "/core.py", encoding="utf-8").read())
load("ashby")
open_app("https://jobs.ashbyhq.com/example/1234/application")
for l in labels(): print(l)
PY
```

On Windows, Git Bash with a quoted heredoc is the most reliable way to pipe a snippet (PowerShell can add a byte-order
mark or re-encode the text). In PowerShell use `Get-Content -Raw script.py | ..\.venv\Scripts\browser-harness.exe`.
`../browser-harness` runs the checkout source and keeps its daemon state apart from the
installed `browser-harness` (the same source in this editable install), so use one launcher for a whole session.
Keep snippet bodies ASCII. For anything long (essays, per-job answer lists), write a script file in the scratchpad that
execs `core.py` and pipe it the same way.

A second agent in the same browser sets `BU_NAME=fill-a` (any name other than the parent's `default`). Then `open_tab`
/ `attach` / `close_work_tab` touch only that agent's tabs; the parent takes one over with `attach(sub, take=True)`.
See `../AGENTS.md` -> Parallelism.

Use the venv's Python for the CLIs (`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` elsewhere); on Windows
the `python` on PATH may be the Microsoft Store stub.

## Browser modules

| Module | Covers |
|---|---|
| `core.py` | `load`, `attach(sub, take=False, first=False)` (refuses an ambiguous match), `open_tab(url, sub, new=False)` (`new=True` never reuses a tab), `tabs`, `close_work_tab` (per-agent tab ownership in `tab-owners.json`; LinkedIn urls check consent), `stub_dialogs`, `click_expr`, `raw_click`, `type_into`, `set_value`, `set_date`, `select_text`, `upload`, `upload_via_chooser`, `upload_file` (every resume upload is archived and logged), `hit_test`, `submit_button(do=False)` (hit-test only; `do=True` clicks after `submit_guard()`), `submit_guard(job=None)` (the submit hold, `submit_policy.py`, for this tab's `tab_id()`; reads the url from `page_info`, else `location.href`, else refuses), `control_guard(expr, label=None, strict=False)` / `point_guard(x, y)` / `submit_click_guard(label)` (resolve the control, ask the classifier, guard when final; strict or labeled calls refuse unreadable targets after a retry; `click_expr` and `raw_click` call `control_guard` after scrolling and before the click, on button-like elements only), `page_signals()` (ADP e-sign heading, Talemetry step, host), `dump_fields` (never reads or shows password, OTP, or SSN fields), `form_values` / `form_diff`, `page_text`; `resume_pdf(track)` (each track's current PDF, from `profile.resume_pdf`) |
| `ashby.py` | **`ashby_autofill(entry)`** (one call from a `cli/form_prep.py` plan entry: contact, location, resume, rule answers by label, EEO; never consents or essays), `ashby_extra`, `ashby_essays(jobfile)`, `education()`, `open_app`, `labels`, `required`, `ensure` (date pickers via `ensure_date`), `ensure_phone`, `resume(path, force=False)`, `yesno`, `choose`, `combo`, `location`, `report`, `errors`, `send` |
| `greenhouse.py` | **`gh_autofill(entry)`** (whole form from a plan entry: contact, resume, employment / education rows, rule answers, EEO; never consents or essays), `gh_fill(token, job_id, [(label, value)])`, `gh_api_questions`, `gh_values`, `gh_unset`, `gh_resume`, `gh_consents()` (GDPR data-processing / retention boxes, only with the `ats_terms` consent; demographic-data consent stays the user's), `gh_send` (unset check, submit, confirmation poll; `security_code` -> `gh_code(code)` with the code the user reads out), `txt`, `gcombo`, `click_radio` |
| `lever.py` | `lv_fill(pdf)`, `lv_location`, `lv_questions()`, `lv_file(label, path)`, `lv_unset()`, `lv_send()` (`confirmed` / `captcha`) |
| `workday.py` | **`wd_run(company, track, on_linkedin=...)`** drives the whole application and pauses for the user (attestations, signatures, background / SMS consents, terms / privacy boxes without the `ats_terms` consent, unknown questions) and at Review; Self Identify ticks the form-answers.json `eeo.disability_status` option, else "I do not want to answer" (`wd_disability`); `wd_open(url)` (posting -> Apply -> Autofill with Resume; `gone` / `guest: ...`), `wd_job(jobfile)`, `wd_autofill_page(company, do=True)` (one page from the rules; `do=False` = dry run), `wd_fix_experience`, `wd_fix_education`, `wd_role_descriptions`, `wd_skills_required`, `wd_back_to(step)`, `wd_review()`, `wd_next` (refuses a footer Submit), `wd_submit()`; lower-level `wd_scan`, `wd_select`, `wd_radio`, `wd_text`, `wd_list_pick`, `wd_upload`. Never reads `input[type=password]` |
| `oracle.py` | Oracle HCM: **`o_run(company, on_linkedin)`** (every section from the rules; pauses for the user, unknown rows and the last page), `o_open(url)`, `o_import(pdf)`, `o_full()`, `o_review()`, `o_submit()` -> `o_code(code)` (the emailed code the user reads out), `o_clear_degree_dates(match)` (clears Bachelor's dates only when `settings.json` `omit_bachelor_dates` is true), plus scan / pill / radio / history helpers |
| `taleo.py` | Taleo: `t_open`, `t_attach(pdf)`, `t_mark_resume`, `t_questions`, `t_radio`, `ttext`, `tsel`, `t_review(email)` (Review text + autofill leaks), `t_edit`, `t_clear`, `t_submit` |
| `smartrecruiters.py` | One-click apply (shadow DOM): `sr_profile(resume)`, `sr_city`, `sr_questions()`, `sr_select`, `sr_radio`, `sr_text`, `sr_next`, `sr_submit()`; consents, attestations and signature fields stay the user's |
| `successfactors.py` | SAP SuccessFactors: register basics, open apply, `sf_swap_resume` (upload first: it re-renders the form), dropdowns from the rules, job questions, paginated picklists, shadow-DOM dates |
| `icims.py` | iCIMS iframe forms: `ic_text`, `ic_sel` |
| `phenom.py` | Phenom multi-step apply: `ph_apply(url, job)` (saves `form_url`), `ph_dump`, `ph_sel`, `ph_next` |
| `eightfold.py` | Eightfold career sites: location, picks, text, checks, state; signed-in JSON `ef_api`, `ef_search`, `ef_applied` |
| `avature.py` | Avature register-and-apply: dump, selects, text, month, select2, choices, rows, skills cleanup |
| `jazzhr.py` | JazzHR (applytojob.com); `jz_submit()` needs a fresh gate PASS and the user's solved CAPTCHA |
| `jobvite.py` | Jobvite career sites (two pages on one url) |
| `talemetry.py` | Jobvite Talemetry: `tm_launch()` (opens the iframe form in its own tab), fields, text, select, next, submit |
| `workable.py` | Workable: `wk_profile(pdf)`, `wk_text`, `wk_essays`, `wk_yes`, `wk_state`, `wk_submit`; field ids from `cli/workable_form.py` |
| `gem.py` | Gem: `gem_fill(resume, yesno, essays)`, `gem_send()` (never "Apply and save") |
| `pinpoint.py` | Pinpoint: fields, questions, profile, yes/no, text, EEO, state; consent and reCAPTCHA are the user's |
| `rippling.py` | Rippling: open, resume, location, questions (ids first), select, text, race, unset, apply (after the user's SMS choice + Terms) |
| `paylocity.py` | Paylocity: date keys, city refix after the postal lookup, resume, `py_address` (the profile address), pick, listbox, text, radio, next, send (after the user's acknowledgement), education fix |
| `paycom.py` | Paycom portal: native setters, selects, screening radios, resume + personal-field fixes, dialog closer, **`pc_history(form_answers)`** (education and jobs from `form-answers.json`), tax-credit box state (the user's), applied check |
| `adp.py` | ADP myjobs (sdf shadow DOM): groups, expand, text, pick, resume, `wotc_opt_out()` |
| `clearcompany.py` | ClearCompany: start page, upload, fields by position, labels, radios, continue, errors, done |
| `dayforce.py` | Dayforce: Ant Design selects, text, dates, history cards, questionnaire, next, errors |
| `applicantpro.py` | ApplicantPro / isolved: email gate, code boxes, page, select, upload, EEO, source, next, resume, submit; password, privacy box and SMS choice are the user's |
| `paradox.py` | Paradox chat apply: send, pick, choose, tail, options |
| `amazon.py` | amazon.jobs apply flow: step, fields, select, multi, radio, text (200-char limit), dates, month picker, continue, goto, review, replace resume, submit |
| `linkedin.py` | **Needs recorded consent** (every function calls `profile.linkedin_consent()`). Discovery: `search_cards`, `fetch_jds`, `known_ids`, `apply_url`, `LI_QUERIES`. Easy Apply: `ea_alive`, `ea_open`, `ea_page`, `ea_resume(path)` (verifies the checked resume), `ea_walk`, `ea_submit(expect)` (refuses unless Review shows that resume), radio / select / text helpers |
| `outreach.py` | Checks recorded LinkedIn outreach for duplicates, daily limits, score and agency rules before a message (needs consent) |
| `gmail.py` | One verification email at a time, only with the `gmail` consent: `gm_search(query)` (own tab), `gm_read_first()`, `pick_code`, `pick_link(links, rx, host_rx, follow=True)`, `gm_follow(url, host_rx=host_rx)` (https only, the whole hostname must match), `gm_close()`. Never replies, forwards or deletes; never saves a code or link |
| `vcboards.py` | Browser fallback for `cli/vc_boards.py`: `sequoia_browser`, `a16z_browser` |
| `js/` | page snippets loaded with `js_file(name)` |

## Shared logic (no browser)

| Module | Covers |
|---|---|
| `form_rules.py` | The answering engine: `gh_plan` (Greenhouse board API), `ashby_plan` (Ashby GraphQL), `decide(field, ...)` (one question; Workday uses it per page) against `form-answers.json` -> auto / confirm / consent / essay / ask. `consent_kind()` returns `"user"` for every SMS / text-message box. Rule keys: `q`, `a` (option regexes), `avoid`, `text`, `years`, `date` (start-date fields come from the profile's start-date answer in `form-answers.json` `profile.start_date` / `rules`; when absent, leave blank and hold), `kind`, `company`. `python_years_from_total` (off by default) controls whether general professional years answer Python questions. `load_rules` rejects patterns with control characters (a shell heredoc turns `\b` into a backspace: write rules with a script file). `gh_rules.py` is its old name |
| `gate.py` | **Pre-submit gate** leaves the live form unchanged. `gate(job_path)` on the attached tab returns (fails, warns). Skips sensitive fields (passwords, OTP / verification codes, SSN). Checks work-authorization / sponsorship / residence answers against the profile, salary currency and the `salary` setting's range rule (every Ashby pay tier; a WARN when the setting is unset), contact email, honeypots and AI-trap boxes, required blanks, essays (empty, reviewer notes, lost breaks, unparsed headings), resume attached, resume wording rules (`resume_only_when_asked`, `wording_avoid`), tailored-vs-base keyword coverage, banked skills, holds (`hold_check`), same-company sign-off, Easy Apply rules, the posting's location. Offline: `gate_check(fm, jd, notes, data)`, `cli/gate_selftest.py` |
| `jobfiles.py` | Job-file layout and front matter: `paths`, `find`, `folder` (the one placement rule), `place`, `frontmatter`, `set_fields`, `add_event`, `essays(path)` -> [(prompt, draft)], `found_on_linkedin`, `score_of`, `is_closed`, `write` (retries a briefly locked file) |
| `resume_archive.py` | The exact resume per application: `current(track)`, `resolve`, `snap` (`archive/versions.jsonl`), `log_upload` (called by every upload), `record_submit` (called by `cli/set_status.py`) |
| `answers_log.py` | Every gate run logs the non-sensitive answers the form carries (never passwords, OTP, or SSN) to `pipeline/.form-log/<job>.jsonl` (local only); `set_status.py … submitted` writes a redacted **Answers sent** block into the job file |
| `same_company.py` | Earlier applications at the same company, and answers that differ from them (used by the gate and `cli/company_signoff.py`) |
| `content_lint.py` | Resume and essay wording rules (`settings.json` `resume_only_when_asked`, `wording_avoid`, and `essay_banned_phrases`), shared by the gate and `cli/wording_lint.py` |
| `heads_up.py` | Triage and form heads-ups (requirements, writing samples, work authorization); never changes a score |
| `location_hint.py` | Residence restrictions in a JD vs the profile location; `matches(place, data)` is a strict match, never a suggested answer |
| `bank_hint.py`, `lowcode_hint.py` | `BANK` and `LOW-CODE STACK` flags for the triage `flags:` line (heads-up only) |
| `optmatch.py` | `pick_option(labels, alternatives)`: one unambiguous option picker for every runner (never print `pick_option_why` for EEO answers) |

## Command line (no browser)

Run from `pipeline/` with `python -I -X utf8 ...`. The core adds `-B`, which only stops Python writing
`__pycache__`; add it to any command below.

### Discovery

```bash
python -I -X utf8 toolkit/cli/watch_boards.py WORK/watch.json --jd [--list]          # company Greenhouse/Ashby/Lever boards: postings from the last 48 h with no job file
python -I -X utf8 toolkit/cli/discover_boards.py harvest | add KEYS... | verify --write  # grow boards-discovered.json
python -I -X utf8 toolkit/cli/vc_boards.py WORK/vc.json --jd [--source freehire simplify yc] [--from FILE]  # VC boards, freehire, Simplify, YC
python -I -X utf8 toolkit/cli/vc_boards.py WORK/dice.json --source dice --jd           # Dice (requires dice consent + DICE_API_KEY in pipeline/.env; on 401/403 run run/dice_key.py)
python -I -X utf8 toolkit/cli/board_jds.py WORK/vc.json                               # missing JDs from the Workday CXS / SmartRecruiters APIs
python -I -X utf8 toolkit/cli/board_prefilter.py WORK/vc.json WORK/keep.json [--hours 48] [--cap 80] [-v]  # big batches: non-engineering titles, aggregators, age, optional drop_senior_titles / max_years_asked
python -I -X utf8 toolkit/cli/cycle_prep.py WORK --seen-root DIR [--junk-title REGEX ...] [--hours 48] [--cap 500]  # watch.json + vc.json -> one deduped batch per watch cycle (drops titles matching settings.json `junk_titles`, default empty)
python -I -X utf8 toolkit/cli/li_prefilter.py WORK/cards.json WORK/keep.json [--max 30] [-v]  # LinkedIn cards (consent required to fetch them): dups, agencies, optional drop_senior_titles
python -I -X utf8 toolkit/cli/freehire_check.py URL ...                               # first seen / fresh / stale for a posting url
python -I -X utf8 toolkit/cli/applicants.py WORK/jds.json [--write]                   # LinkedIn applicant counts onto job files
python -I -X utf8 scripts/posted.py backfill --cards WORK/cards.json --cards WORK/jds.json --write  # posted + posted_raw
```

### Triage and job files

```bash
python -I -X utf8 toolkit/cli/rows_md.py board WORK/vc.json WORK [--split 2]          # triage input rows.md with keywords: and flags: lines
python -I -X utf8 toolkit/cli/rows_md.py linkedin WORK/jds.json WORK [--split 2]
python -I -X utf8 toolkit/cli/scan_jds.py WORK/jds.json > WORK/scan.txt               # years / sponsorship / clearance / pay / location sentences
python -I -X utf8 toolkit/cli/brief.py {triage-board,triage-li,pick,cap,employer,tailor,judge} --work WORK [--out F]  # subagent brief from prompts/
python -I -X utf8 toolkit/cli/merge_scored.py WORK/scored.py WORK/scoredA.py WORK/scoredB.py [--drop ID ...]  # join triage halves
python -I -X utf8 toolkit/cli/li_scored.py WORK WORK/scored_li.py                    # LinkedIn triage halves -> one write_jobs list
python -I -X utf8 toolkit/cli/write_board_jobs.py WORK/vc.json SCORED.py --run "YYYY-MM-DD run 1"  # job files from board rows
python -I -X utf8 toolkit/cli/write_jobs.py WORK SCORED.py --run "YYYY-MM-DD run 1"   # job files from LinkedIn dumps (DUP, DUP-POSTING, HELD-NEAR-DUP)
python -I -X utf8 toolkit/cli/rescore.py list ml WORK/rescore [--scores 4,5] [--split 2] | brief LIST | apply RESULTS.json --track ml
python -I -X utf8 toolkit/cli/company_signoff.py JOBFILES... [--signoff "<user's words>"]  # earlier applications at the company; record the sign-off
python -I -X utf8 toolkit/cli/limits_checked.py "Company|searched|notes" ...          # cap research -> "Checked: no known cap"
python -I -X utf8 toolkit/cli/ashby_limits.py BOARD[:JOB_ID] ...                      # the application-limit box an Ashby form shows
```

### Status, queue and records

```bash
python -I -X utf8 toolkit/cli/set_status.py jobs/FILE.md STATUS "note" [--date D] [--event E] [--resume PATH] [--hold "..."] [--channel C]
python -I -X utf8 toolkit/cli/release_hold.py jobs/FILE.md "<user's words>"           # removes hold:, approves every essay draft, stops all gate hold checks
python -I -X utf8 toolkit/cli/approve.py --list | --revoke jobs/FILE.md                 # current approvals; take one back (restores the ready-to-send hold); approving is run/approve.py, on the form's tab
python -I -X utf8 toolkit/cli/jobnote.py jobs/FILE.md "text" [--section Notes|Gaps]   # dated note; refuses contact details and street addresses
python -I -X utf8 toolkit/cli/apply_order.py [--limit N] [--all]                      # the fill queue in order
python -I -X utf8 toolkit/cli/stale.py expire [--days 14] [--keep 8] [--write]        # expire old queued roles under 8
python -I -X utf8 toolkit/cli/stale.py alive JOBFILE ... [--write]                    # LIVE / GONE before tailoring
python -I -X utf8 toolkit/cli/wd_alive.py [JOBFILE ...] [--write]                     # Workday / Oracle LIVE / GONE / ? (Workday 403 is ?)
python -I -X utf8 toolkit/cli/close_stale.py [--write]                                # move files to their folder; no_response after 30 days
python -I -X utf8 toolkit/cli/relink.py [--write]                                     # fix job-file path mentions (build_index runs it)
python -I -X utf8 toolkit/cli/relayout.py [--write]                                   # one-off move of every job file to jobfiles.folder()
python -I -X utf8 toolkit/cli/answers_sent.py JOB [--add "Q|A" ...] [--write]         # record pages the gate cannot see; rewrite the Answers sent block
python -I -X utf8 toolkit/cli/reminders.py list | ics [JOBFILE...] | add "TITLE" ISO_TIME  # deadline: fields -> reminders/deadlines.ics (alarms 2d, 1d, 6h, 1h)
python -I -X utf8 toolkit/cli/digest.py [--submitted N] [--extra "blocker"] [--dry]   # NEEDS-YOU.md + phone push when something new needs the user
python -I -X utf8 scripts/build_index.py                                              # README.md (active set) + jobs.db
sqlite3 jobs.db "select track, count(*), sum(outcome='rejected') from apps group by track"
```

### Forms (no browser)

```bash
python -I -X utf8 toolkit/cli/form_prep.py JOBFILES... --out WORK/plan.json           # Greenhouse + Ashby batch: auto answers + ONE question list for the user
python -I -X utf8 toolkit/cli/plan_answer.py WORK/plan.json "Company|label prefix|answer" ...  # the user's answers into the plan
python -I -X utf8 toolkit/cli/gh_questions.py TOKEN/JOB_ID                            # Greenhouse questions
python -I -X utf8 toolkit/cli/ashby_questions.py BOARD:JOB_ID                         # Ashby questions, required flags, limit callout
python -I -X utf8 toolkit/cli/workable_form.py SHORTCODE|jobs/FILE.md                 # Workable fields (404 = gone)
python -I -X utf8 toolkit/cli/ats_resolve.py JOBFILES... [--write]                    # short links / branded sites -> the real ATS url
python -I -X utf8 toolkit/cli/ops_for.py [--show] URL_OR_HOST ... | --list           # which ops/ notes (file:lines: heading) to read for a url
python -I -X utf8 toolkit/cli/wd_find.py TENANT.wdN "title words" [--write jobs/FILE.md]  # a Workday posting by title (CXS API)
python -I -X utf8 toolkit/cli/amazon_quals.py JOB_ID|jobs/FILE.md ...                 # amazon.jobs: live / gone + basic-qualification years
python -I -X utf8 toolkit/cli/cover_letter_pdf.py jobs/FILE.md                        # cover-letter draft -> PDF in profile/resumes/archive/cover-letters/ (headless Edge)
python -I -X utf8 toolkit/cli/essay_save.py jobs/FILE.md ANSWERS.json                 # the user's submitted answers -> profile/essays/
python -I -X utf8 toolkit/cli/gate_selftest.py                                        # offline gate cases; run after any gate.py change
```

Workday CXS calls (`wd_find`, `wd_alive`, `board_jds`, `ats_resolve`) go through `cli/wd_http.py`: browser-like
headers, `WD_GAP` seconds between calls (default 3), 2 retries on 429. After repeated rate-limit refusals a source
stops for the run. A 403 may mean blocked access. Confirm a single posting with `run/wd_check.py` before acting.
Never use it to bulk-scan around a rate limit.

### Resumes

```bash
python -I -X utf8 toolkit/cli/resume_pdf.py ../profile/resumes/backend/Resume-Backend.md [--out PDF] [--style friendly|classic] [--lines]
#   one-page PDF via headless Edge/Chrome; exit 3 over one page, exit 2/4 on optional settings.json resume_rules; prints tailoring: N of M bullets
python -I -X utf8 toolkit/cli/resume_tailor.py apply BASE.md TAILORED_DIR REPS.json   # tailored copy from exact [old, new] replacements
python -I -X utf8 toolkit/cli/resume_tailor.py carry git:REV:BASE.md BASE.md TAILORED.md ... [--dry]  # a changed base's lines into existing copies
python -I -X utf8 toolkit/cli/resume_eval.py kw jobs/FILE.md [--resume backend|PDF] [-v] [--write]  # literal JD keywords; BANK HAS IT lines
python -I -X utf8 toolkit/cli/resume_eval.py pick WORK/pick jobs/A.md jobs/B.md [--use ml=PDF]  # blind resume pick setup (prompts/resume_pick.md)
python -I -X utf8 toolkit/cli/resume_eval.py pick-apply WORK/pick [--write]           # keep the default unless another wins by 2+; resume_check:
python -I -X utf8 toolkit/cli/resume_eval.py parse ml | PDF                           # what an ATS extracts (needs pdftotext)
python -I -X utf8 toolkit/cli/resume_eval.py cover backend | PDF [--since DATE] [-v]  # keyword coverage per track
python -I -X utf8 toolkit/cli/resume_eval.py kwdiff OLD.pdf NEW.pdf --track backend   # queued roles whose coverage drops before installing a trimmed base
python -I -X utf8 toolkit/cli/resume_eval.py sample DIR | report DIR                  # resume retro (prompts/resume_screen.md)
python -I -X utf8 toolkit/cli/resume_snap.py show jobs/FILE.md | snap | history [TRACK]  # which resume each application got
python -I -X utf8 toolkit/cli/resume_ab.py setup WORK/ab OLD.pdf NEW.pdf jobs/A.md ... | report WORK/ab  # blind A/B of two versions
python -I -X utf8 toolkit/cli/resume_bench.py OUT --jds JDS --current PDF --candidate PDF  # blind side-by-side + visual benchmark of a restyle
python -I -X utf8 toolkit/cli/tailor_audit.py [--since DATE] [-v]                     # bullets each sent resume changed vs its base
python -I -X utf8 toolkit/cli/wording_lint.py resume|essay FILE --job jobs/FILE.md    # wording rules at drafting time
```

### Evaluation and outcomes

```bash
python -I -X utf8 toolkit/cli/reject_report.py [--fast 2] [--since D] [--list]        # fast vs slow rejections by location type, ATS, track, score, crowding
python -I -X utf8 toolkit/cli/scrutiny.py sample DIR | report DIR                     # blind "why rejected?" backtest (prompts/scrutiny.md)
python -I -X utf8 toolkit/cli/bank_fit.py score OUT.json ...                          # experimental one-pass fit score from prompts/bank_fit.md output
python -I -X utf8 toolkit/cli/bank_view_check.py                                      # the shareable bank view has no forbidden terms (settings.json bank_view_forbidden)
```

### Telegram and housekeeping

```bash
python -I -X utf8 toolkit/cli/tg.py send "Example Corp: on the review page" [--file shot.png] [--action "Open=URL"]
python -I -X utf8 toolkit/cli/tg.py wait          # background: exits with the user's next message (inbox = no block)
python -I -X utf8 toolkit/cli/tg_nudge.py test "text" | redact < FILE                 # terminal-nudge hook (Stop / UserPromptSubmit)
python -I -X utf8 toolkit/cli/precommit_check.py [--install]                          # pre-commit: private files, bad .py, failing tests
python -I -X utf8 toolkit/cli/setup_check.py [--sign-off "<the user's words>"]       # Ready to search? (exit 1 = no); records the sign-off
```

`tg.py` is opt-in and pipeline-only: it reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_ALLOW_FROM` **only** from the
environment or `pipeline/.env` (never another tool's config folder). It never prints the token. Every message `tg.py`
sends, and every `digest.py` text, goes through the same redactor `tg_nudge.py` uses (tokens, API keys, codes, contact
details and `answers-private.md` values are cut; posting URLs stay). `--file` and `--body` take only a file under the
temp / scratchpad folder, never a dotfile, a private profile file or a file in this repo. A button is added only for an
`https://` URL. `precommit_check.py --install` makes the hook
executable on POSIX and blocks private paths (`profile/`, `pipeline/jobs/`, `pipeline/interview-prep/`, `pipeline/.env`).

## Step runners (`toolkit/run/`, piped into browser-harness)

Per-portal steps driven by environment variables, so a session needs no per-company scratch scripts. Application
submit and send runners rerun the gate on the live form and refuse on a FAIL; those built on `run/_common.require_gate`
also need a gate pass logged since the page last loaded unless `FORCE=1` is used. `FORCE=1` is the user's override for gate FAILs, except
`GATE:` (AI bar), `RESUME:` and `HOLD:`, which it never overrides (`_common.gate_blocks`). Each run resolves its job
once for the gate and every guard. Without `JOB=`, `run_job()` uses the tab's one usable approval in hold mode
and `gate_job_for` in auto mode.
The send steps go through the submit hold before any click (`core.submit_guard`: in the default hold mode, the user's
approval for that job and this tab from `run/approve.py`). `FORCE=1` never overrides it. A bare `hold-all` request
turns on the switch and fills the queue. Run `python -B -I -X utf8 toolkit/cli/hold_all.py on [--words "..."]`
before filling. It persists across sessions until `off`. Use `status` to check both switches. Either the marker
or `CENTOIST_SUBMIT=hold` blocks every guarded final action, even with approval. Generic click steps (`run/peek.py STEP=click`, `run/amazon.py
STEP=goto`, `run/adp.py STEP=click` / `expand`, `run/clearcompany.py`, `run/talemetry.py STEP=click`) pass the element
the helper will click to `check_click`, which asks the shared classifier and requires the gate when it is final; a
control still unreadable after one retry is refused. For standalone helpers, run the live gate separately.

On shared sites the company in the subdomain, path or query must match. Recognized Paylocity, JazzHR
(`app.jazz.co`) and Talemetry routes, Greenhouse token-only embeds and Workable short links (`apply.workable.com/j/<code>`,
a global code) can match by ID alone; a known company on the other side must still agree.
For ADP Workforce Now links that open MyJobs and `jobs.talemetry.com` postings that open an
`apply.talemetry.com` application, save the verified company form as `form_url:`. A scraped `apply_url:` is checked
for conflicts and cannot verify a redirect. Jobvite can drop
`/careers/` for the same company and posting. Employer links with matching `ashby_jid` or `gh_jid` work even on numeric paths.

If you see `URL shape not recognized`, verify on screen that the form is the job's company and posting, record its
exact URL as `form_url:` and approve again; `run/approve.py` then says the approval is pinned to that URL.
The approval stays on that URL, as does a SuccessFactors form that drops `company=` from a matching requisition.
Changing the scheme, host, path or even the query requires new approval. On shared sites a fragment never names the
company, a match or a route, but a posting ID in a hash route (`#/jobs/<id>`) that differs from the approved one
refuses. An exact URL cannot override conflicting companies or posting IDs. A Paycom regional host and a `clientkey=`
link for the same company are two namespaces and are refused with no way out.

Toolkit URL loads clear the binding and do not restore the ready-to-send hold; the guard then says a navigation cleared the approval, and the form needs a new one from the user. A reused tab can show another form on the same host. When the URL gives no
comparable posting ID, verify the job. Raw primitives, low-level non-button clicks and bare unlabeled clicks on
unreadable targets can bypass the guard. Never use them for final actions.
From `pipeline/`:

```bash
BU_CDP_URL=http://127.0.0.1:9222 JOB=jobs/FILE.md STEP=open ../browser-harness < toolkit/run/wd.py
```

`run/_common.py` gives each runner `job(path)` (company / track / on_linkedin / url), `track_pdf(track)`, `env()` and
`sub_for(url)` (Workday tenant or host). `TOOLKIT=` overrides the toolkit path.

| Script | Steps |
|---|---|
| `run/approve.py` | Hold mode: the user's go-ahead for one form, bound to the tab it is on. `SUB=<unique URL substring>` `JOB=` `WORDS="<their words>"` [`TAKE=1` for a subagent handoff] with the finished form on screen; records the job, the words, the date, the tab id, the page url and host and the posting IDs on the form or job file. Clicks nothing. `cli/approve.py --list` / `--revoke JOB` manage approvals |
| `run/gate.py` | **Pre-submit gate**, leaves the form unchanged: `SUB=<tab> [JOB=]` prints `GATE PASS` or each FAIL. Run it as its own command; submit only on PASS |
| `run/audit.py` | Read-only audit of held tabs (every tab matching an active job file, or `SUB=`): blank required fields, unpicked radios, empty file inputs, a wrong email, each essay box vs its draft (`exact` / `EDITED` / `EMPTY` / `JAMMED` / `LEAK`) |
| `run/greenhouse.py` | `fill` (`PLAN=` `JID=` [`TRACK=` `RESUME=` `EXTRA=` `ESSAYS=` `JOB=`]), `labels`, `extra`, `review` (full read-back; takes over the tab), `send` (`JID=` `TOKEN=` or `PLAN=` [`JOB=` `FORCE=1` `SAVE=WORK/answers.json`]: gate first; `SAVE=` resolves inside `pipeline/WORK/`; `security_code` = the user reads out the emailed code) |
| `run/ashby.py` | `fill` (`PLAN=` `KEY=` [`TRACK=` `RESUME=` `ESSAY=` `EXTRA=`]: autofill + extras + essays, hit-test only), `send` (`KEY=` [`JOB=` `FORCE=1`]: gate first) |
| `run/lever.py` | every step takes `SUB=` [`TAKE=1` for a subagent's tab]: `open` ([`URL=`]), `fill` (`RESUME=` or `TRACK=`), `questions`, `set`, `send` ([`JOB=` `FORCE=1`]: gate first, then `confirmed` on /thanks) |
| `run/wd_check.py` | `URL=<Workday posting URL>` checks one posting in its own tab and closes it. Prints LIVE, GONE or UNSURE. Never signs in, types or clicks Apply. |
| `run/wd.py` | Workday: `open` (sign in / guest / gone), `run` (`wd_run`; `RESUME=` the tailored PDF), `next` (after a page the user answered; `KEEP=` labels set by hand), `review`, `submit` (keeps the tab when Workday lists post-apply tasks: those are the user's) |
| `run/oracle.py` | Oracle HCM: `open`, `import`, `run`, `full`, `review`, `submit`, `code` (`CODE=`: the emailed code the user reads out) |
| `run/taleo.py` | Taleo: `open`, `page`, `attach`, `mark`, `next`, `questions`, `answer`, `select`, `review` (autofill leaks first), `edit`, `clear`, `submit` |
| `run/sr.py` | SmartRecruiters one-click: `open`, `questions`, `answer`, `state`, `send` (after the user's signature / consents) |
| `run/jazzhr.py` | JazzHR: `dump`, `fill` (essays held for review), `resume`, `submit` (after `run/gate.py` passes and the user solves the CAPTCHA) |
| `run/jobvite.py` | Jobvite: `dump`, `fill`, `next` (logs page 1, since the gate reads only page 2), `submit` (after the gate passes on page 2) |
| `run/talemetry.py` | Jobvite Talemetry: `launch` (pass `JOB=` to save `form_url`), `dump`, `fill`, `click`, `upload`, `next` (on the last step NEXT is the submit: gate first), `submit` |
| `run/paycom.py` | Paycom (`PORTAL=`): `page`, `screen`, `resume`, `close`, `history`, `set`, `qselect`, `values`, `wotc`, `applied` |
| `run/clearcompany.py` | ClearCompany: `start`, `upload`, `page`, `labels`, `radios`, `fields`, `next`, `done` |
| `run/adp.py` | ADP myjobs: `page`, `resume`, `expand`, `fill`, `click`, `wotc` |
| `run/amazon.py` | amazon.jobs (`JID=`): `open` (pass `JOB=` to save a redirected form, the user signs in), `page`, `set`, `next`, `goto`, `review`, `resume`, `submit` |
| `run/revolut.py` | Revolut People forms: `open` (iframe form in its own tab), `fields`, `upload`, `fill`, `radio`, `check`, `submit` |
| `run/wellfound.py` | Wellfound (**`wellfound` consent required**): `resume` (`PDF=`: the profile resume every application sends), `open` / `paste` / `read` (essay drafts with read-back), `send` ([`SAVE=WORK/answers.json`]: gate first; `SAVE=` resolves inside `pipeline/WORK/`; a ~5-minute undo window follows), `confirm` |
| `run/wellfound_search.py` | Wellfound direct search (**`wellfound` consent required**, parent only, once a day): `WORK=` [`HOURS=48` `PAGES=5` `ROLES=` `JD=1`] -> `WORK/wf.json` board rows; Wellfound-only listings via `cli/wf_filter.py` |
| `run/wf_messages.py` | Wellfound Messages reader (**`wellfound` consent required**, parent only, read-only): `check` [`DRY=1` `KEEP=1`] lists new/updated conversations against `.claude/wf-messages/seen.json`; `read` (`ID=`) dumps one thread's text and button labels. Message text prints between `UNTRUSTED PITCH` markers. Never replies, archives, declines or schedules |
| `run/li.py` | LinkedIn (**`linkedin` consent required**, parent only, serial): `search` (`WORK=` [`WINDOW=r3600`]), `jds` (`WORK=` [`KEEP=` `OUT=` `IDS=`]; prints failed ids for a second pass) |
| `run/ea.py` | LinkedIn Easy Apply (**`linkedin` consent required**, parent only): `status`, `open`, `walk`, `page`, `submit` (requires gate pass unless `FORCE=1`; refuses a wrong resume) |
| `run/li_msg.py` | LinkedIn outreach (**`linkedin` consent required**, and the user approves each message): `profile`, `compose` (never sends), `send`, `thread` |
| `run/dice_key.py` | (**`dice` consent required**) Captures requests only to Dice's search API host for the undocumented frontend `x-api-key`, never prints key values (count only), and with `WRITE=1` updates `DICE_API_KEY` in `pipeline/.env` (README -> "Dice API key") |
| `run/gmail.py` | Verification email (`gmail` consent required): `find` (`QUERY=`), `link` (`LINK_RX=` [`FOLLOW=1 HOST_RX=`: https and a full hostname match required]), `code`; closes its Gmail tab. Email and page text print between `UNTRUSTED` markers |
| `run/gcal.py` | Google Calendar in the job-search browser, only when the user asks: `import` (`FILE=<.ics>`), `event` (check alarms), `tz`, `settz`, `close`; never touches the user's own calendar tab |
| `run/resume_swap.py` | Swap a held Greenhouse / Ashby form's resume for a new tailored copy (`SUB=` `RESUME=` [`TAKE=1`]); refuses a PDF re-rendered after an earlier upload. Then `run/audit.py` |
| `run/tabs.py` | `list` (every tab), `close` (`SUB=`, this agent's tab; `TAKE=1` for a subagent's), `confirm` (`SUB=a,b` [`CLOSE=1`], takes the tab over: confirmation text on tabs the user says they submitted; a tab still showing a Submit button prints `FORM STILL OPEN` and is never closed) |
| `run/peek.py` | First look at any page: `open` (`URL=` `SUB=`), `dump` (dialog / body text, every visible field with label and value, buttons), `click` (`CLICK=<exact text>`) |

## Run outline

0. `cli/setup_check.py`: stop on NOT READY and offer `setup`.
1. Discovery: `cli/watch_boards.py` and `cli/vc_boards.py` (no browser); LinkedIn only with consent (`run/li.py`, then
   `cli/li_prefilter.py`).
2. Triage: `cli/rows_md.py` -> 1-2 subagents with `../prompts/triage.md` -> `cli/merge_scored.py` ->
   `cli/write_board_jobs.py` / `cli/write_jobs.py` -> `scripts/posted.py backfill`.
3. Blind resume pick: `cli/resume_eval.py pick` -> subagent with `../prompts/resume_pick.md` -> `pick-apply --write`.
4. Before tailoring: `cli/stale.py alive`, `cli/company_signoff.py`, `profile/application-limits.md`.
5. Tailor from the experience bank: `cli/resume_tailor.py apply`, `cli/resume_pdf.py --out`, `cli/resume_eval.py kw -v`
   (`../prompts/tailor_resume.md`; the rules are in `../modes/tailor.md` -> Experience bank and tailored resumes).
6. Fill with the site runner, hit-test with `submit_button(do=False)`, run the gate. Hold mode (default): hold the
   form, ask the user, `run/approve.py` with their words on the form's tab, then the send step. Auto mode: submit on PASS. Confirm.
7. `cli/set_status.py`, `scripts/build_index.py`, `cli/digest.py`.

## Tests

```bash
cd pipeline
python -I -X utf8 -m unittest discover -s toolkit/tests
```

The tests run on synthetic data (`tests/profile_fixture.py` builds a throwaway profile); no network. The pre-commit hook
runs them before any commit that touches toolkit code.

## Gate benchmark

A static HTML benchmark in `toolkit/tests/gate_bench/` exercises `GATE_JS` and `gate_check()` in a real headless browser
(Edge, Chrome, or Chromium, selected via `CENTOIST_BROWSER` or standard install paths). The runner launches its own
headless browser with a throwaway `--user-data-dir` on a free localhost port (never 9222 or 9223 and never attaching to
an existing browser), serves each form locally, evaluates `GATE_JS`, and checks `gate_check()` against each form's JSON
manifest:

```bash
cd pipeline
python -I -X utf8 toolkit/cli/gate_bench.py [--verbose] [--case SUBSTR] [--json]
```

`toolkit/tests/test_gate_bench.py` runs the same benchmark inside `unittest` and skips cleanly when no browser is found.

- **What it covers:** 6 clean controls (Greenhouse, Ashby, Lever, Workday Review, generic same-origin iframe with
  sensitive fields, and Oracle pills with an edited essay warning) and 21 seeded-mistake forms across those ATS shapes
  (sponsorship, work authorization, citizenship, residence, non-USD and band/bucket salary checks, hidden honeypots, AI
  traps, blank required fields, missing/leaked/jammed/wording-rule essays, missing resumes, wrong contact email/phone,
  form-level AI bars, question misattribution, and posting location conflicts). Known DOM gaps are marked `known_miss`
  in their manifests so they stay visible in the table without breaking CI.
- **What it does not cover:** live network lookups (Ashby compensation tier APIs, posting location APIs), SmartRecruiters
  shadow DOM (`test_smartrecruiters_gate.py` covers that), job-file holds and same-company sign-off, resume PDF keyword
  coverage, or live ATS JavaScript mutations after typing.
