"""leads.db: one row per business (owner, phone, email, notes: private, never put in a report), every audit saved with its evidence, and every report build.
It remembers what was already fetched, so a business is not paid for twice. Lives next to cache.db (DATA_DIR); never commit it."""
import json
import re
import sqlite3
from datetime import datetime

import paths

DB = paths.DATA_DIR / "leads.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (slug TEXT PRIMARY KEY, company TEXT, owner TEXT, phone TEXT, email TEXT, website TEXT, city TEXT, state TEXT, notes TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS audits (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL, saved_at TEXT, checked_on TEXT, rating REAL, reviews INTEGER, est_low INTEGER, est_high INTEGER, audit TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS builds (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL, built_at TEXT, files TEXT);
CREATE TABLE IF NOT EXISTS research (slug TEXT PRIMARY KEY, saved_at TEXT, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audits_slug ON audits(slug, id);
"""


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def save_audit(S: dict, files=None, notes: str = "") -> str:
    """Saves the business (a blank value never wipes a saved one), the whole audit with its evidence, and, when given, the files just built. Returns the slug."""
    b = S["biz"]
    s = slug(b["company"])
    now = datetime.now().isoformat(timespec="seconds")
    r = S.get("reviews") or {}
    lo = hi = None
    try:
        import model

        T = model.compute(S)["T"]
        lo, hi = round(T["revLo"]), round(T["revHi"])
    except Exception:  # noqa: BLE001 - an unfinished audit is still worth keeping
        pass
    with _conn() as c:
        c.execute("INSERT INTO leads(slug,company,owner,phone,email,website,city,state,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(slug) DO UPDATE SET "
                  + ",".join(f"{k}=COALESCE(NULLIF(excluded.{k},''),{k})" for k in ("company", "owner", "phone", "email", "website", "city", "state", "notes")) + ",updated_at=excluded.updated_at",
                  (s, b.get("company"), ((S.get("evidence") or {}).get("lead") or {}).get("owner_name") or b.get("owner") or "", b.get("phone") or "", b.get("email") or "", b.get("website") or "", b.get("city"), b.get("state"), notes, now, now))
        c.execute("INSERT INTO audits(slug,saved_at,checked_on,rating,reviews,est_low,est_high,audit) VALUES(?,?,?,?,?,?,?,?)",
                  (s, now, b.get("date"), r.get("rating"), r.get("count"), lo, hi, json.dumps(S, ensure_ascii=False)))
        if files:
            c.execute("INSERT INTO builds(slug,built_at,files) VALUES(?,?,?)", (s, now, json.dumps(files)))
    return s


def save_research(slug_: str, data: dict) -> None:
    """The background found for a call (owner, family owned, years, services, each with its source)."""
    with _conn() as c:
        c.execute("INSERT INTO research(slug,saved_at,data) VALUES(?,?,?) ON CONFLICT(slug) DO UPDATE SET saved_at=excluded.saved_at, data=excluded.data",
                  (slug_, datetime.now().isoformat(timespec="seconds"), json.dumps(data, ensure_ascii=False)))


def get_research(slug_: str):
    with _conn() as c:
        row = c.execute("SELECT data FROM research WHERE slug=?", (slug_,)).fetchone()
    return row and json.loads(row["data"])


def all_latest():
    """One row per business, newest first: {slug, label, saved_at}, for the builder's list of saved reports."""
    with _conn() as c:
        rows = c.execute("SELECT l.slug, l.company, l.city, l.state, a.checked_on, a.saved_at FROM leads l JOIN audits a ON a.id = (SELECT MAX(id) FROM audits WHERE slug = l.slug) ORDER BY a.saved_at DESC").fetchall()
    return [{"slug": r["slug"], "label": f"{r['company']}, {r['city']} {r['state']} ({r['checked_on']})", "saved_at": r["saved_at"]} for r in rows]


def get_audit(slug_: str):
    with _conn() as c:
        row = c.execute("SELECT audit FROM audits WHERE slug=? ORDER BY id DESC LIMIT 1", (slug_,)).fetchone()
    return row and json.loads(row["audit"])


def latest(name: str):
    """The newest saved audit for a business name: {saved_at, audit}, or None."""
    with _conn() as c:
        row = c.execute("SELECT saved_at, audit FROM audits WHERE slug=? ORDER BY id DESC LIMIT 1", (slug(name),)).fetchone()
    return row and {"saved_at": row["saved_at"], "audit": json.loads(row["audit"])}


if __name__ == "__main__":  # offline self-check on a throwaway file
    import tempfile
    from pathlib import Path

    DB = Path(tempfile.mkdtemp()) / "t.db"
    S = {"biz": {"company": "Acme Tree & Co", "city": "Austin", "state": "TX", "date": "2026-11-02", "phone": "(555) 010-0000", "owner": "Sam"}, "reviews": {"rating": 4.8, "count": 51}}
    assert save_audit(S, files=["a.html"]) == "acme-tree-co"
    S["biz"]["phone"] = ""  # a blank later save must not wipe the phone
    save_audit(S)
    with _conn() as c:
        assert c.execute("SELECT phone FROM leads").fetchone()[0] == "(555) 010-0000"
        assert c.execute("SELECT COUNT(*) FROM audits").fetchone()[0] == 2 and c.execute("SELECT COUNT(*) FROM builds").fetchone()[0] == 1
    assert latest("ACME tree & co")["audit"]["reviews"]["count"] == 51 and latest("nobody") is None
    print("db ok")
