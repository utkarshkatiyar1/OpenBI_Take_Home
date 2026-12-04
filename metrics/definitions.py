"""THE metric layer. Every metric is defined here, once. API and frontend only render what this returns.

If a definition changes, this is the only file that changes. All SQL reads the scoped v_* views (see scope.py),
so every metric is automatically row-level-secure.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    unit: str
    description: str
    sql: str  # must return one row, one column named `value`
    higher_is_better: bool | None = None
    decimals: int | None = None  # rounding applied once, in compute(), half-to-even


REGISTRY: dict[str, Metric] = {}


def _m(**kw):
    m = Metric(**kw)
    REGISTRY[m.name] = m
    return m


_m(name="unique_people", label="Unique people in pool", unit="count",
   description="Distinct people (candidate records deduplicated on normalised phone) visible to the user.",
   sql="select count(*) as value from v_person")

_m(name="pipeline_at_stage", label="Applications at stage (as at date)", unit="count",
   description="Applications whose stage-history interval contains the close of $as_of (valid_from <= t < valid_to).",
   sql="""select count(distinct h.application_sk) as value
          from v_stage_history h join v_stage s on s.stage_sk = h.stage_sk
          where s.stage_name = $stage
            and h.valid_from <  cast($as_of as date) + interval 1 day
            and h.valid_to   >= cast($as_of as date) + interval 1 day""")

_m(name="time_to_hire_median_days", label="Median time to hire (days)", unit="days",
   description="Median whole calendar days from application submitted to Hired, for hires dated within [$start, $end].",
   sql="""select median(datediff('day', cast(applied_at as date), cast(hired_at as date))) as value from v_application
          where hired_at is not null and cast(hired_at as date) between cast($start as date) and cast($end as date)""",
   higher_is_better=False)

_m(name="hires", label="Hires", unit="count",
   description="Applications that reached Hired within [$start, $end].",
   sql="""select count(*) as value from v_application
          where hired_at is not null and cast(hired_at as date) between cast($start as date) and cast($end as date)""",
   higher_is_better=True)

_m(name="offer_acceptance_rate", label="Offer acceptance rate (%)", unit="percent",
   description="accepted / (accepted + declined) x 100; open offers excluded. If $start/$end given, by decided_at.",
   sql="""select 100.0 * sum(case when status = 'accepted' then 1 else 0 end) / nullif(count(*), 0) as value
          from v_offer
          where status in ('accepted', 'declined')
            and ($start is null or decided_at >= cast($start as date))
            and ($end   is null or decided_at <= cast($end as date))""",
   higher_is_better=True, decimals=1)

_m(name="offered_salary_total", label="Total annual offered salary (INR)", unit="inr",
   description="Sum of annual_salary_inr (paise-stored rows normalised) over all offers, any status, for requisitions in $department.",
   sql="""select sum(o.salary_inr) as value from v_offer o join v_requisition r on r.req_sk = o.req_sk
          where r.department = $department""")

STAGE_CONVERSION_SQL = """
with reached as (
  select h.application_sk, s.stage_name from v_stage_history h join v_stage s on s.stage_sk = h.stage_sk
  group by all),
cohort as (
  select application_sk from v_application
  where ($start is null or cast(applied_at as date) >= cast($start as date))
    and ($end   is null or cast(applied_at as date) <= cast($end as date)))
select 100.0 * count(distinct case when t.stage_name = $to_stage then t.application_sk end)
             / nullif(count(distinct case when f.stage_name = $from_stage then f.application_sk end), 0) as value
from cohort c
left join reached f on f.application_sk = c.application_sk and f.stage_name = $from_stage
left join reached t on t.application_sk = c.application_sk and t.stage_name = $to_stage
where f.application_sk is not null
"""
_m(name="stage_conversion", label="Stage conversion (%)", unit="percent",
   description="Of applications (applied within [$start,$end]) that ever reached $from_stage, % that ever reached $to_stage.",
   sql=STAGE_CONVERSION_SQL, higher_is_better=True, decimals=1)

FUNNEL = [("Applied", "Screen"), ("Screen", "Interview"), ("Interview", "Offer"), ("Offer", "Hired")]
DEFAULT_START, DEFAULT_END = date(2026, 1, 1), date(2026, 6, 30)


def compute(con, name, **params):
    m = REGISTRY[name]
    bind = {k: params.get(k) for k in _param_names(m.sql)}
    value = con.execute(m.sql, bind).fetchone()[0]
    if value is not None and not isinstance(value, (int, float)):
        value = float(value)
    if value is not None and m.decimals is not None:
        value = float(Decimal(repr(float(value))).quantize(Decimal(1).scaleb(-m.decimals), rounding=ROUND_HALF_EVEN))
    return {"name": m.name, "label": m.label, "unit": m.unit, "value": value, "params": {k: str(v) if v is not None else None for k, v in bind.items()}}


def _param_names(sql):
    import re
    return sorted(set(re.findall(r"\$([a-z_]+)", sql)))


def period_over_period(con, name, start: date, end: date, **params):
    """Current window vs. the equal-length window immediately before it. Delta arithmetic lives here, not in the UI."""
    span = (end - start).days + 1
    pstart, pend = start - timedelta(days=span), start - timedelta(days=1)
    cur = compute(con, name, start=start, end=end, **params)["value"]
    prev = compute(con, name, start=pstart, end=pend, **params)["value"]
    delta = None if cur is None or prev is None else round(cur - prev, 1)
    pct = None if delta is None or not prev else round(100.0 * delta / prev, 1)
    m = REGISTRY[name]
    good = None if delta is None or m.higher_is_better is None or delta == 0 else (delta > 0) == m.higher_is_better
    return {"name": name, "label": m.label, "unit": m.unit, "current": cur, "previous": prev, "delta": delta,
            "delta_pct": pct, "improved": good,
            "current_period": [str(start), str(end)], "previous_period": [str(pstart), str(pend)]}


def funnel(con, start=None, end=None):
    return [{"from": a, "to": b, **compute(con, "stage_conversion", from_stage=a, to_stage=b, start=start, end=end)} for a, b in FUNNEL]


def summary(con, start: date = DEFAULT_START, end: date = DEFAULT_END, as_of: date = date(2026, 3, 31)):
    return {
        "period": [str(start), str(end)],
        "unique_people": compute(con, "unique_people"),
        "pipeline_at_offer": compute(con, "pipeline_at_stage", stage="Offer", as_of=as_of),
        "time_to_hire": period_over_period(con, "time_to_hire_median_days", start, end),
        "hires": period_over_period(con, "hires", start, end),
        "offer_acceptance": compute(con, "offer_acceptance_rate"),
        "offer_acceptance_pop": period_over_period(con, "offer_acceptance_rate", start, end),
        "engineering_offered_salary": compute(con, "offered_salary_total", department="Engineering"),
        "funnel": funnel(con, start, end),
    }
