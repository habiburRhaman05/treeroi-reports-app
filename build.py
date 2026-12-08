"""python build.py data/arbor-services.json  ->  Generated Reports/<slug>-client.html, -review.html and -missing-data.md"""
import json
import re
import sys
from pathlib import Path

import os

from dotenv import load_dotenv

import missing
import paths
import render

HERE = Path(__file__).resolve().parent


def build(data_file: Path) -> list:
    load_dotenv(HERE / ".env")
    password = os.environ.get("REPORT_PASSWORD", "").strip()
    if not password:
        sys.exit("Set REPORT_PASSWORD in treeroi-report-v2/.env (it locks the full report).")
    S = json.loads(data_file.read_text(encoding="utf-8"))
    slug = re.sub(r"[^a-z0-9]+", "-", S["biz"]["company"].lower()).strip("-")
    out = paths.OUT
    made = []
    for version in ("prospect", "review"):  # prospect: the report that is sent, details locked. review: internal, everything shown with MISSING DATA marks
        path = out / f"{slug}-{'client' if version == 'prospect' else version}.html"
        path.write_text(render.render(S, version, password), encoding="utf-8")
        made.append(path)
    md = out / f"{slug}-missing-data.md"
    md.write_text(missing.as_markdown(S, missing.find_missing(S), missing.claims_to_confirm(S)), encoding="utf-8")
    return made + [md]


if __name__ == "__main__":
    for p in build(Path(sys.argv[1]) if len(sys.argv) > 1 else paths.DEFAULTS):
        print(p)
