"""Row-level security. The ONLY place that decides which rows a user can see.

Every data/metric query reads the per-connection temp views v_* created here, never gold.* directly.
Scope is derived from the user's id (taken from a verified token) looked up in gold.dim_user + dim_requisition.
No request parameter feeds into it. Unknown role => empty scope (deny by default).
"""

VIEWS = ("v_requisition", "v_application", "v_stage_history", "v_offer", "v_interview", "v_person", "v_stage")


def allowed_req_sks(con, user_id):
    row = con.execute("select role from gold.dim_user where user_id = ?", [user_id]).fetchone()
    if row is None:
        return []
    role = row[0]
    if role == "admin":
        return None  # unrestricted
    col = {"recruiter": "recruiter_id", "hiring_manager": "hiring_manager_id"}.get(role)
    if col is None:
        return []
    return [r[0] for r in con.execute(f"select req_sk from gold.dim_requisition where {col} = ?", [user_id]).fetchall()]


def build_views(con, user_id):
    """Create scoped temp views on `con` (a per-request cursor). Returns role."""
    reqs = allowed_req_sks(con, user_id)
    role = con.execute("select role from gold.dim_user where user_id = ?", [user_id]).fetchone()
    role = role[0] if role else None
    if reqs is None:
        cond = "true"
    elif not reqs:
        cond = "false"
    else:
        cond = "req_sk in (" + ",".join(str(int(x)) for x in reqs) + ")"  # ints from our own table
    con.execute(f"create or replace temp view v_requisition as select * from gold.dim_requisition where {cond}")
    con.execute(f"create or replace temp view v_application as select * from gold.fact_application where {cond}")
    con.execute("create or replace temp view v_stage_history as select h.* from gold.fact_stage_history h "
                "where h.application_sk in (select application_sk from v_application)")
    con.execute(f"create or replace temp view v_offer as select * from gold.fact_offer where {cond}")
    con.execute("create or replace temp view v_interview as select i.* from gold.fact_interview i "
                "where i.application_sk in (select application_sk from v_application)")
    if role == "admin":
        con.execute("create or replace temp view v_person as select * from gold.dim_person")
    else:
        con.execute("create or replace temp view v_person as select * from gold.dim_person "
                    "where person_sk in (select person_sk from v_application)")
    con.execute("create or replace temp view v_stage as select * from gold.dim_stage")
    return role
