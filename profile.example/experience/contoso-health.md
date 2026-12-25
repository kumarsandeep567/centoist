# Contoso Health: Software Engineer (Jun 2023 - Jan 2025)

EXAMPLE FILE: Contoso Health and everything below are made up for the sample candidate Alex Rivera.

Contoso Health runs an appointment scheduling platform for outpatient clinics. Alex was one of 8 engineers on the
scheduling team.

## Scheduling APIs

**Problem and users:** about 120 clinics booked appointments through Contoso's REST APIs; slow availability searches
timed out at peak hours.
**What I owned:** the availability and booking endpoints.
**Hard parts:** availability search ran one query per provider. Found with query logging; fixed with a composite index
and a single batched query, plus a short-lived Redis cache for each clinic's calendar.
**Results:** p95 latency fell from 800 ms to 250 ms (production metrics, before and after, over two weeks each).
**Stack:** Python, Django REST Framework, PostgreSQL, Redis.
**Sources:** Alex's notes 2025-02-01; resume v1.

## Appointment reminder pipeline

**Problem and users:** clinics lost revenue to missed appointments; reminders were sent by a nightly cron job that
failed silently.
**What I owned:** designed and built the event-driven replacement.
**Decisions:** AWS SQS plus Lambda instead of the cron job, with a dead-letter queue and idempotency keys so a retry
never sends a reminder twice.
**Results:** sends about 50,000 SMS and email reminders a week; the no-show rate at the pilot clinics fell from 18% to
12% over three months (clinic-reported).
**Stack:** Python, AWS SQS, AWS Lambda, Twilio, PostgreSQL.
**Topics I can speak to:** queues, idempotency, retries, dead-letter queues.
**Sources:** Alex's notes 2025-02-01.

## Clinic staff dashboard

**What I owned:** built the React and TypeScript screens clinic staff use to manage schedules and waitlists.
**Results:** replaced a spreadsheet workflow at 40 clinics.
**Stack:** React, TypeScript, Django REST Framework.
**Sources:** Alex's notes 2025-02-01.

## CI/CD and deployments

**What I owned:** moved the team's deploys from manual scripts to GitHub Actions, Docker and Terraform on AWS ECS.
**Results:** deploy time fell from about 40 minutes to 12 minutes; rollbacks became one click.
**Stack:** GitHub Actions, Docker, Terraform, AWS ECS.
**Sources:** Alex's notes 2025-02-01.

## Audit logging

**What I owned:** implemented an append-only audit log of every record access, required for the company's HIPAA
compliance review.
**Stack:** Python, PostgreSQL.
**Sources:** Alex's notes 2025-02-01.

## Open questions

- None yet.
