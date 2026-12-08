"""Market check from DataForSEO Labs: how much search traffic the businesses that hold these searches get, against this client.
One call (serp_competitors, about $0.01) lists the domains ranking for the five searches with their estimated monthly visits.
The gap between the best local competitor and the client is a second, independent sense of how many more leads are reachable;
the report's own estimate (search volume x click share) is unchanged. Unchecked, with the reason, if the call is blocked or fails."""
import cache
import dataforseo_client

NAMESPACE = "market_v1"
DIRECTORIES = ("yelp.", "angi.", "angieslist.", "homeadvisor.", "thumbtack.", "facebook.", "nextdoor.", "bbb.org", "mapquest.", "yellowpages.", "porch.", "houzz.", "instagram.", "youtube.",
               "reddit.", "wikipedia.", "linkedin.", "pinterest.", "forbes.", "homeguide.", "networx.", "fixr.", "improvenet.", "buildzoom.", "superpages.", "chamberofcommerce.", "manta.",
               "tripadvisor.", "indeed.", "glassdoor.", "alignable.", "birdeye.", "expertise.", "bark.", "homedepot.", "lowes.", "usda.", "gov", "edu")


def _local(domain: str, client: str) -> bool:
    d = (domain or "").lower()
    return bool(d) and not d.endswith(client) and not any(x in d for x in DIRECTORIES)


def run(client_domain: str, keywords: list, location_code: int) -> dict:
    key = f"{client_domain}|{location_code}|{','.join(sorted(keywords))}"
    hit = cache.get(NAMESPACE, key)
    if hit is not None:
        return hit
    out = {"checked": False, "error": None, "client_visits": None, "leaders": [], "gap_visits": None, "keywords": keywords}
    try:
        res = dataforseo_client.post("dataforseo_labs/google/serp_competitors/live",
                                     {"keywords": keywords, "location_code": location_code, "language_code": "en", "limit": 30})
        rows = (res[0].get("items") if res else None) or []
        row = lambda r: {"domain": r.get("domain"), "visits": round(r.get("etv") or 0), "keywords_in_top": r.get("keywords_count"), "avg_position": r.get("avg_position")}  # noqa: E731
        me = next((row(r) for r in rows if (r.get("domain") or "").lower().endswith(client_domain.lower())), None)
        leaders = sorted((row(r) for r in rows if _local(r.get("domain"), client_domain.lower())), key=lambda r: -r["visits"])[:3]
        out.update(checked=True, client_visits=me["visits"] if me else 0, client_found=bool(me), leaders=leaders)
        out["gap_visits"] = max(0, (leaders[0]["visits"] if leaders else 0) - out["client_visits"])
    except Exception as exc:  # noqa: BLE001 - never guess: report why it is unchecked
        out["error"] = str(exc)[:200]
    if out["checked"]:
        cache.set(NAMESPACE, key, out)
    return out


if __name__ == "__main__":
    # offline check with a fake DataForSEO answer
    import sys
    sys.path.insert(0, ".")
    dataforseo_client.post = lambda *a, **k: [{"items": [
        {"domain": "yelp.com", "etv": 9000, "keywords_count": 5, "avg_position": 2},
        {"domain": "happytree.com", "etv": 420.4, "keywords_count": 5, "avg_position": 1.6},
        {"domain": "www.client.com", "etv": 30, "keywords_count": 2, "avg_position": 9},
        {"domain": "other.com", "etv": 100, "keywords_count": 3, "avg_position": 4}]}]
    cache.set = lambda *a, **k: None
    cache.get = lambda *a, **k: None
    r = run("client.com", ["tree removal"], 1)
    assert r["checked"] and r["client_visits"] == 30 and r["leaders"][0]["domain"] == "happytree.com" and r["gap_visits"] == 390, r
    print("ok", r)
