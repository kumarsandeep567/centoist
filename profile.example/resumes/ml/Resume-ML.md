# **Alex Rivera**

[alex.rivera@example.com](mailto:alex.rivera@example.com) | (217) 555-0100 | [linkedin.com/in/alex-rivera-example](https://www.linkedin.com/in/alex-rivera-example) | [github.com/alex-rivera-example](https://github.com/alex-rivera-example)

# **PROFESSIONAL EXPERIENCE**

## **Software Engineer (AI Platform)** \- Northwind Analytics			*Feb 2025 – Present*

* Built a retrieval-augmented report Q&A agent in Python and FastAPI on PostgreSQL and pgvector using table-aware chunking, hybrid BM25 and embedding search, and LLM reranking, raising answer accuracy **from 58% to 81%** on a 300-question labeled set
* Designed an LLM evaluation harness in pytest and GitHub Actions that runs on every prompt change, catching 14 regressions in 6 months and cutting manual QA **from 2 days to 2 hours**
* Reduced p95 answer latency of the Q&A agent **from 4.2 s to 1.9 s** for about 1,200 weekly users by caching embeddings and trimming retrieved context
* Engineered an internal LLM gateway with rate limiting, circuit breakers, and provider fallback for four product teams, serving 40,000 requests a day and cutting LLM spend **30%** with Redis response caching
* Co-designed a multi-tenant permissions model for the Q&A agent and implemented its row-level policy checks in the retrieval layer
* Built Airflow data connectors for enterprise S3 and Snowflake sources, shortening customer onboarding **from 7 weeks to 3** across 6 customers

## **Software Engineer** \- Contoso Health			*Jun 2023 – Jan 2025*

* Designed an event-driven reminder pipeline on AWS SQS and Lambda with idempotency keys and a dead-letter queue, sending **50,000 reminders a week** without duplicates
* Optimized availability and booking REST APIs in Django and PostgreSQL for 120 clinics with composite indexes, batched queries, and Redis caching, cutting p95 latency **from 800 ms to 250 ms**
* Migrated deployments to GitHub Actions, Docker, and Terraform on AWS ECS, cutting deploy time **from 40 to 12 minutes** with one-click rollbacks
* Developed React and TypeScript scheduling screens for clinic staff, replacing a spreadsheet workflow at **40 clinics**

# **PROJECTS**

## **Issue Digest** \- [View on GitHub](https://github.com/alex-rivera-example/issue-digest)

* Created a Python tool that summarizes and clusters new GitHub issues with a local model through Ollama, used weekly by 3 open-source projects and starred **200 times**
* Handled long issue threads without context-window overflows by summarizing each thread before clustering with scikit-learn, running weekly in GitHub Actions over the GitHub REST API for private repos

# **SKILLS**

**ML and AI**: RAG, hybrid search, reranking, LLM evaluation, prompt engineering, pgvector, scikit-learn, Ollama

**Languages**: Python, TypeScript, SQL

**Backend and Cloud**: FastAPI, Django REST Framework, PostgreSQL, Redis, AWS (ECS, S3, SQS, Lambda), Docker, Terraform, GitHub Actions, OpenTelemetry, Grafana

**Data**: Airflow, Snowflake

# **EDUCATION**

## **State University** \- *Master of Science in Computer Science*			*Aug 2021 – May 2023*

Coursework in Machine Learning, Natural Language Processing, Distributed Systems, and Database Systems

## **Lakeside College** \- *Bachelor of Science in Computer Science*			*Aug 2017 – May 2021*
