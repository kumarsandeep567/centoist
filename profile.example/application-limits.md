# Application limits

Companies and portals that cap how many applications one candidate may submit in a window (often 60 days or more),
or lock out re-applying for a period. A weak application there uses a slot you may want for a better role, so the
agent asks you before filling at a capped company (`pipeline/modes/triage.md` -> Application limits).

Working copy: `profile/application-limits.md` (`profile.APPLICATION_LIMITS`). Keep your consents to apply at capped
companies here.

How this file is maintained:

- **Cap research.** After triage, companies with a new 6+ role that appear in neither table below get one background
  research subagent (`prompts/cap_research.md`; web search only). Its findings are merged by the parent: a cap with a
  citable source goes in **Caps**; everything else goes in **Checked: no known cap** with
  `toolkit/cli/limits_checked.py "Company|what was searched|notes"`. Never add a cap from a guess.
- **Forum-only reports** (Blind, Reddit, Glassdoor) go in **Caps** with "Reported" in the Source column.
- **A submit refused with a "limiting applications" message** adds the company here, with the date.
- **Your consent** is recorded in the Consent column: the date and the roles you named. The agent applies only to
  those roles.
- Re-check a row whose Checked date is more than 6 months old.

The row marked *(example)* shows the format. Verify or delete it before relying on it.

## Caps

| Company / portal | Limit | Source | Withdraw / rejection frees a slot? | Consent | Checked |
|---|---|---|---|---|---|
| Example Corp *(example)* | Reported: up to 3 applications per 90 days | Reported (candidate forums); verify on the application form | Unknown | | YYYY-MM-DD |

## Checked: no known cap

Do not change the header line or the separator under it: `toolkit/cli/limits_checked.py` finds the table by them and
keeps the rows sorted.

| Company | Checked | Searched | Notes |
|---|---|---|---|
| Example Corp *(example)* | YYYY-MM-DD | careers FAQ, Greenhouse form text, web | FAQ allows several roles at once |
