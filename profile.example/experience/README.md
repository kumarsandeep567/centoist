# Experience bank

The full record of what you have done, deeper than any one-page resume. The pipeline builds every tailored resume,
form answer and essay draft from this folder, so the more true detail it holds, the less the agent has to guess (it
never guesses: a fact that is not here, in `../answers.md` or on a resume is not used).

Everything in this folder is a made-up example for the fictional candidate **Alex Rivera**. Replace it with your own
work before the first run.

Say `setup` (or later `add experience`) to Claude to build this bank with you from your resumes and an interview. A file
you have checked gets a `confirmed: user, <date>` line under its title (a role file, or `education.md` or a project file
if you have no work roles yet); the pipeline searches only once one file has it and the setup is signed off.

Keep personal identifiers out of the bank: no SSN, street address, passwords, salary history or references. Form
answers belong in `../answers.md` (and the sensitive ones in `../answers-private.md`).

## What it is used for

1. **Tailored resumes.** Every application gets its own resume, rebuilt from a track resume plus the bank facts that
   fit that job description. A fact may appear on a tailored resume when it is in this bank, even if no base resume
   shows it.
2. **Form answers.** Facts here count as a source for questions like "have you used X?", "years of Y", tools, and
   AI-use questions, alongside `../answers.md`.
3. **Essays and cover letters.** Drafts take their stories, decisions, struggles and results from here, written in
   the voice of `../essays/STYLE.md`.

**Choose bullets per job description.** Many JDs care less about headline work (AI, a flagship feature) and more about
core engineering (APIs, queues, databases, CI/CD, testing, on-call). Core-engineering entries are first-class options
for any backend, platform or full-stack JD and may push the headline bullets off the page when the JD does not ask for
them. Keep any configured role bullet floor (`settings.json` -> `resume_rules.bullet_floors`) and the one-page rule.

**Order bullets by relevance.** Inside each role, the bullet that best matches the JD's main requirement goes first;
the least relevant is the first to cut. Roles stay in reverse-chronological order.

**Nothing here is invented.** Every entry comes from you (your notes, your submitted essays, `../answers.md`) or from
a resume you approved. When the agent adds or restructures an entry, it cites the source. When something is unclear
or two sources disagree, it goes under **Open questions** instead of being guessed.

## Ownership

Everything on your resumes is assumed to be your own work. Work you did with others, where your share needs care, is a
**team item**: list it in `team-items.md` and decide once how it may be claimed (see below).

## Wording for collaborative work

Team items you clear are written with action verbs that match your real contribution. Never "built solo",
"single-handedly" or "independently", and never split credit in one line ("the team built X; I built Y").

| Contribution | Verbs |
|---|---|
| Your own work | Built, Designed, Developed, Engineered, Implemented |
| Shared design or creation | Co-designed, Co-developed, Collaborated on |
| Your piece inside a shared system | Implemented, Integrated, Extended, Contributed to, Automated |
| Analysis and quality work | Analyzed, Evaluated, Validated, Benchmarked, Tested, Monitored, Optimized |

Prefer opening with your own verb and naming the shared system as the setting ("Implemented the policy evaluator for
a jointly designed permissions model"). "Co-" verbs are the exception, not the default, and each of "Co-designed",
"Collaborated on" and "Contributed to" opens at most one bullet per resume. Avoid casual phrasing ("Helped",
"Worked on", "Teamed up"): pick a precise verb.

## Layout

- One file per role: `northwind-analytics.md`, `contoso-health.md` (name them `<company>-<role>.md` or similar)
- `education.md`: degrees, coursework, academic projects
- `projects/<name>.md`: side projects
- `skills.md`: every tool and language, where it was used and how deeply, so "have you used X / years of X" questions
  have an answer. The toolkit reads its table: keep the header row `| Skill | Where | Depth |`, one skill per row, and
  leave **Where** empty for a skill you have not used in real work.
- `team-items.md`: the register of team items (`cleared` / `declined` / `undecided`). The toolkit reads headings of
  the form `## <n>. <title>` and a `status: cleared` line under each.
- Optional: `claimable-view.md`, a filtered view of the bank for blind scorers (`toolkit/cli/bank_view_check.py`
  checks it); `personal-interests.md` for hobby prompts.

## Entry template (one per project or workstream inside a role file)

```markdown
## <Project name>

**Problem and users:** who used it, what was broken or slow before, why it mattered to them.
**What I owned:** your part, versus the team's.
**Hard parts:** what went wrong, the symptoms, how it was found, what fixed it.
**Decisions:** what was chosen, what was tried or rejected, and why.
**Results:** each number with its baseline, how it was measured, and over what window.
**Stack:** languages, frameworks, services, tools.
**Topics I can speak to:** evaluation, security, cost, latency, customers, incidents, mentoring, ...
**What I'd do differently:** in your own words.
**Sources:** where each fact came from (your notes YYYY-MM-DD, an essay file, a resume version).
```

Every number needs its baseline and how it was measured. A metric belongs to the project it was measured on: never
move it to another role or project on a resume, even when the technique was the same.

## Open questions (whole bank)

- Example: "Northwind eval set size: notes say 300 questions, an older resume says 250. Which is current?"
