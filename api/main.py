"""Thin API over the Gold layer. No metric logic here: it calls metrics.definitions and returns the result."""
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from metrics import definitions as M
from metrics.scope import build_views
from pipeline.config import DB_PATH

from .auth import UserId, check_password, issue_token

app = FastAPI(title="Northbeam hiring metrics")
_base = None


def _db():
    global _base
    if _base is None:
        _base = duckdb.connect(str(DB_PATH), read_only=True)
    return _base


@contextmanager
def scoped(user_id):
    """Per-request cursor with scope views for this user. Handlers only ever see v_* through this."""
    cur = _db().cursor()
    try:
        role = build_views(cur, user_id)
        if role is None:
            raise HTTPException(401, "unknown user")
        yield cur, role
    finally:
        cur.close()


class Login(BaseModel):
    email: str
    password: str


@app.post("/auth/login")
def login(body: Login):
    row = _db().cursor().execute("select user_id from gold.dim_user where email = ?", [body.email.strip().lower()]).fetchone()
    ok = check_password(body.password)  # always evaluated: no user-enumeration timing difference
    if not row or not ok:
        raise HTTPException(401, "invalid credentials")
    return {"access_token": issue_token(row[0]), "token_type": "bearer"}


@app.get("/api/me")
def me(uid: str = UserId):
    with scoped(uid) as (cur, role):
        r = cur.execute("select user_id, name, email, role from gold.dim_user where user_id = ?", [uid]).fetchone()
        n = cur.execute("select count(*) from v_requisition").fetchone()[0]
    return {"user_id": r[0], "name": r[1], "email": r[2], "role": r[3], "requisitions_in_scope": n}


def _period(start, end):
    s, e = start or M.DEFAULT_START, end or M.DEFAULT_END
    if s > e:
        raise HTTPException(422, "start after end")
    return s, e


@app.get("/api/summary")
def summary(start: date | None = None, end: date | None = None, as_of: date = date(2026, 3, 31), uid: str = UserId):
    s, e = _period(start, end)
    with scoped(uid) as (cur, _):
        return M.summary(cur, s, e, as_of)


@app.get("/api/metrics/{name}")
def metric(name: str, start: date | None = None, end: date | None = None, stage: str | None = None,
           department: str | None = None, as_of: date | None = None, uid: str = UserId):
    if name not in M.REGISTRY:
        raise HTTPException(404, "unknown metric")
    s, e = _period(start, end)
    with scoped(uid) as (cur, _):
        return M.compute(cur, name, start=s, end=e, stage=stage, department=department, as_of=as_of or date(2026, 3, 31))


@app.get("/api/requisitions")
def requisitions(uid: str = UserId):
    with scoped(uid) as (cur, _):
        cur.execute("select req_id, title, department, location, status, headcount, hiring_manager_id, recruiter_id "
                    "from v_requisition order by req_id")
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


@app.get("/api/applications")
def applications(req_id: str | None = None, stage: str | None = None, limit: int = Query(50, ge=1, le=200),
                 offset: int = Query(0, ge=0), uid: str = UserId):
    """Candidates against the user's requisitions. `req_id` only NARROWS within scope; a foreign req_id returns nothing."""
    with scoped(uid) as (cur, _):
        cur.execute(
            """select a.application_id, p.full_name, p.email, r.req_id, r.title, a.applied_at, a.current_stage, a.days_to_hire
               from v_application a join v_person p on p.person_sk = a.person_sk join v_requisition r on r.req_sk = a.req_sk
               where ($req_id is null or r.req_id = $req_id) and ($stage is null or a.current_stage = $stage)
               order by a.applied_at desc, a.application_id limit $limit offset $offset""",
            {"req_id": req_id, "stage": stage, "limit": limit, "offset": offset})
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, [str(v) if hasattr(v, "isoformat") else v for v in r])) for r in cur.fetchall()]


@app.get("/api/health")
def health():
    return {"ok": True}


_web = Path(__file__).resolve().parent.parent / "web"
if _web.exists():
    app.mount("/static", StaticFiles(directory=_web), name="static")

    @app.get("/")
    def index():
        return FileResponse(_web / "index.html")
