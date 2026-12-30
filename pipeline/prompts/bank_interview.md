# Experience-bank interview (setup and "add experience")

Used by: the parent itself, never a subagent. modes/setup.md -> Setup, steps 1-3, and the `add experience` command. It is a
conversation with the user: draft the experience bank from what the user dropped into `inbox/`, then interview them
one role at a time and write each answer into the bank the same turn. No browser, no network, no LinkedIn.

## Inputs

- The profile's `inbox/` folder (next to `experience/`: `{EXPERIENCE}/../inbox/`): the user's own source files.
- What the user types in this session.
- The bank as it stands, when there is one: on `add experience` and on a resumed setup, read every file in
  `{EXPERIENCE}/` first, including `team-items.md` and its Decisions log, and `skills.md`.
- Templates: `{EXPERIENCE}/README.md` (layout, entry template, team items, wording for collaborative work), and for the
  shape of a finished bank the sample files in `profile.example/experience/` (fictional; never copy a fact from them).
- Today's date, for source tags.

Read nothing else about the user: no browser, no web search, no LinkedIn page, no file outside `inbox/` and the
profile. A LinkedIn data export (the archive LinkedIn emails on request) is fine when the user puts it in `inbox/`;
never scrape LinkedIn.

## Step 1: read the inbox

- **PDF:** `pdftotext -layout -enc UTF-8 <file> -`. Git for Windows ships `pdftotext` in `ucrt64/bin` or
  `mingw64/bin`; on macOS `brew install poppler`; on Debian or Ubuntu `sudo apt install poppler-utils`. If it is
  missing, say what to install, or ask the user to drop a TXT, DOCX or MD copy instead.
- **DOCX:** Python's standard library only:

  ```
  python -I -X utf8 -c "import sys,zipfile,xml.etree.ElementTree as E;W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}';r=E.fromstring(zipfile.ZipFile(sys.argv[1]).read('word/document.xml'));print('\n'.join(''.join(t.text or '' for t in p.iter(W+'t')) for p in r.iter(W+'p')))" <file.docx>
  ```

  It reads body text only: text boxes, headers and footers may be missing.
