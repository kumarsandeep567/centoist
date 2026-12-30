# Other ATS notes: every vendor without a file of its own, one heading each
Read only the heading for your host (`toolkit/cli/ops_for.py --show <url>` prints it). A vendor moves to its own file once its notes pass about 600 words.

## iCIMS

- **Recognize:** `careers-<company>.icims.com/jobs/<id>/...` or `external-<company>.icims.com/...`.
- **Tools:** `toolkit/icims.py` (`ic_center`, `ic_click`, `ic_sel`, `ic_text`), `toolkit/run/gate.py`.
- **Steps:**
  1. `.../job?mode=apply` opens a login/email gate inside a **same-origin iframe** (`?in_iframe=1`). Never navigate directly to the iframe URL (it nests another iframe).
  2. Gate (email + privacy checkbox + often hCaptcha + account password on Candidate Profile): the user completes consent, CAPTCHA, and passwords.
  3. Steps typically run: Candidate Profile (resume upload `#PortalProfileFields.Resume_File` via `DOM.setFileInputFiles(objectId=...)`, contact, address, history), Candidate/EEO/Portal Forms, Job Specific Questions, then Submit (`#cp_form_submit_i`, `#eeop_form_submit_i`, `#quesp_form_submit_i`).
  4. **There is no Review page**: Submit on the last questions step (even if a later "Assessments" step appears in the header) submits immediately and lands on `.../job?mode=submit_apply` ("Your application was submitted successfully."). Run `run/gate.py` before clicking that final Submit.
