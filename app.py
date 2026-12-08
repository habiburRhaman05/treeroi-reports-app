"""TreeROI Growth Report Builder. python app.py, then open http://127.0.0.1:8300
Serves Chris's builder page (templates/builder.html) behind the report password, plus three calls it uses:
  /api/audit-job  fill the audit from DataForSEO and the other checks (one business at a time)
  /api/preview  render the final report for the Report tab
  /api/build    write the report files for the business on screen"""
import hashlib
import hmac
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import quote

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from jinja2 import Environment, FileSystemLoader, select_autoescape

import build
import lock
import missing
import paths
import render

HERE = Path(__file__).resolve().parent
load_dotenv(HERE / ".env")
env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=select_autoescape(["j2"]))
app = FastAPI()
LOCK = threading.Lock()  # one collection at a time: it drives a browser and shares the saved-results database
VERSIONS = {"prospect": "client.html", "review": "review.html", "missing": "missing-data.md"}
LABELS = {"prospect": "Report to send (details open with the password)", "review": "Internal review copy (never send)", "missing": "Missing data list (internal)"}


def _token():
    return hmac.new(os.environ.get("REPORT_PASSWORD", "").encode(), b"treeroi-report-builder", hashlib.sha256).hexdigest()


@app.middleware("http")
async def gate(request: Request, call_next):
    """Nothing is shown without the report password: every page except /login redirects there."""
    if request.url.path != "/login" and not (os.environ.get("REPORT_PASSWORD", "").strip() and hmac.compare_digest(request.cookies.get("rb", ""), _token())):
        return RedirectResponse("/login", status_code=303)
    return await call_next(request)


@app.get("/login", response_class=HTMLResponse)
def login_page(bad: int = 0):
    return env.get_template("app_login.html.j2").render(bad=bad, unset=not os.environ.get("REPORT_PASSWORD", "").strip())


@app.post("/login")
def login(password: str = Form("")):
    real = os.environ.get("REPORT_PASSWORD", "")
    if not real.strip() or not hmac.compare_digest(password.encode(), real.encode()):
        return RedirectResponse("/login?bad=1", status_code=303)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie("rb", _token(), httponly=True, samesite="strict")
    return r


@app.get("/logout")
def logout():
    r = RedirectResponse("/login", status_code=303)
    r.delete_cookie("rb")
    return r


@app.get("/", response_class=HTMLResponse)
def builder():
    return HTMLResponse((HERE / "templates" / "builder.html").read_text(encoding="utf-8"))


def fail(msg, code=400):
    return JSONResponse({"error": msg}, status_code=code)


def slug_of(S):
    return re.sub(r"[^a-z0-9]+", "-", S["biz"]["company"].lower()).strip("-")


class Stopped(Exception):
    """Raised inside a running fetch when the user pressed Stop."""


JOBS = {}  # job id -> {"state": queued|running|done|error, "step": text, "result": audit data, "error": text}


def _run_job(jid, lead, spend, fresh=False):
    import cache
    import collect

    job = JOBS[jid]

    def progress(step, detail=""):
        if job.get("cancel"):  # checked before every search and every check, so a stop takes effect within moments (a check already running finishes first)
            raise Stopped()
        if job["current"] and job["current"] != step:
            job["done"].append(job["current"])
        job.update(current=step, detail=detail)

    try:
        with LOCK:
            if job.get("cancel"):  # stopped while waiting in line
                raise Stopped()
            job.update(state="running", started=time.time())
            tok = cache.FRESH.set(fresh)  # fresh: ignore saved results for this run; otherwise only what is missing or failed is fetched
            try:
                S = collect.collect(lead, spend=spend, progress=progress)
            finally:
                cache.FRESH.reset(tok)
            try:  # keep what was just paid for even if the report is never built
                import db

                db.save_audit(S)
            except Exception:  # noqa: BLE001 - the fetch result still goes to the page
                pass
        job.update(done=[s for s, _ in collect.STEPS], current=None, detail="")
        job.update(state="done", result={k: S[k] for k in ("biz", "volumesVerified", "keywords", "nearbySearches", "cityPages", "reviews", "competitors", "web", "gbp", "paid", "ops", "evidence")})
    except Stopped:  # nothing is saved to the audit; the checks that finished stay in cache.db, so they are not paid for again
        job.update(state="stopped", current=None, detail="")
    except Exception as exc:  # noqa: BLE001 - shown to the user instead of a blank error
        job.update(state="error", error=f"Collection failed: {exc}")


