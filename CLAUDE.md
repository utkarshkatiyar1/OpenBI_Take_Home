# Agent context — Northbeam ATS data layer

Read this before touching code. Owner reviews every diff; agent does not decide design.

## Layout
- `northbeam_ats_pack/` raw export (read-only, never edit)
- `pipeline/` bronze -> silver -> gold (DuckDB). Entry: `python -m pipeline.run`
- `metrics/definitions.py` THE ONLY place a metric is defined. SQL lives here.
- `api/` FastAPI. Reads metrics only through `metrics.definitions.compute`.
- `web/index.html` renders API JSON. NO arithmetic on metric values.
- `docs/` plan, reconciliation, worklog, estimates

## Hard rules
1. Metric logic exists once (`metrics/definitions.py`). Never re-implement in api/, web/, tests (tests assert against control totals, not re-derived SQL).
2. Row-level scope is enforced ONLY by `metrics/scope.py` (temp views `v_*` built per request from the verified token's user id, looked up in DB). Metric/data SQL reads `v_*` views, never `gold.*` directly. Request params never choose scope.
3. Pipeline must be idempotent: rerun = same row counts.
4. Stage is history: `gold.fact_stage_history` (valid_from/valid_to). Never use `applications.current_stage` for answers (stale in 96 rows).
5. Control totals are not adjusted; differences are explained in `docs/RECONCILIATION.md`.
6. No secrets in repo. `JWT_SECRET`, `DEMO_PASSWORD` from env.

## Commands
- build: `python -m pipeline.run`
- test: `python -m pytest -q`
- serve: `JWT_SECRET=... DEMO_PASSWORD=... uvicorn api.main:app`
