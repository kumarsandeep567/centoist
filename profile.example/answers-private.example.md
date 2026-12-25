# Private answers

<!--
SHAPE ONLY. Copy this file to profile/answers-private.md and fill in only what you are willing to give.
Every value below is a placeholder.

This file holds the sensitive answers that must never be shared, pasted into chat, sent to a phone notification or
committed: self-identification, birth date, a different legal name, a second email. profile/ is gitignored and the
pre-commit hook (pipeline/toolkit/cli/precommit_check.py --install) refuses any staged file under profile/, but keep it
local anyway (no cloud sync of this file).

Leave a section as "decline" (or delete it) to keep the default: the agent declines voluntary questions and holds
required ones for you. Never put an SSN or a password here.
-->

## Self-identification (only if you choose to answer)

- Gender: <decline | your answer>
- Hispanic or Latino: <decline | Yes | No>
- Race / ethnicity: <decline | your answer>
- Veteran status: <decline | your answer>
- Disability status: <decline | your answer>
- Pronouns: <leave blank | your answer>

When you answer any of these, also change the matching pattern in form-answers.json -> eeo (for example
"gender": ["^female$"]) so the form fillers pick that option.

## Personal details some forms require

- Date of birth: <YYYY-MM-DD, only for forms that require it; otherwise held>
- Alternate email: <optional>
- Legal name, if different from the name in answers.md: <optional>

## Notes

- <anything else you consider private and want the agent to ask you about rather than store in answers.md>