@app.post("/api/audit-job")
async def api_collect(request: Request):
    """Starts the collection in the background and returns at once: a live fetch takes minutes, longer than a browser will wait on one request."""
    b = await request.json()
    name, url, city, state = (str(b.get(k) or "").strip() for k in ("name", "url", "city", "state"))
    skip_site = bool(b.get("skip_site"))
    if url and not re.match(r"https?://", url, re.I):  # "jaxtree.com" typed without https:// made the website and speed checks fail
        url = "https://" + url
    if b.get("fresh") and not b.get("spend"):
        return fail("A fresh report needs live checks. Tick “Run live checks”, or use Get missing data.")
    if not (name and (url or skip_site) and city and state):
        return fail("Enter name, website, city and state.")
    if state.lower() in ("or", "oregon"):
        return fail("Oregon is Monkeyman’s home market, so these leads are skipped.")
    lead = {"id": re.sub(r"[^a-z0-9]+", "-", f"{name}-{state}".lower()).strip("-"), "name": name, "url": url, "city": city, "state": state.upper(), "owner_name": str(b.get("owner") or "").strip(), "skip_site": skip_site}
    import collect

    jid = os.urandom(6).hex()
    JOBS[jid] = {"state": "queued", "steps": [{"id": i, "label": t} for i, t in collect.STEPS], "done": [], "current": None, "detail": "Waiting for the previous fetch to finish" if LOCK.locked() else "Starting", "started": time.time()}
    threading.Thread(target=_run_job, args=(jid, lead, bool(b.get("spend")), bool(b.get("fresh"))), daemon=True).start()
    return {"job": jid}


@app.post("/api/audit-job/{jid}/stop")
def api_stop(jid: str):
    job = JOBS.get(jid)
    if not job:
        return fail("Unknown fetch.", 404)
    if job["state"] in ("queued", "running"):
        job["cancel"] = True
    return {"state": job["state"]}


@app.get("/api/audit-job/{jid}")
def api_collect_status(jid: str):
    job = JOBS.get(jid)
    if not job:
        return fail("Unknown fetch. Press Fetch again.", 404)
    return {**{k: job.get(k) for k in ("state", "steps", "done", "current", "detail", "result", "error")}, "elapsed": round(time.time() - job["started"])}


@app.get("/api/audits")
def api_audits():
    """Every saved report: the businesses in leads.db first (newest first), then older audits that only exist as files in data/."""
    import db

    rows, seen = [], set()
    try:
        for r in db.all_latest():
            rows.append({"id": "db:" + r["slug"], "label": r["label"]})
            seen.add(r["slug"])
    except Exception:  # noqa: BLE001 - the files below still load
        pass
    for p in sorted(paths.AUDITS.glob("*.json"), key=lambda p: -p.stat().st_mtime):
        try:
            b = json.loads(p.read_text(encoding="utf-8"))["biz"]
            if db.slug(b["company"]) not in seen:
                rows.append({"id": p.stem, "label": f"{b['company']}, {b['city']} {b['state']} ({b['date']})"})
        except Exception:  # noqa: BLE001 - a file that no longer loads is skipped
            continue
    return rows


@app.get("/api/balance")
def api_balance():
    """What is left of the DataForSEO credit (asking is free), shown beside the page title."""
    try:
        import dataforseo_client

        return {"balance": round(float(dataforseo_client.get("appendix/user_data")[0]["money"]["balance"]), 2)}
    except Exception as exc:  # noqa: BLE001
        return fail(str(exc)[:120], 502)


@app.get("/api/lead")
def api_lead(name: str = ""):
    """The newest saved audit for this business name, so the builder can warn before paying for it again."""
    import db

    return db.latest(name) or {}


@app.get("/api/audit/{aid}")
def api_audit(aid: str):
    if aid.startswith("db:") and re.fullmatch(r"[a-z0-9-]+", aid[3:]):
        import db

        found = db.get_audit(aid[3:])
        return found or fail("Not found.", 404)
    p = paths.AUDITS / f"{aid}.json"
    if not re.fullmatch(r"[a-z0-9-]+", aid) or not p.exists():
        return fail("Not found.", 404)
    return json.loads(p.read_text(encoding="utf-8"))


