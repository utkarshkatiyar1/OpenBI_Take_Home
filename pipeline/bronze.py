"""Bronze: land the seven files as-is (all VARCHAR) + lineage columns.

Idempotent: a batch is keyed by the file's sha256. Re-landing the same file
replaces that batch's rows; a changed file lands as a new batch (history kept).
Silver reads only the latest batch per table.
"""
import csv
import hashlib
import json
from datetime import datetime, timezone

import openpyxl
import pandas as pd

from .config import PACK

SOURCES = {
    "candidates": "candidates.csv",
    "applications": "applications.csv",
    "stage_events": "stage_events.csv",
    "requisitions": "requisitions.json",
    "users": "users.json",
    "interviews": "interviews.json",
    "offers": "offers.xlsx",
}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _s(v):
    if v is None:
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat(sep=" ")
    return str(v)


def _read(path):
    if path.suffix == ".csv":
        with open(path, encoding="utf-8", newline="") as f:
            return [dict(r) for r in csv.DictReader(f)]
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    ws = openpyxl.load_workbook(path, read_only=True).active
    rows = ws.iter_rows(values_only=True)
    head = next(rows)
    return [dict(zip(head, r)) for r in rows]


def load(con):
    con.execute("create schema if not exists bronze")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    counts = {}
    for name, fname in SOURCES.items():
        path = PACK / fname
        sha = _sha(path)
        rows = _read(path)
        df = pd.DataFrame([{k: _s(v) for k, v in r.items()} for r in rows]).astype("string")
        df["_source_file"] = fname
        df["_file_sha256"] = sha
        df["_batch_id"] = sha[:12]
        df["_loaded_at"] = now
        df["_row_num"] = range(1, len(df) + 1)
        con.register("_stg", df)
        con.execute(f"create table if not exists bronze.{name} as select * from _stg where false")
        con.execute(f"delete from bronze.{name} where _file_sha256 = ?", [sha])
        con.execute(f"insert into bronze.{name} select * from _stg")
        con.unregister("_stg")
        counts[name] = len(df)
    return counts
