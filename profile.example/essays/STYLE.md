# How application answers read

The agent reads this before drafting any essay, cover letter or "why us" answer, then checks this folder for an earlier
answer to the same prompt. The aim: answers that sound like a person talking about their work, not a resume summary.

These are starting defaults. The best source of your voice is your own rewrites: when you edit a draft before
submitting, save both versions here (`pipeline/toolkit/cli/essay_save.py` writes the file; add a "What changed" note)
and add the pattern to this file with the date. The examples below are for the sample candidate Alex Rivera.

Every draft is held for your review before the form is submitted.

## Shape

- **One paragraph per part of the prompt, in the prompt's order.** A three-part question ("what was it / what did you
  own / what went wrong") gets at least three paragraphs, each opening with the prompt's own words.
- **Length follows the prompt.** Use the word or character limit when there is one. With no limit, keep a
  single-question prompt to two or three short paragraphs, and add a short paragraph per part for a multi-part prompt.
- **Open on you, not the employer.** The first lines say what you built or care about, in plain words. Recruiters may
  read only the opening, so lead with what the job description stresses most.
- **Metrics go together near the end**, one or two that carry the point. Do not thread a number through every
  sentence.
- **End on the outcome**, not a one-line moral. Technical answers close on the result or what changed. A lesson only
  when the prompt asks for one, as a plain sentence inside the story.
- **Pick the story the role is about.** A prompt about a production search outage on a backend role wants the query or
  index failure itself, not an unrelated CI hiccup.

## Every answer is built on a job description line

Before drafting, list the job description's asks (responsibilities and "what we're looking for") and give each prompt
the ask it can carry. Record that line in the draft's "facts used" note. An answer that would fit any company is not
done.

## Story content

- **Show the struggle, with symptoms.** "A prompt change that looked harmless made the agent quote half a table, and
  we only found out when a store manager emailed support."
- **Say why it was hard.** "Nothing failed loudly. The answers were fluent, just wrong."
- **Show the decision, including what was rejected.** "I looked at a separate vector database, but our reports and
  their permissions already lived in PostgreSQL, so I kept one store and added pgvector."
- **Ownership verbs:** "I proposed", "I decided", "I broke the problem into smaller experiments".
- **Honest starting point**, without volunteering a gap the job description cares about.
- **"Why us" answers name the product and its users**, and tie your past work to why it matters there.

## Openers

Open a "why us" or "what interests you" answer on a concrete hook from your own work: a question you kept asking, a
problem that shaped what you built. Then reach the company through that problem. Banned openers: "What draws me to
X", "What interests me about X", "What caught my attention about this role".

Example (Alex): "Most of the questions store managers asked our agent were really one question: can I trust this
number?"

## No stock pivots or closers

Move to the company by naming what its problem has in common with your work, in plain words. Example phrases to avoid
(configure any you want `pipeline/toolkit/content_lint.py` to flag in `../settings.json` -> `essay_banned_phrases`,
which is empty by default): "That's why X stands out to me", "That's what draws me to X", "This is why I'm excited
about X", "X is a natural next step for me", "I'm excited about the opportunity to ...".

## Voice

- **Contractions:** I'd, I've, wasn't, didn't, it's.
- **Plain words over clipped aphorisms.** "Caching cut p95 latency in half, which mattered because managers waited on
  every page load" rather than "Latency kills adoption."
- **Mild hedges, not drama.** "The harder part was tracking down why cached rows went stale" rather than "Everything
  broke at once."
- **Oxford comma** in lists of three.
- **No internal jargon or code names.** No em-dashes.
- **Avoid colons** in answers (optional style suggestion; times like 9:30 are fine). Join the parts with a comma, "and", "which" or a new sentence.

## Claims

- Every employer, metric, tool and year comes from `../experience/`, `../answers.md`, a resume or your own earlier
  essays. Never invent one to fill an angle; skip the angle or ask.
- Don't assert how the company works ("on a 20-person team, everyone owns ..."); say what you want instead.
- Don't echo job description specifics you haven't done; name the area instead.
- Avoid inline credit-splitting asides (such as listing headcount on a shared project); name shared work at the team or
  product level and leave the split for the interview. Team items follow `../experience/team-items.md`.
- "Why are you looking for a change?" opens with what you want to do more of, never with the current company.

## Cover letters

- About you, not your employer: tell the stories in first person and name the employer rarely.
- No subheadings. Lead with what the job description stresses most in the first two paragraphs.

## Before / after (Alex, example)

| draft | rewrite |
|---|---|
| "At Northwind Analytics, I leveraged cutting-edge RAG to drive accuracy gains." | "I built the retrieval side of a Q&A agent that store managers use to read their weekly reports." |
| "That's why your platform team stands out to me." | "Your customers ask the same question in a different domain: is this number right?" |
| "Evaluation is a journey, not a destination." | (cut: end on the result instead) |
