import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACK = Path(os.environ.get("ATS_PACK", ROOT / "northbeam_ats_pack"))
DB_PATH = Path(os.environ.get("WAREHOUSE_DB", ROOT / "warehouse" / "northbeam.duckdb"))
