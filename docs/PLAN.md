# Plan handed to agent (owner-written)

Decisions made before coding, from profiling the export:
- Person identity = normalised 10-digit phone (email collides across namesakes: 574 vs control 560; email-OR-phone union over-merges to 533).
- Orphan-requisition applications (23) -> `silver.quarantine_application`, excluded from Gold. Not silently dropped.
- Stage = history table from `stage_events` ordered by `event_seq`; "as at day D" = interval containing end of D.
- Engineering offers >= 10,000,000 are paise (x100); normalise /100, flag the row.
- Metrics: single module, SQL against scoped views. API/frontend only render.
- RLS: per-request DuckDB temp views filtered by the user's requisition set.
- Dropped on purpose: extensions A/B (C if time), interview analytics, CRUD, refresh tokens, cloud infra beyond one free host.

Build order / commits: scaffold, bronze, silver, gold, recon+tests, metrics, api+rls, web, deploy, docs.
