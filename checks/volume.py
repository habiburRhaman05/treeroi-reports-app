"""DataForSEO keyword search volume for the lead's city. Small towns often return null/low; never inflate."""
import cache
import dataforseo_client
from constants import SEARCH_TEMPLATES, SEED_KEYWORDS

NAMESPACE = "volume"


def _fetch(keywords: list, location_code: int) -> dict:
    results = dataforseo_client.post(
        "keywords_data/google_ads/search_volume/live",
        {"keywords": keywords, "location_code": location_code, "language_code": "en"},
    )
    return {row["keyword"]: row.get("search_volume") for row in (results or [])}


def run(location_code: int) -> dict:
    cache_key = str(location_code)
    hit = cache.get(NAMESPACE, cache_key)
    if hit is not None:
        return hit

    result = {"monthly_volume": None, "breakdown": {}, "checked": False, "error": None}
    try:
        breakdown = _fetch(SEED_KEYWORDS, location_code)
        result["breakdown"] = breakdown
        known = [v for v in breakdown.values() if v is not None]
        result["monthly_volume"] = sum(known) if known else 0
        result["checked"] = True
    except Exception as exc:  # noqa: BLE001 - failure rule: "not checked", never guess
        result["error"] = str(exc)

    if result["checked"]:
        cache.set(NAMESPACE, cache_key, result)
    return result


CHECKED_KEYWORDS = [t.replace(" near me", "").strip() for t in SEARCH_TEMPLATES]


def counted(vol: dict) -> dict:
    """Demand we can stand behind: only the searches whose rankings we checked count toward V.
    The other seed terms are listed as 'not counted' instead of inflating the estimate."""
    breakdown = vol.get("breakdown") or {}
    used = {k: breakdown.get(k) for k in CHECKED_KEYWORDS if k in breakdown}
    rest = {k: v for k, v in breakdown.items() if k not in CHECKED_KEYWORDS and v}
    total = sum(v for v in used.values() if v) if vol.get("checked") else None
    return {"monthly_volume": total, "counted": used, "not_counted": rest}


if __name__ == "__main__":
    b = {"checked": True, "breakdown": {"tree service": 390, "tree trimming": 260, "tree removal": 110, "emergency tree removal": 10, "crane tree removal": 10,
                                        "arborist": 390, "stump grinding": 260, "tree pruning": 70, "stump removal": 40}}
    assert counted(b)["monthly_volume"] == 780 and sum(counted(b)["not_counted"].values()) == 760, counted(b)
    assert counted({"checked": False})["monthly_volume"] is None
    import json
    import sys

    loc = int(sys.argv[1]) if len(sys.argv) > 1 else 1026201  # Austin, TX
    print(json.dumps(run(loc), indent=2))
