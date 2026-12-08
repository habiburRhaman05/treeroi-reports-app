"""Google PageSpeed Insights (free API, runs on Google's servers): the ONE speed measurement used by the score, the table and the text.
Real-user field LCP (CrUX p75) when Google has it, pass at 2.5 s or less; otherwise lab mobile LCP, pass at 4.0 s or less."""
import os

import httpx

import cache

NAMESPACE = "pagespeed"
API = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
METRICS = {"lcp_s": "largest-contentful-paint", "fcp_s": "first-contentful-paint", "tbt_ms": "total-blocking-time", "cls": "cumulative-layout-shift"}


def _fetch(url: str) -> dict:
    params = {"url": url, "strategy": "mobile", "category": "performance"}
    if os.environ.get("PAGESPEED_API_KEY"):
        params["key"] = os.environ["PAGESPEED_API_KEY"]
    resp = httpx.get(API, params=params, timeout=90)
    resp.raise_for_status()
    data = resp.json()
    lh = data["lighthouseResult"]
    audits = lh["audits"]
    out = {"score": round(lh["categories"]["performance"]["score"] * 100)}
    for key, audit in METRICS.items():
        v = audits[audit].get("numericValue")
        out[key] = None if v is None else round(v / 1000, 2) if key.endswith("_s") else round(v, 2) if key == "cls" else round(v)
    field = ((data.get("loadingExperience") or {}).get("metrics") or {}).get("LARGEST_CONTENTFUL_PAINT_MS") or {}
    out["field_lcp_s"] = round(field["percentile"] / 1000, 2) if field.get("percentile") is not None else None
    return out


FIELD_PASS_S = 2.5
LAB_PASS_S = 4.0


def verdict(ps: dict) -> dict:
    """{'seconds', 'source': 'field'|'lab', 'passes'} or passes=None when PageSpeed could not run (scored 0, flagged)."""
    if not ps or not ps.get("checked"):
        return {"seconds": None, "source": None, "passes": None}
    if ps.get("field_lcp_s") is not None:
        return {"seconds": ps["field_lcp_s"], "source": "field", "passes": ps["field_lcp_s"] <= FIELD_PASS_S}
    if ps.get("lcp_s") is not None:
        return {"seconds": ps["lcp_s"], "source": "lab", "passes": ps["lcp_s"] <= LAB_PASS_S}
    return {"seconds": None, "source": None, "passes": None}


def check(url: str) -> dict:
    hit = cache.get(NAMESPACE, url)
    if hit is not None:
        return hit
    result = {"checked": False, "error": None}
    try:
        result.update(_fetch(url))
        result["checked"] = True
    except Exception as exc:  # noqa: BLE001 - failure rule: "not checked", never guess
        msg = str(exc)
        result["error"] = "Google PageSpeed quota reached. Add a free PAGESPEED_API_KEY to .env." if "429" in msg else msg
    if result["checked"]:  # failures are not cached so a later retry can succeed
        cache.set(NAMESPACE, url, result)
    return result


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(check(sys.argv[1] if len(sys.argv) > 1 else "https://www.davey.com"), indent=2))
