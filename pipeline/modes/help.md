# Centoist commands and options
Read on a help request. Print only the text inside the fence, verbatim, then stop.

```
centoist: find, triage, tailor, fill, and send applications (hold mode by default)

Usage:
  run | pipeline | apply          Discover, triage, fill; clean 6+ wait for your OK
                                  (auto mode: submitted)
  find | search | scrape          Discover + triage only (no fill/submit)
  triage                          Re-score existing jobs/ files (no browser)
  fill | prefill                  Fill ready_to_fill; clean ones wait for your OK
                                  (auto mode: submitted)
  fill [this] <url|file>          Fill that posting even if score is 5
  apply to this <url|file>        Same as fill this; sent only if clean and >= 6
                                  (hold mode: on your OK)
  submit it | send <file|company> Your OK for one filled form: run/approve.py, then send
  approve essays                  Release held jobs whose only wait was essay review;
                                  send on your OK (auto mode: submitted)
  watch                           One early-apply cycle: company boards + fresh feeds,
                                  triage, fill (submit clean 6+ in auto mode), then
                                  digest + phone push (unattended: discover and triage only)
  <company or board url>          Discover that source, then fill (submit clean 6+ in
                                  auto mode)
  setup                           Build your profile together: experience bank, answers,
                                  consents, settings, first resumes (no browsing, no search)
  add experience                  Add a new role, project, degree or skill to the bank
  --help | -h | help | ?          Show this usage and stop

Options (say them in the same message):
  discover N                      Cap new postings this run (default 30 LinkedIn, only with
                                  consent, + 80 from board APIs)
  fill N | submit N               Cap fill/submit this run (default 20)
  search-only                     Discover + triage; do not fill
  hold-all                        Turn on hold-all and fill (alone, fill the queue).
                                  Never submit, even in auto mode or with approval.
                                  Stays on across sessions until you say hold-all off.
  hold-all off | hold-all status  Clear the profile switch or check both switches.
                                  CENTOIST_SUBMIT=hold still blocks sends until unset.
  submit-all                      Auto mode: submit every finished form except holds
                                  (hold mode: each form still needs your OK)
  <track>                         Restrict to one track (e.g. backend, ml) for this run
  serial                          Do not dispatch child agents
  status                          Print a count table of jobs/ and stop

Statuses: found | ready_to_fill | ready_for_review | submitted
          interviewing | rejected | skipped

Mode:     settings.json "submit": "hold" (default) sends a form only after your OK for
          that one form and its tab (run/approve.py, 24 h); "auto" submits clean forms itself.
Submit:   score >= 6, clean form, gate PASS, no pending essay drafts, confirmation seen.
Limits:   ask before filling at companies that cap applications (profile/application-limits.md).
Hold:     missing required answers, score 5, essay drafts awaiting review, employer bars
          AI-assisted applications, take-homes, required video/voice recordings, stuck form,
          suspected non-employer.
Consents: LinkedIn, Dice, Wellfound, ATS terms and Gmail require recorded consent
          (profile/consents.json).
Human:    passwords, CAPTCHAs, signatures, attestations, SMS opt-ins, essay approval.

Parallel: 1-2 child agents for triage / essays / ATS JSON, plus 1 off-LinkedIn filler on
          its own tab (own BU_NAME). Never parallel LinkedIn.
```
