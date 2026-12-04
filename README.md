# Northbeam hiring metrics

Bronze/Silver/Gold on DuckDB, one metric layer, a FastAPI service with row-level scoping, and a thin static frontend.
Control totals reproduce 5/5 — see [docs/RECONCILIATION.md](docs/RECONCILIATION.md).

## Run it (about 2 minutes)

```bash
pip install -r requirements.txt
python -m pipeline.run                       # builds warehouse/northbeam.duckdb (safe to rerun: no duplicates)
python -m pytest -q                          # 5 control totals + access-control tamper tests
export JWT_SECRET="$(python -c 'import secrets;print(secrets.token_urlsafe(48))')"
export DEMO_PASSWORD=choose-one              # every seeded user shares it (demo only)
uvicorn api.main:app                         # http://localhost:8000
```

Sign in with any email from `northbeam_ats_pack/users.json`, e.g. `simran.jain@northbeam.example` (admin, sees everything),
`uday.varma@northbeam.example` (hiring manager, 3 requisitions), `rahul.singh@northbeam.example` (recruiter).

## Layout

| Path | What |
|---|---|
| `pipeline/` | `bronze.py` (as landed + lineage), `silver.py` (clean/dedupe/quarantine), `gold.py` (star schema), `run.py` |
| `metrics/definitions.py` | **The only place a metric is defined.** SQL + rounding + period-over-period |
| `metrics/scope.py` | **The only place access scope is decided** |
| `api/` | FastAPI: auth, endpoints. Calls the metric layer; contains no metric logic |
| `web/index.html` | Renders API output. No arithmetic on metrics |
| `tests/` | control totals, RLS tamper tests |
| `docs/` | plan, reconciliation, worklog, estimates, deploy notes |
| `CLAUDE.md` | agent context file |

## Gold model

| Table | Grain |
|---|---|
| `fact_application` | one row per application tied to a valid requisition |
| `fact_stage_history` | one row per application per stay in a stage (`valid_from` inclusive, `valid_to` exclusive) |
| `fact_offer` | one row per offer extended against a valid application |
| `fact_interview` | one row per scheduled interview on a valid application |
| `dim_person`, `dim_requisition`, `dim_user`, `dim_stage`, `dim_date` | one row per person / requisition / user / stage / day |

Stage is history: "how many applications sat at Offer on 31 March" is `valid_from < '2026-04-01' and valid_to >= '2026-04-01'`.
Orphan-requisition applications go to `silver.quarantine_application` (counted in `gold.dq_summary`), not Gold.
People are deduplicated on normalised phone (see reconciliation for why not email).
Re-running: Bronze batches are keyed by file SHA-256 (same file replaces its own batch); Silver/Gold are `create or replace` from the latest batch.

## One metric layer

Time to hire, stage conversion, offer acceptance, hires and a period-over-period comparison are defined in
`metrics/definitions.py`. Change a definition there and nowhere else. Gold stores raw facts only (`applied_at`, `hired_at`,
offer `status`, `salary_inr`); no derived metric column exists. Check:
`grep -rnE "median|datediff|accepted" --include=*.py --include=*.html . | grep -v tests/` hits only `metrics/definitions.py`
(plus `pipeline/silver.py`'s status normalisation, which is cleaning, not a metric).

## Access control: how I know it cannot be bypassed

- Scope is derived server-side from the token's `sub` only; the role and requisition list are re-read from the database on **every** request. Role claims inside a token, `user_id`/`role` query params and request bodies are never consulted (tests: `test_forged_claims_do_not_widen_access`, `test_extra_user_params_ignored`).
- Handlers never touch `gold.*`. Each request gets its own DuckDB cursor with temp views `v_*` already filtered (`metrics/scope.py`); metrics and endpoints query only those views, so a new endpoint or metric is scoped by construction. The filter `req_sk in (...)` is applied to every fact, and dependent views (stage history, interviews, people) are filtered through `v_application`.
- A client-supplied `req_id` can only narrow within scope; a foreign one returns an empty list (test `test_editing_req_id_param_cannot_reach_foreign_req`).
- Unknown role or unknown user: empty scope / 401 (deny by default). Tokens expire in 1 hour. Parameters are bound, never interpolated (the only interpolated values are integer keys read from our own table).
- The DB connection is opened `read_only=True`, so the API cannot mutate Gold.
- Not covered: DuckDB is a single process; there is no database-level user separation, so protection is the application layer. I would not claim more.

## Deployment

`Dockerfile` + `render.yaml` are included (Render free web service; the warehouse is built into the image).
**Deployed URL:** https://northbeam-hiring-metrics.onrender.com/ (Render free tier; it sleeps when idle, so the first request can take about a minute). Sign-in credentials are shared with the reviewer separately.
Secrets (`JWT_SECRET`, `DEMO_PASSWORD`) come from the host's secret store, never the repo.

### What I would change before real users touched it
1. Real identity: SSO/OIDC (the client's IdP), no shared demo password; MFA, short-lived access tokens + refresh, server-side revocation.
2. Push RLS down: Postgres with row-level security policies (or a warehouse with row access policies) so scope is enforced in the database too, plus an audit log of who viewed which candidate.
3. PII: encrypt at rest, restrict email/phone exposure to need-to-know, retention policy, field-level masking for hiring managers, and a DPIA.
4. Incremental, scheduled pipeline (orchestrator, alerting on control-total drift and quarantine growth) instead of build-at-image-time; keep Bronze immutable in object storage.
5. Rate limiting, CORS allow-list, HTTPS-only, security headers, dependency scanning, secrets rotation.
6. Free-tier hosts sleep and have ephemeral disks: fine for a demo, not for users.

## What I left out (on purpose)
Extensions A/B/C; CRUD and user management; refresh tokens; interview analytics (loaded into Gold as `fact_interview`, no metrics on it); fuzzy matching beyond phone identity; a polished UI. Reasons are in [docs/WORKLOG.md](docs/WORKLOG.md).