- **MD / TXT:** read as is.
- **LinkedIn export:** as a ZIP (list it with Python's `zipfile`), an unzipped folder, or loose CSV files, read only
  the CSVs about **positions, education, skills, projects, certifications and publications**. Never open messages,
  connections, invitations, the profile / contact CSVs, or anything else in it, whatever its form.
- A file you cannot read (a scanned PDF with no text layer, an image, a password-protected file, an old `.doc`): say so
  plainly, name the file, and ask for a text copy. Never guess its content.

Contact details (email, phone, LinkedIn, GitHub or portfolio URLs, location) never go into the bank. Note that you saw
them; they are confirmed with the user and written to `answers.md` and `form-answers.json` in Setup step 4.

Then tell the user, in a few lines, what you found: the roles (employer, title, dates), schools, projects and skills,
and where two sources disagree.

## Step 2: draft the bank

**First run** (no `{EXPERIENCE}/` files besides the templates): create the files below. `team-items.md` keeps its
intro and item format and starts with no items. **`add experience` or a resumed setup:** never reset a file. Append new
roles, entries, rows and team items; number new team items after the last one; never change a team item's status or
approved wording, a Decisions log line, or a `confirmed:` line without the user's words; never rewrite or reorder
confirmed entries the user did not mention.

Write in `{EXPERIENCE}/`, in the template of `{EXPERIENCE}/README.md`:

- One file per role: `<company>-<role>.md` (lowercase, hyphens), e.g. `acme-software-engineer.md`. Two roles at one
  company get the start year too (`acme-software-engineer-2021.md`, `acme-software-engineer-2023.md`). Title line
  `# <Employer>: <Title> (<Start> - <End>)`, one or two sentences on what the employer does (only as the sources say),
  then one `## <Project>` entry per project or workstream, with the template's fields.
- `education.md`: degrees, dates, GPA only if a source shows it, coursework, academic projects. A `## Publications`
  section only when the user has publications.
- `projects/<slug>.md`: side projects.
- `skills.md`: keep the header row `| Skill | Where | Depth |`, one skill per row. **Where** names the role or project
  with real use; leave it empty for a skill seen only on a skills list or in coursework, and say so under **Depth**.
- `team-items.md`: the register (see Team items below).
- An `## Open questions` section at the end of every file.

Drafting rules:

- **Every fact has a source.** Each entry's **Sources:** line names where its facts came from: `resume 2024`,
  `inbox/<file>`, `LinkedIn export`, `user, YYYY-MM-DD`. A fact from a different source than the rest of its entry
  gets an inline `(source: user, YYYY-MM-DD)`.
- **Never invent** a metric, tool, title, date, employer, team size, user count or result. A template field the
  sources do not answer stays empty or says `(ask)`; it is never filled with a plausible guess.
- **Never upgrade wording beyond the source.** "Worked on" does not become "led"; "helped migrate" does not become
  "migrated"; "about 30%" does not become "30%". Keep the source's verb until the user gives a stronger true one.
- **Conflicts go under Open questions**, both versions with their sources ("Start date: resume says Jun 2023, LinkedIn
  export says Jul 2023. Which is right?"). Do not pick one.
- **Only real work names a tool.** Role files, project files and `education.md` must not name, anywhere (Open
  questions and Team items sections included), a tool the user has not confirmed using, a coursework-only tool, or a
  tool from an undecided or declined team item. The toolkit counts a tool named in those files as bank evidence, and
  the gate then expects it on tailored resumes. Keep such tools only in `team-items.md` (refer to the item by number:
  "team item 2, undecided"), in `skills.md` with an empty **Where**, or in the conversation; write questions without
  the tool name ("Which message queue did the reminder pipeline use?"). A course project the user wants counted as
  real work is written as an entry with its own facts, not as coursework. (The toolkit also skips Open questions and
  Team items sections, `source:` / `confirmed:` lines and inline source tags, but do not rely on that.)
- **No personal identifiers in the bank:** no SSN, ID numbers, street address, passwords, salary history, references,
  contact details, or other people's names. Colleagues are "the team lead", "a designer". No confidential client names
  or internal code names unless the user says they may appear.
- Shared work is never written as the user's own. Until the user rules on it, it lives only in `team-items.md` as
  `undecided` (below), not in a role file's results.

## Step 3: interview, one role at a time

Newest role first, then the next. Inside a role, the project the user names as most important first.

- **Short batches:** 3 to 5 questions per message, numbered, so the user can answer by number. Never a 20-question
  form.
- **Write as you go:** each answer goes into the file the same turn, tagged `user, YYYY-MM-DD`. Show the changed lines
  (or a one-line summary per field) so the user sees what was written.
- **Ask only what is missing or unclear.** Do not ask again what a source already says, unless it conflicts.
- **Stop when the user says so.** List what is still open under that file's Open questions and move on. A role the user
  chooses not to be interviewed on keeps its sourced facts from the inbox; it stays unconfirmed.

Question bank, per project (pick the ones the sources leave open):

1. **Problem and why it mattered:** what was broken, slow or missing before? Who felt it?
2. **Users and scale:** who used it (internal team, customers, how many)? How much traffic, data or money went
   through it?
3. **What you owned:** which parts did you design or build yourself, and which did others? Who else worked on it?
4. **Hard parts:** what went wrong? What were the symptoms, how did you find the cause, what fixed it?
5. **Decisions:** what did you choose, what did you try or reject, and why?
6. **Results:** what changed, with the number before and after, how it was measured, and over what window? If there is
   no number, what observable change was there?
7. **Stack:** languages, frameworks, services and tools actually used on this project.
8. **Topics:** what could you speak to in an interview (testing, cost, latency, security, customers, incidents,
   mentoring)?
9. **Looking back:** what would you do differently? (Optional; in the user's words.)

Per role, once: the title as it appeared on the offer or the company's records, exact start and end months, the team
and its size, and whether the role had a different official title.

Then, once for the whole bank:

- **skills.md:** for each skill, where it was used and how deeply (years, daily or occasional, which parts). A skill
  the user has only studied keeps an empty **Where**.
- **education.md:** degrees, dates, coursework the user wants listed, academic projects (the same questions as above,
  shorter).
- **Publications:** ask once whether there are any; record them only if there are.

## Team items

When an answer shows shared work ("we built", "the team designed", "I paired with"), ask what the user did and what
others did. If the share needs care, add it to `{EXPERIENCE}/team-items.md`, after the last item:

```markdown
## <n>. <short title> (<Employer>, <year>)

status: undecided
What happened: <who did what, in the user's words>
Question for the user: may a resume say "<proposed wording>"?
```

Number items in order, continuing from the last one. Propose wording with the verbs in `{EXPERIENCE}/README.md` ->
Wording for collaborative work (Co-designed, Collaborated on, Contributed to, then Implemented / Integrated for the
user's own part); never "built solo", "single-handedly" or "the team built X; I built Y". The user rules once:

- **Cleared:** set `status: cleared`, add `Approved wording: "<their approved line>"`, and log it.
- **Declined:** set `status: declined` and log it.
- Either way add a line to `## Decisions log`: `- YYYY-MM-DD, item <n>: <cleared with the wording above | declined>
  by the user.`

Only the approved wording of a `cleared` item counts as resume evidence; the rest of the item never does. Never ask
about the same item twice, and never reopen a logged decision unless the user does.

## Confirming an entry

When a role's interview ends, show the user a short summary of the file (projects, results with their numbers, the
open questions) and ask whether it is right. On their yes, add a line under the title:

```
confirmed: user, YYYY-MM-DD
```

Change nothing else on that yes. A user with no work roles yet (a new graduate) confirms `education.md` or a
`projects/<slug>.md` file the same way. The pipeline starts searching only once at least one role, education or
project file carries this line and the setup is signed off (modes/setup.md -> Setup, Ready to search). If the user edits
the file later, keep the line and add the new facts with their source.

## "add experience" (later additions)

The same steps for one new role, project, degree or skill: read the existing bank first, read any new file the user
drops into `inbox/`, draft the new entry, interview, confirm. Append only (Step 2). Track resumes are not changed by
this; offer to rebuild one only if the user asks (`{RESUMES}/STYLE.md` -> Changing a track base).

## Truth rules (never break)

- Every fact traces to a file in `inbox/` or to the user's own words, with its source tag.
- Never invent, never round up, never strengthen a verb, never move a metric to another project or role.
- Never fill a gap from what is typical for the title, the employer or the industry.
- What is unclear stays under Open questions until the user settles it.
- Self-ID answers and a birth date never go into the bank; they belong in `answers-private.md`. SSNs, other ID numbers
  and passwords go in no profile file at all.
