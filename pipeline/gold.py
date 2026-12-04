"""Gold: star schema. Grain stated per table. Surrogate keys are dense integers assigned deterministically."""

SQL = """
create schema if not exists gold;

-- dim_stage: one row per ATS stage
create or replace table gold.dim_stage as
select * from (values (1,'Applied',1,false),(2,'Screen',2,false),(3,'Interview',3,false),(4,'Offer',4,false),
                      (5,'Hired',5,true),(6,'Rejected',6,true),(7,'Withdrawn',6,true)) t(stage_sk,stage_name,stage_order,is_terminal);

-- dim_person: one row per real person (deduplicated candidate records)
create or replace table gold.dim_person as
select row_number() over (order by person_key) person_sk, person_key, full_name, email, first_source, first_seen_at, n_candidate_records
from silver.person;

-- dim_requisition: one row per requisition
create or replace table gold.dim_requisition as
select row_number() over (order by r.req_id) req_sk, r.req_id, r.title, r.department, r.location, r.headcount, r.opened_date, r.closed_date, r.status,
       hm.user_id hiring_manager_id, rc.user_id recruiter_id
from silver.requisition r
left join silver.app_user hm on hm.user_id=r.hiring_manager_id
left join silver.app_user rc on rc.user_id=r.recruiter_id;

-- dim_user: one row per user
create or replace table gold.dim_user as
select row_number() over (order by user_id) user_sk, user_id, name, email, role, department from silver.app_user;

create or replace table gold.dim_date as
select cast(strftime(d,'%Y%m%d') as integer) date_key, d::date as cal_date, year(d) as cal_year, month(d) as cal_month, strftime(d,'%Y-%m') as year_month
from generate_series(date '2025-09-01', date '2026-12-31', interval 1 day) t(d);

-- fact_application: grain = one row per application tied to a valid requisition.
create or replace table gold.fact_application as
with last_ev as (
  select application_id, arg_max(to_stage, event_seq) derived_stage from silver.stage_event group by application_id),
hired as (
  select application_id, min(changed_at) hired_at from silver.stage_event where to_stage='Hired' group by application_id)
select row_number() over (order by a.application_id) application_sk, a.application_id,
       p.person_sk, r.req_sk, a.candidate_id, a.applied_at, cast(strftime(a.applied_at,'%Y%m%d') as integer) applied_date_key,
       s.stage_sk current_stage_sk, le.derived_stage current_stage,
       a.current_stage_src source_current_stage_stale,
       h.hired_at, case when h.hired_at is not null then datediff('day', a.applied_at::date, h.hired_at::date) end days_to_hire,
       h.hired_at is not null is_hired
from silver.application a
join silver.candidate_person cp on cp.candidate_id=a.candidate_id
join gold.dim_person p on p.person_key=cp.person_key
join gold.dim_requisition r on r.req_id=a.req_id
left join last_ev le on le.application_id=a.application_id
left join gold.dim_stage s on s.stage_name=le.derived_stage
left join hired h on h.application_id=a.application_id;

-- fact_stage_history: grain = one row per application per stay in a stage (valid_from inclusive, valid_to exclusive).
create or replace table gold.fact_stage_history as
select row_number() over (order by e.application_id, e.event_seq) stage_history_sk,
       fa.application_sk, s.stage_sk, e.changed_at valid_from,
       coalesce(lead(e.changed_at) over (partition by e.application_id order by e.event_seq), timestamp '9999-12-31') valid_to,
       lead(e.changed_at) over (partition by e.application_id order by e.event_seq) is null is_current,
       e.event_seq
from silver.stage_event e
join gold.fact_application fa on fa.application_id=e.application_id
join gold.dim_stage s on s.stage_name=e.to_stage;

-- fact_offer: grain = one row per offer extended against an application tied to a valid requisition.
create or replace table gold.fact_offer as
select row_number() over (order by o.offer_id) offer_sk, o.offer_id, fa.application_sk, fa.req_sk, fa.person_sk,
       o.offered_at, o.decided_at, o.status, o.status in ('accepted','declined') is_decided, o.status='accepted' is_accepted,
       o.salary_inr, o.salary_unit_corrected, o.currency
from silver.offer o join gold.fact_application fa on fa.application_id=o.application_id;

-- fact_interview: grain = one row per scheduled interview on a valid application.
create or replace table gold.fact_interview as
select row_number() over (order by i.interview_id) interview_sk, i.interview_id, fa.application_sk, u.user_sk interviewer_user_sk,
       i.scheduled_at, i.type, i.outcome, i.score
from silver.interview i join gold.fact_application fa on fa.application_id=i.application_id
left join gold.dim_user u on u.user_id=i.interviewer_id;

-- data-quality ledger: what was excluded and why
create or replace table gold.dq_summary as
select 'applications_quarantined_no_requisition' check_name, count(*) n from silver.quarantine_application
union all select 'offers_salary_unit_corrected', count(*) from silver.offer where salary_unit_corrected
union all select 'candidate_records', count(*) from silver.candidate
union all select 'unique_people', count(*) from silver.person
union all select 'applications_stale_current_stage', count(*) from gold.fact_application where source_current_stage_stale<>current_stage;
"""


def build(con):
    con.execute(SQL)
