# Subagent prompts

Every prompt or rubric the parent sends to a subagent lives here (and `bank_interview.md`, which the parent follows
itself while it talks with the user), so prompt changes are tracked in git and results can
be tied to the prompt version that produced them. Edit the file, then use it; don't improvise a
new prompt inline. Per-batch details (paths, company lists, essay prompts) go in the `{...}` slots or a short
"Batch notes" line, not into the fixed rules.

| File | Used by | Blind? |
|---|---|---|
| `_untrusted.md` | the untrusted-data policy: first in every `toolkit/cli/brief.py` brief, and named by every template that hands a subagent posting, web, email or message text (fences and closing reminder: `toolkit/prompt_fence.py`; one layer, not a control, Centoist #9) | n/a (read by every such subagent) |
| `audit_batch_verify.md` | read-only verification of a rule-audit fix batch before commit | n/a (code + diff only) |
| `bank_fit.md` | optional / experimental one-pass scorer: gates, core / must / nice requirements, page-budget bullet selection and coverage as structure (`toolkit/cli/bank_fit.py score` computes the fit in code); sending the candidate's record to another model provider needs the user's OK | yes: jds + `{EXPERIENCE}/claimable-view.md` only |
| `bank_interview.md` | the parent itself, never a subagent: `setup` and `add experience` (modes/setup.md -> Setup, steps 1-3): read `inbox/`, draft the experience bank with a source on every fact (appending, never resetting, on a rerun), interview the user one role at a time, team items, entry confirmation | no: a conversation with the user |
| `bank_fix.md` | rebuild a tailored copy so every banked JD skill (`kw -v` `BANK` lines) is in a bullet or in `bank_skip:` | no |
| `cap_research.md` | application-cap research (modes/triage.md -> Application limits -> Cap research) | n/a (web only) |
| `code_fix.md` | fix one batch of verified toolkit bugs with regression tests | n/a (code only) |
| `code_review.md` | read-only bug hunt over one toolkit area (`{AREA}`); the parent verifies each finding before fixing | n/a (code only) |
| `company_research.md` | web-only company research for interview prep (`pipeline/interview-prep/<company>/research.md`, private/gitignored) | n/a (web only) |
| `employer_check.md` | web-only check of a suspected non-employer posting (staffing firm, lead funnel, or repost) per posting | n/a (web only) |
| `essay_draft.md` | essay drafts held for review (modes/tailor.md -> Essay drafts; voice rules in `{ESSAYS}/STYLE.md`) | no |
| `essay_review.md` | a second reviewer checks pasted essay drafts before the user reads them (truth vs the bank, prompt coverage, voice, hiring-manager read); sharing essays or experience with another model provider needs the user's OK; report only, the parent applies fixes | no |
| `gaps_refresh.md` | rewrite a job file's `## Gaps` against the tailored resume it will send | no |
| `jd_label.md` | optional / experimental: bucket a stratified JD set 0-3 against `{EXPERIENCE}/claimable-view.md` for bank-fit validation; sending the candidate's record to another model provider needs the user's OK | yes: batch file only (prompt + claimable view + 15 JDs) |
| `mutation_check.md` | mutate answer-path code in a scratch copy to find rules no test guards | n/a (code only) |
| `posting_alive.md` | is a queued role still open? (backlog expiry, `toolkit/cli/stale.py alive` + WebFetch; parent closes the GONE ones) | n/a (APIs and public pages only) |
| `privacy_audit.md` | read-only audit of what leaves the machine across browser-harness and the pipeline toolkit | n/a (code only) |
| `process_research.md` | web-only research on how one company's application process works | n/a (web only) |
| `rejection_forensics.md` | blind case review diagnosing why recently submitted applications were rejected | yes: shuffled cases only (no `key.json` or `jobs/`) |
| `resume_critique.md` | blind cold read of a single track resume PDF before drafting a new version | yes: `critique/resume.pdf` only |
| `resume_pick.md` | blind resume pick before upload (`toolkit/cli/resume_eval.py pick` / `pick-apply`) and two-version A/B (`resume_ab.py`) | yes: resume-A/B/... + jds only |
| `resume_rescore.md` | track rescore after a new resume version (`toolkit/cli/rescore.py`) | no |
| `resume_screen.md` | resume retro recruiter screen (`resume_eval.py sample` / `report`) | yes |
| `resume_visual.md` | blind visual review of two PDF versions of a track resume (`resume_bench.py`) | yes: `visual/resume-J.pdf` + `resume-K.pdf` only |
| `retire_pass.md` | read-only backlog pass flagging queued roles that are dead on arrival | no |
| `rule_backfill.md` | read-only audit finding standing markdown rules not yet encoded in code or `form-answers.json` | n/a (docs + code only) |
| `salary_research.md` | web-only market pay research for an interview (`pipeline/interview-prep/<company>/salary.md`, private/gitignored) | n/a (web only) |
| `scrutiny.md` | "why would they reject this?" screen (`toolkit/cli/scrutiny.py sample` / `report`) | yes: cases + resume text only |
| `tailor_resume.md` | batch tailoring: one tailored resume per job from `{EXPERIENCE}/`, rendered, keyword-checked, blind A/B set up (never scored by the builder; the parent runs `resume_pick.md` Two versions) | no: sees the bank, the JD, STYLE.md |
| `test_review.md` | read-only review verifying `toolkit/tests/` assert the documented rules rather than bugs | n/a (code + docs only) |
| `triage.md` | triage of `rows.md` halves (modes/triage.md -> Triage; modes/watch.md -> Watch loop and alerts, step 4) | no: sees AGENTS.md, modes/triage.md, resumes, keywords: lines |

Blind prompts must stay unchanged between two runs that are compared (old vs new resume, backtest vs live): change
them in a commit of their own and say why.