- **Gotchas:**
  - **Iframe coordinates:** work through `document.querySelector('iframe').contentDocument`. Always `scrollIntoView` **first**, then read both the iframe rect and the element rect, because scrolling shifts the iframe.
  - **Cross-origin sub-frames:** Candidate Forms / State Disclosures / VEVRAA self-ID steps often live in a cross-origin `<company>.icims.com/forms` frame that is not a separate CDP target. Reach it with `Page.getFrameTree`, then `Page.createIsolatedWorld(frameId)`, then `Runtime.evaluate(contextId=...)`; leave signature/background-check forms to the user.
  - **Dropdown variants:** `icimsdropdown-ajax="1"` selects have no `<option>`s until opened; real-click `#{id}_icimsDropdown`, then click the visible `li[role=option]` or `ul.dropdown-results li.dropdown-result` (don't match bare `li`, which hits the step bar). Paginated lists (State, School) load matches only after typing/setting `input.dropdown-search` with real key presses or `input` events. Selects without an `_icimsDropdown` anchor (`icimsdropdown-enabled=0`) are plain native `<select>`s (`.value` + `change`).
  - **Resume parse & profile:** uploading reloads the profile and pre-fills contact/history; check for duplicated school blocks (the Delete anchor may be 0-wide; call `.click()` in JS) and required End Dates on current jobs.
  - **Short session timeout (~10 min):** collect answers before reaching the questions page; re-login returns to step 1 with the profile saved.
  - **Pre-submit gate:** `gate.py` automatically picks the document (top or same-origin iframe) with the most form fields, and `logged_form_upload` matches iCIMS steps by host + `/jobs/<id>/`.

---

## JazzHR

- **Recognize:** `<co>.applytojob.com/apply/<token>`.
- **Tools:** `toolkit/run/jazzhr.py` (`dump`, `fill`, `resume`, `submit`), `toolkit/jazzhr.py` (`jz_fields`, `jz_status`, `jz_resume`, `jz_fill`, `jz_submit`, `jz_dates`).
- **Steps:**
  1. Open the form in a posting-specific tab (`open_tab(url, sub="<token>")`); `run/jazzhr.py` refuses to attach to a different posting's tab when `JOB=` is passed.
  2. `STEP=fill` (`JOB=` `RESUME=<abs PDF>`): clicks `#resumator-choose-upload`, attaches the resume, fills contact/selects/dates, and holds essays and signatures (`eeoc_disability_signature`) for the user.
  3. Paste approved essays via native textarea setter + `input`/`change`, read back, and release any hold (`cli/release_hold.py`).
  4. User solves the visible reCAPTCHA ("Human Check") and signs any disability signature box.
  5. `STEP=submit`: reruns `gate.py`, verifies CAPTCHA and resume, submits, and confirms `/apply/confirm/<token>` ("Your application has been received."). Close the tab immediately after confirmation.
- **Gotchas:**
  - **Resume widget quirk:** `#resumator-resume-value` sits inside a hidden wrapper (`#resumator-resume-upload-wrapper.none`). Always click `#resumator-choose-upload` ("Attach resume") **before** uploading; otherwise the file looks set but Submit bounces. Even when properly attached, JazzHR shows no filename next to the button; tell the user it is attached so they don't re-pick it.
  - **Date pickers (`resumator-datepicker`, `hasDatepicker`):** jQuery UI datepickers (usually `yy-mm-dd`). Typing free text ("As soon as possible") or `MM/DD/YYYY` silently bounces Submit with "Please fix the highlighted errors" and nothing highlighted, and the reload **clears the file input**. Always read `datepicker("option","dateFormat")` and set via `set_date` / `jQuery(sel).datepicker("setDate", ...)`. Use `STEP=resume` to re-attach after any bounce.
  - **Numeric salary fields:** some "desired salary range" inputs reject formatted text ("Your answer must be a number"); type a bare number.

---

## Jobvite and Talemetry

### Jobvite (`jobs.jobvite.com`)
- **Recognize:** `jobs.jobvite.com/<co>/job/<id>/apply`.
- **Tools:** `toolkit/run/jobvite.py` (`dump`, `fill`, `next`, `submit`), `toolkit/jobvite.py` (`jv_fields`, `jv_status`, `jv_page`, `jv_resume`, `jv_fill`, `jv_log_page`, `jv_next`, `jv_submit`).
- **Steps:**
  1. `STEP=fill` (`JOB=` `RESUME=`): page 1 attaches resume and fills contact, address (Country before State), salary, and sponsorship.
  2. `STEP=next`: runs `gate.py` on page 1, records page 1 answers to the local answers log (page 2's gate cannot see page 1), and advances to page 2.
  3. `STEP=fill` on page 2: fills EEO and non-signature fields (any field labelled "signature" is left for the user).
  4. `STEP=submit`: reruns `gate.py` on page 2, verifies CAPTCHA, submits, and prints confirmation.
- **Gotchas:** Pass `JOB=` so `attach_for_job` binds strictly to that posting's tab ID.

### Jobvite Talemetry (`apply.talemetry.com`)
- **Recognize:** careers page "Apply Now" triggers `javascript: CareerSite.Apply.launchApplicantJob(...)`, loading an `apply.talemetry.com/application/<uuid>` iframe.
- **Tools:** `toolkit/run/talemetry.py` (`launch`, `dump`, `fill`, `click`, `upload`, `next`, `submit`), `toolkit/talemetry.py` (`tm_launch`, `tm_step`, `tm_fields`, `tm_text`, `tm_select`, `tm_set`, `tm_click`, `tm_next`, `tm_submit`).
- **Steps:**
  1. Run `STEP=launch SUB=<posting> JOB=<file>` to open the Talemetry iframe in its own tab and save `form_url`.
  2. Walk steps (privacy `I ACCEPT`, contact, resume upload via `STEP=upload`, personal info, work/education review, job questions, optional documents/EEO).
  3. **Run `run/gate.py` before the final step's NEXT or SUBMIT.**
- **Gotchas:**
  - **Last step's NEXT can be Submit:** on some 8-step forms ("STEP 8 OF 8"), there is no SUBMIT button: clicking NEXT submits immediately. Treat NEXT on the final step as Submit and run the gate first.
  - **MUI native selects & raw click:** HTMLSelectElement value setter works on selects, but **NEXT requires `raw_click`** (`click_expr` silently stays on the step).
  - **Confirmation is a blank page:** after Submit, the screen goes blank with no thank-you text. Reloading the URL shows "The requested application has already been completed." (`tm_submit` checks this).
  - **Parser fixes:** check parsed schools/dates on the Work & Education step (`STEP=click CLICK=EDIT IDX=N`). Self-ID selects need exact full option text, and a second "Your Name" box is a user signature.

---

## Paycom

- **Recognize:** `paycomonline.net/v4/ats/web.php/portal/<PORTAL>/...`.
- **Tools:** `toolkit/run/paycom.py` (`page`, `screen`, `resume`, `close`, `history`, `set`, `qselect`, `values`, `wotc`, `applied`), `toolkit/paycom.py` (`pc_set`, `pc_select`, `pc_fix_personal`, `pc_screen`, `pc_qradio`, `pc_qselect`, `pc_resume`, `pc_close_start`, `pc_history`, `pc_wotc_state`, `pc_values`, `pc_applied`).
- **Steps:**
  1. Attach by `<PORTAL>` ID. "Apply" opens "Getting You Started" (name, email x2, phone, required SMS Yes/No, Privacy Policy `uiLib` checkbox that ignores scripted clicks; the user completes this and clicks Continue).
  2. Knockout screening page: `STEP=screen` (radios by group index in page order; IDs regenerate after every click).
  3. Main single-page form: `STEP=resume` (`AUTOFILL=0` avoids autofill corruption, then `STEP=history` fills education/employment from `profile/form-answers.json`; with `AUTOFILL=1`, run `pc_fix_personal()` right after because autofill overwrites middle name, address, and dates).
  4. `STEP=set` / `STEP=qselect` for remaining fields and dropdown questions. User handles supervisor names, required professional references, unticking WOTC (`STEP=wotc`), and Authorization e-signature.
  5. Confirmation (`STEP=applied`): either "Application Submitted!" or Candidate Home showing "Roles you have applied to ... Applied <date>".
- **Gotchas:**
  - **Finish in one sitting:** "Getting You Started" creates a candidate record; if the session expires, restarting says "email address already registered" and forces a user sign-in.
  - **Use `pc_set` (native setter by ID):** normal typing does not stick on Paycom inputs.
  - **Stuck upload modals:** "New Resume/CV Uploaded" and "Start Application" dialogs stay open behind plain JS clicks and silently block every subsequent click (`Add Employer` does nothing). Use `STEP=close` (`pc_close_start` raw-clicks them).
  - **Pre-ticked WOTC checkbox:** "I would like to complete this questionnaire" can arrive pre-ticked and ignores scripted clicks; flag for the user to untick.
  - **Header salary typos:** verify header pay figures against the JD body before computing the target salary.

---

## Paylocity

- **Recognize:** `recruiting.paylocity.com/Recruiting/Jobs/Apply/<id>`.
- **Tools:** `toolkit/paylocity.py` (`py_resume`, `py_address`, `py_pick`, `py_listbox`, `py_text`, `py_heard`, `py_radio`, `py_next`, `py_send`, `py_fix_education`, `py_date_keys`, `py_city_refix`).
- **Steps:**
  1. No account required; usually 4 steps (Application, EEO, Optional Identity / References, Review + Work Auth + Acknowledgement, then Submit, which lands on `/Jobs/Success/<id>`).
  2. Upload resume (`#btn-resume`); inspect parsed work history and education carefully (`py_fix_education()`).
  3. Fill address (`py_address()`), custom dropdowns (`py_listbox`), radios (`py_radio`), and date fields (`py_date_keys`). User handles required SMS opt-in, required references (if a References step asks for phone numbers), and final acknowledgement checkbox.
- **Gotchas:**
  - **Silent bounce to step 1 on Submit:** inspect `window.publicApplyStore.getState().validationContext` for `"valid":false` entries. An invalid `info.jobId` means the posting closed (`Jobs/Details/<id>` redirects to `Jobs/JobNotFound`). Check that before asking the user to touch a long-open tab.
  - **Parser disasters:** can split every bullet into a separate work-history row, drop all company names, set every "Degree Obtained" to "Other", overwrite a school's Country with the wrong value, or invent graduation dates. Delete extra rows highest-index-first (no confirm dialog) and re-check "Currently Working Here" because re-indexing can leave it ticked on past jobs. Refill Responsibilities via native setter + `input`/`change`. To re-upload a resume without re-parsing, untick `#useAttachedResumeToFillOutApplication` first.
  - **Country/State & USPS address traps:** State dropdowns vary by tenant; some use full names in react-select (type full name, Enter, Tab, verify wrapper `innerText`), others use **two-letter state codes** (e.g., `CA`) where you must click the leaf inside `#<id>-dropdown-list-container` (Enter alone resets on Next). USPS street autocomplete can rewrite City/ZIP and change Address 2 into a picker (`py_city_refix()`). Edge autofill can also overwrite typed addresses; set address boxes via native setter + `input`/`change`/`blur` and read back.
  - **Native date inputs (`info.dateAvailableToStart`):** `insertText` and native setters fail; click and press each digit key (`py_date_keys`).
  - **LinkedIn URL:** must be full `https://www.linkedin.com/in/...` or Next Step refuses.
  - **Yes/No comboboxes:** `div[role=combobox][data-for]` with options in `#<id>__listbox li` (`py_listbox`).
  - **Review page & gate:** Review renders earlier answers as plain text; log earlier pages with `cli/answers_sent.py --add` if the gate reads only 1 answer.
  - **Short saved JDs:** board rows for Paylocity roles can omit eligibility or clearance blocks; check the live posting before tailoring.

---

## ADP

### ADP myjobs (`myjobs.adp.com/<company>/cx/...`)
- **Recognize:** `myjobs.adp.com/...` with `sdf-*` web components and shadow DOM.
- **Tools:** `toolkit/run/adp.py` (`page`, `resume`, `expand`, `fill`, `click`, `wotc`), `toolkit/adp.py` (`sdf_click`, `sdf_type`, `sdf_select_open`, `sdf_pick`, `adp_groups`, `adp_expand`, `adp_text`, `adp_pick`, `adp_shows`, `adp_click`, `adp_resume`, `wotc_opt_out`).
- **Steps:**
  1. Candidate sign-in required (`/auth`, where the user signs in).
  2. Upload resume (`STEP=resume`): opens modal with `#Select_a_file` inside `SDF-FILE-UPLOADER` shadow root (file chooser interception does not fire; `adp_resume` walks shadow roots for `objectId`, calls `DOM.setFileInputFiles`, and clicks **Save**).
  3. Walk Select Source, Preliminary Questions (conditional; re-read after each Next), and Application Form accordions (`STEP=expand` opens one collapsed entry at a time; fields are `adp-form-group[data-name]`).
  4. User completes E-Signature consent / legal name / Accept.
- **Gotchas:**
  - **E-Sign Next can be the FINAL Submit** (no Review page on some tenants). Show the consent text and get explicit user approval before advancing.
  - **Virtualized selects (`sdf-select-simple`):** render only ~20 options; click the "Filter..." box, type a prefix, then click (`adp_pick` retries once if Country misses).
  - **Resume parse merges roles:** check Employment and Education accordions; the parser merges consecutive roles at the same company and leaves Type (Current/Previous), Country, State, Major, and Graduated blank.
  - **Confirmation:** "Application Submitted! You can download any related documents in your Candidate Profile."

### ADP WOTC (`tcs.adp.com/txcs-ui/taxcredits/...`)
- **Recognize:** third-party redirect from ClearCompany, Workday ("Take Assessment"), or other ATSs for Work Opportunity Tax Credit.
- **Tools:** `run/adp.py STEP=wotc` (`wotc_opt_out()`).
- **Gotchas:** Even clicking **Opt Out** + confirm still leaves personal/SSN/age-under-40 fields on the opt-out screen. Stop at the first personal field and hand it to the user (never enter SSN or placeholder digits).

---

## Phenom

- **Recognize:** `<co>.phenompro.com/.../apply?jobSeqNo=...` or branded careers sites using `a[data-ph-at-id=apply-link]` and `step=N&stepname=...`.
- **Tools:** `toolkit/phenom.py` (`ph_dump`, `ph_sel`, `ph_click`, `ph_next`).
- **Steps:**
  1. Use `ph_apply(url, job)` with the posting's full apply link and job file to open the form and save `form_url`. If the job page renders slowly, use the full URL for `/apply?jobSeqNo=<seq>&step=1&stepname=personalInformation` (some tenants require sign-in or a 6-digit email OTP into six auto-advancing `N-otp` inputs; reject `#onetrust-reject-all-handler` first if it covers the email box).
  2. **Stub dialogs before uploading** (`stub_dialogs()`): resume upload fires a native `alert("You have Uploaded Resume Successfully.")`.
  3. Walk My Information, My Experience, Application Questions, Voluntary Disclosures, and Review (`stepname=summary`). Confirmation: `applythankyou?status=success` (or `offline-success`).
- **Gotchas:**
  - **Pending `alert()` freezes the daemon:** if the upload alert was not stubbed, accept it immediately with `cdp("Page.handleJavaScriptDialog", accept=True)`; otherwise `page_info()` returns only `{'dialog': ...}` across every tab in the daemon.
  - **Aurelia vs React tenants:** on Aurelia tenants, `ph_sel` (`.value` + `input`/`change`) sticks. On React tenants, native setters change the DOM without updating React state (dependent selects like Region stay disabled, and `type=date` / skills textareas revert); invoke the element's `__reactEventHandlers$*.onChange({target: e, currentTarget: e, persist(){}})` after the native setter.
  - **Slow step transitions and Submit.** Wait about 10 seconds for the DOM to catch up with `step=`. After a live gate pass and the required approval, use `ph_click("^Submit$")`. Before any retry, check for an `applySubmit` request to avoid submitting twice. If the guarded helper cannot reach the control, leave the final click to the user.
  - **Review is read-only text** (and sometimes omits job questions/EEO), so `gate.py` reads 0 answers. Read answers back before each Next and verify the Review summary manually.
  - **Widgets & parse:** `react-datepicker` may ignore typing (use `.react-datepicker__year-select` / `__month-select` + day `aria-label`, or click `[class*=year-text]` for year pickers). `react-bootstrap-typeahead` multi-values use `.rbt-menu.show a.dropdown-item`. Check pre-ticked email/SMS marketing opt-ins and untick them; replace fragmented parsed skills textareas with clean resume skills lines. Some visa-type text boxes reject hyphens; strip `-` if validation rejects the value.

---

## Rippling

- **Recognize:** `ats.rippling.com/<board>/jobs/<uuid>` (open/closed API: `api.rippling.com/platform/api/ats/v1/board/<board>/jobs`).
- **Tools:** `toolkit/rippling.py` (`rp_open`, `rp_resume`, `rp_location`, `rp_questions`, `rp_select`, `rp_text`, `rp_race`, `rp_unset`, `rp_apply`).
- **Steps:**
  1. `rp_open(board, uuid)`, then `rp_resume(path)`, then `rp_location()` (must click `li[role=option]` so `input-externalPlaceId` is set).
  2. Dump `rp_questions()` **before** answering (once answered, the container's first line becomes the selected value, obscuring the question label).
  3. Fill selects (`rp_select`), text (`rp_text`), race (`rp_race`: the third `input-select-search-input`), and essays. User handles SMS opt-in and Terms of Service agreement.
  4. `rp_apply()`, then confirmation: `step=confirmation`, "You have successfully applied to <title>".
- **Gotchas:**
  - **Spinning Apply button = hidden CAPTCHA:** if clicking Apply spins without confirming, do **not** re-click. Hold for the user to solve the CAPTCHA in the open tab; it submits automatically on solve.
  - **Required radio groups without `aria-required`:** `rp_unset()` can return empty while a required SMS radio blocks Submit (`rp_apply()` now reports `"This field is required"`). Radio `data-value` can be `true`/`false` instead of Yes/No; match by `innerText`. Some tenants put SMS labels two parents up, or use custom 0-width checkboxes (`name^=customQuestions.`) where you must click the `<label>`.
  - **Bundled citizenship/sponsorship options:** read full option text before picking (e.g., "No - I am a US Citizen or Permanent Resident"). Rippling selects have no clear button; reload the page to discard a wrong pick.
  - **Replacing a resume on a held form:** the visible "remove" text is screen-reader-only; click `[data-testid=chip] [role=button][aria-labelledby*="-prefix"]`, then upload into the first `input[type=file]` (the second is cover letter). `input.files.length` stays 0; verify via "File <name> uploaded successfully" and `uploads.jsonl`.
  - **Long essays:** `fill_input` drops newlines and takes minutes; use the native `HTMLTextAreaElement.prototype.value` setter + `input`/`change` and verify `t.value === text`.
  - **Liveness false positive:** the HTML embeds "404 / expired" i18n strings on live pages; always check the JSON board API, not HTML text.
  - **Randomized field names:** some forms assign random `name` attributes that confuse `gate.py`'s label pairing; verify manually and get user approval for `FORCE=1` if values are correct.

---

## Avature

- **Recognize:** `<tenant>.avature.net/...` or branded enterprise portals with `ApplicationMethods`, `Register`, `EEOQuestions`, `select2Container<id>`, and `methodButton--file`.
- **Tools:** `toolkit/avature.py` (`av_dump`, `av_sel`, `av_txt`, `av_month`, `av_select2`, `av_choice`, `av_checked`, `av_add_row`, `av_remove_skills`).
- **Steps:**
  1. Often register-and-apply: upload resume on `ApplicationMethods` ("From Device" / `#methodButton--file` to reveal Continue; `#resumeFile`), skip "Join our Talent Network" marketing ("No thanks, continue to apply"), then complete Register (user enters passwords), Questions / EEO, Summary, and Submit (`/Success` or `JobSuccess`).
  2. Inspect parsed work/education/skills carefully (`av_remove_skills`, `av_add_row`).
- **Gotchas:**
  - **Hidden twin inputs on radios/checkboxes:** Avature places a `type=hidden` input with the same `name` **before** the real control, so `querySelector('input[name=X]')` clicks/reads the wrong element. Always filter `type !== 'hidden'` and click `label[for]` (`av_choice`, `av_checked`).
  - **Fuzzy `select2` dropdowns:** AJAX `select2` boxes have no jQuery `.select2()` API; raw-click `.select2Container<id>`, type, and click `.select2-results__option`. Fuzzy search can match bizarre options (e.g., "USD" to "Binance USD"); verify exact option text. If an employer isn't in the list, pick "Other" and fill the text box.
  - **Failed Continue clears file inputs:** if validation fails on a page that carries a Resume/CV field, the reload clears it; re-attach before clicking Continue again.
  - **Session expiry** preserves page 1 (Register) but resets page 2 (Questions).
  - **Email & gate quirks:** some tenants reject certain email domains; use the profile email. When resume upload happens on step 1, `gate.py`'s "no resume attached" on the final page is a known false alarm; verify `uploads.jsonl`.

---

## Eightfold

- **Recognize:** `<tenant>.eightfold.ai/...` or enterprise career sites using `/careers/apply?pid=<id>` and `/api/pcsx/...` (note: some Eightfold job pages hand off "Apply Now" to Oracle HCM).
- **Tools:** `toolkit/eightfold.py` (`ef_location`, `ef_all_locations`, `ef_pick`, `ef_kb_pick`, `ef_txt`, `ef_check`, `ef_state`, `ef_api`, `ef_search`, `ef_applied`).
- **Steps:**
  1. Account portals: user signs in and bootstraps profile from resume. Check `position_details` (`positionUserActions.applyAction.status === 'allowed'`, not `log_in`) **before** uploading or filling.
  2. Select all relevant locations (`ef_all_locations`: location is a toggle multiselect that gates the work-authorization section).
  3. Fill comboboxes and text inputs; user ticks certification/code-of-conduct/arbitration boxes.
  4. Submit and confirm via `/careers/apply/success` or `ef_applied(pid)` (success redirect can take 8+ s).
- **Gotchas:**
  - **Silent Submit failure = expired session, not CAPTCHA:** a page header can still show the user's initials while `POST /api/application/v2/submit` returns `401` (or upload returns `400`). Hook `fetch`/XHR or check `position_details` (`status: log_in`) before blaming CAPTCHA. After user re-signs in on `/candidate/login`, reopen `/careers/apply?pid=...`; the autosaved draft restores answers, but privacy/acknowledgement checkboxes reset on reload. Sessions also do not always propagate to newly opened tabs.
  - **Resume upload resets fields:** selecting or uploading a new resume ("Upload new" via `upload_via_chooser`; setting the bare file input alone can fail) re-parses the profile and clears address, country, work authorization, and job-specific radios. Always upload first and re-read the entire form after any resume swap. On no-account Eightfold portals, a hidden privacy "I Agree" dialog gates the file picker; intercept the chooser and let the user click Select file, then I Agree.
  - **Combobox clicks:** options only register on raw CDP `mousePressed`/`mouseReleased` on the option `<button>` (`ef_pick`). IDs `input-NN` regenerate. If `ef_pick` misses (or `ef_kb_pick` matches a shared `aria-labelledby` prefix on another field), target by input ID or focus the combobox and use `ArrowDown` (`aria-activedescendant`) + `Enter`.
  - **PCSX JSON endpoints:** on signed-in portals, run multi-request `fetch(..., {credentials:'include'})` loops asynchronously into `window.__x` and poll, because `js()` times out after 5 s.
  - **Gate false alarm:** when the attached resume renders as a text input, `gate.py`'s `RESUME FAIL` is a false alarm; verify the picker text and `uploads.jsonl`.

---

## Dayforce

- **Recognize:** `jobs.dayforcehcm.com/en-US/<co>/CANDIDATEPORTAL/jobs/<id>`.
- **Tools:** `toolkit/dayforce.py` (`df_put`, `df_sel`, `df_value`, `df_text`, `df_date`, `df_errors`, `df_update_all`, `df_q_text`, `df_q_radio`, `df_next`).
- **Steps:**
  1. Apply, then "Apply without an Account", then a privacy modal ("I agree to the Privacy Statement" + Save).
  2. "Import Resume" parses jobs and degrees well; save edited history cards with `df_update_all()`.
  3. Walk Candidate Info, Questionnaire, and Submit (user ticks Candidate Acknowledgement and solves the **reCAPTCHA image challenge** triggered by Submit). Confirmation: `/apply/success` with confirmation number.
- **Gotchas:**
  - **Ant Design (`antd`) selects:** clicking `.ant-select-item-option` often misses; open the input, type, and press **Enter** (`df_sel`).
  - **Phone dialing code:** set `rc_select_N` to `+1 United States of America` or the phone fails validation.
  - **Conditional source details:** selecting "Job Board" makes "Additional Details" required.

---

## SAP SuccessFactors

- **Recognize:** `career<N>.successfactors.com` / `.eu`, `career<N>.sapsf.com`, `career-hcm<N>.ns2cloud.com`, often fronted by `jobs2web` (`/talentcommunity/apply/<id>`).
- **Tools:** `toolkit/successfactors.py` (`sf_register_basics`, `sf_open_apply`, `sf_swap_resume`, `sf_fill_dropdowns`, `sf_job_questions`, `sf_unset`, `sf_pick`, `sf_date`, `sf_radio`, `sf_radio_questions`).
- **Steps:**
  1. Candidate account required (user creates/signs in; `sf_register_basics` fills non-password fields). Always enter via the posting's "Apply now" dropdown, then "Apply Now" (`sf_open_apply`) while signed in; direct `talentcommunity/apply/<id>` links often bounce to the homepage when signed out.
  2. Click "Expand all sections" (`#NN:_expandAllSections`, the number varies by tenant), then **upload/swap the resume FIRST** (`sf_swap_resume`); on `career4` tenants, uploading parses history and re-renders the entire form with new IDs, wiping earlier answers and revealing job-specific questions.
  3. Fill dropdowns (`sf_fill_dropdowns`, `sf_pick`), dates (`sf_date`), radios (`sf_radio`), and history fixes. User handles at-will / background / drug / gender-consent / SMS / Typed Signature boxes and clicks Apply.
- **Gotchas:**
  - **Tenant version differences (`career4` vs `career5` vs `career8`):**
    - On `career8` and some `career4` tenants, Apply and Save are spans. After a live gate pass and the required approval, use a guarded helper or send runner. If it cannot reach the control, leave the final click to the user.
    - Required text boxes (`NN:_txtFld`) may lack `aria-label`; match via `label[for]`.
  - **Profile carries the previous resume:** on repeat applications, the form pre-attaches the account's last resume; always call `sf_swap_resume` and verify the displayed filename.
  - **Paginated / lazy picklists:** Fiori comboboxes (`NN:_input`, then `li.globalMenuItem`) sometimes fail to open (retry up to 3x) and show ~200 items without infinite-scrolling further; use `sf_pick(id, text)` to type the filter key-by-key. Regional school lists may require picking "Other" + free text. Employment Country may say "USA" while Profile Country says "United States".
  - **UI5 shadow-DOM dates (`#NN:_datepicker`):** click, Ctrl+A, type `MM/DD/YYYY`, then press `Enter`/`Tab` (`sf_date`) or the date clears on Save.
  - **Parse quirks:** often marks every parsed job "Present Employer: Yes"; fix past rows to No. Check majors when the list lacks an exact match.
  - **Confirmation variants:** either "Your application has been sent. Thank you!" / "We have successfully received your application." on the same URL, OR a redirect back to Candidate Profile with no thank-you page; expand "Jobs Applied (N)" to verify the role is listed.

---

## Workable

- **Recognize:** `apply.workable.com/<co>/j/<shortcode>/apply/`.
- **Submit hold:** the short link `apply.workable.com/j/<shortcode>` is a global posting ID, so a job file with that `url` approves on the company form without `form_url:`; another shortcode, or a company that differs from one the job file names, is refused.
- **Tools:** `toolkit/cli/workable_form.py` (no-browser form API `apply.workable.com/api/v1/jobs/<shortcode>/form`; check during triage for required cover letters/essays and 404s), `toolkit/workable.py` (`wk_profile`, `wk_clear_optional_address`, `wk_text`, `wk_essays`, `wk_yes`, `wk_state`, `wk_submit`).
- **Steps:**
  1. Check `cli/workable_form.py` first for field IDs and required essay/document holds.
  2. `wk_profile(pdf)`, `wk_text(...)`, `wk_yes(...)`, `wk_essays(...)`, then check `wk_state()` + `run/gate.py`, then `wk_submit()`.
  3. Confirmation: `.../apply/?success` ("Thank you! Your application has been submitted successfully."), followed by an optional EEO survey.
- **Gotchas:**
  - **Avatar/Photo file input comes first:** forms with an optional Photo field place `input[data-ui=avatar]` before `input[data-ui=resume]`. Always target `[data-ui=resume]` (`wk_profile` does this); if a resume lands in avatar, click its `dismiss` button and reset `input.files` with `new DataTransfer().files`.
  - **Address autocomplete swallows typing:** typing into City/ZIP can append into Address. Use `set_value` or leave optional Address/City/Postcode blank (`wk_clear_optional_address`).
  - **Radio state:** clicking `div[role=radio]` sets `aria-checked="true"` while the hidden `<input type=radio>` stays `.checked === false`; verify `aria-checked`. Question text for `fieldset[role=radiogroup]` sits on `fieldset.parentElement.parentElement`.
  - **Reformatting fields:** phone (`555-xxx-xxxx`) and numeric salary (`85,000`) reformat on input, triggering `type_into` mismatch errors; compare digits.
  - **Hidden required fields:** textareas labelled "(Optional) If yes..." can still have the HTML `required` attribute, causing Submit to fail silently; inspect `[...inputs].filter(e => !e.checkValidity())`.
  - **Slow Submit / Cloudflare Turnstile:** a background tab can stay on disabled "Submitting..." for several minutes and still land on `?success` on its own; never re-click right away. If `challenges.cloudflare.com/turnstile` is present and stuck, hold for the user to bring the tab forward.

---

## ClearCompany

- **Recognize:** `<co>.clearcompany.com/careers/jobs/<id>/apply/...`.
- **Tools:** `toolkit/run/clearcompany.py` (`start`, `upload`, `page`, `labels`, `radios`, `fields`, `next`, `done`), `toolkit/clearcompany.py` (`cc_start`, `cc_upload`, `cc_fields`, `cc_set_index`, `cc_text_by_label`, `cc_labels`, `cc_radio`, `cc_radio_groups`, `cc_click`, `cc_errors`, `cc_page`, `cc_body`, `cc_done`).
- **Steps:**
  1. Do not click the public job page's `target=_blank` APPLY link (creates an unowned popup tab); navigate directly to its `href`.
  2. `STEP=start`: fills name, email x2, mobile. User must answer SMS (`sms-opt-in`) and future-consideration radios before Continue creates the candidate record.
  3. Walk pages (5-9 pages: resume, personal/history/questions, EEO, optional WOTC handoff to `tcs.adp.com`, legal/arbitration forms, final agreement).
  4. User signs final certify/at-will agreement ("First and Last Name", "Today's Date", "I Agree").
- **Gotchas:**
  - **Repeated field IDs:** work/education blocks reuse IDs; address them by position (`cc_set_index`). Checking "Currently Employed" hides that row's End Date and shifts every later field's index by 1; untick it before reordering rows by index, then re-tick.
  - **Cross-origin legal OOPIF:** some tenants embed an Arbitration / Applicant Statement in a cross-origin `forms.hrmdirect.com` iframe. Read it via `Target.getTargets` (`type=iframe`) + `js(..., target_id=...)`; initials/signature/Submit are user-only.
  - **Salary format & parser quirks:** salary boxes may only reveal `$0.00` formatting after Continue (`cc_errors()`). Check parsed employer names (trailing commas), blank countries, missing end titles, and wrong majors.
  - **"Saving..." button after Submit:** Submit can stay on "Saving..." while the apply-message box already says "Thank you for applying." That is the confirmation; never click Submit twice.

---

## Gem

- **Recognize:** `jobs.gem.com/<co>/<id>` (inline form on the job page, no account required).
- **Tools:** `toolkit/gem.py` (`gem_fill`, `gem_radio`, `gem_send`), `toolkit/run/gate.py`.
- **Steps:**
  1. `gem_fill(resume, yesno=[...], essays=[...])` fills inputs by DOM order (many lack IDs/labels) and radios in Yes/No pairs.
  2. Run `run/gate.py`, then `gem_send()` (clicks **"Apply without saving"** or **"Apply"**, never "Apply and save"). Confirmation replaces the form: "Congratulations! Your application for ... has been received!".
- **Gotchas:**
  - **Never click "Apply and save":** it only saves a Gem profile and sends no application. Only the "Congratulations! ... has been received!" banner counts as submitted.
  - **LinkedIn URL format:** Gem rejects `linkedin.com/in/...` without `https://www.`.
  - **Reload resets email:** after a reload, Gem keeps radios but can revert the email box to a browser-saved value; re-check email before submitting.
  - **Non-standard labels & controls:** privacy/in-office controls can use long option text ("Yes- I have reviewed...") or checkboxes instead of plain Yes/No radios, and sponsorship can be a plain textarea. Inspect labels by index if `gem_radio` refuses.

---

## UKG / UltiPro

- **Recognize:** `recruiting<N>.ultipro.com/<tenant>/JobBoard/...` (sign-in at `signin-us.ultipro.com`).
- **Tools:** `toolkit/run/peek.py`, `toolkit/run/gate.py`.
- **Steps:**
  1. "Apply now" is a `<ukg-button data-automation=apply-now-button>` web component (scroll into view and `click_at_xy` its center). User signs in or creates the account.
  2. One-page form with sections. Attach resume in Documents (`#Documents input[type=file]` or the last `input[type=file]`, type `Resume`), fill address (Country before State), EEO (`#EthnicOrigin` appears after Ethnic Origin), questions (`MultipleChoiceResponseN` / `TextResponseN`), and dates. User ticks certify-true attestation.
  3. Click the **visible** `<ukg-button data-automation=btn-submit>`'s shadow-root button at its on-screen position (a raw click on the host does nothing, and the first DOM match can be a hidden 0x0 copy; its shadow button has no `innerText`; check the host's `textContent`). A "save changes to your presence?" modal may appear before `ApplicationSubmitted` ("Thank you! Your application was submitted.").
- **Gotchas:**
  - **Silent session timeout:** when the session expires, the page still looks normal, but Documents uploads return HTTP 200 and still display "No documents uploaded" before later redirecting to `Timeout/TimeOut`. If an upload doesn't list, have the user re-sign in and fill in one fast script with the upload first.
  - **Top "Upload Resume" parse-review trap:** uploading at the top puts the page in parse-review mode (`visible: !isParsingResume()`), hiding Submit until "Save and continue" at the bottom is clicked. It also sets an end date on the current job, adds bullet fragments as skills (remove via `aria-label="Remove <skill>"`), adds a second visible empty address block (fill the visible `#AddressLine1` etc.), and empties Documents (re-attach there).
  - **Shadow-DOM start date (`ApplicationAvailableStartDateInput`):** `mm`/`dd`/`yyyy` boxes auto-advance (clearing all three with Backspace bounces focus; type `mm`, click `dd`, type `dd`, then `yyyy`). If the picker unmounts, reload brings it back (re-read radios after any reload).
  - **Gate false alarms:** `gate.py` can flag repeated work/education labels as "same question" and the empty add-skill box as blank; verify manually and get user approval for `FORCE=1`.

---

## amazon.jobs

- **Recognize:** `amazon.jobs/...` leads to `account.amazon.jobs/en-US/applicant/jobs/<id>/apply` (sign-in at `passport.amazon.jobs`).
- **Tools:** `toolkit/cli/amazon_quals.py` (no-browser `search.json` check for liveness and basic-qualification years; run before triage, as board JDs omit qualifications), `toolkit/run/amazon.py` (`open`, `page`, `set`, `next`, `goto`, `review`, `resume`, `submit`), `toolkit/amazon.py`.
- **Steps:**
  1. Run `STEP=open JID=<id> JOB=<file>` to save the redirected application URL. The user signs in.
  2. First application walks: Contact, SMS Notifications ("Skip & continue"), General, Education, Job-specific questions, Work Eligibility, Resume, Acknowledgement (user), Identity verification (government ID + selfie; user only, never touch), EEO, Veteran, then Review & submit.
  3. Repeat applications carry profile/history/resume/ID forward and open directly on Job-specific questions, then jump to Review after Work Eligibility. Always re-check Review: "previously applied", sponsorship, government-employee radios, and the attached resume (swap via `STEP=resume` on Review's `input#document-replace-input`).
  4. `STEP=submit`; the confirmation URL ends `summary?result=success`.
- **Gotchas:**
  - **Review and submit.** Blur the last field with Tab. After a live gate pass and the required approval, use `run/amazon.py STEP=submit JID=<job ID>`. If it cannot reach the control, leave the final click to the user.
  - **Dropdowns & pickers:** native `<select>`s need the HTMLSelectElement value setter + `input`/`change` (State populates only after Country). School/major use `select2` (`amz_select2`). Graduation month (`YYYY-MM`) discards typed text on blur; use `amz_month` (click `.datepicker-months .prev` and `td.month`). Start date (`YYYY-MM-DD`) takes key-by-key typing (`amz_date_keys`).
  - **Pre-filled Work Eligibility follow-ups:** check every conditional follow-up carefully (some conditional questions are not enforced by Continue; verify every Work Eligibility answer at Review).
  - **"How did you hear" = Other** reveals a required `#HOW_DID_YOU_HEAR_ABOUT_THIS_ROLE_OTHER` box.
  - **Upload tracking:** `resume_archive` keys `amazon.jobs` by job ID across `/en/jobs/<id>` and `/applicant/jobs/<id>/apply`; verify `resume_sha` after submit.

---

## Other ATSs and portals

### Pinpoint

- **Pinpoint** (`*.pinpointhq.com`): `toolkit/pinpoint.py` (`pp_fields`, `pp_questions`, `pp_profile`, `pp_yn`, `pp_text`, `pp_eeo`, `pp_state`). Rails form, no account. Checkboxes have a hidden twin (`value=0`) with the same name; target `input[type=checkbox][name=...]`. Country/State/Education/EEO are native `<select>`s behind visible search boxes. Visible reCAPTCHA and consent box are user-only (answers and resume survive a CAPTCHA reload).

### Dover

- **Dover** (`app.dover.com/apply/<co>/<id>`): single page, no account. Two `input[type=file]` inputs: `[0]` is autofill, `[1]` is the real Resume (displays `Resume: NAME.pdf`). MUI inputs (`:rN:`) take `type_into`; work-auth radios store labels in `value`. Submit ("Apply") may need a second click to POST and show "Thanks for applying!". Cloudflare Turnstile usually auto-passes.

### Paycor Recruiting

- **Paycor Recruiting** (`recruitingbypaycor.com` / `?gnk=apply` leading to `SubmitResume.action`): cross-origin iframe that frame-busts if opened directly. Use `fr = iframe_target('recruitingbypaycor')` (or `'SubmitResume'`), `js(expr, target_id=fr)`, native setter + `input`/`change`, and `Target.attachToTarget(fr, flatten=True)` + `DOM.setFileInputFiles`. Apply opens the form. Leave Submit to the user because no guarded helper reaches this iframe. Certification, SMS, CCPA, and reCAPTCHA are user-only.

### BambooHR

- **BambooHR** (`<co>.bamboohr.com/careers/<id>`): inline form, no account. State/Country are Fabric selects (`button.fab-SelectToggle`, then the exact `[role=option]`). File input disappears after upload (verify filename in page text). `nickname_*` is a honeypot (leave blank). Visible reCAPTCHA sits above Submit (user-only).

### Breezy HR

- **Breezy HR** (`<co>.breezy.hr/p/<id>/apply`): single page, native inputs (`cResume`, `cName`, `cEmail`, `cPhoneNumber`, `section_<n>_question_<k>`), no CAPTCHA. `hp_<hex>` is a honeypot (never fill); `smsConsent` is optional. Confirmation: `/apply/submitted`. Breezy may later email a `/q/<id>` link asking for a 4-digit email code; entering it shows "Responses Submitted".

### Comeet

- **Comeet** (`comeet.com/jobs/...` embeds the iframe `comeet.co/jobs/<uid>/<pos>/apply?token=...`): open the iframe `src` directly in its own tab (`run/peek.py STEP=open`). Plain inputs (`inputFirstName`, `inputLastName`, `inputEmail`, `inputTel`, `inputLink`, `inputNote`, file input `cv` `[0]`). No account. Check the iframe during liveness checks; a careers page can still list a closed position whose iframe says "may have been closed" (cross-origin iframe appears in `Target.getTargets`, not `Page.getFrameTree`).

### Revolut People

- **Revolut People** (`people-jobs.com/<tenant>/apply/<id>` embeds a cross-origin iframe `revolutpeople.com/<tenant>/public/careers/apply/<id>`): `toolkit/run/revolut.py` (`open`, `fields`, `upload`, `fill`, `radio`, `check`, `submit`). Open the iframe URL directly, reject cookies, and upload CV **first** (it parses and re-renders IDs). React inputs ignore value setters (`Input.insertText` only). Essay inputs are single-line. "Preferred work locations" is a required pill multiselect. After Submit, a "Thank you for your application!" modal covers the button (never re-click).

### ApplicantPro / isolved

- **ApplicantPro / isolved**: `toolkit/applicantpro.py` (`ap_email_start`, `ap_code`, `ap_page`, `ap_select`, `ap_upload`, `ap_eeo`, `ap_source`, `ap_next`, `ap_resume`, `ap_submit`). Starts with a 6-digit email code in six 1-char boxes (press digits one at a time; `insertText` only fills box 1), then creates an account (user sets password, Privacy Policy, SMS). If Job Questions bounces to My Account, follow `/apply/a<id>.php` (`ap_resume`). Confirmation: `/apply/thanks.php`.

### Teamtailor

- **Teamtailor** (`careers.<co>.com`): modal form, no account. Resume `#candidate_resume_remote_url`; booleans `candidate[answers_attributes][N][boolean]` (`true`/`false`); choices `...[choice]`; race uses "Select an option" + `role=menuitemradio`; `#candidate_consent_given` (privacy), `_future_jobs` (leave unticked); submit `input[name=commit]`, which shows "Thanks for applying."

### Keka

- **Keka** (`<co>.keka.com/careers/applyjob/<id>`): single page, no account; `#captcha` and `#candidateConsent` are user-only (bad CAPTCHA keeps the form). Resume `#resume-upload` parses generic titles and shifts dates 1 month early; fix `designation_N`, jQuery UI `#experienceDateOfJoining_N`, `isCurrentlyWorking_0`, and remove junk skill pills highest-index-first (`removeSkill(i)`).

### Hirebridge

- **Hirebridge** (`recruit.hirebridge.com`): email, then verify email, then a single page (`#uploadedresume`, `ApplicationQuestions_*` native selects via `selectedIndex` + `change`, `#btnOptInThisJob`, typed-name acknowledgment `#ctl00_pageContent_initialok` = user). Conditional selects appear after answers (re-read). Selects have no `<label>`, so `gate.py` reads "Select..."; read back by parent block before asking for `FORCE=1`.

### GoHire

- **GoHire** (`jobs.gohire.io` embeds the iframe `app.gohire.io/widget/<id>/<job>`): Angular inputs (`fill_input`), `.gh-widget-checkbox-wrapper` (`.gh-widget-checkbox-checked`), untick pre-ticked SMS `.dash-checkbox`. **Submit (`.gh-widget-btn.primary-btn`) is slow (24-60 s)** while `api.gohire.io/upload-chunk` finishes; click once with a real mouse click and poll 60 s for "Application Sent!" before calling it stuck; never double-click.

### Zoho Recruit

- **Zoho Recruit** (`<co>.zohorecruit.*/jobs/Careers/<id>/...`): "I'm interested" opens inline form; `rec-form_<n>` IDs vanish on re-render (index text inputs in order; second `input[type=file]` is Resume, first is autofill). Visible image CAPTCHA is user-only.

### HiBob

- **HiBob** (`<co>.careers.hibob.com/jobs/<id>/apply`): Angular form; text inputs (`name="/candidate/..."`) take `type_into`, but radios, `initialConsent`, and "Add file" (no DOM file input, no intercepted chooser) ignore automation; fill text and hold for the user.

### Paradox "Olivia" chat

- **Paradox "Olivia" chat** (`toolkit/paradox.py`: `ox_tail`, `ox_options`, `ox_send`, `ox_pick`, `ox_choose`): chat bot asks fields sequentially with option labels + "Done" button and an `input[type=file]` resume step.

### Notion forms

- **Notion forms** (`*.notion.site`): plain DOM-order inputs (`type_into` / `Input.insertText`), radios `input[type=radio][value=select_option]` (click wrapping label), resume via `upload_via_chooser` on the Upload `div`, Submit is a `div` (not `<button>`).

### AppOne

- **AppOne** (`appone.com/MainInfoReq.asp` leads to `ApplicantLogin.asp`): account login wall first (user signs in).

### Work at a Startup (YC)

- **Work at a Startup (YC)** (`ycombinator.com/companies/<co>/jobs/<id>` leads to `workatastartup.com/jobs/<id>`): header **Apply** is YC funding; click "Apply to role ›" (strip `target=_blank`). User signs in with YC account. Apply opens a founder message textarea (min 50 chars) + **Send** (= Submit; button changes to "Applied"). Check the posting's work-authorization note against `profile/answers.md` before applying.

### Infor CloudSuite HCM

- **Infor CloudSuite HCM** (`*.inforcloudsuite.com/hcm/...`): candidate account required (user signs in).
