# **Alex Rivera**

[alex.rivera@example.com](mailto:alex.rivera@example.com) | (217) 555-0100 | [linkedin.com/in/alex-rivera-example](https://www.linkedin.com/in/alex-rivera-example) | [github.com/alex-rivera-example](https://github.com/alex-rivera-example)

# **PROFESSIONAL EXPERIENCE**

## **Software Engineer (AI Platform)** \- Northwind Analytics			*Feb 2025 – Present*

* Built an internal LLM gateway service in Python and FastAPI for four product teams with rate limiting, circuit breakers, and provider fallback, serving 40,000 requests a day and cutting LLM spend **30%** through Redis response caching
* Designed the retrieval API behind a report Q&A agent on PostgreSQL and pgvector with hybrid search and reranking, raising answer accuracy **from 58% to 81%** on a 300-question labeled set
* Co-designed a multi-tenant permissions model for the Q&A agent and implemented its row-level policy checks in the retrieval layer
* Instrumented the agent and gateway services with OpenTelemetry tracing and Grafana dashboards, reducing the median time to isolate a failing component during on-call incidents **from 45 to 10 minutes**
* Engineered Airflow connectors for enterprise S3 and Snowflake data, shortening customer onboarding **from 7 weeks to 3** across 6 customers

## **Software Engineer** \- Contoso Health			*Jun 2023 – Jan 2025*

* Optimized availability and booking REST APIs in Django and PostgreSQL for 120 clinics with composite indexes, batched queries, and Redis caching, cutting p95 latency **from 800 ms to 250 ms**
* Designed an event-driven reminder pipeline on AWS SQS and Lambda with idempotency keys and a dead-letter queue, sending **50,000 reminders a week** without duplicates
* Migrated deployments to GitHub Actions, Docker, and Terraform on AWS ECS, cutting deploy time **from 40 to 12 minutes** with one-click rollbacks
* Implemented an append-only audit log of record access in PostgreSQL for the company's HIPAA compliance review
* Developed React and TypeScript scheduling screens for clinic staff, replacing a spreadsheet workflow at **40 clinics**

# **PROJECTS**

## **Issue Digest** \- [View on GitHub](https://github.com/alex-rivera-example/issue-digest)

* Created a Python tool that summarizes and clusters new GitHub issues with a local model through Ollama, used weekly by 3 open-source projects and starred **200 times**
* Handled long issue threads without context-window overflows by summarizing each thread before clustering with scikit-learn, running weekly in GitHub Actions over the GitHub REST API for private repos

# **SKILLS**

**Languages**: Python, TypeScript, JavaScript, SQL

**Backend**: FastAPI, Django REST Framework, PostgreSQL, Redis, REST APIs, pytest

**Cloud and DevOps**: AWS (ECS, S3, SQS, Lambda, IAM), Docker, Terraform, GitHub Actions, OpenTelemetry, Grafana

**Data and ML**: Airflow, Snowflake, pgvector, RAG, LLM evaluation

# **EDUCATION**

## **State University** \- *Master of Science in Computer Science*			*Aug 2021 – May 2023*

Coursework in Distributed Systems, Database Systems, Machine Learning, and Natural Language Processing

## **Lakeside College** \- *Bachelor of Science in Computer Science*			*Aug 2017 – May 2021*
