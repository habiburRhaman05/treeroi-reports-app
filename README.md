# TreeROI Growth Report Builder

A local web app that builds a personalised **Growth Report** for a tree-service business. You enter the business, press one button to pull the real data, fix anything missing, and get a finished report file to send. The report design is Chris Ruvalcaba's (Monkeyman's Tree Service) and is reproduced exactly.

## Features

**Builder**
- Looks and works like Chris's builder page (Audit / Report / Settings tabs); enter the business once.
- **Fetch from DataForSEO** fills the audit automatically, with a live checklist: each check ticks off, the current one spins with detail text, a timer runs, and the checklist disappears when it is done.
- Fix missing fields by hand; anything not collected is marked **MISSING DATA** instead of guessed.
- Report tab: preview three versions, then **Build report files**.
- One business at a time. No batch building, so nothing is spent behind your back.
- Whole app is behind a login (the report password).

**What it collects**
- Google rankings for 9 searches: Maps, page 1 and AI answers.
- Search demand for the business's services, with 12-month seasonality and cost per click (what the searches are worth).
- Google Maps listing, reviews and owner replies.
- Website check: tap-to-call, quote form, booking, trust details; phone speed test (Google PageSpeed).
- Facebook ad check; Google ads and Local Services Ads seen on the biggest searches.
- Questions people ask (people-also-ask, related searches).
- Maps top-20 benchmark: where the business ranks and how its reviews compare.
- Review themes: an AI reads the newest reviews and says what customers praise and complain about.
- Search traffic of the best local competitors.

**The report**
- Chris's design, filled from the data, with his pricing model (tested against his original code).
- **Locked details:** the summary and prices are open; the detail sections (fix lists, call questions, seasonality, value, ads, questions, benchmark, review themes) are encrypted in the file and open in place with the report password.
- Booking link: https://treeroi.com/book-a-call
- Files per business: `-client.html` (the one to send), `-review.html` (internal, gaps marked), `-missing-data.md` (list of what is missing and who can fill it).

**Saved evidence and updates**
- The audit and the evidence behind it are stored encrypted inside every report, so you can reopen and update a report later (from the saved list, or open a report file). No phone numbers or emails are stored.
- Results are cached, so a business you already researched costs nothing to rebuild.

**Safety**
- Paid calls are blocked unless you tick "Run live checks" (about $0.20 of DataForSEO credit per new business).
- A failed check shows "Not checked" with the reason; the app never invents data.
- Oregon businesses are skipped (Monkeyman's home market).

## Run it

1. `pip install -r requirements.txt` and `playwright install chromium`.
2. Copy `.env.example` to `.env` and fill in the keys (DataForSEO, PageSpeed, Claude, and `REPORT_PASSWORD`).
3. Double-click `start.bat` (or run `python app.py`) and open http://127.0.0.1:8300, then sign in with the report password.
4. Business section: name, website, city, state, owner. Press **Fetch from DataForSEO**, fix the red fields, open the **Report** tab, press **Build report files**. Files land in `out/`.

If Fetch says the browser could not reach the builder, an ad blocker is probably blocking it: allow `127.0.0.1:8300`.

Command line, one report: `python new_report.py "Business" https://their-site.com "City" ST --owner "First Last"` (add `--cached` to spend nothing and use saved results only).

## Hosting

`Dockerfile` installs Chromium and runs `python app.py` on `HOST` / `PORT`. Add a persistent disk at `/data` (`DATA_DIR`), set the variables from `.env.example` as environment variables (not a file), run **one** instance, and keep the repository private. Works on Render, Fly.io or a small VPS. It cannot run on Cloudflare Workers, Vercel or Netlify (Python, Playwright and minutes-long jobs). If a client's network blocks the host's address, put your own domain in front (optionally through Cloudflare's proxy).

## Folders and files

| Path | What it is |
|---|---|
| `app.py`, `start.bat` | The web app and the Windows launcher |
| `collect.py` | Runs the checks and fills the audit |
| `checks/` | The data checks (DataForSEO, website, speed, ads, reviews, themes, market) |
| `render.py`, `templates/` | Chris's report and builder page |
| `model.py`, `tests/` | The pricing model and its test against Chris's JavaScript |
| `missing.py` | Finds missing items |
| `lock.py` | Encryption for the locked details and saved audit |
| `build.py`, `new_report.py` | Build files; command-line one-report run |
| `paths.py`, `defaults.json` | Where data lives; Chris's starting assumptions |
| `data/`, `Generated Reports/`, `cache.db` | Saved audits, built reports, saved check results (created on first run, not in git) |
| `CHANGELOG.md` | What changed and when |
| `CLAUDE.md` | Handoff notes: why it is built this way and what to leave alone |

## Tests

```
set PYTHONUTF8=1
python tests/test_model.py defaults.json tests/chris_compute.js    (needs Node; compares with Chris's original code)
python lock.py                                                       (encryption self-test)
cd checks && python market.py && python demand.py && python local_market.py && python themes.py    (offline self-tests)
```

## Configuration

See `.env.example`. Required: `REPORT_PASSWORD`, `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD`. Optional: `PAGESPEED_API_KEY` (higher speed-test quota), `CLAUDE_API_KEY` (review themes; without it they show "Not checked"), `DATA_DIR` (where data is kept when hosted).
