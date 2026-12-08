"""Scrapingdog Google Search API: pay-as-you-go FALLBACK for serp.py when DataForSEO fails (out of credit, outage).
Same result shape as serp._run_search. One request per search gives both the local 3-pack (our "map top 3") and organic page 1.
It has no AI Overview field, so that signal is marked unavailable instead of guessed (see ai_check.summarize)."""
import os

import httpx

import matching
from geo import _full_state_name

API = "https://api.scrapingdog.com/google"


def parse(data: dict, lead_domain: str, lead_name: str) -> dict:
    """Pure: Scrapingdog JSON -> serp result fields."""
    pack = data.get("local_results") or []
    leaders = [p.get("title") for p in pack[:3]]
    position = next((p.get("position") for p in pack if matching.name_match(p.get("title", ""), lead_name)), None)
    org_pos = next(
        (o.get("rank") for o in (data.get("organic_results") or []) if matching.domain_match(matching.normalize_domain(o.get("link", "")), lead_domain)),
        None,
    )
    return {
        "maps_top3": position is not None and position <= 3,
        "maps_position": position,
        "maps_depth": len(pack),  # the 3-pack only: a lead outside it is "not in top 3", position unknown
        "map_leaders": leaders,
        "map_leader_details": [_business(p, i + 1, lead_name) for i, p in enumerate(pack[:3])],
        "organic_page1": org_pos is not None,
        "organic_position": org_pos,
        "ai_overview_text": "",
        "ai_overview_sources": [],
        "ai_overview_names_lead": None,
        "ai_overview_available": False,
        "source": "scrapingdog",
    }


def _business(p: dict, rank: int, lead_name: str) -> dict:
    gps = p.get("gps_coordinates") or {}
    return {
        "title": p.get("title"), "rank": p.get("position") or rank, "is_lead": matching.name_match(p.get("title", ""), lead_name),
        "rating": p.get("rating"), "reviews": p.get("reviews"), "address": p.get("address"), "lat": gps.get("latitude"), "lng": gps.get("longitude"),
    }


def run(keyword: str, city: str, state: str, lead_domain: str, lead_name: str) -> dict:
    key = os.environ.get("SCRAPE_DOG_API")
    if not key:
        return {"checked": False, "error": "SCRAPE_DOG_API is not set in .env"}
    try:
        resp = httpx.get(
            API,
            params={"api_key": key, "query": keyword, "country": "us", "language": "en", "location": f"{city}, {_full_state_name(state)}, United States", "results": 10},
            timeout=90,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Scrapingdog {resp.status_code}: {resp.text[:150]}")
        return {**parse(resp.json(), lead_domain, lead_name), "checked": True, "error": None}
    except Exception as exc:  # noqa: BLE001 - failure rule: not checked, never guess
        return {"checked": False, "error": str(exc).replace(key, "***")}


if __name__ == "__main__":
    import json
    import sys

    sample = {
        "local_results": [{"position": 1, "title": "Good Guys Tree Service"}, {"position": 2, "title": "Happy Tree Service of Austin"}, {"position": 3, "title": "Beny's Tree Service"}],
        "organic_results": [{"rank": 1, "link": "https://www.reddit.com/r/x"}, {"rank": 4, "link": "https://austintreeamigos.com/"}],
    }
    r = parse(sample, "austintreeamigos.com", "Happy Tree Service of Austin")
    assert r["maps_top3"] and r["maps_position"] == 2 and r["organic_page1"] and r["organic_position"] == 4 and r["ai_overview_available"] is False
    assert not parse(sample, "other.com", "Nobody Co")["maps_top3"]
    print("parse ok")
    if len(sys.argv) > 1:
        from dotenv import load_dotenv

        load_dotenv()
        print(json.dumps(run("tree removal Austin TX", "Austin", "TX", sys.argv[1], sys.argv[2]), indent=1))
