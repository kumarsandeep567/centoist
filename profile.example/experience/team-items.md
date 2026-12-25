# Team items

EXAMPLE FILE for the sample candidate Alex Rivera.

Work done with others, where how much you may claim needs a decision. Decide each item once; the agent then follows the
status on every application without asking again:

- `cleared`: use it, in the approved wording below, with collaborative verbs (`README.md` -> Wording for
  collaborative work). No question, no hold.
- `declined`: never use it.
- `undecided`: the agent asks you, and holds the form, only when this item is among the best matches for a job.
  Your answer goes into the Decisions log and the status changes.

The toolkit reads each `## <n>. <title>` heading and the `status:` line under it (only `cleared` items count as
evidence for a resume bullet).

## 1. Multi-tenant permissions model (Northwind Analytics, 2025)

status: cleared
What happened: Alex and the team lead designed the row-level permissions model that decides which store data each
customer user may see in the Q&A agent; Alex implemented the policy checks in the retrieval layer.
Approved wording: "Co-designed a multi-tenant permissions model for the Q&A agent and implemented its row-level policy
checks in the retrieval layer"

## 2. Kubernetes migration of the analytics workers (Northwind Analytics, 2025)

status: undecided
What happened: the platform team moved the batch workers from ECS to Kubernetes; Alex wrote the Helm chart for the
report-indexing worker. Unclear whether that is enough to list Kubernetes.
Question for the user: may a resume say "Migrated the report-indexing worker to Kubernetes with Helm"?

## Decisions log

- 2025-12-01, item 1: cleared by the user with the wording above.
