# Ashby notes: hosted boards and company embeds
Read this before a form on `jobs.ashbyhq.com` or a company page with `ashby_jid=`.

## Ashby

- **Recognize:** `jobs.ashbyhq.com/<board>/<id>/application` or company-hosted pages with `?ashby_jid=<id>` (open the `jobs.ashbyhq.com` URL directly unless the board is only rendered on the company domain).
- **Tools:** `toolkit/cli/form_prep.py` (public GraphQL API), `toolkit/cli/ashby_questions.py`, `toolkit/cli/ashby_limits.py`, `toolkit/run/ashby.py` (`fill`, `send`), `toolkit/ashby.py` (`open_app`, `ashby_autofill`, `ashby_extra`, `ashby_essays`, `education`, `ensure`, `ensure_date`, `resume`, `yesno`, `choose`, `combo`, `location`, `report`, `errors`, `send`), `toolkit/run/resume_swap.py`.
- **Steps:**
  1. Check `cli/ashby_limits.py` and `cli/form_prep.py` first (prints application-limit callouts and all non-auto questions).
  2. `STEP=fill` (`PLAN=` `KEY=<job id prefix>` [`RESUME=` `ESSAY=` `EXTRA=`]): opens a per-posting tab, fills profile, resume (`#_systemfield_resume`), rule answers, EEO, and essays, and hit-tests Submit.
  3. Inspect `report()` and any `errors()`.
  4. `STEP=send`: runs `toolkit/gate.py`, hit-tests Submit (note `elementFromPoint` hits the inner `<span>`, so check `h.closest('button')`), and confirms "Your application was successfully submitted".
- **Gotchas:**
  - **One tab per posting, not per host:** always pass `KEY=<job id prefix>` (`open_app` / `open_tab(..., sub="<job id prefix>")`). Using the bare host navigates an open/held form on another Ashby board away. Two roles on the same board share a board prefix; use the job ID prefix.
  - **Silent or unadvertised application caps:** some boards cap applications per window only at Submit, with no limit callout on the posting. On `no_confirmation`, read the page error before retrying; never blindly re-click or mark submitted.
  - **Closed boards still in the API:** `api.ashbyhq.com/posting-api/job-board/<board>` (needs a `User-Agent` header or returns 403) can still list postings whose `/application` page returns 404. `cli/stale.py alive` fetches the HTML page too. If a fill fails on every field (`Name: Name`, `Email: Email`), check if the page is 404.
  - **React state requirements:** JS native value setters look filled but fail Submit with "Missing entry for required field". Use real typing (`type_into` / `ensure`), real clicks on radio `<label>`s, and real clicks on `.ashby-application-form-input-yesno-option` buttons. If a Yes/No button looks active yet fails validation, click the other option, then the intended one, and resubmit.
  - **Controls & pickers:**
    - Comboboxes (Location, School, payroll location) often have no `type` attribute (`input:not([type=hidden]):not([type=radio]):not([type=checkbox])`). Use `combo(...)` / `location(...)`, not plain `ensure()`. Some Location comboboxes accept countries only ("United States"); `ashby_autofill` falls back automatically.
    - Date pickers (`input.ashby-application-form-input-date`, graduation date) are react-datepickers: use `ensure_date` (click, press keys `MM/DD/YYYY`, Enter, Tab/Escape).
    - Education History block: `education()` handles the school typeahead (match by domain/country when multiple campuses share a name) and native month/year selects.
    - Multi-select EEO checkboxes and custom checkbox fieldsets: if `choose()` reports `NO OPTION`, click the matching `<label>` inside the fieldset and verify `input.checked`.
    - Single-option acknowledgement radios can contain zero-width characters; match with `includes`, not `===`.
    - Some boards relabel `_systemfield_name` to "First Name" beside a custom "Last Name" input; `ashby_autofill` checks the label prefix.
    - Short-text `<input>` essay fields strip newlines; paste as a single space-joined paragraph.
    - SMS consent (`input[name=communicationConsent]`, no `id`) is always left for the user (never ticked by the agent).
  - **Resume replacement:** `resume()` skips if the displayed filename already matches; pass `force=True` (or use `run/resume_swap.py`) to overwrite a same-named file. Uploading to `#_systemfield_resume` does not trigger the top autofill banner.
  - **Custom-domain embeds:** if `jobs.ashbyhq.com/<board>/<id>/application` returns 404 while the company's own careers page renders an Ashby form, fill by input `name` (`_systemfield_name`, `_systemfield_email`, `_systemfield_resume`, question UUIDs, `survey:...:_systemfield_eeoc_*`).
  - **Tag cleanup:** if writing ad-hoc DOM selectors with `data-q`, clear previous tags first so queries never hit an earlier field.
