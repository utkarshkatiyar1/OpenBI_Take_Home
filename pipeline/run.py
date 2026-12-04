import duckdb

from . import bronze, gold, silver
from .config import DB_PATH


def main():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    counts = bronze.load(con)
    silver.build(con)
    gold.build(con)
    print("bronze rows:", counts)
    for t in ("dim_person", "dim_requisition", "fact_application", "fact_stage_history", "fact_offer", "fact_interview"):
        print(f"gold.{t}:", con.execute(f"select count(*) from gold.{t}").fetchone()[0])
    print(con.execute("select * from gold.dq_summary").fetchall())
    con.close()


if __name__ == "__main__":
    main()
