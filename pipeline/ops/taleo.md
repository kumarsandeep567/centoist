# Taleo notes: career sections
Read this before a posting or form on `*.taleo.net`.

## Taleo

- **Recognize:** `<tenant>.taleo.net/careersection/<section>/jobdetail.ftl?job=<id>` or `jobapply.ftl?job=<id>`.
- **Tools:** `toolkit/run/taleo.py` (`open`, `page`, `attach`, `mark`, `next`, `questions`, `answer`, `select`, `review`, `edit`, `clear`, `submit`), `toolkit/taleo.py` (`t_open`, `t_attach`, `t_mark_resume`, `t_questions`, `t_radio`, `ttext`, `tsel`, `t_review`, `t_edit`, `t_clear`, `t_submit`, `tpage`, `tnext`, `terrors`).
- **Steps:**
  1. `STEP=open SECTION=<careersection>` (required: the tenant's career section from its careers url; `t_open(url, section)`), then Apply, then privacy "I Accept" (only with the `ats_terms` consent; otherwise it stops there for the user), then login or "Apply as Guest" (`login-guestapply`, first application only; returning emails require an account password from the user).
  2. Profile Upload / Attachments (`resumeUploadRadio` + `[id$=ResumeUploadInputFile]` via `objectId`; or skip parse and attach on Attachments). On repeat applications, make sure the desired resume is actually ticked for this submission (`t_mark_resume`).
  3. Walk About You, Education & Experience, Job Profile Questions (`[id$=saveContinueCmdBottom]`).
  4. eSignature (`[id$=dv_cs_esignature_FullName]`): the user types their name directly (JS `.value` does not register; do not interact while the user types).
  5. `STEP=review`, then clear any browser-autofill leaks (`STEP=edit N=` + `STEP=clear SUFFIX=`), then `STEP=submit` (`[id$=ftf-submitCmdBottom]`). Confirmation: "Application complete. Thank you for your online job submission..."
- **Gotchas:**
  - **Browser autofill leaks:** Edge autofill frequently injects the account email into the Attachment Comments box, Certification Number/ID (`dv_cs_certification_numberId`), or search keyword boxes on Save/Attach even when they looked empty. Always check `STEP=review`'s LEAKS output and clear via the section Edit links (`[id$=page_N-genericPageSummary-editPageLink]`, which return straight to Review).
  - **Signed-in profiles carry stale answers** (e.g., old sponsorship answers or prior attachments), OR after a session reset carry **nothing**. Re-check every page and every sponsorship radio.
  - **Repeated IDs & cascades:** Education/Experience blocks share long element IDs; index `querySelectorAll('[id$=...]')[n]`. Country, State, and Metro selects cascade (wait ~2 s between changes). Prescreening radios match `/(^|-)3-qr/` + exact label text.
  - **Overwrite prompt:** attaching a resume with the same filename as an existing account file opens `[id$=YesOverwriteFileCommand]`; let the user decide before overwriting their stored file.
  - **Resume parse damage:** truncates employer names, sets wrong graduation months, strips `%` / `~` / parentheses from Achievements, and leaves "Current Job" unticked. Rewrite descriptions from the tailored `.md` (escape non-ASCII bullets as `\u2022` in piped scripts).
  - **Session error on Submit:** Taleo sometimes throws "Please exit the application and open a new session" even when Submit succeeded. Check `mysubmissions.ftl` ("Completed Submissions" / "New Application Received") before resubmitting.
  - **Hidden password modal:** some tenants keep a hidden "confirm with your password" `<input type=password>` in the DOM; always filter `type !== 'password'` in dumps.
  - **CC-305 Disability iframe:** some tenants embed Disability in a same-origin `document-html-viewer` iframe.
  - **Upload-log URL:** set the job file's `apply_url` to `jobapply.ftl?job=<id>` if the branded careers URL differs from the Taleo host, so `find_upload` matches it.