def _audit(b):
    S = b.get("S")
    if not isinstance(S, dict) or not (S.get("biz") or {}).get("company") or not (S["biz"].get("date") or ""):
        raise ValueError("Add the company name and date first.")
    return S


@app.post("/api/open")
async def api_open(request: Request):
    """Reads the audit saved inside a report file. It is encrypted, so only this server (which has the password) can open it."""
    import re as _re

    m = _re.search(r'id="treeroi-data">([^<]+)</script>', str((await request.json()).get("html") or ""))
    if not m:
        return fail("No saved audit found in that file. It may be the older locked version, or not a report from this builder.")
    try:
        return json.loads(lock.decrypt(m.group(1), os.environ.get("REPORT_PASSWORD", "")))["audit"]
    except Exception:  # noqa: BLE001 - wrong key or damaged file
        return fail("That report was built with a different report password, so its saved audit cannot be opened.")


@app.post("/api/preview")
async def api_preview(request: Request):
    b = await request.json()
    try:
        return {"html": render.render(_audit(b), b.get("version") if b.get("version") in ("prospect", "call", "review") else "prospect", os.environ.get("REPORT_PASSWORD", "").strip())}
    except Exception as exc:  # noqa: BLE001
        return fail(str(exc))


@app.post("/api/build")
async def api_build(request: Request):
    b = await request.json()
    try:
        S = _audit(b)
        slug = slug_of(S)
        if not slug:
            return fail("Add the company name first.")
        data = paths.AUDITS / f"{slug}.json"
        data.write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
        build.build(data)
        import db

        db.save_audit(S, files=[f"{slug}-{v}" for v in VERSIONS.values()])  # the full audit with phone and email, private; reports never carry them
    except SystemExit as exc:  # build.py stops when REPORT_PASSWORD is missing
        return fail(str(exc))
    except Exception as exc:  # noqa: BLE001
        return fail(str(exc), 500)
    return {"missing": len(missing.find_missing(S)), "files": [{"label": LABELS[k], "url": f"/out/{slug}-{v}"} for k, v in VERSIONS.items()]}


@app.post("/api/owner")
async def api_owner(request: Request):
    """One deliberate click = one DataForSEO AI Mode search, about $0.004 (saved afterwards, so asking again is free)."""
    b = await request.json()
    name, city, state = (str(b.get(k) or "").strip() for k in ("name", "city", "state"))
    if not (name and city and state):
        return fail("Enter company, city and state first.")
    import owner

    return owner.run(name, city, state)


@app.get("/api/sms-defaults")
def api_sms_defaults():
    return {"base": os.environ.get("REPORT_BASE_URL", "https://treeroi.com/report/").rstrip("/") + "/", "sender": os.environ.get("SMS_SENDER", "Chris from TreeROI")}


@app.post("/api/sms")
async def api_sms(request: Request):
    b = await request.json()
    try:
        import sms

        S = _audit(b)
        link = str(b.get("link") or "").strip()
        if not link:
            return fail("Add the report link first.")
        return {"options": sms.make(S, link, str(b.get("sender") or "Chris from TreeROI"), str(b.get("note") or "").strip()), "facts": sms.facts(S)}
    except Exception as exc:  # noqa: BLE001
        return fail(str(exc))


@app.get("/api/reports")
def api_reports():
    """Every file in Generated Reports, newest first, so the Reports tab shows what has been built."""
    fs = [p for p in paths.OUT.iterdir() if p.is_file() and p.suffix in (".html", ".md")]
    return [{"name": p.name, "url": "/out/" + quote(p.name), "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))} for p in sorted(fs, key=lambda p: -p.stat().st_mtime)]


@app.get("/out/{name}")
def out_file(name: str):
    p = paths.OUT / name
    if p.parent != paths.OUT or p.suffix not in (".html", ".md") or not p.is_file():
        return HTMLResponse("Not built yet.", status_code=404)
    return FileResponse(p, filename=name)


if __name__ == "__main__":
    # on a host, set HOST=0.0.0.0 (the Dockerfile does) and the platform's PORT; locally it stays on this computer
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8300")))
