# Targets

Watch list for discovery. The agent reads this before LinkedIn or any company board. Postings that fail **Title** or
**Location** are not written to `jobs/`. Do not invent companies: skip any row with no real board URL.

This is an example. Edit every section for your own search; the rows marked *(example)* are public boards of
well-known companies, there only to show the format. Note that `toolkit/cli/watch_boards.py` polls every Greenhouse,
Ashby or Lever URL that appears in a table row of this file, so delete the example rows you do not want watched.

The title and location filters in code (`toolkit/cli/boards_common.py` `INCLUDE` / `EXCLUDE` / `US()`) follow this
file; change both together.

## Title

Include if the title is any of:

- Software Engineer, Software Development Engineer
- Backend, Platform, Infrastructure, Full-Stack
- ML Engineer, Machine Learning Engineer, MLOps
- AI Engineer, Applied AI, LLM Engineer
- Titles close to the ones above

Exclude (do not write a job file):

- Security operations, SOC, pentest, GRC, network engineer, IT support, helpdesk, sysadmin
- Director, Manager, Head of, VP, Recruiter, Sales, Account Executive
- Intern, internship, co-op
- PM-only, data-analyst-only (unless you ask for that title)

Staff / Principal is not an automatic skip: score it; it will usually land below the bar.

## Location

From `answers.md` (example: United States only).

- US remote: yes
- Hybrid / on-site in the US, including relocation: yes
- Your home metro area: yes
- Outside the US: no

## LinkedIn

LinkedIn automation needs your explicit consent in `profile/consents.json` (its terms forbid automated access and the
account can be restricted or banned). Without it, skip this section and use the boards below.

Run **separate** searches, one per query. Do not combine every track into one box: LinkedIn's search is semantic, and
`OR` / `NOT` are ignored. Staffing agencies (and, when `settings.json` `drop_senior_titles` is true, senior titles)
are filtered after the search by `li_prefilter.py`.

- Time window: past week (`f_TPR=r604800`); apply to last-24-hour postings first.
- Sort: newest first (`sortBy=DD`).
- United States geo: `geoId=103644278`.

Queries come from `settings.json` `search_queries` (default when unset or empty:
`["software engineer", "backend engineer", "machine learning engineer"]`), which feeds LinkedIn (`LI_QUERIES` in
`toolkit/linkedin.py`), the VC / freehire / YC keyword lists, `discover_boards.py`, and `wellfound_search.py`.

Example:

`https://www.linkedin.com/jobs/search/?keywords=software%20engineer&geoId=103644278&f_TPR=r604800&sortBy=DD`

## Companies

Polled **before** LinkedIn (LinkedIn is optional and requires consent). `toolkit/cli/watch_boards.py` polls every
Greenhouse, Ashby, and Lever board URL that appears in a table row below, regardless of the Priority column (use
Priority as a human note and tie-breaker for browser-only career sites).

Detect the ATS from the board URL (modes/discover.md -> Discover -> Company boards in `targets.md`). Greenhouse, Lever and Ashby have public JSON APIs;
everything else goes through the browser. Workday is filled with you present (you create the account).

| Company | ATS | Board URL | Priority | Notes |
|---|---|---|---|---|
| Stripe *(example)* | greenhouse | https://boards.greenhouse.io/stripe | medium | Format example; verify the token before relying on it. |
| Notion *(example)* | ashby | https://jobs.ashbyhq.com/notion | medium | Format example; verify the board name. |
| Palantir *(example)* | lever | https://jobs.lever.co/palantir | low | Format example; verify the company slug. |

To add a company, append a row with a real board or careers URL. No placeholders.

## VC portfolio boards

Aggregated boards of portfolio-company postings, fetched before LinkedIn with `toolkit/cli/vc_boards.py` (no browser).
It applies the Title and Location rules, skips postings already in `jobs/`, and pulls the JD from the Greenhouse /
Lever / Ashby API. Check `profile/application-limits.md` per company.

| Board | URL | Notes |
|---|---|---|
| Sequoia | https://jobs.sequoiacap.com/jobs | Indexes about a day late: use a 3-day window. |
| a16z | https://jobs.a16z.com/jobs | If a query overflows, the script prints `FALLBACK a16z`: run `a16z_browser` (`toolkit/vcboards.py`). |

## freehire

https://freehire.me: an open-source aggregator of company ATS boards (Workday, iCIMS, Oracle, SmartRecruiters and
others), fetched by the same `vc_boards.py` run through its keyless public API. Filters: software / backend /
full-stack / ML / AI categories, US, first seen in the last day (`--fh-days`), optional `seniority` filter via
`settings.json` (off by default), clearance-required roles dropped only when `profile.citizen_restriction_applies()` is
true, no aggregator or staffing sources. Each row shows its ATS and `fresh` / `stale`.

Do not use its extension, CV upload, inbox or account features: they would put your answers and resume on a
third-party service.

**Backfill sweep** (weekly, or when a run has cap to spare):
`vc_boards.py WORK/fh-back.json --source freehire --fh-days 14 --fh-sources ashby,greenhouse,lever`: older roles
still open, startup-heavy boards with a JD API. It never outranks last-24-hour postings in apply order.

## Simplify

https://github.com/SimplifyJobs/New-Grad-Positions: a community-maintained list of new-grad and entry-level roles,
fetched by the same `vc_boards.py` run from the repository's `listings.json` (one GET, no key, no account). Filters:
active rows added in the last 2 days (`--sp-days`), Software / AI / ML / Data categories, US locations, and rows marked
"U.S. Citizenship is Required" dropped only when `profile.citizen_restriction_applies()` is true. Check the JD for
citizenship or clearance requirements before scoring. Do not use Simplify's extension, autofill or account.

## Y Combinator

https://www.ycombinator.com/jobs: YC's public job board, fetched by `vc_boards.py --source yc` (window `--yc-days`,
default 3), no login. Optionally drops postings above `settings.json` `max_years_asked` (off by default). Applying goes
through your own Work at a Startup
account (you sign in; the agent never types a password); the apply step is usually a short note to the founder, an
essay draft held for your review.

## Do not use

- Job-alert email parsing
- Any "links someone dropped" inbox file
- Your everyday browser profile
