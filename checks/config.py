"""Settings the checks read. DATA_DIR holds cache.db, data/ (saved audits) and out/ (built reports): the project folder locally, the mounted disk on a host."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("DATA_DIR") or Path(__file__).resolve().parent.parent)
DATA_DIR.mkdir(parents=True, exist_ok=True)
LAUNCH_ARGS = ["--no-sandbox"] if os.environ.get("CHROMIUM_NO_SANDBOX") else []  # needed for Chromium as root in Docker
