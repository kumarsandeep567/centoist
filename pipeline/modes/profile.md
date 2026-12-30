# Profile files, settings and private data
Read before setup, triage, tailoring or filling, and before updating profile data.

## Profile

The user's data lives outside the code, in `profile/` at the repo root (gitignored). `CENTOIST_PROFILE` points
elsewhere when set, never at `profile.example/` or inside it (`toolkit/profile.py` refuses that: it is the versioned
sample). Build it together (`setup`, see `modes/setup.md`) or have the user copy and edit `profile.example/`.
`toolkit/profile.py` holds every path.

```
profile/
  answers.md            canonical form answers in prose: contact, work authorization, sponsorship, location,
                        salary rule, start date, education, how to answer common questions
  answers-private.md    optional: sensitive answers (self-ID / EEO, birth date, alternate email); never quoted
  form-answers.json     machine form of answers.md: profile / contact fields, address, education, and the
                        question rules form_rules.decide() applies (q, a, avoid, text, years, date, kind, company)
  settings.json         optional tuning; every key defaults to empty (see below)
  consents.json         the user's recorded consents (linkedin, dice, wellfound, ats_terms, gmail), written only from their own words
  submit-approvals.json the user's per-application send approvals, each bound to a tab (run/approve.py); local only, refused by the pre-commit hook
  hold-all.json         optional local switch with the time set and optional words, managed by toolkit/cli/hold_all.py
  application-limits.md companies / portals that cap applications; the user's consent per company
  experience/           the experience bank: one file per role, projects/, skills.md, team-items.md
  resumes/<track>/      one folder per user-defined track (e.g. backend, ml): the resume .md (source) and its rendered PDF
  resumes/STYLE.md      how a resume reads: bullet shape, punctuation, format, attribution
  resumes/archive/      every resume version sent (sha-named), uploads.jsonl, tailored/, cover-letters/, drafts/
  essays/               the user's own past answers, as submitted
  essays/STYLE.md       the user's essay voice
  inbox/                setup source files the user drops in (resumes, LinkedIn export, notes); local only,
                        gitignored, refused by the pre-commit hook
  setup.json            the user's setup sign-off ({"signed_off": "user, <date>", "user_words": "..."}), written only
                        on their yes (toolkit/cli/setup_check.py --sign-off)
```

`settings.json` keys (all optional; all default to empty / off, and `submit` to `"hold"`):

