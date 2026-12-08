"""Demand from the Google Ads keyword data: monthly searches, how they move through the year, and what a click costs.
One DataForSEO call (about $0.075 for all terms) gives all of it; the older volume check kept only the yearly average.
Result is in the same shape as volume.run() plus `months`, `peak`, `low`, `top3_share_pct` and per-term cost per click."""
import calendar

import cache
import dataforseo_client

NAMESPACE = "demand_v1"


def run(location_code: int, keywords: list) -> dict:
    key = f"{location_code}|{','.join(sorted(keywords))}"
    hit = cache.get(NAMESPACE, key)
    if hit is not None:
        return hit
    out = {"checked": False, "error": None, "breakdown": {}, "monthly_volume": None, "terms": {}, "months": [], "peak": None, "low": None, "top3_share_pct": None, "search_value_month": None, "avg_cpc": None}
    try:
        rows = dataforseo_client.post("keywords_data/google_ads/search_volume/live", {"keywords": keywords, "location_code": location_code, "language_code": "en"}) or []
        by_month = {}
        for r in rows:
            kw = r.get("keyword")
            out["breakdown"][kw] = r.get("search_volume")
            out["terms"][kw] = {"volume": r.get("search_volume"), "cpc": r.get("cpc"), "competition": r.get("competition"),
                                "low_bid": r.get("low_top_of_page_bid"), "high_bid": r.get("high_top_of_page_bid")}
            for m in r.get("monthly_searches") or []:
                if m.get("search_volume") is not None:
                    by_month[(m["year"], m["month"])] = by_month.get((m["year"], m["month"]), 0) + m["search_volume"]
        known = [v for v in out["breakdown"].values() if v is not None]
        out["monthly_volume"] = sum(known) if known else 0
        months = sorted(by_month.items())[-12:]
        out["months"] = [{"ym": f"{y}-{m:02d}", "month": calendar.month_name[m], "volume": v} for (y, m), v in months]
        if len(months) >= 6:
            vols = [v for _, v in months]
            avg = sum(vols) / len(vols)
            hi, lo = max(months, key=lambda x: x[1]), min(months, key=lambda x: x[1])
            if avg > 0:
                out["peak"] = {"month": calendar.month_name[hi[0][1]], "volume": hi[1], "vs_avg_pct": round((hi[1] / avg - 1) * 100)}
                out["low"] = {"month": calendar.month_name[lo[0][1]], "volume": lo[1], "vs_avg_pct": round((lo[1] / avg - 1) * 100)}
                out["top3_share_pct"] = round(sum(sorted(vols, reverse=True)[:3]) / sum(vols) * 100)
        paid = [(t["volume"], t["cpc"]) for t in out["terms"].values() if t["volume"] and t["cpc"]]
        if paid:
            out["search_value_month"] = round(sum(v * c for v, c in paid))
            out["avg_cpc"] = round(sum(v * c for v, c in paid) / sum(v for v, _ in paid), 2)
        out["checked"] = True
    except Exception as exc:  # noqa: BLE001 - never guess: report why it is unchecked
        out["error"] = str(exc)[:200]
    if out["checked"]:
        cache.set(NAMESPACE, key, out)
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    mk = lambda kw, v, c, seas: {"keyword": kw, "search_volume": v, "cpc": c, "competition": "HIGH", "low_top_of_page_bid": 1.0, "high_top_of_page_bid": 5.0,  # noqa: E731
                                 "monthly_searches": [{"year": 2025 + (i >= 2), "month": (i + 10) % 12 + 1, "search_volume": s} for i, s in enumerate(seas)]}
    dataforseo_client.post = lambda *a, **k: [mk("tree removal", 100, 10.0, [60, 60, 70, 80, 90, 100, 120, 160, 100, 90, 80, 70]), mk("stump", 50, None, [40] * 12)]
    cache.get, cache.set = lambda *a: None, lambda *a: None
    r = run(1, ["tree removal", "stump"])
    assert r["checked"] and r["monthly_volume"] == 150 and len(r["months"]) == 12, r
    assert r["peak"]["vs_avg_pct"] > 30 and r["low"]["vs_avg_pct"] < 0 and r["search_value_month"] == 1000 and r["avg_cpc"] == 10.0, r
    dataforseo_client.post = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("blocked"))
    assert run(1, ["x"])["checked"] is False
    print("ok", r["peak"], r["low"], r["top3_share_pct"])
