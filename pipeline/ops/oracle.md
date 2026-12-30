# Oracle Cloud HCM notes: candidate experience sites
Read this before a posting or form on `*.fa.*.oraclecloud.com` (also reached through `ars2.equest.com`).

## Oracle Cloud HCM

- **Recognize:** `*.fa.*.oraclecloud.com/hcmUI/CandidateExperience/...` (sometimes reached via `ars2.equest.com` or an Eightfold "Apply Now" handoff).
- **Tools:** `toolkit/run/oracle.py` (`open`, `import`, `run`, `full`, `review`, `submit`, `code`), `toolkit/oracle.py` (`o_open`, `o_import`, `o_run`, `o_full`, `o_review`, `o_submit`, `o_code`, `o_scan`, `o_autofill`, `o_pill`, `o_radio`, `o_cx`, `o_cx_search`, `o_checks`, `o_address`, `o_history`, `o_fix_employers`, `o_fix_education`, `o_clear_degree_dates`, `o_skills`, `o_delete_skill`, `clear_combo`), `toolkit/cli/wd_alive.py`.
- **Steps:**
  1. Run `cli/wd_alive.py` first: queries `recruitingCEJobRequisitionDetails` (no auth) for liveness and `ExternalPostedEndDate` (postings can close in 2 days; prioritize soonest-closing).
  2. `STEP=open`: clicks Apply and enters email (leaving the honeypot empty). The user agrees to the recruitment terms/privacy checkbox (clicking its label opens a modal; press **AGREE**) and continues. Returning emails may trigger a 6-digit email verification code (`#pin-code-1..6`) here (`STEP=code CODE=...`).
  3. `STEP=import`: uploads the resume. On a second application for the same account, swap the resume **first** (REMOVE RESUME, then upload) because re-importing resets Country and Education.
  4. `STEP=run`: fills address, questions, and history fixes section by section, pausing on user items, unknown rows, or the final page.
  5. **Easy-apply wizard (`.../easy-apply`):** has no review page and no Submit button; entering the emailed code on the last step submits immediately. Before the code step, always run `STEP=full` (`o_full()`) to open the full multi-section form and inspect hidden imported defaults (Work Preferences, Diversity, Disability, opt-ins, timeline entries).
  6. `STEP=review`, then the user signs e-signature ("Full Name"), then `STEP=submit`. If it returns `code`, enter the user's emailed 6-digit code with `STEP=code CODE=...`. Confirmation is `.../my-profile` listing the job as "Under Consideration" / "Application Submitted".
- **Gotchas:**
  - **Sessions expire quickly** while waiting on the user; collect answers up front and fill in one pass.
  - **`cx-select` comboboxes** only search on real key presses (`press_key` character by character, wait ~2.5 s, click exact `[role=gridcell]` inside `#{aria-controls}`). A loose substring match picks wrong entries (e.g., "United States Minor Outlying Islands"). Clear a `cx-select` with its `button[aria-label^="Remove value"]`, not Backspace. State lists stay empty until Country is selected/re-picked.
  - **Phone input trap:** the "Phone Number" label can point to the country-code dropdown (`+1`); the actual digits go in `input[type=tel][aria-label="Phone Number"]`.
  - **Resume import quirks:** often blanks Country/Address (refill Country first so address inputs appear with new IDs), strips `https://` from URLs, drops repeated employer names in list view (`o_fix_employers` checks the edit form), leaves degrees as "Unnamed Major" (`o_fix_education`), and creates junk skill tiles (`article.apply-flow-profile-item-tile`; delete via `button.apply-flow-profile-item-tile__delete-icon`). Select a `.beautiful-timeline-item` first to reveal its `.beautiful-timeline-item__edit-icon`.
  - **Dynamic shifts:** answering a row can reveal follow-up questions and shift row indices (`o_autofill` re-finds by label). Re-running `o_run` overwrites manual per-job answers with generic rules unless a rule exists.
  - **Mixed controls:** Yes/No rows can mix `button.cx-select-pill-section` pills (watch for curly apostrophes like `Master’s`) and native radios (`label.apply-flow-input-radio`) on the same page. Hidden autosize `<textarea>` mirrors have no ID.
  - **Gate terms dialog:** on some tenants, the email-gate checkbox links to a background-check/drug-test/at-will disclaimer rather than a privacy notice. Inspect inspect the modal text; if it's a disclaimer, the user ticks it.
  - **Post-apply WOTC:** `my-profile` may offer a Tax Credit / WOTC form after Verify; never fill (asks for SSN, which is user-only).
