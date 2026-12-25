# Resume style

How a resume reads: bullet shape, wording, format. **The agent reads this before every tailored copy and before any
edit to a track resume.** It is the resume counterpart of `../essays/STYLE.md`. `pipeline/toolkit/cli/resume_pdf.py`
always enforces the one-page check; every other style check below is optional and off by default unless you enable it
in `../settings.json` -> `resume_rules`.

These are optional starting suggestions. Change them to your taste, and add each new preference you give the agent here,
with the date and your words, plus a worked example when there is one. The examples use the sample candidate Alex
Rivera; replace them with your own once you have some.

## Source format

Each user-defined track folder under `resumes/` (examples: `backend/`, `ml/`; configured in `settings.json` -> `tracks`)
holds one Markdown resume, named by `settings.json` -> `resume_basename`
(default `Resume-{TRACK}.md`). `resume_pdf.py` renders it to a one-page PDF. The format is the Markdown Google Docs
exports, so the same file opens in Docs:

```
# **Your Name**                     first H1: the name; the next paragraph is the contact line
# **SECTION**                       later H1s: section headers (PROFESSIONAL EXPERIENCE, SKILLS, EDUCATION ...)
## **Title** \- Company<TAB>*Date*  role / school line; text after the tab is right-aligned
Plain line                          a sub-line (coursework, a degree under a school)
* bullet                            bullets
**Label**: a, b, c                  skill lines
```

Keep the words EXPERIENCE, SKILL and EDUCATION in the section headers: the parse check looks for them.

## Bullet shape

Every bullet is one sentence in the same order, so the page reads evenly:

1. **Verb + what was built, and where it runs or whom it serves.** "Built an LLM gateway in Python and FastAPI for
   four product teams"
2. **How:** the techniques that make it work, folded in with "with" / "using" (two or three named techniques).
   "with rate limiting, circuit breakers, and provider fallback"
3. **The result last**, opened with raising / cutting / improving / serving: "cutting LLM spend **30%** through
   Redis response caching". A "so ..." clause on why it matters only when no result carries the point.

Name the mechanism precisely ("hybrid BM25 and embedding search", not "smart search"). Precise names read as expertise
and match the job description's terms.

Don't:
- walk through steps as a chain of verbs ("splits ..., links ..., and expands ...": reads like a procedure)
- stack comma clauses ("so answers use full context, not fragments, raising ...")
- open with a label and a colon ("Built a RAG pipeline: hybrid search, ...")

Worked example (Alex, the same facts three ways):

| version | text | verdict |
|---|---|---|
| colon list | Built a Q&A agent: hybrid search, reranking, pgvector, 58% to 81% accuracy | reads as a spec list |
| step chain | Built a Q&A agent that chunks reports, embeds them in pgvector, searches with BM25 and embeddings, and reranks with an LLM, raising ... | reads like a procedure |
| **good** | Built a retrieval-augmented report Q&A agent on PostgreSQL and pgvector using table-aware chunking, hybrid BM25 and embedding search, and LLM reranking, raising answer accuracy **from 58% to 81%** on a 300-question labeled set | one sentence, mechanism named, result last |

### Opening verbs (suggested: vary openers)

Consider using any opening verb at most twice on one resume. Pick the verb that names the act, never a grander one:

| What the bullet did | Verbs |
|---|---|
| designed the shape of a system or API | Designed, Architected, Modeled |
| made it | Engineered, Implemented, Developed, Built (twice at most) |
| took it to users / production | Shipped, Launched, Deployed |
| made it faster / cheaper / steadier | Optimized, Reduced, Cut, Hardened, Stabilized |
| made a process run by itself | Automated, Streamlined, Standardized |
| measured or proved it | Instrumented, Load-tested, Validated, Benchmarked |
| moved or replaced something | Migrated, Replaced, Refactored, Consolidated |
| grew it | Scaled, Extended |
| worked with people | Scoped, Partnered with, Led (only where the bank says you led) |
| team items | the collaborative verbs in `../experience/README.md` |

Never upgrade the act to vary it: no "Led" / "Spearheaded" / "Architected" unless the bank shows that role.

## Punctuation, bold and length (optional; configurable in `resume_rules`)

Suggested defaults if you want tight, uniform bullets (all off in `resume_pdf.py` unless enabled in
`../settings.json` -> `resume_rules`):

- **Avoid colons in bullets** (`resume_rules.no_colons`). Join the parts with that / with / using / and. Times and
  ratios (12:30, 3:1) are exempt.
- **One bold phrase per bullet: the result** (`resume_rules.max_bold_per_bullet`). A second number goes unbolded, in
  parentheses if needed.
- **Limit semicolons per bullet** (`resume_rules.max_semicolons`, e.g. `1`).
- **Bullet length caps** (`resume_rules.max_bullet_chars_current`, `resume_rules.max_bullet_chars`), e.g. 2-3 printed
  lines per bullet.
