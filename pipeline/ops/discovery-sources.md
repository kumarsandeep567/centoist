# Discovery source notes: Wellfound, Dice, freehire, VC boards, Simplify and YC
Read this before discovery or applying on `wellfound.com`, `dice.com`, `freehire.me`, the VC boards, Simplify or YC.

## Wellfound

> [!WARNING]
> **Consent gate:** Wellfound automation runs from the user's signed-in session and may get the account restricted. `toolkit/profile.py` (`wellfound_consent()`) blocks `run/wellfound_search.py`, `run/wellfound.py`, `run/wf_messages.py`, and any other Wellfound runner until explicit user consent (`granted: true`, `date`, `words`) is recorded in `profile/consents.json`. Ask first, explain the risk, and record the user's words and date.

- **Recognize:** `wellfound.com/jobs/<id>` and public role pages `/role/l/<role>/united-states?page=N`.
- **Tools:** `toolkit/run/wellfound_search.py` (parent only, serial), `toolkit/cli/wf_filter.py`, `toolkit/run/wellfound.py` (`resume`, `open`, `paste`, `read`, `send`, `confirm`), `toolkit/run/wf_messages.py` (read-only `check` / `read` for recruiter messages).
- **Direct search:**
  - Plain HTTP is bot-blocked; `run/wellfound_search.py` runs same-origin `fetch(..., {credentials:'include'})` from the signed-in tab over `/role/l/<role>/united-states?page=1..5` (Apollo state in `__NEXT_DATA__`), where nearly all 48 h listings appear (the logged-in `/jobs` feed has an empty `?page=2`).
  - `cli/wf_filter.py` keeps **Wellfound-only** roles (drops 501+ companies, watched boards, ATS-imported listings, and roles open on the company's own Greenhouse/Ashby/Lever board; newly found boards go to `discover_boards.py`).
  - For Wellfound rows arriving via `freehire` (whose `first_seen` is not the real post date), check Posted/Reposted age and whether the role is live on the company's own ATS first. If "Apply on website" goes off-site, verify that target URL is not 404 before tailoring.
- **Applying:**
  - **Shared profile resume:** Wellfound has no per-application file input: every application sends the **profile resume**, and after clicking Send there is a ~5-minute undo window before it transmits. Keep one fixed base resume on the profile (the gate names it; the `wellfound_profile_track` setting makes it require one track's base PDF; apply only when it fits well untailored, tailoring via the written response instead), or if `STEP=resume` is used, apply strictly one at a time (`STEP=resume` refuses for 6 minutes after a `send`).
  - **Never click "Add these to your profile?"** after a resume upload; the profile is public to all recruiters; leave profile edits to the user.
  - Apply refuses if the profile has no Skills (downshift input). Profile textareas (`bio`, `whatIveBuilt`) drop newlines under `fill_input`; use native setter + `input`/`change` and reload to verify.
  - `STEP=send SAVE=WORK/answers.json` runs `gate.py` (missing file input is an expected WARN checked against `uploads.jsonl`) and saves edited answers inside `pipeline/WORK/` for `cli/essay_save.py`. `STEP=confirm` checks `/jobs/applications` for `Pending` + age.

---

## Dice

> [!WARNING]
> **Consent gate:** Dice's search API key is an undocumented frontend key, and using it may break Dice's terms. `toolkit/profile.py` (`dice_consent()`) blocks `run/dice_key.py` and `vc_boards.py --source dice` until explicit user consent (`granted: true`, `date`, `words`) is recorded in `profile/consents.json`. Ask first, explain the risk, and record the user's words and date.

- **Recognize:** `www.dice.com/job-detail/<guid>` via `toolkit/cli/vc_boards.py --source dice --jd`.
- **Tools:** `toolkit/cli/vc_boards.py`, `toolkit/run/dice_key.py`.
- **Setup & key rotation:** requires `DICE_API_KEY` in `pipeline/.env` (see README "Dice API key"; it is an undocumented frontend `x-api-key` sent by dice.com's web app, not a personal credential). `run/dice_key.py` captures only requests to Dice's search API host, never prints key values (count only), and writes `pipeline/.env` only with `WRITE=1`. On HTTP 401/403 ("the API key was refused"), run from `pipeline/`:
  - macOS / Linux:
    ```bash
    BU_CDP_URL=http://127.0.0.1:9222 WRITE=1 ../browser-harness < toolkit/run/dice_key.py
    ```
  - Windows (PowerShell):
    ```powershell
    $env:BU_CDP_URL = "http://127.0.0.1:9222"; $env:WRITE = "1"
    Get-Content -Raw toolkit\run\dice_key.py | ..\.venv\Scripts\browser-harness.exe
    ```
  If it prints `NO SEARCH BOX`, capture `x-api-key` from any `job-search-api.svc.dhigroupinc.com` request in the browser.
- **Gotchas:**
  - `sortBy=postedDate` returns 400 (relevance only), so read all pages.
  - **Timing & role:** recruiter/contract spam peaks ~08:10-09:10 ET (13:10-14:10 UTC; 1 hour earlier during EDT); direct employers arrive in one daily batch ~15:50-16:20 ET (20:50-21:20 UTC; 1-2 days behind their own ATS). Run once daily after 16:30 ET (21:30 UTC) as a **gap-filler** for direct employers with off-site apply URLs (`vc_boards.py` drops rows `freehire` already carries via `fh_carries()` and skips Dice Easy Apply).
  - Apply URLs may be double-wrapped (`jsv3.recruitics.com`, `ad.doubleclick.net`, `rr.jobsyn.org`); `_unwrap()` strips trackers.
  - **Truncated JDs:** Dice copies can drop citizenship/clearance requirements at the end; for roles that may carry citizenship or clearance requirements, check the employer's live posting before tailoring.

---

## freehire, VC boards, Simplify, and YC

Applying to a YC company on Work at a Startup: [other-ats.md](other-ats.md#work-at-a-startup-yc).

- **Tools:** `toolkit/cli/vc_boards.py` (`--source sequoia a16z freehire simplify yc`, `--jd`), `toolkit/vcboards.py` (`sequoia_browser`, `a16z_browser`), `toolkit/cli/boards_common.py`, `toolkit/cli/freehire_check.py`.
- **freehire (`freehire.me/api/v1`):** keyless, 600 req/min (`X-RateLimit-*`; back off on 429). Filter with `open_within_days` (first-crawled; `posted_within_days` can be reset by reposts), `countries=us`, `reality=fresh`, optional `seniority` (from `settings.json`, off by default), and `requires_clearance=false` only when `profile.citizen_restriction_applies()` is true. Check `meta.ignored_params` for dropped params.
  - `apply_url` can be a go-link (`freehire.me/api/v1/go/<slug>`, resolved by `fh_resolve`). Rows that resolve to `linkedin.com/jobs/view/<id>` need a `run/li.py STEP=jds` check for applicant count before tailoring. Rows that resolve to third-party aggregators (Indeed, etc.) need a web-search lookup for the employer's own ATS URL before tailoring.
  - Timestamps ending in `T00:00:00Z` are date-only (cannot prove "< 24 h"). `countries=us` can still leak non-US roles; `foreign_only()` filters them while preserving raw US strings without state codes. `enrichment.company_size` is populated on only ~10% of rows.
- **Sequoia (`jobs.sequoiacap.com`, Consider):** `POST /api-boards/search-jobs` requires `csrfToken` + cookie (else 412). Free-text query keys are ignored; filter with `postedSince` (`P3D`), `locations`, `jobTypes`, `remoteOnly`. Indexes ~1 day late. Browser fallback (`sequoia_browser`) calls the API from inside the page (can stall ~10 s after load).
- **a16z (`jobs.a16z.com`, Next.js):** first 25 hits live in `self.__next_f` (`initialData`); `q` matches single words. Over-25 queries split by market/stage/state, or fall back to `a16z_browser` clicking "Show more jobs".
- **Simplify (`SimplifyJobs/New-Grad-Positions`, `dev` branch):** `.github/scripts/listings.json`. Uses custom location strings ("Remote in UK" would fool a naive regex, so `simplify()` parses them itself). Many rows are Workday/Oracle/iCIMS; `--jd` and `cli/board_jds.py` pull JDs from freehire/CXS/SmartRecruiters APIs.
- **YC (`www.ycombinator.com/jobs`):** Inertia `data-page` JSON (`props.jobPostings`, `props.job.description`, JSON-LD `datePosted`). `?page=2` repeats page 1 without login, so `vc_boards.py` unions the public role/city pages.
