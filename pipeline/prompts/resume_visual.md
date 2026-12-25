# Resume visual review rubric (two versions, blind)

Used for every restyle or repositioning of a track resume, next to the side-by-side `resume_pick.md` run
(`{RESUMES}/STYLE.md` -> "Changing a track base"). Give one fresh subagent this file and a
`visual/` directory holding `resume-J.pdf` and `resume-K.pdf`. It must not read `visual-key.json`, `side-key.json`,
`jobs/`, `resumes/` or any other file: it does not know which version is current or new. Keep the rubric unchanged
between runs.

## Prompt

You are a hiring manager for the role family named in the brief (for example Backend Engineer). Two PDF
versions of one candidate's resume are in `visual/`: `resume-J.pdf` and `resume-K.pdf`. Same person, same employers
and dates; they differ in layout, wording, ordering or emphasis. Open both PDFs and read them as images (the Read
tool renders PDFs), then write `visual/results/review.md` with these sections:

1. **Pass 1: 6-second skim.** For each version: where your eye lands first, the title and level it reads as, the
   three strongest things you remember, and whether the hierarchy guides you.
2. **Pass 2: 60-second read.** A table scoring each version 1-10 on (a) readability / visual comfort, (b) technical
   depth / credibility, (c) impact and ownership that fits the role family (for example, owning system design,
   reliability, and measurable outcomes), (d) reads human-written
   (10 = clearly human). One short paragraph per score explaining it with quoted examples.
3. **Pass 3: substance diff.** A table of every fact, metric, technology or scope item that appears in only one
   version, and whether its absence weakens that version for the role. Then a table of wording where one version is
   vaguer, weaker, ungrammatical or more jargon-heavy, saying which reads better.
4. **Verdict.** Which version you would forward to the hiring team and why (under 80 words), plus up to five concrete
   fixes for the version you prefer, each tied to a quoted line. Do not invent facts in the fixes: rewording and
   reordering only.

Judge only what is on the page. Do not reward length or keyword density for its own sake. Leave out work
authorisation, sponsorship and location.
