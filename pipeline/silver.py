"""Silver: typed, trimmed, deduplicated, conformed. Rebuilt from latest Bronze batch (deterministic)."""
import re

TABLES = ["candidates", "applications", "stage_events", "requisitions", "users", "interviews", "offers"]

SQL = """
create schema if not exists silver;

-- candidate records (one per source id), cleaned
create or replace table silver.candidate as
select upper(trim(candidate_id)) candidate_id,
       clean_name(full_name) full_name,
       lower(trim(email)) email,
       right(regexp_replace(phone,'[^0-9]','','g'),10) phone10,
       trim(source) source,
       try_cast(created_at as timestamp) created_at
from (select * from b_candidates qualify row_number() over (partition by upper(trim(candidate_id)) order by _row_num desc)=1);

-- person = one human. Key: normalised phone (email is derived from name and collides across namesakes).
create or replace table silver.person as
select phone10 person_key,
       arg_max(full_name, created_at) full_name,
       arg_max(email, created_at) email,
       arg_min(source, created_at) first_source,
       min(created_at) first_seen_at,
       count(*) n_candidate_records
from silver.candidate group by phone10;

create or replace table silver.candidate_person as
select candidate_id, phone10 person_key from silver.candidate;

create or replace table silver.requisition as
select upper(trim(req_id)) req_id, trim(title) title, trim(department) department, trim(location) location,
       upper(trim(hiring_manager_id)) hiring_manager_id, upper(trim(recruiter_id)) recruiter_id,
       try_cast(headcount as integer) headcount, try_cast(opened_date as date) opened_date,
       try_cast(closed_date as date) closed_date, lower(trim(status)) status
from (select * from b_requisitions qualify row_number() over (partition by upper(trim(req_id)) order by _row_num desc)=1);

create or replace table silver.app_user as
select upper(trim(user_id)) user_id, trim(name) name, lower(trim(email)) email, lower(trim(role)) role, trim(department) department
from (select * from b_users qualify row_number() over (partition by upper(trim(user_id)) order by _row_num desc)=1);

create or replace table silver.application_all as
select upper(trim(application_id)) application_id, upper(trim(candidate_id)) candidate_id, upper(trim(req_id)) req_id,
       try_cast(applied_at as timestamp) applied_at, trim(current_stage) current_stage_src,
       lower(is_active)='true' is_active_src
from (select * from b_applications qualify row_number() over (partition by upper(trim(application_id)) order by _row_num desc)=1);

-- applications that cannot be tied to a requisition: quarantined, not silently dropped
create or replace table silver.quarantine_application as
select a.*, 'req_id not in requisitions' reason from silver.application_all a
where a.req_id not in (select req_id from silver.requisition);

create or replace table silver.application as
select * from silver.application_all where req_id in (select req_id from silver.requisition);

create or replace table silver.stage_event as
select upper(trim(event_id)) event_id, upper(trim(application_id)) application_id,
       nullif(trim(from_stage),'') from_stage, trim(to_stage) to_stage,
       try_cast(changed_at as timestamp) changed_at, try_cast(event_seq as integer) event_seq,
       upper(trim(changed_by)) changed_by
from (select * from b_stage_events qualify row_number() over (partition by upper(trim(event_id)) order by _row_num desc)=1)
where upper(trim(application_id)) in (select application_id from silver.application_all);

create or replace table silver.interview as
select upper(trim(interview_id)) interview_id, upper(trim(application_id)) application_id,
       try_cast(scheduled_at as timestamp) scheduled_at, upper(trim(interviewer_id)) interviewer_id,
       trim(type) type, lower(trim(outcome)) outcome, try_cast(score as integer) score
from (select * from b_interviews qualify row_number() over (partition by upper(trim(interview_id)) order by _row_num desc)=1);

-- Offers: salary for some rows is stored in paise (x100). No genuine value lies between 3,000,000 and 90,000,000,
-- so >= 10,000,000 is treated as paise and divided by 100. The row is flagged.
create or replace table silver.offer as
select upper(trim(offer_id)) offer_id, upper(trim(application_id)) application_id, trim(department) department_src,
       try_cast(offered_at as date) offered_at, try_cast(annual_salary as double) salary_src,
       case when try_cast(annual_salary as double) >= 10000000 then try_cast(annual_salary as double)/100
            else try_cast(annual_salary as double) end salary_inr,
       try_cast(annual_salary as double) >= 10000000 salary_unit_corrected,
       upper(trim(currency)) currency, lower(trim(status)) status, try_cast(decided_at as date) decided_at
from (select * from b_offers qualify row_number() over (partition by upper(trim(offer_id)) order by _row_num desc)=1);
"""


def clean_name(s):
    if s is None:
        return None
    return re.sub(r"\s+", " ", s.strip()).title()


def build(con):
    con.create_function("clean_name", clean_name, ["VARCHAR"], "VARCHAR", null_handling="special")
    for t in TABLES:
        con.execute(
            f"create or replace temp view b_{t} as select * from bronze.{t} "
            f"where _batch_id=(select arg_max(_batch_id,_loaded_at) from bronze.{t})"
        )
    con.execute(SQL)
