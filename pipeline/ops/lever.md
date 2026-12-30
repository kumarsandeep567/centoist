# Lever notes: hosted application pages
Read this before a form on `jobs.lever.co`.

## Lever

- **Recognize:** `jobs.lever.co/<company>/<id>` (form at `.../apply`).
- **Tools:** `toolkit/run/lever.py` (`open`, `fill`, `questions`, `set`, `send`), `toolkit/lever.py` (`lv_fill`, `lv_location`, `lv_questions`, `lv_file`, `lv_unset`, `lv_send`). Liveness API: `api.lever.co/v0/postings/<co>`.
- **Steps:**
  1. `STEP=open` (`SUB=` [`URL=`]): navigates to `/apply` and prints questions.
  2. `STEP=fill` (`SUB=` `RESUME=` or `TRACK=`): uploads resume (`input[name=resume]`), fills standard fields (`name`, `email`, `phone`, `org`, `urls[...]`), selects Location (`div.dropdown-location`), and prints `lv_unset()`.
  3. `STEP=set`: fills custom card questions (`cards[<uuid>][fieldN]`), selects, radios, and checkboxes. Attach extra card files (e.g., cover letter) with `lv_file(label_start, path)`.
  4. `STEP=send`: runs `toolkit/gate.py`, clicks `#btn-submit`, polls for `/thanks` ("Application submitted!").
- **Gotchas:**
  - Resume upload displays the filename in **UPPERCASE** (`FILENAME.PDF Success!`); use case-insensitive checks and verify `resumeStorageId` is populated.
  - `selectedLocation` initializes to `{"name":""}` (truthy); always select a `div.dropdown-location` suggestion.
  - `lv_questions()` truncates option lists to 10 and drops labels of 70+ chars; read long radio options directly from `input[type=radio]` values before answering.
  - `lv_unset()` can miss a blank custom radio (e.g., "completed by a person" attestations); rely on `toolkit/gate.py` rather than `lv_unset() == []` alone.
  - Invisible hCaptcha usually passes; `lv_send()` returns `captcha` if a challenge blocks Submit, and tolerates transient `document.body === null` errors while `/thanks` loads.
