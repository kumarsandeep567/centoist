# Profile (example)

Everything the pipeline knows about **you** lives in one folder, separate from the code. This folder is a complete,
working example for a made-up candidate, **Alex Rivera** (alex.rivera@example.com, Springfield, IL). None of it is a
real person's data.

## Set up your own profile

The quickest route: say `setup` to Claude in `pipeline/` and it builds this folder with you (`pipeline/modes/setup.md` ->
Setup). To do it by hand:

1. Copy this folder to `profile/` at the repository root (next to `pipeline/`):

   - macOS / Linux: `cp -r profile.example profile`
   - Windows (PowerShell): `Copy-Item -Recurse profile.example profile`

   Or keep it anywhere else and point the pipeline at it with `CENTOIST_PROFILE` (absolute path), never at this
   folder or inside it: it is tracked in git, and `toolkit/profile.py` refuses it.
2. Replace Alex's details with yours, in this order:
   1. `answers.md`: contact, location, **work authorization and sponsorship**, salary rule, start date, education.
   2. `form-answers.json`: the same answers in the form the form fillers read (see below). Keep the two consistent.
   3. `experience/`: your real work, one file per role (read `experience/README.md` first). The more true detail it
      holds, the better every tailored resume and essay draft.
   4. `resumes/<track>/Resume-<TRACK>.md`: one base resume per user-defined track folder you apply for (examples:
      `backend`, `ml`; listed in `settings.json` -> `tracks` or discovered from subfolders under `resumes/`), built
      from your experience files. Add, rename, or remove track folders to fit your search.
   5. `resumes/STYLE.md` and `essays/STYLE.md`: how your resumes and answers should read. The defaults are sensible;
      adjust them, and add your own rules over time.
   6. `settings.json`: optional; every key is documented in its `_doc` block. Set `salary.minimum` if you want
      required salary questions answered for you (left null, they are held for you), and `alert_hours` if the
      Telegram nudge should follow another timezone than the computer's.
   7. `consents.json`: leave every consent off. Claude asks you for each one when it first needs it (below).
   8. `application-limits.md`: companies and portals that cap applications, plus your per-company consent to apply.
3. Render each resume and check it fits one page (from `pipeline/`, with the repo `.venv` active):

   ```bash
   python -I -X utf8 toolkit/cli/resume_pdf.py ../profile/resumes/backend/Resume-Backend.md --out ../profile/resumes/backend/Resume-Backend.pdf
   ```

   Without `--out` the PDF goes to `profile/resumes/archive/drafts/`. Copy it next to the `.md` as
   `Resume-Backend.pdf` (the name `settings.json` -> `resume_basename` gives): that file is the one uploaded. Repeat
   for each track folder (e.g., `ml/Resume-ML.md`).
4. Make the profile ready to search. The pipeline searches, triages and fills nothing until all of these hold:
   - `answers.md` and `form-answers.json` hold your answers (no Alex Rivera values left) and agree, and
     `form-answers.json` -> `address` has `city`, `state`, `state_name` and `country`;
   - at least one track has its `.md` and the rendered PDF next to it;
   - at least one experience file you checked carries a `confirmed: user, YYYY-MM-DD` line under its title: a role
     file, or `education.md` or a `projects/` file if you have no work roles yet;
   - `setup.json` records your sign-off: tell Claude "setup is done", or write
     `{"signed_off": "user, YYYY-MM-DD", "user_words": "<your words>"}` yourself.

   Check with `python -I -X utf8 toolkit/cli/setup_check.py` (from `pipeline/`): it prints `READY` or what is missing.

## What each file is

