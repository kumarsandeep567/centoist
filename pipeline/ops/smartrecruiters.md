# SmartRecruiters notes: one-click application forms
Read this before a posting or form on `*.smartrecruiters.com`.

## SmartRecruiters

- **Recognize:** `jobs.smartrecruiters.com/oneclick-ui/company/<co>/publication/<uuid>` or API `api.smartrecruiters.com/v1/companies/<co>/postings/<id>`.
- **Tools:** `toolkit/run/sr.py` (`open`, `questions`, `answer`, `state`, `send`), `toolkit/smartrecruiters.py` (`sr_deep`, `sr_all`, `sr_profile`, `sr_city`, `sr_next`, `sr_questions`, `sr_select`, `sr_radio`, `sr_text`, `sr_submit`, `sr_definition`, `sr_gate_fold`), `toolkit/cli/ats_resolve.py`, `toolkit/cli/board_jds.py`, `toolkit/run/gate.py`.
- **Steps:**
  1. Always open the API's `applyUrl` (which redirects with `?dcr_ci=<Company>`); navigating directly to `/publication/<uuid>` without `dcr_ci` can throw "Exception occurred".
  2. `STEP=open`: fills profile + resume and sets City (`sr_city` tries city, then falls back to postal code for postal-only tenants).
  3. `STEP=questions`: advances to `/screening` and parses the JSON `definition` attribute of `sr-screening-questions-form` (much cleaner than scraping the DOM).
  4. `STEP=answer`: answers `spl-autocomplete` selects, `spl-radio` groups, and `spl-input` text boxes. Leave consent boxes, attestations, and "Name (Signature Field)" for the user.
  5. Run `toolkit/run/gate.py` (uses `SR_FORM_JS` + `sr_gate_fold` to inspect shadow DOM), then `STEP=send`. Even with `FORCE=1` the live gate runs and `GATE:`, `RESUME:` and `HOLD:` failures still block sending. Confirm `/success`.
- **Gotchas:**
  - **Nested shadow DOM (`spl-*`):** every control lives inside shadow roots; use the shared walker in `smartrecruiters.py` (`sr_deep` / `sr_all`); never add a duplicate walker. `Next` is an `spl-button`, not `<button>`.
  - **200-character limit on "text" screening questions:** type `text` renders as `<input maxlength=200>` even for essay-like prompts. Check `maxlength` via `sr_all("input,textarea")` before drafting essays.
  - **EEO shared UUIDs:** gender and ethnicity selects can share one question UUID; pass the full IDs (`..._gender`, `..._ethnicity`) to `sr_select`. Multi-select EEO values may read back blank in `STEP=answer` even when set; verify visually or in `gate.py`.
  - **Page-1 Experience / Education dialogs:** tenants that require manual Experience/Education rows open inline `spl-input` comboboxes (`ariarole=combobox`, `menu-<id>`). Typed text is discarded on Save unless you click the offered `spl-select-option`. Target visible copies only (hidden duplicate IDs exist). Dates (`spl-date-picker`) take `MM/YYYY`.
