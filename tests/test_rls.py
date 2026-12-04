"""Access control tests, run against the real API. We tamper with the request the way an attacker would."""
import os

import duckdb
import jwt
import pytest
from fastapi.testclient import TestClient

os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123456"
os.environ["DEMO_PASSWORD"] = "pw-for-tests"

from api.main import app  # noqa: E402
from pipeline.config import DB_PATH  # noqa: E402

client = TestClient(app)
db = duckdb.connect(str(DB_PATH), read_only=True)


def login(user_id):
    email = db.execute("select email from gold.dim_user where user_id=?", [user_id]).fetchone()[0]
    r = client.post("/auth/login", json={"email": email, "password": "pw-for-tests"})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def reqs_of(col, uid):
    return {r[0] for r in db.execute(f"select req_id from gold.dim_requisition where {col}=?", [uid]).fetchall()}


HM = db.execute("select hiring_manager_id from gold.dim_requisition group by 1 order by count(*) desc limit 1").fetchone()[0]
REC = db.execute("select recruiter_id from gold.dim_requisition group by 1 order by count(*) desc limit 1").fetchone()[0]
ADMIN = db.execute("select user_id from gold.dim_user where role='admin'").fetchone()[0]


def all_apps(h):
    out, off = [], 0
    while True:
        page = client.get("/api/applications", params={"limit": 200, "offset": off}, headers=h).json()
        out += page
        if len(page) < 200:
            return out
        off += 200


def test_unauthenticated_rejected():
    assert client.get("/api/summary").status_code == 401
    assert client.get("/api/applications", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_wrong_password_rejected():
    assert client.post("/auth/login", json={"email": "x@y", "password": "nope"}).status_code == 401


def test_hiring_manager_sees_only_own_reqs_and_candidates():
    h = login(HM)
    own = reqs_of("hiring_manager_id", HM)
    assert {r["req_id"] for r in client.get("/api/requisitions", headers=h).json()} == own
    apps = all_apps(h)
    assert apps and {a["req_id"] for a in apps} <= own


def test_recruiter_sees_only_owned_reqs():
    h = login(REC)
    assert {r["req_id"] for r in client.get("/api/requisitions", headers=h).json()} == reqs_of("recruiter_id", REC)


def test_editing_req_id_param_cannot_reach_foreign_req():
    h = login(HM)
    foreign = next(iter(reqs_of("hiring_manager_id", "U999") or
                        {r[0] for r in db.execute("select req_id from gold.dim_requisition where hiring_manager_id<>?", [HM]).fetchall()}))
    assert client.get("/api/applications", params={"req_id": foreign}, headers=h).json() == []


def test_forged_claims_do_not_widen_access():
    # attacker signs nothing valid: wrong key
    forged = jwt.encode({"sub": ADMIN, "exp": 9999999999, "role": "admin"}, "wrong-key-wrong-key-wrong-key-xxxxxx", algorithm="HS256")
    assert client.get("/api/summary", headers={"Authorization": "Bearer " + forged}).status_code == 401
    # valid token for HM with an added role claim: role is read from DB, claim ignored
    tok = jwt.encode({"sub": HM, "exp": 9999999999, "role": "admin"}, os.environ["JWT_SECRET"], algorithm="HS256")
    r = client.get("/api/summary", headers={"Authorization": "Bearer " + tok}).json()
    assert r["unique_people"]["value"] < 560


def test_extra_user_params_ignored():
    h = login(HM)
    base = client.get("/api/summary", headers=h).json()["unique_people"]["value"]
    spoof = client.get("/api/summary", params={"user_id": ADMIN, "role": "admin"}, headers=h).json()["unique_people"]["value"]
    assert base == spoof < 560


def test_scoped_metrics_are_subset_of_admin():
    adm = client.get("/api/summary", headers=login(ADMIN)).json()
    hm = client.get("/api/summary", headers=login(HM)).json()
    assert adm["unique_people"]["value"] == 560
    assert hm["hires"]["current"] <= adm["hires"]["current"]


def test_unknown_metric_404_and_sql_injection_param_is_data():
    h = login(ADMIN)
    assert client.get("/api/metrics/nope", headers=h).status_code == 404
    r = client.get("/api/metrics/offered_salary_total", params={"department": "x' or '1'='1"}, headers=h)
    assert r.status_code == 200 and r.json()["value"] is None


def test_deleted_user_token_is_rejected():
    tok = jwt.encode({"sub": "U9999", "exp": 9999999999}, os.environ["JWT_SECRET"], algorithm="HS256")
    assert client.get("/api/summary", headers={"Authorization": "Bearer " + tok}).status_code == 401