| File | What it holds | Read by |
|---|---|---|
| `answers.md` | Canonical form answers, human-readable: contact, location, work authorization, sponsorship, salary rule, start date, education, screening questions, EEO policy | the agent, before every fill |
| `answers-private.example.md` | Shape of `answers-private.md`: self-identification, birth date and other sensitive answers | the agent, only when a form requires one |
| `form-answers.json` | The machine form of `answers.md`: `profile` (contact and location fields), `address`, `employment`, `education`, `gpa`, `eeo` (option patterns per field), `rules` (question regex -> answer), `skills_deny` (Workday skill tags to remove) | `toolkit/profile.py`, `form_rules.py`, the ATS fillers, `gate.py` |
| `settings.json` | Optional settings (all filters/checks off by default): `tracks`, `track_title_rules`, `search_queries`, resume file names and font size, `resume_rules`, `project_style_checks`, `max_years_asked`, `seniority`, `drop_senior_titles`, salary rule, `python_years_from_total`, `omit_bachelor_dates`, wording rules (`resume_only_when_asked`, `wording_avoid`, `essay_banned_phrases`), `timezone` / `alert_hours`, Wellfound profile track, staffing filters, aliases | various CLIs (see `_doc`) |
| `consents.json` | Explicit opt-ins: `linkedin` (LinkedIn automation), `dice` (Dice search / key capture), `wellfound` (Wellfound automation), `ats_terms` (ticking ATS terms / privacy boxes), `gmail` (reading verification emails) | `toolkit/profile.py` (`consent`, `linkedin_consent`, `dice_consent`, `wellfound_consent`, `ats_terms_consent`, `gmail_consent`) |
| `setup.json` | Created at sign-off: `{"signed_off": "user, <date>", "user_words": "..."}`. Not in this example | `toolkit/profile.py` (`setup_signoff`), `cli/setup_check.py` |
| `inbox/` | Created by `setup`, not in this example: the source files you give it (resumes, LinkedIn export, notes). Local only: gitignored and refused by the pre-commit hook. Delete or keep it after setup | the agent, during `setup` and `add experience` |
| `application-limits.md` | Companies and portals that cap applications, plus your recorded per-company consent to apply | `toolkit/profile.py` (`APPLICATION_LIMITS`), `limits_checked.py`, the agent |
| `experience/` | The experience bank: roles, projects, skills, education, team items | tailoring, essays, keyword checks |
| `resumes/<track>/` | Base resume per track (`.md` source, rendered `.pdf`) | upload, blind resume pick, tailoring |
| `resumes/STYLE.md` | How a resume reads | tailoring |
| `resumes/archive/` | Created by the pipeline: every resume version sent, tailored copies, cover letters, `uploads.jsonl` | the pipeline |
| `essays/` | `STYLE.md` plus your own past answers (`YYYY-MM-DD-<company>-<role>.md`) | essay drafts |
| `references/` | Optional, local only: professional references (third-party data) | only when a form requires them |

### form-answers.json rules

Each entry in `rules` answers one kind of question:

- `q`: regex matched against the question label (case-insensitive); `not`: a regex that excludes labels.
- `text`: the answer for a text box; `a`: regexes that pick a dropdown or radio option, tried in order; `avoid`: a
  regex for options never to pick.
- `kind`: `confirm` (shown to you for an OK before it is filled) or `ask` (always your call).
- `years`, `years_since` (an ISO date; the years are computed on the day), `years_range` ([low, high]) answer
  "years of experience" questions; `skill: true` limits a rule to questions about one tool, `generic: true` to
  general experience questions.
- `when`: `linkedin` / `not_linkedin` (for "how did you hear about us").
- `company`: a regex; the rule applies only at matching companies.
- `applied_before: true`: answer "have you applied before?" from your job files.
- `date`: optional relative offset (e.g. `+14d`) or ISO date for date pickers. Start-date fields read the profile's
  start-date answer (`profile.start_date` and/or a `rules` entry; the rule wins, and date fields take only a date value); when absent, the field stays blank and the form is
  held for you.
- `src`: where the answer comes from, shown in logs.

The salary answer is computed from `settings.json` -> `salary` (see `answers.md` -> Compensation), not by `rules`;
with no `salary.minimum` every required salary question is held for you.

Self-identification answers come only from `eeo`. With no pattern for a question, the fillers pick the decline
option ("I do not want to answer"); a pattern that matches no option leaves the question for you.

## Privacy

- `profile/` is gitignored, and the pre-commit hook refuses any staged file under it. Never commit your profile, and
  never paste its contents into an issue, a chat with someone else, or a cloud service.
- Put sensitive answers (self-identification, birth date, a second email) in `answers-private.md`, never in
  `answers.md`. Never store an SSN, ID numbers or passwords anywhere in the profile: forms that ask for them are held
  for you.
- Street addresses go only in `form-answers.json` -> `address`, and are typed only into forms that require one.
- The experience bank should hold work facts, not personal identifiers.

## Consents

`consents.json` holds five opt-ins, all off in the example. The agent asks you about each one the first time it is
needed, explains the risk, and records the date and your own words; it never sets one for you. A consent counts only
with `granted: true` and a filled-in `date` and `words`. Set `granted` back to `false` to withdraw.

- `linkedin`: LinkedIn's User Agreement forbids automated access, and LinkedIn can restrict or ban an account it
  detects. Every LinkedIn helper and guest-API check refuses to run without it.
- `dice`: Dice's search API key is an undocumented frontend key, and using it may break Dice's terms. `run/dice_key.py`
  and `vc_boards.py --source dice` refuse to run without it.
- `wellfound`: Wellfound automation runs from your signed-in session and may get your account restricted. Every
  Wellfound runner refuses to run without it.
- `ats_terms`: lets the form fillers tick an application site's terms of use / privacy / data-processing boxes.
  Without it they leave those boxes for you and pause.
- `gmail`: lets the agent read one verification code or validation link from your Gmail (in the job-search browser)
  for the application in progress. Without it the agent asks you for the code.

Attestations, e-signatures, background-check authorizations, arbitration agreements and SMS / marketing opt-ins stay
yours whatever this file says.
