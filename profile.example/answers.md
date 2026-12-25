# Answers

<!--
EXAMPLE for the fictional candidate Alex Rivera. Replace every value with your own.

This is the human-readable source of truth for job application answers. The agent fills forms only from this file,
the chosen resume and experience/. A required question that none of them answers is left blank and the form is held
for you: the agent never guesses work authorization, sponsorship, salary, EEO, disability or veteran answers.

Keep form-answers.json (the machine form the form fillers read) consistent with this file: when you change an answer
here, change it there too (or ask the agent to).

Sensitive answers (self-identification, birth date, a second email) do NOT go here: put them in answers-private.md
(copy answers-private.example.md) and leave a pointer line here. SSNs, other ID numbers and passwords go in no profile
file at all. profile/ is gitignored, but treat this file as something you might share.
-->

## Contact

- Full name: Alex Rivera
- Preferred first name: Alex
- Email: alex.rivera@example.com
- Phone: (217) 555-0100 (mobile)
- LinkedIn: https://www.linkedin.com/in/alex-rivera-example
- GitHub: https://github.com/alex-rivera-example
- Website / portfolio: none (leave blank)

## Location

- Current location: Springfield, IL, United States
- Street address: in form-answers.json -> address, used only when a form requires it; optional address fields stay
  blank.
- Open to relocation within the US: Yes
- Remote, hybrid and on-site roles in the US: Yes
- Roles outside the US: No
- "Do you live in / are you based in <city>?": answered only when it matches the location above; anything else is held
  for you to decide.

## Work authorization

<!-- The most important answers on any form. Check them against your real status before the first run. -->

- Legally authorized to work in the US: Yes
- Require visa sponsorship now or in the future: No
- U.S. citizen: Yes (the agent shows this answer to you for confirmation on each form)
- Security clearance: none

## Compensation

<!-- The form fillers and the pre-submit gate read the number from settings.json -> salary ({"minimum": 85000,
     "rule": "range"}). The example settings.json leaves minimum null, so every required salary question is held for
     you until you set it. Keep this section and that setting in step. -->

- Optional salary fields: leave blank.
- Required salary field, posting shows a range: the low end of the range when it is at or above $85,000; $85,000
  when the range straddles it; the top of the range when the whole range is below it.
- Required salary field, no posted range: $85,000.
- Equity / bonus expectations: held for you.
- Currency: USD.

## Availability

- Start date: Two weeks after an offer (if left blank in the profile, start-date fields stay empty and the form is held for you)
- Notice period: 2 weeks
- Willing to work overtime / on-call rotation: Yes

## Education

- Master of Science in Computer Science, State University, Aug 2021 - May 2023, GPA 3.4
- Bachelor of Science in Computer Science, Lakeside College, Aug 2017 - May 2021
- Highest degree: Master's

## Experience

- Years of professional experience: since June 2023 (the forms compute it from that date)
- Current employer: Northwind Analytics (Software Engineer, AI Platform, since Feb 2025)
- Previous employer: Contoso Health (Software Engineer, Jun 2023 - Jan 2025)
- "Have you used X / years of X": from experience/skills.md
- Previously worked at the company you are applying to: No (except where noted per company)
- Previously applied to the company: answered from the job files (earlier applications)

## Screening questions

- At least 18 years old: Yes
- Willing to undergo a background check: Yes (the consent / authorization box itself is yours to tick)
- Willing to take a drug test: Yes
- Bound by a non-compete or non-solicit: No
- Valid driver's license: held for you
- Text messages / SMS opt-ins: always left for you to tick on the form (marketing texts and talent newsletters: No)
- "Did you use AI to write this application?": held for you (write your answer here once you decide)
- "How did you hear about us?": LinkedIn when the posting was found there; otherwise "Company website"
- Referral: none unless noted per company

## Voluntary self-identification (EEO)

<!-- Policy: decline every voluntary self-identification question (gender, race / ethnicity, veteran, disability)
     unless YOU fill in an answer. If you choose to answer, write the real answers in answers-private.md and change the
     matching "eeo" patterns in form-answers.json. The agent never infers them. -->

- Gender, race / ethnicity, veteran status, disability status: decline to self-identify
- Pronouns: leave blank unless required, then held for you
- Answers you chose to give, if any: see answers-private.md

## Never entered by the agent

- Social Security number or other government ID numbers (give them to HR directly when asked)
- Passwords, e-signatures, attestations, tax-credit (WOTC) questionnaires
- Anything a form asks that is not answered above, in the resume or in experience/
