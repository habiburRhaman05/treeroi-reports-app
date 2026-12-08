"""SQLite cache: (namespace, key) -> JSON value. Used to avoid repeat API calls and to resume batch runs."""
import contextvars
import json
import sqlite3
import time
from pathlib import Path

from config import DATA_DIR

DB_PATH = DATA_DIR / "cache.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (namespace, key)
)
"""


# Set for one run to ignore saved results and fetch everything again (new data is still saved). Per-run via contextvars, so another
# run in the same process keeps using its cache. Location lists and the daily usage counter are never bypassed.
FRESH = contextvars.ContextVar("cache_fresh", default=False)
_ALWAYS_CACHED = {"geo", "usage"}


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(_SCHEMA)
    return conn


def get(namespace: str, key: str):
    if FRESH.get() and namespace not in _ALWAYS_CACHED:
        return None
    with _conn() as conn:
        row = conn.execute(
            "SELECT value FROM cache WHERE namespace = ? AND key = ?", (namespace, key)
        ).fetchone()
    return json.loads(row[0]) if row else None


def set(namespace: str, key: str, value) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO cache (namespace, key, value, created_at) VALUES (?, ?, ?, ?)",
            (namespace, key, json.dumps(value), time.time()),
        )


def has(namespace: str, key: str) -> bool:
    with _conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM cache WHERE namespace = ? AND key = ?", (namespace, key)
        ).fetchone()
    return row is not None


def cached(namespace: str):
    """Decorator: cache a function's JSON-serializable return value by its first arg (the key)."""

    def wrap(fn):
        def inner(key, *args, **kwargs):
            existing = get(namespace, key)
            if existing is not None:
                return existing
            result = fn(key, *args, **kwargs)
            set(namespace, key, result)
            return result

        return inner

    return wrap
