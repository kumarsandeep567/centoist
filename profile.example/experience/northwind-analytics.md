# Northwind Analytics: Software Engineer, AI Platform (Feb 2025 - Present)

EXAMPLE FILE: Northwind Analytics and everything below are made up for the sample candidate Alex Rivera.

Northwind Analytics sells reporting and forecasting dashboards to mid-size retail chains. Alex joined the 5-engineer
AI Platform team, which builds the LLM features inside the product and the services behind them.

## Report Q&A agent (retrieval-augmented generation)

**Problem and users:** store managers at customer chains asked support how to read their weekly reports; answers lived
in about 40,000 PDF and HTML report archives and help articles. Support needed two days on average to reply.
**What I owned:** the retrieval pipeline, the API that serves answers, and the evaluation set. A product designer and
one other engineer built the chat UI.
**Hard parts:** tables in the PDFs were split across chunks, so answers quoted half a table. Found by reading the 50
worst-scoring answers in the eval set. Fixed with table-aware chunking that keeps a table and its caption together.
**Decisions:** chose PostgreSQL with pgvector over a separate vector database, because the reports already lived in
PostgreSQL and one store kept permissions in one place. Added hybrid search (BM25 plus embeddings) and an LLM reranker
after embeddings alone missed exact SKU and store-number lookups.
**Results:** answer accuracy on a 300-question labeled set rose from 58% to 81% (graded by two support leads, March to
May 2025). p95 response time fell from 4.2 s to 1.9 s after caching embeddings and trimming context. About 1,200
store managers use it weekly.
**Stack:** Python, FastAPI, PostgreSQL, pgvector, an OpenAI-compatible LLM API, Redis, Docker, AWS ECS.
**Topics I can speak to:** retrieval evaluation, chunking, reranking, latency, permissions in RAG.
**What I'd do differently:** "Build the eval set before the first prototype, not after the first complaint."
**Sources:** Alex's notes 2025-06-10; resume v1.

## Evaluation harness in CI

**Problem and users:** prompt and model changes broke answers silently; the team found out from customers.
**What I owned:** designed and built the harness; the team now adds cases to it.
**Hard parts:** LLM grading drifted between runs. Pinned the grader model and temperature, and added exact-match
checks for numbers and SKUs.
**Decisions:** ran it in GitHub Actions on every pull request that touches a prompt, instead of a nightly job, so the
author sees the regression before merging.
**Results:** cut manual QA per release from about 2 days to 2 hours; caught 14 regressions before release in its first
6 months.
**Stack:** Python, pytest, GitHub Actions, PostgreSQL.
**Sources:** Alex's notes 2025-09-02.

## LLM gateway service

**Problem and users:** four product teams called LLM providers directly, each with its own retries and no cost view.
**What I owned:** built the gateway and migrated the four teams onto it.
**Hard parts:** a provider outage in July 2025 caused cascading timeouts. Added circuit breakers and fallback to a
second provider.
**Decisions:** a small internal HTTP service instead of a shared library, so rate limits and cost tracking live in one
place.
**Results:** serves about 40,000 requests a day; response caching in Redis cut LLM spend 30% month over month; no
customer-facing outage from a provider failure since the fallback shipped.
**Stack:** Python, FastAPI, Redis, OpenTelemetry, Grafana, AWS ECS, Terraform.
**Topics I can speak to:** rate limiting, retries and backoff, circuit breakers, cost tracking, observability.
**Sources:** Alex's notes 2025-09-02.

## Customer data onboarding

**Problem and users:** enterprise customers needed their own data (S3 exports, Snowflake tables) connected before the
Q&A agent was useful to them.
**What I owned:** joined scoping calls with 6 enterprise customers, wrote the connectors, and supported each launch.
**Results:** average onboarding time fell from about 7 weeks to 3 weeks across those 6 customers.
**Stack:** Python, AWS S3, Snowflake, Airflow.
**Topics I can speak to:** working with customers, scoping, data quality, post-launch support.
**Sources:** Alex's notes 2025-11-20.

## On-call and observability

**What I owned:** one week in five on the team's on-call rotation; added OpenTelemetry tracing and Grafana dashboards
for the agent and the gateway.
**Results:** median time to find the failing component in an incident fell from about 45 minutes to 10 (team
retrospective numbers, 2025).
**Sources:** Alex's notes 2025-11-20.

## Team items

See `team-items.md`: item 1 (multi-tenant permissions model, cleared) and item 2 (analytics worker migration,
undecided).

## Open questions

- None yet.
