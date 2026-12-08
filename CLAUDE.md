# TreeROI Growth Report Builder: handoff notes

Read this first in a new session. Ideas not built yet are in NEXT-TO-DO.md. It says what this is, why it is built this way, and what to leave alone. Feature list for users is in README.md; history is in CHANGELOG.md. Add a CHANGELOG entry with every change.

## What this is and why

Ridwan (works with Chris Ruvalcaba, owner of Monkeyman's Tree Service; the product is TreeROI) sends tree-service owners a personalised "Growth Report" by email (sent manually from Gmail, so "email" means the Gmail text, not the report). Chris designed the report and a builder page (`templates/builder.html`) where the numbers are typed in by hand. This project fills those numbers automatically from real data (DataForSEO and a few free checks), then builds the report files.

It replaces an older tool (`../google-maps-scraper`, in a sibling folder in the original workspace; a copy of its checks is in `checks/`). That tool is not touched by this one.

## Rules (do not break these)

1. **Chris's report format must not change.** `templates/report.html.j2` and the builder page are his design. "Build around it." Ask before touching the design. The call and review versions may add to it (fix lists, MISSING DATA marks), never restyle it.
2. **One report at a time.** Never build several automatically (batch builds were tried and rejected: they spend money and the user wants to check each one).
3. **Nothing is shown without the report password.** Every page except `/login` redirects there. Detail sections inside the report are encrypted in the file; the client's version shows no password box (`unlock_form=False` in `render.render`), the details are opened on the call from the details-shown version.
4. **Never spend money by accident.** Paid calls (DataForSEO, Scrapingdog, Scrappey) are blocked in `collect._block_paid()` unless the run has `spend=True` (the builder's "Run live checks" box, about $0.20 per business; `new_report.py --cached` spends nothing). `get_task` stays open: re-reading a review request that was already paid for is free. Saved results in `cache.db` make re-runs of known businesses free.
5. **Never guess.** A check that fails or was not run shows "Not checked" with a reason (the failure rule). Missing data is marked, never invented. Do not store phone numbers or emails in a report.
6. **Oregon leads are skipped** (Monkeyman's home market).
7. Ask before editing reports or the template; keep CHANGELOG.md current.

## How it works

`python app.py` (or `start.bat`) serves FastAPI on 127.0.0.1:8300 (`HOST` and `PORT` override on a host).

- `/` serves `templates/builder.html`: Chris's page verbatim plus an add-on script at the bottom that overrides `renderAudit` and `renderReport`, adds the Website field, saved-report list, Fetch box with live checklist, evidence panel and the Report-tab preview/build buttons. His state `S` lives in localStorage key `treeroi-growth-builder-v3`.
- `POST /api/audit-job` starts a background thread (global `LOCK`: one fetch at a time, because Playwright and the cache are shared); the browser polls `GET /api/audit-job/{id}` every second for the checklist (steps, current step, detail, elapsed, result or error). A single long request was tried first and timed out.
- `collect.collect(lead, spend, progress)` runs the checks listed in `STEPS`: rankings (9 searches), demand, listing and reviews, website, speed, Facebook ads, review themes, market (ads, questions, Maps top 20), competitor traffic. It returns the audit `S` including `S["evidence"]`.
- `/api/preview` and `/api/build` call `render.render(S, version, password)` and `build.build()`. Built files land in `Generated Reports/` as `<slug>-client.html` (the one that is sent: summary open, details encrypted), `<slug>-review.html` (internal, MISSING DATA marks) and `<slug>-missing-data.md`. The "call" version is preview-only. Audits are saved in `data/<slug>.json`.
- `/api/open` decrypts the audit embedded in a built report file (`<script id="treeroi-data">`) with the server's password, so an old report can be reopened and updated.

## Files

| File | Role |
|---|---|
| `app.py` | Web app, login gate, jobs, preview and build routes |
| `collect.py` | Runs the checks and fills the audit; spend guard |
| `render.py`, `templates/report.html.j2`, `templates/details.html.j2` | The report. `details` holds the locked sections (fix lists, call questions, seasonality, value, ads, questions, Maps benchmark, review themes) |
| `model.py`, `tests/test_model.py` | Chris's pricing model ported to Python and cross-checked against his JavaScript (`tests/chris_compute.js`) |
| `missing.py` | Finds missing items: AUTO (the tool collects it), NEW (a new check could), PERSON (ask the owner) |
| `lock.py` | AES-256-GCM with PBKDF2-SHA256 (200,000 rounds); format base64(salt16 + iv12 + ciphertext); decrypted in the browser with WebCrypto and on the server with `cryptography` |
| `sms.py`, `checks/owner.py` | SMS texts from audit facts; owner lookup via DataForSEO Google AI Mode (about $0.004) |
| `db.py` | `leads.db`: per business (owner, phone, email, notes), every audit with evidence, every build. Private: never in a report. Checked before a live fetch so nothing is paid for twice |
| `call_sheet.py`, `checks/brief.py` | Builds `Call Sheet for Chris.html` from `leads.db` (private, has phone numbers). `brief.py` researches who runs a business (2 DataForSEO searches, about $0.006, saved) |
| `checks/ai_search.py`, `checks/dfs_ai.py` | AI search: Google AI Overview per search (free, read from the ranking results), ChatGPT and Claude answers for the 3 biggest searches (DataForSEO LLM Responses, about $0.04 a search), AI search volume (country level). No SerpApi anywhere |
| `build.py`, `new_report.py` | Build from a saved audit; one-command CLI from a business to files |
| `paths.py` | Where `data/`, `Generated Reports/` and `cache.db` live (`DATA_DIR`); puts `checks/` on the import path |
| `checks/` | The data checks. Old project's modules (serp, site_check, pagespeed, ads_check, profile_reviews, volume, competitors, geo, matching, cache, dataforseo_client, llm_client, scrapingdog_serp, scrappey_check, fallback_fetch, constants) plus the new ones: `demand.py`, `local_market.py`, `market.py`, `themes.py`. Each new one has an offline self-test (`cd checks && python market.py`) |
| `defaults.json` | Chris's assumptions, plan and signature: the starting point of every audit |
| `Dockerfile`, `requirements.txt`, `.env.example` | Hosting |

## Why it is built this way

- **Encrypted details inside one file** instead of two files (email version and call version): the user wanted the password to unlock details inside the same report. Placeholders (`data-slot`) are replaced in place after decryption, so the locked text is not in the page source.
- **Evidence stored encrypted in the report** because research used to be lost once the report was sent; now a report can be reopened and updated.
- **Saved results first:** the old tool's SQLite cache is kept so businesses already researched cost nothing.
- **Demand data:** the old checks priced extra searches (arborist, stump grinding, stump removal, tree pruning) and threw the result away; the 12-month history and cost per click were also discarded. Now they feed seasonality, total demand and the value of the searches. Nearby-city data is deliberately not used: the client says which cities they serve.
- **Port of Chris's `compute()`** to Python with a test against his original code, so no number or sentence can drift from his page. One deliberate change since the port (2026-11-04, Ridwan's decision): the high end of "Get into the top 3 map spots" uses a top-3 click share, not spot 1. It is made in `model.py`, `templates/builder.html` and `tests/chris_compute.js` alike; any further change must be made in all three and re-tested.

## Gotchas

- Run Python with `PYTHONUTF8=1` on Windows (the model test crashes on cp1252 otherwise). The `.venv` lives inside this folder (create it once: `python -m venv .venv`, `pip install -r requirements.txt`, `playwright install chromium`); `start.bat` uses it if present, else system Python.
- Playwright (website and Facebook-ad checks) must run in a plain thread, not the asyncio loop.
- Keep ONE worker/instance: job progress is held in memory.
- Ad blockers blocked an endpoint named `/api/collect` (browsers report "NetworkError"). Avoid words like collect/track/ad in URL paths.
- The Bash tool on Windows breaks multi-line commands with many quotes; write a script file and run it.
- Chris's builder re-renders on every change; fast automated typing loses fields (tab out after each field in tests).
- The model's upside figure can look inflated when leads-a-month is unknown (seen on Capitol).
- Do not print `.env` values.

## Status and open items

- Verified: pricing model, encryption (wrong password rejected, right one opens everything), builder flow in a real browser, live checklist, cached report builds, standalone folder run.
- **Not yet verified against live DataForSEO:** the Labs `serp_competitors` market check, the demand check (`monthly_searches`, `cpc` fields), the ads / Local Services Ads / people-also-ask item names and the Maps depth-20 parsing. If a field differs they degrade to "Not checked" with a reason. One live Fetch (about $0.20) will confirm; fix any mismatch in `checks/`.
- **Not yet verified:** the Docker image (Chromium inside the container).
- Hosting: it was on Render but the client's ISP blocks `onrender.com`. Options discussed: a custom domain (optionally through Cloudflare's proxy), a small VPS, Fly.io. Cloudflare Workers cannot run this app (Python, Playwright, long jobs). The folder is meant to move out into its own private git repository (never commit `.env`, `data/`, `cache.db`).
- `data/` may hold leftover audits from an interrupted batch run (about 14 files); safe to delete.
- Review themes use Claude only (`WRITER_PROVIDERS=claude`); other provider keys are in `google-maps-scraper/.env`.