| Key | Read by | Meaning |
|---|---|---|
| `submit` | `submit_policy.py` (via `core.submit_guard`, the module submit helpers, `run/_common.require_gate`) | `"hold"` (default; also absent, null or any value but the exact string `"auto"`): no guarded final submit / apply / send action without the user's approval for that one form and its tab (`run/approve.py`, 24 h, revoked on `submitted`). `"auto"`: clean forms are submitted under the core's submit rules, still through the gate. Either `hold-all.json` or `CENTOIST_SUBMIT=hold` blocks every guarded final action, even with approval or in auto mode. The file persists across sessions until `hold-all off`. |
| `tracks` | `profile.py` | list of track folder names under `profile/resumes/` (e.g. `["backend", "ml"]`); when absent/empty, uses the subfolders that exist under `profile/resumes/` (excluding `archive`) |
| `track_title_rules` | `profile.py` | `{"<regex>": "<track>"}`: optional mapping from job title patterns to a default track (empty by default) |
| `track_labels` | `profile.py` | display label per track in resume file names, e.g. `{"backend": "Backend", "ml": "ML"}` (defaults to uppercase folder name) |
| `resume_basename` | `profile.py` | resume file name stem, `{TRACK}` replaced by the label (default `Resume-{TRACK}`) |
| `max_years_asked` | `vc_boards.py`, `discover_boards.py`, `board_prefilter.py`, `wellfound_search.py` | integer or `null`; discovery drops postings asking more years. `null` (default) = no years filter |
| `seniority` | `vc_boards.py` | optional freehire seniority filter string (e.g. `"junior,middle"`). `null` (default) = not sent |
| `drop_senior_titles` | `li_prefilter.py`, `board_prefilter.py`, `wellfound_search.py` | bool, `false` by default; when `true`, drops senior / staff / principal titles and senior pay bands at discovery |
| `exclude_titles` | `boards_common.py` | list of title regexes dropped at discovery (title filter and LinkedIn), added to a small built-in base (security / SOC / helpdesk / sales / recruiter); empty by default |
| `resume_rules` | `resume_pdf.py` | optional object of resume checks, every rule off when absent (`no_locations`, `max_bullet_chars`, `max_bullet_chars_current`, `bullet_floors`, `font_floor_pt`, `max_bold_per_bullet`, `max_semicolons`, `no_colons`, `max_same_opener`, `clickable_contact_links`). Only the one-page check is unconditional |
| `required_contact_domain` | `resume_pdf.py` | a domain the resume's contact line must show (e.g. a personal site) |
| `stated_years` | `resume_eval.py` | floor for reported years of experience (else the resume's date sum) |
| `own_writeups` | `resume_eval.py` | `{"file.md": [1, 2]}`: write-ups in `experience/` the user authored, by number |
| `cover_letter_contact` | `cover_letter_pdf.py` | `["Full Name", "email / phone / url"]` for the letter header (else form-answers.json `profile`: full_name, email, phone, linkedin, website) |
| `triage_summary` | `cli/brief.py` | short candidate notes added to triage briefs |
| `company_aliases` | `boards_common.py` | `{"alternate name": "canonical key"}` for dedup |
| `agency_patterns` | `boards_common.py` | extra regexes for staffing / reseller posters on boards |
| `junk_titles` | `cycle_prep.py` | list of regexes for job titles to drop during watch-cycle prep (default empty) |
| `li_agency_patterns` | `li_prefilter.py` | extra regexes for agency posters on LinkedIn cards |
| `excluded_employers` | `boards_common.py` | employers to drop at discovery (exclusion reason: `excluded employer (settings)`) |
| `board_skip_patterns` | `discover_boards.py` | boards to skip during board discovery |
| `dead_boards` | `watch_boards.py` | `["ashby:token", ...]`: boards to stop polling |
| `dice_skip_employers` | `vc_boards.py` | Dice posters to skip |
| `workday_branded_sites` | `ats_resolve.py` | `{"careers.example.com": ["tenant", "wd5", "Site"]}` |
| `bank_view_forbidden` | `bank_view_check.py` | `{"label": "regex"}`: terms the shareable bank view must not contain |
| `salary` | `form_rules.py`, `gate.py` | `{"minimum": 85000, "rule": "range"}`. No minimum (default): every required salary question is held for the user, never invented. `range`: no posted band -> the minimum; band at or above it -> its low end (rounded up to a thousand); straddling -> the minimum; entirely below -> its top. `minimum`: always the minimum. The gate checks typed answers against it (only a WARN when unset) |
| `resume_font_size` | `resume_pdf.py` | `{"track": pt}` body size per track; default 10 pt for every track |
| `resume_only_when_asked` | `content_lint.py`, `gate.py` | list of `{"pattern": "<regex>", "label": "<term>"}`: a resume or essay term allowed only when the JD mentions it; the gate FAILs otherwise |
| `wording_avoid` | `content_lint.py`, `gate.py` | list of `{"pattern": "<regex>", "say": "<suggestion>"}`: a content-lint WARN with the suggestion |
| `search_queries` | `linkedin.py`, `vc_boards.py`, `discover_boards.py`, `wellfound_search.py` | list of plain query strings feeding LinkedIn (`LI_QUERIES`), VC / freehire / YC keyword lists, `discover_boards`, and `wellfound_search`; empty (default) uses `["software engineer", "backend engineer", "machine learning engineer"]` |
| `python_years_from_total` | `form_rules.py` | bool, `false` by default; when `true`, general professional years answer Python years-of-experience questions (when `false`, Python is treated like any other tool) |
| `essay_banned_phrases` | `content_lint.py`, `gate.py` | list of phrases or regexes flagged in essay drafts; empty (default) = none |
| `project_style_checks` | `resume_pdf.py` | bool, `false` by default; when `true`, enables project-section lint checks (capitalization, anchor links, no project years, 2-4 bullets) |
| `omit_bachelor_dates` | `oracle.py` | bool, `false` by default; when `true`, form fillers clear Bachelor's degree dates |
| `timezone` | `tg_nudge.py` | IANA timezone name (e.g. `"America/Chicago"`). Empty (default) = the computer's local timezone |
| `alert_hours` | `tg_nudge.py` | `{"timezone": "", "start": 8, "end": 22}`: when the terminal nudge may message the user. A top-level `timezone`, when set, takes precedence; both empty = the computer's local zone (an IANA name or fixed offset such as `UTC+00:00` otherwise) |
| `wellfound_profile_track` | `gate.py` | a track whose base PDF must be the Wellfound profile resume (gate FAIL otherwise). Empty (default): the gate only WARNs, naming the resume Wellfound will send |

Self-ID / EEO answers come only from `form-answers.json` `eeo` (option patterns per question). With no answer, the
fillers pick the decline option ("I do not want to answer"), never a default "No, I do not have a disability".

Rules for profile data:

- `answers-private.md`, `form-answers.json`, `consents.json`, `submit-approvals.json`, `.env` and the street address
  never leave the machine.
  Never quote them in job files, notes, commits, terminal text or Telegram messages.
- New answers the user gives go into `answers.md` and `form-answers.json` the same turn (sensitive ones into
  `answers-private.md`).
- New facts the user gives about their work (projects, numbers, tools, decisions) go into `experience/` the same turn,
  with the date and "user". Conflicting numbers go under that file's Open questions until the user settles them.
