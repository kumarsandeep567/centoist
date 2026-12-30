# Resume evaluation and run wrap-up
Read after every run and before reviewing resume performance or rejections.

## Resume retro

On demand ("evaluate my resume", a new resume version, or a run of rejections in one track), score a resume against the
JDs applied to, per track, with `toolkit/cli/resume_eval.py`:

1. `parse` the PDF: what an ATS text extractor sees (contact fields, section headers, role dates).
2. `cover`: keyword coverage of required vs preferred JD lines, and how many JDs ask for more years than the resume
   shows. Compare rejected applications with the rest.
3. `sample` a blind JD set, then one fresh child agent per resume screens it with `prompts/resume_screen.md` (it never
   sees `key.json`, `jobs/` or triage notes). `report` joins its results with outcomes.
   Without fresh, isolated reviewers, mark "blind review pending" and report only the non-blind results.

Compare versions on the same sample. Read results as relative, not as a real ATS score. Suggestions only reword or
surface what is true in the profile; never add a skill, employer or metric to match a JD.

**Fast rejections.** A rejection within 2 days of applying is usually an automatic knockout on a form answer, not a
reader. `set_status.py ... rejected` tags each one. Run `toolkit/cli/reject_report.py` monthly and whenever 5+ new
rejections come in: it compares fast vs slow rejections vs roles that progressed vs ones still open, by location type,
ATS, track, score and crowding. Tell the user what is over-represented among the fast ones and open those job files'
Notes for the answers given.

## After each run

1. Rebuild `README.md` and `jobs.db` (`python -B -I -X utf8 scripts/build_index.py`). Close every tab that is not a
   `ready_for_review` hold or waiting on the user.
2. Run `toolkit/cli/digest.py [--submitted N] [--extra "blocker"]`: it rewrites `NEEDS-YOU.md` and pushes to the phone
   only when something new waits on the user. Add `--no-push` when Telegram is not set up.
3. Tell the user: N found, N submitted, N ready_for_review (and why each was held), N still `ready_to_fill`, N skipped,
   and any blockers (login, CAPTCHA, missing answers). For each essay hold, print the company, title and essay prompt.
   List heads-ups that need a decision: non-employers, core-stack gaps, same-company sign-offs, capped companies,
   LOW keyword checks.
4. **Never commit user data.** `profile/`, `pipeline/jobs/`, `pipeline/README.md`, `pipeline/interview-prep/`,
   `pipeline/.env`, cookies, tokens and browser profile data are private, gitignored and blocked by the pre-commit hook.
   The pre-commit hook (`python -B -I -X utf8 toolkit/cli/precommit_check.py --install`, executable on POSIX; hooks are not
   versioned) refuses a commit that stages any private file, a `.py` file with a control character or parse error, or
   toolkit code while the tests fail. Never bypass it with `--no-verify`; fix the cause.
5. If you added or changed a helper, commit that separately with what broke and what you changed, and add the lesson to
   the matching `ops/` file.
