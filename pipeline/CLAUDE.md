@AGENTS.md

## Claude Code only

- At session start check CronList for a requested watch loop, except for a `help` or `status` request. Use `/loop` for the cycle in
  `modes/watch.md`. Session loops stop when the session closes or the computer sleeps and can
  expire after a few days. Restart if the user wants it. A `/loop` cycle is attended: it
  fills, and in auto mode submits, under the core's rules. Keep OS-scheduled or headless runs to discovery and triage.
- With Telegram enabled, keep one `toolkit/cli/tg.py wait` running with `run_in_background`.
  A message ends the wait and re-invokes Claude. Read it, answer with `tg.py send` and restart
  `wait`. If the listener stops unexpectedly, restart it and say so. Never overlap waits or run
  `inbox` while a wait runs.
- Optional Stop and UserPromptSubmit hooks in `pipeline/.claude/settings.local.json` run
  `toolkit/cli/tg_nudge.py`. After three minutes without desk input the end-of-turn nudge can send
  the final text during alert hours. It replaces addresses, codes, SSNs, password values, emails,
  phone numbers and code blocks with `[in terminal]`. Put the ask first and omit addresses and codes.
- Use `Agent` for fresh child agents when allowed, `WebSearch` for web search and `WebFetch`
  to fetch a page. Preserve all domain and access restrictions.
