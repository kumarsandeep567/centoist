# Greenhouse notes: hosted boards, embeds and short links
Read this before a form on `*.greenhouse.io`, `grnh.se` or a company page with `gh_jid=`.

## Greenhouse

- **Recognize:** `job-boards.greenhouse.io/<token>/jobs/<id>`, company-hosted embeds (`?gh_jid=<id>` or `job_board/js?for=<token>`), or `grnh.se/<code>` short links.
- **Tools:** `toolkit/cli/form_prep.py` (plans batches via public API `boards-api.greenhouse.io/v1/boards/{token}/jobs/{id}?questions=true`), `toolkit/cli/ats_resolve.py` (resolves `grnh.se`), `toolkit/cli/gh_questions.py`, `toolkit/run/greenhouse.py` (`fill`, `labels`, `extra`, `review`, `send`), `toolkit/greenhouse.py` (`gh_autofill`, `gh_fill`, `gh_resume`, `gh_consents`, `gh_values`, `gh_unset`, `gh_code`, `gh_send`, `gcombo`, `txt`, `click_radio`), `toolkit/run/resume_swap.py`.
- **Steps:**
  1. Resolve embed/short links to `https://job-boards.greenhouse.io/embed/job_app?for=<token>&token=<id>` (avoids redirects back to marketing pages).
  2. Run `cli/form_prep.py` across the batch to surface all `ask`, `confirm`, `essay`, and `consent` items without opening a browser.
  3. `STEP=fill` (`PLAN=` `JID=` [`RESUME=` `EXTRA=` `ESSAYS=` `JOB=`]): attaches resume (`#resume`), fills profile, employment/education, rule answers, EEOC, and demographic selects, and ticks the GDPR processing/retention boxes (`gh_consents()`) only with the `ats_terms` consent in `consents.json`.
  4. When the user edits a held tab, run `STEP=review` to read every answer back in full (including essays), then `STEP=send` with `SAVE=WORK/answers.json` to capture edited essays for `cli/essay_save.py`.
  5. Confirmation lands on `/confirmation` ("Thank you for applying.").
- **Gotchas:**
  - **React-select comboboxes:** require real clicks (`gcombo`); JS-only selection fails validation. Selected text lives in `[class*=single-value]` or `.select__multi-value`, not `input.value`. Filter options to visible `[class*=select__option]` because the phone country list (`iti`) stays in the DOM with `role=option`. Check `.select__multi-value` chips on multi-select race/ethnicity before adding an option so you don't add a duplicate.
  - **Hidden/conditional EEO & demographic fields:** `race` renders only after `hispanic_ethnicity` is set. Company-specific demographic questions use numeric DOM IDs (not `question_N`) and are omitted from the board API; `gh_fill` falls back to `label[for]` (`[dom]`). `demographic_data_consent_applies` in the API may have no rendered checkbox on the page; check the DOM before holding.
  - **Location (`candidate-location`)** and **Phone Country (`country`, option `United States +1`)** are standard fields outside the API questions. Always verify `candidate-location`'s displayed container text before `send`, since `gh_unset` can miss an empty react-select input.
  - **Replacing a resume on a held form:** `#resume` disappears once a file is attached. `gh_resume(path)` (or `run/resume_swap.py`) clicks `[aria-labelledby=upload-label-resume] button[aria-label="Remove file"]`, waits for `#resume` to return, and uploads. Check `form_diff` afterwards.
  - **Freeform dropdown follow-ups:** an option can reveal an `<id>-freeform` single-line `<input>` with a tight `maxLength` (e.g., 255 chars); check `maxLength` before drafting.
  - **Silent no-op Submit:** a Submit click can leave the form unchanged with no error. `gh_send` polls `/confirmation` (~24 s) and retries once; if it still fails, inspect `[id$=-error]` and `.select__control--error`.
  - **8-character email security code:** Submit may request an 8-char code into `#security-input-0..7`. Enter via `gh_code(code)` into empty boxes only (never retype into filled auto-advancing boxes) and verify the joined value equals the code before `gh_send`. Codes expire and there is no resend button; after expiry or two failed tries ("too many attempts"), close the tab, `STEP=fill` again, and `STEP=send` for a fresh code.
  - **User self-submit on held tab:** if a held tab looks empty after `back_forward`, check `history.forward()` for `/confirmation` before refilling.
