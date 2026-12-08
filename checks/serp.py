"""DataForSEO SERP: Maps pack, organic page 1, and AI Overview for the 5 README searches."""
from datetime import date

import cache
import dataforseo_client
import matching
import scrapingdog_serp
from constants import SEARCH_TEMPLATES

NAMESPACE = "serp"
LANGUAGE_CODE = "en"
MAPS_DEPTH = 20
ORGANIC_DEPTH = 10


def _keyword_for(template: str, city: str, state: str) -> str:
    return template.replace("near me", f"{city} {state}").strip()


def _maps_check(keyword: str, location_code: int, lead_domain: str, lead_name: str) -> dict:
    items = dataforseo_client.post(
        "serp/google/maps/live/advanced",
        {"keyword": keyword, "location_code": location_code, "language_code": LANGUAGE_CODE, "depth": MAPS_DEPTH},
    )
    results = (items[0].get("items") if items else None) or []
    maps_top3 = False
    maps_position = None
    leaders, details, you = [], [], None
    for item in results:
        rank = item.get("rank_group")
        is_lead = matching.is_lead(item_domain=item.get("domain", ""), item_title=item.get("title", ""), lead_domain=lead_domain, lead_name=lead_name)
        if rank and rank <= 3:
            leaders.append(item.get("title"))
            details.append(_business(item, rank, is_lead))
        if is_lead and maps_position is None:
            maps_position, you = rank, _business(item, rank, True)
            if rank and rank <= 3:
                maps_top3 = True
    return {"maps_top3": maps_top3, "maps_position": maps_position, "maps_depth": MAPS_DEPTH, "map_leaders": leaders, "map_leader_details": details, "maps_you": you}


def _business(item: dict, rank, is_lead: bool) -> dict:
    """Rating, reviews and address are already in the Maps response, so the competitor table costs no extra calls."""
    rating = item.get("rating") or {}
    return {
        "title": item.get("title"), "rank": rank, "is_lead": is_lead,
        "rating": rating.get("value"), "reviews": rating.get("votes_count"),
        "address": item.get("address"), "lat": item.get("latitude"), "lng": item.get("longitude"),
    }


def _ai_overview_from(items: list) -> dict:
    for item in items:
        if item.get("type") == "ai_overview":
            text = " ".join(el.get("text", "") for el in (item.get("items") or []) if el.get("text"))
            refs = item.get("references") or []
            return {"text": text, "references": refs}
    return {"text": "", "references": []}


def _organic_and_ai(keyword: str, location_code: int, lead_domain: str, lead_name: str) -> dict:
    results = dataforseo_client.post(
        "serp/google/organic/live/advanced",
        {
            "keyword": keyword,
            "location_code": location_code,
            "language_code": LANGUAGE_CODE,
            "depth": ORGANIC_DEPTH,
            "load_async_ai_overview": True,
        },
    )
    items = (results[0].get("items") if results else None) or []

    organic_page1 = False
    organic_position = None
    for item in items:
        if item.get("type") != "organic":
            continue
        if matching.domain_match(item.get("domain", ""), lead_domain):
            organic_page1 = True
            organic_position = item.get("rank_group")

    ai = _ai_overview_from(items)
    ai_names_lead = False
    if ai["text"]:
        # AI Overview local-business cards rarely expose a per-card domain, so a direct
        # business-name mention in the overview text is the primary signal here.
        domain_in_text = matching.normalize_domain(lead_domain) in ai["text"].lower()
        name_in_text = matching.normalize_name(lead_name) in matching.normalize_name(ai["text"])
        ref_domain_match = any(matching.domain_match(r.get("domain", ""), lead_domain) for r in ai["references"])
        ai_names_lead = domain_in_text or name_in_text or ref_domain_match

    return {
        "organic_page1": organic_page1,
        "organic_position": organic_position,
        "ai_overview_text": ai["text"],
        "ai_overview_sources": ai["references"],
        "ai_overview_names_lead": ai_names_lead,
    }


def _run_search(template: str, city: str, state: str, location_code: int, lead_domain: str, lead_name: str) -> dict:
    keyword = _keyword_for(template, city, state)
    cache_key = f"{keyword}|{location_code}|{lead_domain}"
    hit = cache.get(NAMESPACE, cache_key)
    if hit is not None:
        return hit

    # every snapshot carries its date and location so runs are never mixed without a label
    result = {"query": keyword, "checked": False, "error": None, "checked_at": date.today().isoformat(), "location_code": location_code}
    try:
        result.update(_maps_check(keyword, location_code, lead_domain, lead_name))
        result.update(_organic_and_ai(keyword, location_code, lead_domain, lead_name))
        result["checked"] = True
    except Exception as exc:  # noqa: BLE001 - failure rule: "not checked", never guess
        result["error"] = str(exc)
        # DataForSEO failed (credit, outage, internet): try the pay-as-you-go Scrapingdog fallback
        fb = scrapingdog_serp.run(keyword, city, state, lead_domain, lead_name)
        if fb["checked"]:
            result.update(fb, error=None, fallback_reason=str(exc)[:200])
        else:
            result["error"] += f" | Scrapingdog fallback: {fb['error']}"

    if result["checked"]:  # failures are not cached, so a retry only re-fetches this search
        cache.set(NAMESPACE, cache_key, result)
    return result


def run(city: str, state: str, location_code: int, lead_domain: str, lead_name: str) -> list:
    return [_run_search(t, city, state, location_code, lead_domain, lead_name) for t in SEARCH_TEMPLATES]


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 5:
        print("usage: python serp.py <lead_name> <lead_domain> <city> <state> <location_code>")
        sys.exit(1)
    name, domain, city, state, loc = sys.argv[1:6]
    print(json.dumps(run(city, state, int(loc), domain, name), indent=2))
