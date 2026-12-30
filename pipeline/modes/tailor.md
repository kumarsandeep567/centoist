# Resume tailoring and essay drafts
Read before editing a resume, drafting answers or handling essay approval.

## Experience bank and tailored resumes

Every application gets a resume built to match its JD as closely as the truth allows. The experience bank
(`profile/experience/`) is the source; the track resume is only the starting layout (header, section order, style).
Keyword fixes alone are not tailoring. Read `resumes/STYLE.md` before every tailored copy and every base edit; it holds
how a resume reads, and `resume_pdf.py` always enforces the one-page limit plus any optional checks enabled in
`settings.json` -> `resume_rules` (font floor, bullet floors, lengths, bold count, semicolons, colons, no locations).

Use `prompts/tailor_resume.md` when delegating to a fresh child agent. Otherwise work solo and say so.

1. Check repeat-company sign-off per `modes/triage.md` and run `stale.py alive JOB`. Copy the track resume `.md` to `resumes/archive/tailored/<date>-<company>/` with the
   same filename and work there (`toolkit/cli/resume_tailor.py apply` makes the copy from exact replacements).
2. List the JD's main requirement and desired lines, most stressed first.
3. For each, find the strongest true evidence in `experience/`: role files, `projects/`, `skills.md`, and the `cleared`
   items in `team-items.md` (in their approved wording). Note which line each bullet answers.
4. Rebuild the bullets from that map: swap in bank bullets, drop bullets no JD line asks for (down to any configured
   role floor in `settings.json` -> `resume_rules.bullet_floors`), rewrite and merge, reorder so the JD's top
   requirement leads each role, and reword in the JD's terms. Any wording change stays true to the bank fact behind it.
5. Run `resume_eval.py kw JOB --resume PDF -v`. Fix every miss, `wording` gap and `Skills line only` line the bank backs
   with a bullet, and reorder the Skills lines so the JD's stack comes first. Every `BANK HAS IT` skill goes into a
   bullet, or into the job file's `bank_skip:` with the reason (the bullet it lost to). "Did not fit" is not a reason;
   the gate fails unresolved ones.
6. Every bullet that answers a named requirement names the JD's tool or term in its first words, and never describes a
   move away from a tool the JD asks for.
7. Render with `resume_pdf.py <md> --out <pdf>` (headless Edge, Chrome or Chromium, found on Windows, macOS or Linux;
   `CENTOIST_BROWSER` names another executable). It prints `tailoring: N of M bullets differ from <base>` and flags
   `UNDER-TAILORED` under 3: redo it. Literal coverage must not drop below the base's; note `keywords: base N% ->
   tailored M%`.
8. Under Notes, write the requirement -> bullet map (one line each) and what was cut. Then rewrite `## Gaps` against
   the copy being sent: an `As sent (updated <date> against <folder>):` block first, resolved gaps listed as such, the
   triage text kept below with resolved items struck.
9. `resume_eval.py kw JOB --resume PDF --write`.

Rules:

- Never add anything `experience/`, `answers.md` and the resumes do not contain.
- **Team work is asked, not assumed.** `experience/team-items.md` lists every team collaboration as `cleared` (use it
  in its approved wording, with collaborative verbs: Co-designed, Collaborated on, Contributed to), `declined` (never
  use it) or `undecided`. Only an `undecided` item among a JD's best matches holds a form: ask the user once, then
  record the decision in the register's log so it is never asked again.
- **Missing context goes to the user, not into a draft.** When a question needs a fact the bank lacks, ask for it and
  add the answer to the right `experience/` file.
- A tailored resume does not hold a clean form. Upload the tailored PDF (`run/ashby.py` / `run/greenhouse.py` take
  `RESUME=<path>`), then `set_status.py ... submitted --resume <tailored PDF>`.
- A held form whose resume changes gets the new copy in a **new** tailored folder, swapped in with
  `toolkit/run/resume_swap.py`. Never re-render a PDF that is attached in an open tab.
- To compare a rebuild with the copy it replaces, `toolkit/cli/resume_ab.py` runs a blind A/B. `tailor_audit.py` counts
  how many bullets each sent resume changed.

## Essay drafts

When the form asks for a paragraph, cover letter, "why this company", "why this role", "tell us about a time", or any
free text longer than a short phrase: **write a high-quality draft, put it in the form, and hold for review.** Do not
skip the job, leave the box empty, or submit. Take-homes, live coding and "build this repo" assignments are not essays:
do not complete them; hold and tell the user.

How to write the draft (`prompts/essay_draft.md`):

- Read `essays/STYLE.md` first: the user's voice. Check `essays/` for a past answer to a matching prompt and condense the
  user's own words instead of drafting new ones.
- Tie every claim to a specific JD requirement and a specific fact from the chosen (tailored) resume or `experience/`.
- Name the company and the role. Use their product and domain language from the JD, not "passionate about leveraging
  AI".
- First person, concrete, short. Hit the word or character limit if there is one; otherwise 120-180 words for a single
  question unless the prompt asks for more.
- Sound like a person, not a resume summary: what was hard, the decision and what was rejected, one or two metrics that
  carry the point, why it matters to this company. Plain words over internal jargon.
- No employers, titles, years, metrics or skills beyond the profile. If the prompt depends on something the profile
  lacks, ask the user (then record the answer in `experience/`); otherwise skip that angle. Do not invent it, and do not
  volunteer the gap.
- When the user writes their own answers, save them with `toolkit/cli/essay_save.py JOBFILE ANSWERS.json` (Greenhouse:
  `run/greenhouse.py STEP=send SAVE=WORK/answers.json` captures them before the click; `SAVE=` paths resolve inside
  `pipeline/WORK/`, created if missing), fill in its "What changed" stubs, and add anything new about their voice to
  `essays/STYLE.md`.
- `toolkit/cli/wording_lint.py` checks resume and essay wording at drafting time; the gate runs the same rules.

In the job file, under **Essay drafts**, record the exact prompt, the full draft, the facts used, and `status: waiting
for review`. Paste the same text into the form so the user can edit in the open tab, then **read every box back**: no
reviewer notes ("facts used", "waiting for review") may leak into a box. After a run, list every held essay with its
prompt in one line. When the user approves, run `release_hold.py` with their words, but only when the essays were the
only reason the job was held and they approved every draft. It removes the whole `hold:`, marks every draft approved,
notes "released for submit", and its `released:` line stops the gate's hold checks (score under 6, pending essays,
suspected non-employer). Otherwise keep the hold and ask. In hold mode the form stays `ready_for_review` and still
needs their words to send it (`run/approve.py` on the form's tab) and a passing gate. Submit what is in the form, not
the old draft.