- Plain outcome phrasing, no internal jargon or code names unless a job description uses the term.

## Lead with the job description's term

When a requirement names a tool or term ("infrastructure as code (e.g., Terraform)"), the bullet that answers it names
that tool in its first few words, as the thing built, not at the end of a list where a skimming reader (or a keyword
screener) never reaches it. In the same bullet:

- Keep the job description's exact phrase; a shortened form loses the match.
- The result is the closing clause, never added after a semicolon, and it has to parse.
- Say a count once.
- Claim only the scope the bank shows.

| JD asks for | before (term buried) | after |
|---|---|---|
| "CI/CD with GitHub Actions" | Cut deploy time from 40 to 12 minutes by moving deploys to GitHub Actions, Docker, and Terraform | Migrated deployments to GitHub Actions, Docker, and Terraform on AWS ECS, cutting deploy time **from 40 to 12 minutes** |
| "LLM evaluation" | Wrote pytest cases that run in CI on prompt changes, cutting manual QA from 2 days to 2 hours | Designed an LLM evaluation harness in pytest and GitHub Actions that runs on every prompt change, cutting manual QA **from 2 days to 2 hours** |

Limits:
- **Never rename the work to fit the term.** A reminder pipeline stays a reminder pipeline, not a "notification
  platform", unless the bank calls it that.
- **Team items keep their approved words** (`../experience/team-items.md`).
- After rewording four or more bullets, rerun the blind A/B (`pipeline/toolkit/cli/resume_ab.py`) before the upload.

## Never tell a move away from the job description's tool

When the job description names a tool, a bullet shows you working in it; it never says you replaced it, migrated off
it or chose something better. Name both tools plainly instead ("Terraform and Pulumi infrastructure as code"), so a
reader at a shop that uses the first one does not read you as preferring the other.

## Frame the work for the reader

A reader files you under the label a bullet leads with. Lead with the layer the job description asks for: for a
general backend role, Alex's Q&A agent bullet leads with "the retrieval API on PostgreSQL" rather than "an AI agent".
The facts stay the same; only the frame changes. Cut the bullets whose frame the role does not use first.

## Reader-friendly, never thinner

The `friendly` layout (ragged right, roomier spacing) is the `resume_pdf.py` default. Readability comes from layout and
phrasing, never from cutting proof: keep the mechanisms, test suites, tooling and scale.

## Truth and attribution

- Every claim traces to `../experience/`, `../answers.md` or an approved resume. Rewording into the job description's
  terms must stay true to the bank fact behind it; never add a skill, employer, metric or year none of them shows.
- Metrics stay on the project they were measured on.
- Team items: only `cleared` ones, in their approved wording (`../experience/team-items.md`).
- No confidential client names or internal code names.

## Format and page

- **One page [always checked].** `resume_pdf.py` exits 3 when over and lists the short last lines, the cheapest cuts.
  Trim words, a clause, or a bullet above any configured floor.
- **Font size and optional floor.** Body size defaults to 10 pt (per-track override in `../settings.json` ->
  `resume_font_size`). To enforce a minimum font size, set `resume_rules.font_floor_pt` in `../settings.json` (off by
  default; exits 4 when below a configured floor).
- **Minimum bullets per role (optional):** set `resume_rules.bullet_floors` in `../settings.json`, e.g.
  `[["Present", "Current role", 4], ["Contoso", "Contoso Health", 3]]` (a regex that matches the role line, a
  display name, the minimum). Off by default; exits 2 on a miss when configured.
- **Clickable contact line:** keep every email and URL on the contact line as a `[text](url)` link. To require a
  specific domain on it (e.g. your personal site), set `required_contact_domain` in `../settings.json` (off by default).
- **Locations on role or education lines (optional):** if you prefer omitting cities on role/education lines
  ("Northwind Analytics", not "Northwind Analytics, Chicago, IL") and want `resume_pdf.py` to enforce it, set
  `resume_rules.no_locations: true` in `../settings.json` (off by default).

## Projects (optional; enforced by `resume_pdf.py` only when `settings.json` -> `project_style_checks` is `true`)

- Line 1: the project name, then " - " and an anchor text linking to the repo:
  `## **Issue Digest** \- [View on GitHub](https://github.com/...)`. Never the bare URL.
- Then 2 to 4 bullets in the role bullet shape.
- No year on the project line.
- When the page runs over, compact Education first (one line per degree) before cutting a bullet.

## Changing a track base

- Benchmark any restyle before it replaces the current base: the same blind job description set, side by side with
  `pipeline/prompts/resume_pick.md`, plus a look at both PDFs. Adopt it only if it at least ties on fit.
- When a trim removes a word, check queued roles with `resume_eval.py kwdiff OLD NEW --track T` before installing it.
