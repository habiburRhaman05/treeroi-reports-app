"""Where things live. Import this first: it also puts checks/ on the import path."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "checks"))
from config import DATA_DIR  # noqa: E402

AUDITS = DATA_DIR / "data"  # one saved audit per business
OUT = DATA_DIR / "Generated Reports"  # built report files
AUDITS.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
DEFAULTS = HERE / "defaults.json"  # Chris's assumptions, plan and signature: the starting point of every audit
