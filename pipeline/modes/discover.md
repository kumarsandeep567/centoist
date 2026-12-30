# Discovery sources, application channels and freshness
Read before searching, checking posting dates or choosing an application channel.

## Discover

Sources, in the order a run uses them. The no-browser sources come first: a company's own board lists a role hours to
days before aggregators and LinkedIn copy it, and by then it is crowded.

### Company board watchlist (first)

`toolkit/cli/watch_boards.py WORK/watch.json --jd` polls the Greenhouse / Ashby / Lever board of every company with a
job file, the `targets.md` boards and the boards in `boards-discovered.json` (no browser). It reports postings
published in the last 48 h that have no job file yet, so an untriaged row comes back next poll. `--list` shows the
watchlist.

`toolkit/cli/discover_boards.py` grows the list: `harvest` reads the boards behind freehire rows that pass the
filters, `add` takes boards from web search restricted to ATS hosts (use a fresh child agent if available), and
`verify --write` keeps the live ones with a relevant posting. Search engines find boards, not fresh postings; their
results are often weeks old.

Triage watchlist rows like board rows and write them with `write_board_jobs.py WORK/watch.json SCORED.py --run
"YYYY-MM-DD run 1"` (`posted` = the ATS publish time; `--run` is required).

### Company boards in `targets.md`

For each board URL, detect the ATS and pull the listing JSON. Browser only if the API fails.

| ATS | Listing API |
|---|---|
| Greenhouse | `https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` |
| Lever | `https://api.lever.co/v0/postings/{company}?mode=json` |
| Ashby | `https://api.ashbyhq.com/posting-api/job-board/{boardName}?includeCompensation=true` |
| Workday / other | Browser. Save the JD. Workday: fill later with the user present. |

The token / slug is the path segment of the public board (`boards.greenhouse.io/{token}`, `jobs.lever.co/{company}`,
`jobs.ashbyhq.com/{boardName}`). Filter to the user's tracks, skip hard excludes, and write a job file per new posting
with the full JD from the API.

### VC portfolio boards, freehire, Simplify, YC

`toolkit/cli/vc_boards.py WORK/vc.json --jd` reads the Sequoia and a16z portfolio boards, freehire.me (a keyless
aggregator of company ATS boards, including Workday, iCIMS, Oracle and SmartRecruiters), the community Simplify
new-grad list and YC's public job board. It writes new matching US postings with their JD and ATS publish time
(`ats_published`), deduped against `jobs/`.

- The default `--source` list is `sequoia a16z freehire simplify yc`; `dice` runs only when named.
- Triage them like board postings, then write job files with `write_board_jobs.py WORK/vc.json SCORED.py --run "..."`.
  `posted` = `ats_published` when present, else the board's date; `posted_raw` names the board.
- A row with no JD API: `--jd` looks the url up on freehire; rows still without a JD go through
  `toolkit/cli/board_jds.py WORK/vc.json` (Workday CXS and SmartRecruiters APIs, no browser). Only what is left needs
  the browser before scoring.
- A board date with no time of day (`T00:00:00Z`) is marked "(date only)" and does not count toward "posted in the
  last N hours".
- After repeated rate-limit refusals (HTTP 429 / 403), a source stops for the run; do not fall back to the browser
  to get around rate limits.
- YC applications go through the user's Work at a Startup account: pause for their sign-in. The founder note is an
  essay draft held for review.
- These are safe for a child agent (no browser, no LinkedIn).

### One posting from a link

`fill <url>`, `fill this <url>` and `apply to this <url>` are the same request. No tool takes a bare URL, so make the
job file like this.

1. Check active, parked and closed job files for that URL, or company and title. If one exists, use it; never
   recreate a closed role.
