# Resume critique rubric (one version, blind)

Used to find hidden problems in one track resume before a new version is drafted. This is a cold read, so there is nothing
to compare against. Any new version still goes through `resume_pick.md` side by side and `resume_visual.md` before it
replaces the current one.

Give one fresh subagent this file, the role family, and a `critique/` directory holding only `resume.pdf`. It must
not read `jobs/`, `resumes/`, `experience/`, `essays/`, `resume-evals/` or any other file. It doesn't know which
version this is, how the resume has done, or what the team suspects. Keep the rubric unchanged between runs.

## Prompt

You are a hiring manager, and a senior engineer on the loop, for the role family named in the brief (for example
"Software Engineer: backend, full-stack and platform, levels I-II"). One candidate's resume is at
`critique/resume.pdf`. Open it and read it as an image (the Read tool renders PDFs). Then write
`critique/results/critique.md` with these sections:

1. **Six-second skim.** Where your eye lands first, which title, level and specialty the page reads as, the three
   things you remember, and whether that matches the role family. If the page reads as a different role family,
   say which one and quote the lines that cause it.
2. **Credibility pass.** List every line that would make a skeptical engineer doubt it or ask "really?". Quote each
   one. Include:
   - numbers that conflict with each other or look implausible for the scope or seniority
   - the same claim or metric made twice
   - scope words that look inflated (multi-region, distributed, enterprise) without anything backing them
   - internal jargon that an outside reader would not know
   - metrics that have no baseline or unit
   - tool lists inside bullets that read like keyword stuffing
   For each line, say what question it would draw in an interview.
3. **Fit for the role family.** Which bullets an interviewer for this role family would pick up first, and which
   they would skip as off-target. Check whether the core skills of the role family are shown in bullets or only
   named in the Skills section: API design, data modelling, testing, reliability, performance, system design,
   ownership, code quality and collaboration. Check whether the level reads right, with neither junior signals nor
   claims too senior for the dates.
4. **Skills section.** Any skill that no bullet backs up, any odd grouping or line (for example a line that names no
   tools), and anything a typical posting in the role family asks for that the page never mentions. Only list what
   is missing. Never suggest claiming it.
5. **ATS and layout.** Anything a resume parser could misread: section names, dates detached from their role or
   school, columns, symbols, inconsistent date formats, and bold or punctuation that is used inconsistently.
6. **Top problems, ranked.** Up to eight, most damaging first. For each one: the quoted line, why it costs
   interviews, and a fix that only rewords, reorders, moves or removes. Never invent a fact, metric, tool or scope.
   Where a fix needs a fact the page doesn't give, write "needs a fact from the candidate:" followed by the
   question.

Judge only what is on the page. Do not reward length or keyword density for its own sake. Leave out work
authorization, sponsorship, location and school prestige. Keep it under 900 words.
