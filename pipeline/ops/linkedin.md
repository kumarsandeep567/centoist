# LinkedIn notes: search, Easy Apply and outreach (consent required)
Read this before anything on `linkedin.com`. Parent agent only, one step at a time.

## LinkedIn

> [!WARNING]
> **Consent gate:** LinkedIn's terms forbid automated access, and the account can be restricted or banned. `toolkit/profile.py` (`linkedin_consent()`) blocks `run/li.py`, `run/ea.py`, and `run/li_msg.py` until explicit user consent (`granted: true`, `date`, `words`) is recorded in `profile/consents.json`. Run LinkedIn scripts serially from the **parent agent only**.

- **Tools:** `toolkit/run/li.py` (`search`, `jds`), `toolkit/run/ea.py` (`open`, `walk`, `page`, `submit`, `status`), `toolkit/run/li_msg.py` (`profile`, `compose`, `send`, `thread`), `toolkit/linkedin.py` (`search_cards`, `fetch_jds`, `known_ids`, `apply_url`, `premium_applicants`, `ea_alive`, `ea_open`, `ea_page`, `ea_resume`, `ea_walk`, `ea_submit`, `ea_click`, `ea_upload`, `radio_q`, `radio_aria`, `sel_q`, `text_lab`, `edit_edu`), `toolkit/cli/li_prefilter.py`, `toolkit/cli/applicants.py`.

### Search and JD fetching
- `/jobs/search/?...` redirects to `/jobs/search-results/?...` and **drops `sortBy=DD`**. `window="r3600"` does not strictly limit to 1 hour (treats results as newest-first up to ~24 h); filter by card age.
- **Boolean `OR`/`NOT` operators are not honoured:** search is semantic/personalized; stick to plain queries + `cli/li_prefilter.py`.
- Job cards are `div[role=button][componentkey^="job-card-component-ref-"]` (scroll the scrollable ancestor to load ~25 cards). Only the selected card has `a[href*="/jobs/view/"]`. External Apply is a `linkedin.com/safety/go/?url=` redirect (decode `url`).
- **JD selector fallback:** `fetch_jds` clicks "… more" under "About the job" and walks up until 200+ chars. If `fetch_jds` prints length 0, stop and fix the selector (runs are resumable).
- **Reposts & guest fallback:** search cards say "Posted N ago" even for reposts; only the job page header (`jds.json` `head`) reveals "Reposted N ago" and applicant counts. Signed-out tabs fall back to the guest layout (`guest=True`; re-fetch apply links after sign-in).
- **Long fetches & failed IDs:** logged-in pages take 14-25 s each; run 20+ fetches in the background and re-run on failed IDs (`KEEP=`). If the shell is reaped for low memory, the daemon may keep running the script and finish writing `jds.json` minutes later; check `jds.json` mtime before using the LinkedIn tab for Easy Apply.
- **Open/closed check without browser:** `linkedin.com/jobs-guest/jobs/api/jobPosting/<id>` (requires LinkedIn consent via `profile.linkedin_consent()`, space 5-10 s) shows "No longer accepting applications" / "Not currently accepting applications" and applicant count.

### Easy Apply
- **Steps:** `ea_alive(ids)` first, then `STEP=open JID=<id> JOB=<file>` (opens job's own tab `linkedin.com/jobs/view/<id>`, uploads the track/tailored PDF, walks known fields), then `STEP=page` / `STEP=walk` (`EXTRA='[[full question, radio|text|select, answer]]'`), then `STEP=submit` (requires a gate pass unless `FORCE=1`; `ea_submit` verifies the review state, or single-page submit state, and the expected resume filename, and unticks Follow; verify review email and city manually before submitting). Pass `JID=` on every step when multiple Easy Apply tabs exist.
- **Gotchas:**
  - **Clicking Easy Apply:** `click_at_xy` does nothing; JS `.click()` works. Saved drafts show "Continue" instead of Easy Apply (`ea_open` handles both, printing `RESUMED DRAFT`). Dismissing, then Save, keeps answers but **drops uploaded files** and keeps an old Contact-info email.
  - **Modal & regenerating IDs:** modal is not `role=dialog` (anchor on `Apply to <Company>`, climb until parent contains "Skip to search"). **Input IDs regenerate after every click**: never cache IDs; re-read before each action.
  - **Contact email & city persistence:** Contact-info email is a dropdown limited to verified emails on the LinkedIn account; verify it on Review. **Location (city) persists from the previous Easy Apply**; check it on every Review page and reset to the profile city if needed (`click_at_xy`, select, Backspace, `type_text`, wait ~3 s, click exact `[role=option]`).
  - **Pre-selected stale resume:** Easy Apply always pre-selects the last uploaded PDF (and same-named variants look identical). Always upload explicitly (`ea_resume` / `RESUME=<abs path>`) and verify `uploads.jsonl` and the Review filename.
  - **Single-page vs ATS-backed (7-8 page) forms:** single-page forms skip Review (`ea_submit` accepts Submit as the only forward button; Phone may start blank). ATS-backed forms (Workday/SmartRecruiters inside LinkedIn) add Country/Postal/Phone country code (match `"United States of America (+1)"` exactly, not prefix) and Education entries imported with "N/A" Degree/Field (`edit_edu`, click Save). On 8-page review screens `gate.py` reads few answers; log earlier pages with `cli/answers_sent.py --add`.
  - **Upload & control quirks:** Resume has no file input until clicked (`upload_via_chooser`). Radio variants include `div[role=radio]` (`radio_q`), `<fieldset>` without inline question text, and plain `input[type=radio aria-label=...]` with sibling `<p>` (`radio_aria`). Native `<select>`s accept HTMLSelectElement value setter + `change`. Numeric boxes reject `"10+"` or formatted currency like `"$85,000"`; enter digits only. Optional "Summary" textareas are essays (set via native setter on `window.__dlg`).
  - **Submission failures & verification:** if `ea_submit` says `CONFIRM NOT FOUND`, read `[role=alert], .artdeco-toast-item` for any error banner and stop rather than looping; refreshing often clears transient errors. Ignore success toasts in `role=alert`. Untick "Follow <Company>" on Review (`ea_submit` does this). Before `set_status.py submitted`, verify the tab URL's `/jobs/view/<id>` matches the job file's ID.

### Outreach / InMail (`run/li_msg.py`)
- Requires user approval for message text; `toolkit/outreach.py` enforces a 5/day cap, recipient dedup, and non-employer blocks.
- **InMail locks the thread** until the recipient replies; always pass `ATTACH=<tailored PDF>` on the first message.
- If clicking Connect under "More" does nothing, navigate to its `<a href="/preload/custom-invite/?vanityName=...">` directly. Stop immediately on any limit/restriction alert.
