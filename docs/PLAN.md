# Plan I gave the agent

Written before any code. Each decision came from profiling the export against CONTROL_TOTALS.txt, not from guessing. If something here changes, CLAUDE.md and the reconciliation note change with it.

## What I decided

**Identity.** A person is one normalised 10-digit phone number. Email looks like the obvious key but it is derived from the name, so two different people called Divya Verma share an address while having four different phones. Email gives 574, phone gives 560 (the control). I tried linking on email OR phone transitively and rejected it because it over-merges to 533.

**Stage is history.** I build `fact_stage_history` from `stage_events` ordered by `event_seq`, with `valid_from` inclusive and `valid_to` exclusive. "At Offer on 31 March" means the interval contains the close of that day. I do not use `applications.current_stage` for any answer; it disagrees with the last event in 96 applications.

**Orphans.** 23 applications point at requisitions that do not exist. They go to a quarantine table with a reason and a count, and stay out of Gold. I do not delete them silently.

**Salary.** All the outliers are Engineering offers, none sit between 3M and 90M, and dividing the large ones by 100 gives the control exactly. So anything at or above 10M is treated as paise and flagged.

**Metrics.** Defined once, in `metrics/definitions.py`. Gold stores raw facts only, so there is no derived column that could become a second definition. The API calls that file and the frontend only displays what comes back.

**Access control.** Scope comes from the user id in a verified token, looked up in the database on every request. Roles in the token, query parameters and request bodies never decide scope. Each request gets temp views already filtered to the user's requisitions, and no endpoint reads `gold.*` directly.

## What I chose to drop
Extensions A and B (C only if hours remain), CRUD and user management, refresh tokens, interview analytics, a polished UI, and any cloud setup beyond one free host. The marks are in the control totals, the stage history, the single metric layer and the access control, so that is where the hours went.

## Build order and commits
Scaffold, Bronze, Silver, Gold, metrics, API with scoping, web, deploy files, docs. One commit per step.
