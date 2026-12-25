# Issue Digest (side project, 2024)

EXAMPLE FILE: a made-up side project for the sample candidate Alex Rivera.

## Issue Digest

**Problem and users:** open-source maintainers get more GitHub issues than they can read; Alex wanted a weekly summary
of new issues grouped by topic.
**What I owned:** all of it (personal project).
**Hard parts:** long issue threads overflowed the local model's context window. Fixed by summarizing each thread
first, then clustering the summaries.
**Decisions:** ran a local model through Ollama instead of a hosted API, so maintainers can use it on private repos
without sending code out.
**Results:** about 200 GitHub stars; used weekly by 3 small open-source projects (maintainer reports, 2024).
**Stack:** Python, Ollama, scikit-learn (clustering), GitHub REST API, GitHub Actions.
**Link:** https://github.com/alex-rivera-example/issue-digest (example URL)
**Sources:** Alex's notes 2024-12-15.
