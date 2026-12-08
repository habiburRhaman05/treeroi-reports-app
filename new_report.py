"""One command from a business to finished report files.
  python new_report.py "Business Name" https://their-site.com "City" ST [--owner "First Last"] [--cached]
Collects the data (about $0.13 of DataForSEO credit for a business we have not run before; --cached spends nothing and uses saved results only),
writes data/<id>.json, then builds the prospect, full (password-locked), review and missing-data files in out/.
Fill the "needs a person" items in data/<id>.json afterwards and run `python build.py data/<id>.json` again."""
import argparse
import json
import re
from pathlib import Path

import build
import collect
import paths

HERE = Path(__file__).resolve().parent

ap = argparse.ArgumentParser()
ap.add_argument("name"), ap.add_argument("url"), ap.add_argument("city"), ap.add_argument("state")
ap.add_argument("--owner", default=""), ap.add_argument("--cached", action="store_true")
a = ap.parse_args()
if a.state.strip().lower() in ("or", "oregon"):
    raise SystemExit("Oregon leads are skipped (Monkeyman's home market).")
lead = {"id": re.sub(r"[^a-z0-9]+", "-", f"{a.name}-{a.state}".lower()).strip("-"), "name": a.name, "url": a.url, "city": a.city, "state": a.state.upper(), "owner_name": a.owner}
S = collect.collect(lead, spend=not a.cached)
data = paths.AUDITS / f"{lead['id']}.json"
data.write_text(json.dumps(S, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"data: {data}")
for p in build.build(data):
    print(p)