2. Get the full job description: the listing API under [Company boards in `targets.md`](#company-boards-in-targetsmd)
   for Greenhouse, Lever and Ashby, else the browser. A LinkedIn link needs the `linkedin` consent: ask for it, or
   ask for the employer's own posting. With consent, use `run/li.py STEP=jds IDS=<job id>` for it, score it and write
   it with `write_jobs.py` instead of steps 3 and 4.
3. Score it per [triage](triage.md#triage). Write one row to `WORK/one.json`:
   `[{"source": "link", "ats": "greenhouse", "company": "...", "title": "...", "apply_url": "...", "locations": ["City, ST"], "jd": "..."}]`
   `locations` is a list of the posting's own location text (`"Remote (US)"` for a US remote role), copied from the
   posting, never from the profile: the gate FAILs when the posting names cities and the job file names none of them.
   Add `posted` when the ATS publish time is known. Then write `WORK/one.py`:
   `B = [dict(i=0, score=7, resume="<track>", why="...", gaps="...")]`
4. Run `toolkit/cli/write_board_jobs.py WORK/one.json WORK/one.py --run "YYYY-MM-DD link"`. `DUP` / `DUP-URL`: use
   the file it names. `NEAR-DUP?`: check the named file before filling. `FIX COMPANY`: set the employer's name and
   rerun.

What a score under 6 means for a named posting is in [triage](triage.md#triage).

### Dice (optional, only with the user's consent)

**Dice's search API key is an undocumented frontend key, and using it may break Dice's terms.** Ask for the `dice`
consent first, explain the risk, and record the user's words and date in `profile/consents.json` (see [Consents](../AGENTS.md#consents)).
Both `toolkit/run/dice_key.py` and `vc_boards.py --source dice` check `profile.dice_consent()` and refuse without it.

With consent, `vc_boards.py WORK/dice.json --source dice --jd` (once a day) adds direct-employer, full-time Dice roles
with an off-site apply url that freehire does not already carry. Never Dice Easy Apply. It needs `DICE_API_KEY` in
`pipeline/.env` (README -> "Dice API key"). When the run stops with "the API key was refused" (401 / 403), refresh it
with `toolkit/run/dice_key.py` (`WRITE=1`; browser, no login; captures only requests to Dice's search API host, never
prints key values (count only) and writes `pipeline/.env` only with `WRITE=1`) and rerun.

### Wellfound (optional, only with the user's consent)

**Wellfound automation runs from the user's signed-in session and may get the account restricted.** Ask for the
`wellfound` consent first, explain the risk, and record the user's words and date in `profile/consents.json` (see
[Consents](../AGENTS.md#consents)). Every Wellfound runner (`run/wellfound_search.py`, `run/wellfound.py`, `run/wf_messages.py` and any
other Wellfound runner) checks `profile.wellfound_consent()` and refuses without it.

With consent, `toolkit/run/wellfound_search.py` (browser, signed-in profile, parent only, one request at a time with
3-5 s gaps) writes `WORK/wf.json` in the board-row format. `cli/wf_filter.py` keeps Wellfound-only listings: large
companies, watched boards, ATS-imported listings and roles open on the company's own board are dropped, and the boards
it finds go to `WORK/wf_boards.txt` for `discover_boards.py add`. A big-company role seen on Wellfound goes through the
company's own board, never Wellfound.

Wellfound sends the **profile** resume with every application, and a recruiter may see the profile as it is now. Keep
one fixed, untailored base resume on the profile (the gate names it in a WARN; with the `wellfound_profile_track`
setting it FAILs unless that track's base PDF is on the profile); apply on Wellfound only when that resume fits the
role at 7+ on the blind pick, and put the per-job tailoring into the written note instead.

### LinkedIn (only with the user's consent)

**LinkedIn's user agreement forbids automated access.** Using the LinkedIn features (search, job pages, Easy Apply,
messages) on the user's behalf can get their account restricted or permanently banned.

Before any LinkedIn browsing on the user's behalf, ask for the `linkedin` consent and record it (see [Consents](../AGENTS.md#consents)).
Name the risk: LinkedIn's terms forbid automated access, and their account may be restricted or banned. Ask whether
they still want you to use LinkedIn.

Every LinkedIn entry point (`toolkit/linkedin.py`, `toolkit/outreach.py`, guest-API calls such as in `stale.py`, and
`open_tab` / `attach` in `core.py` on a linkedin.com url) calls `profile.linkedin_consent()`, which stops the run when
that record is missing or incomplete.
Never write the record yourself without the user's words, and never edit it to get past the check. If the user withdraws
consent, set `granted` to `false`.

**No consent: no LinkedIn.** Discovery uses the ATS boards and feeds above. Do not open LinkedIn links the user did not
ask about; for a LinkedIn posting, look for the employer's own posting instead (`ats_resolve.py`, the company board,
freehire).

When the user asked for LinkedIn by name, ask for the consent and wait. You may offer the board search instead, but
do not run it or any other substitute unasked. A general `run` or `find` uses the boards as usual. No tool records
the consent: edit `profile/consents.json`, keeping its other keys, with
`"linkedin": {"granted": true, "date": "YYYY-MM-DD", "words": "<verbatim reply>"}`.

With consent:

- Searches are separate per query; boolean OR / NOT does not work (the search is semantic). Queries come from
  `settings.json` `search_queries` (default: `["software engineer", "backend engineer", "machine learning engineer"]`),
  which also feeds the VC / freehire / YC keyword lists, `discover_boards`, and `wellfound_search`.
  Example: `https://www.linkedin.com/jobs/search/?keywords=software%20engineer&f_TPR=r604800&sortBy=DD`
- `toolkit/run/li.py` runs it: `STEP=search` (cards), then `toolkit/cli/li_prefilter.py` (dups, agencies, senior
  titles; newest first, cap 30), then `STEP=jds` (it prints the ids whose JD fetch failed; rerun those with `KEEP=`).
  A link the user shares: `STEP=jds IDS=<id>`.
- On a login page, checkpoint or rate limit: stop LinkedIn for the run (parent and every child agent) and say so.
- Save the full JD verbatim. Record `posted` / `posted_raw` with `scripts/posted.py backfill --cards <cards.json>
  --cards <jds.json> --write`. Pass `jds.json` too: search cards say "Posted" even for reposts, and only the job page
  says "Reposted".
- If the apply button goes off-site, follow it once and record the ATS url and vendor.
- Outreach messages (`run/li_msg.py`) need the same consent, plus the user's approval of each message text.

### Easy Apply and Indeed Apply

Easy Apply is the fallback channel; prefer the employer's own site or ATS.

1. **Employer site first, one channel per role.** When a LinkedIn Easy Apply role is also posted on the employer's own
   site or ATS, apply there, never through both. Look for it on the company's board (`watch_boards.py --list`),
   freehire, `ats_resolve.py` and the careers page. Write the employer url into `apply_url` and set `ats`.
2. **Easy Apply only when all of these hold:** the poster is the named employer; no employer posting was found; the
   role is not a repost; it scores 6+, or 7+ with over 100 applicants. Otherwise it is `skipped` with the reason, or
   `found` when only the score bar misses.
3. **An agency's Easy Apply is resume sharing.** An agency can pass the resume to its other clients. A staffing or
   recruiter post, or "our client", gets the [Suspected non-employer](triage.md#suspected-non-employers) heads-up, and nothing is uploaded until the user
   says so.
4. **Indeed:** use Indeed Apply only for a job the employer posted on Indeed directly. Otherwise apply on the company's
   site.
5. **Track the channel.** On `submitted`, `set_status.py` writes `channel:` (`easy_apply`, `ats`, `indeed`, `email`,
   `wellfound` or `yc`), guessed from `ats` / `apply_url`. Pass `--channel` when the guess is wrong. Compare outcomes
   by channel once each has enough applications.

### Postings and freshness

- `posted` is the **original** publish time (ATS) when known, not LinkedIn's repost age. Run `scripts/posted.py`
  right after writing job files, before deciding apply order.
- For a LinkedIn find with an ATS `apply_url`, run `toolkit/cli/freehire_check.py <apply_url>`: it prints when freehire
  first saw the posting (a repost cannot reset that) and `fresh` / `stale` / `likely-evergreen`. If `posted` would
  otherwise stay blank, use that first-seen date with `posted_raw: "freehire first seen <date>"`. Note `stale` /
  `likely-evergreen` under Gaps.
- A "Reposted" label with no ATS date means the original date is unknown: `posted` stays blank.
- When the user asks for N postings from the last X hours, count only those whose ATS publish time (or, with no ATS
  time, a "Posted", not "Reposted", job page) is inside that window. Report reposts separately.
