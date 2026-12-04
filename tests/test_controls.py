"""The five control totals (CONTROL_TOTALS.txt), read through the metric layer as an unrestricted admin.
Expected values are the published controls, not re-derived SQL."""
from datetime import date

import duckdb
import pytest

from metrics import definitions as M
from metrics.scope import build_views
from pipeline.config import DB_PATH


@pytest.fixture(scope="module")
def adm():
    base = duckdb.connect(str(DB_PATH), read_only=True)
    uid = base.execute("select user_id from gold.dim_user where role='admin' order by user_id").fetchone()[0]
    con = base.cursor()
    build_views(con, uid)
    return con


def test_1_unique_people(adm):
    assert M.compute(adm, "unique_people")["value"] == 560


def test_2_offer_stage_as_at_31_march(adm):
    assert M.compute(adm, "pipeline_at_stage", stage="Offer", as_of=date(2026, 3, 31))["value"] == 32


def test_3_median_time_to_hire(adm):
    v = M.compute(adm, "time_to_hire_median_days", start=date(2026, 1, 1), end=date(2026, 6, 30))["value"]
    assert round(v) == 58, v


def test_4_engineering_offered_salary(adm):
    assert M.compute(adm, "offered_salary_total", department="Engineering")["value"] == 200_700_000


def test_5_offer_acceptance(adm):
    assert M.compute(adm, "offer_acceptance_rate")["value"] == 51.2
