"""What the search results around the client look like, from data DataForSEO already returns for a search (the older checks kept only yes/no):
  paid_market()  who buys ads on the biggest searches, whether Local Services Ads show, the questions people ask, related searches
  benchmark()    all ~20 Maps listings for the head search: ratings and review counts, and where the client sits
Item names follow DataForSEO's documented SERP types; anything not found is simply left out, never guessed."""
from statistics import median

import cache
import dataforseo_client
import matching

NAMESPACE = "local_market_v1"


def _domain(item: dict) -> str:
    return (item.get("domain") or "").lower().removeprefix("www.")


def _names(items) -> list:
    out = []
    for i in items or []:
        t = i if isinstance(i, str) else (i.get("title") or i.get("keyword") or "")
        if t:
            out.append(t)
    return out


def paid_market(keywords: list, location_code: int, client_domain: str, client_name: str) -> dict:
    out = {"checked": False, "error": None, "searches": [], "client_runs_ads": None, "client_in_lsa": None, "lsa_present": None, "advertisers": [], "questions": [], "related": []}
    try:
        ads, questions, related = {}, [], []
        lsa_any, in_lsa, in_ads = False, False, False
        for kw in keywords:
            key = f"paid|{kw}|{location_code}"
            r = cache.get(NAMESPACE, key)
            if r is None:
                res = dataforseo_client.post("serp/google/organic/live/advanced", {"keyword": kw, "location_code": location_code, "language_code": "en", "depth": 10})
                items = (res[0].get("items") if res else None) or []
                r = {"query": kw, "ads": [], "lsa": False, "lsa_names": [], "questions": [], "related": []}
                for it in items:
                    t = it.get("type")
                    if t == "paid":
                        r["ads"].append({"domain": _domain(it), "title": it.get("title")})
                    elif t in ("local_services", "local_services_pack"):
                        r["lsa"] = True
                        r["lsa_names"] += _names(it.get("items"))
                    elif t == "people_also_ask":
                        r["questions"] += _names(it.get("items"))
                    elif t == "related_searches":
                        r["related"] += _names(it.get("items"))
                cache.set(NAMESPACE, key, r)
            out["searches"].append({"query": kw, "advertisers": [a["domain"] for a in r["ads"]], "lsa": r["lsa"]})
            for a in r["ads"]:
                if a["domain"]:
                    ads[a["domain"]] = a.get("title")
                    in_ads = in_ads or a["domain"].endswith(client_domain.lower())
            lsa_any = lsa_any or r["lsa"]
            in_lsa = in_lsa or any(matching.normalize_name(client_name) and matching.normalize_name(client_name) in matching.normalize_name(n) for n in r["lsa_names"])
            questions += r["questions"]
            related += r["related"]
        out.update(checked=True, client_runs_ads=in_ads, lsa_present=lsa_any, client_in_lsa=in_lsa if lsa_any else None,
                   advertisers=[{"domain": d, "title": t} for d, t in ads.items() if not d.endswith(client_domain.lower())][:8],
                   questions=list(dict.fromkeys(questions))[:10], related=[x for x in dict.fromkeys(related) if x.lower() not in {k.lower() for k in keywords}][:10])
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    return out


def benchmark(keyword: str, location_code: int, client_domain: str, client_name: str) -> dict:
    out = {"checked": False, "error": None, "query": keyword, "listings": 0, "rows": []}
    try:
        key = f"maps|{keyword}|{location_code}"
        rows = cache.get(NAMESPACE, key)
        if rows is None:
            res = dataforseo_client.post("serp/google/maps/live/advanced", {"keyword": keyword, "location_code": location_code, "language_code": "en", "depth": 20})
            rows = []
            for it in (res[0].get("items") if res else None) or []:
                rt = it.get("rating") or {}
                rows.append({"rank": it.get("rank_group"), "title": it.get("title"), "rating": rt.get("value"), "reviews": rt.get("votes_count"), "category": it.get("category"),
                             "is_client": matching.is_lead(item_domain=it.get("domain", ""), item_title=it.get("title", ""), lead_domain=client_domain, lead_name=client_name)})
            cache.set(NAMESPACE, key, rows)
        counts = [r["reviews"] for r in rows if r["reviews"] is not None]
        top10 = [r["reviews"] for r in rows[:10] if r["reviews"] is not None]
        me = next((r for r in rows if r["is_client"]), None)
        out.update(checked=True, listings=len(rows), rows=rows, median_reviews=round(median(counts)) if counts else None, top10_median_reviews=round(median(top10)) if top10 else None,
                   median_rating=round(median([r["rating"] for r in rows if r["rating"]]), 1) if any(r["rating"] for r in rows) else None,
                   client_rank=me["rank"] if me else None, client_reviews=me["reviews"] if me else None,
                   client_beats_pct=round(sum(1 for c in counts if me and me["reviews"] is not None and c < me["reviews"]) / len(counts) * 100) if counts and me and me["reviews"] is not None else None)
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    cache.get, cache.set = lambda *a: None, lambda *a: None
    serp = [{"items": [{"type": "paid", "domain": "www.ads.com", "title": "Ads Inc"}, {"type": "paid", "domain": "client.com", "title": "Me"}, {"type": "local_services", "items": [{"title": "Happy Tree LLC"}]},
                       {"type": "people_also_ask", "items": [{"title": "How much does tree removal cost?"}]}, {"type": "related_searches", "items": ["tree removal cost", "tree removal near me"]}]}]
    dataforseo_client.post = lambda *a, **k: serp
    r = paid_market(["tree removal near me"], 1, "client.com", "Capitol Tree Care")
    assert r["checked"] and r["client_runs_ads"] and r["lsa_present"] and r["client_in_lsa"] is False and r["advertisers"][0]["domain"] == "ads.com", r
    assert r["questions"] == ["How much does tree removal cost?"] and r["related"] == ["tree removal cost"], r
    maps = [{"items": [{"rank_group": i + 1, "title": f"Biz {i}", "rating": {"value": 4.5, "votes_count": v}, "domain": "x.com"} for i, v in enumerate([300, 200, 100, 50, 10])] + [{"rank_group": 6, "title": "Capitol Tree Care", "rating": {"value": 4.9, "votes_count": 166}, "domain": "client.com"}]}]
    dataforseo_client.post = lambda *a, **k: maps
    b = benchmark("tree service Austin TX", 1, "client.com", "Capitol Tree Care")
    assert b["checked"] and b["listings"] == 6 and b["client_rank"] == 6 and b["client_beats_pct"] == 50 and b["median_reviews"] == 133, b
    dataforseo_client.post = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("blocked"))
    assert paid_market(["x"], 1, "c.com", "C")["checked"] is False and benchmark("x", 1, "c.com", "C")["checked"] is False
    print("ok")
