"""Who holds the map spots: rating, reviews, address and times in the top 3, from the Maps results serp.py already
fetched (no extra API calls). Also who Google's AI answer names, and how far the leaders sit from the lead.
Every sentence it produces is backed by a number in this data; nothing is said when the data is missing."""
import math
import re
from statistics import median

import matching


def _miles(a, b) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def street(address) -> str:
    """'1234 Lavaca St, Austin, TX 78701' -> 'Lavaca St'."""
    first = (address or "").split(",")[0].strip()
    return re.sub(r"^[\d\-]+\s+", "", first)


def _num(v):
    """Rating and review counts as numbers. The Scrapingdog fallback returns text like '4.9' and '216', DataForSEO returns numbers."""
    if v is None or isinstance(v, (int, float)):
        return v
    m = re.search(r"\d[\d,]*\.?\d*", str(v))
    if not m:
        return None
    n = float(m.group(0).replace(",", ""))
    return int(n) if n.is_integer() else n


def _clean(b: dict) -> dict:
    return {**b, "rating": _num(b.get("rating")), "reviews": _num(b.get("reviews"))}


def _coords(b: dict):
    return (b["lat"], b["lng"]) if b.get("lat") is not None and b.get("lng") is not None else None


def build(serp_results: list, profile: dict, lead_name: str, pillars: list = None) -> dict:
    checked = [r for r in serp_results if r.get("checked")]
    leaders = {}
    for r in checked:
        for b in r.get("map_leader_details") or []:
            if b.get("is_lead") or not b.get("title"):
                continue
            b = _clean(b)
            row = leaders.setdefault(b["title"], {**b, "top3": 0})
            row["top3"] += 1
            for k in ("rating", "reviews", "address", "lat", "lng"):  # keep the first non-empty value seen
                row[k] = row.get(k) if row.get(k) is not None else b.get(k)
    rows = sorted(leaders.values(), key=lambda b: (-b["top3"], -(b.get("reviews") or 0)))

    maps_you = _clean(next((r["maps_you"] for r in checked if r.get("maps_you")), None) or {})
    you = {
        "title": lead_name,
        "top3": sum(1 for r in checked if r.get("maps_top3")),
        "rating": profile.get("rating") if profile.get("rating") is not None else maps_you.get("rating"),
        "reviews": profile.get("review_count") if profile.get("review_count") is not None else maps_you.get("reviews"),
        "address": profile.get("address") or maps_you.get("address"),
        "lat": profile.get("lat") if profile.get("lat") is not None else maps_you.get("lat"),
        "lng": profile.get("lng") if profile.get("lng") is not None else maps_you.get("lng"),
    }
    here = _coords(you)
    for b in rows:
        b["miles"] = round(_miles(here, _coords(b)), 1) if here and _coords(b) else None
    dists = [b["miles"] for b in rows if b["miles"] is not None]

    # Google's AI answer: which map leaders it names, per search (a name beats "0 of 5")
    ai_named = {}
    for r in checked:
        text = matching.normalize_name(r.get("ai_overview_text") or "")
        if not text:
            continue
        named = [b["title"] for b in rows if matching.normalize_name(b["title"]) and matching.normalize_name(b["title"]) in text]
        if named:
            ai_named[r["query"]] = named

    ranked = sorted([*rows[:5], {**you, "is_you": True}], key=lambda b: (-b["top3"], -(b.get("reviews") or 0)))
    return {
        "rows": rows[:6],
        "ranked": ranked,
        "you": you,
        "searches": len(checked),
        "median_miles": round(median(dists), 1) if dists else None,
        "ai_named": ai_named,
        "dates": sorted({r["checked_at"] for r in checked if r.get("checked_at")}),
        "points": points(rows[:6], you, len(checked), pillars or []),
    }


STEP_CHECKS = ("g_page1", "g_ai", "r_replies", "r_pace")  # steps that explain the rankings above


def points(rows: list, you: dict, searches: int, pillars: list = ()) -> list:
    """What is going right (ok) and what to improve (not ok), each backed by a number in the table or a scored step."""
    if not rows or not searches:
        return []
    n, mine, rating = you.get("top3", 0), you.get("reviews"), you.get("rating")
    out = [{"ok": n > 0, "text": f"You hold a top map spot on {n} of {searches} searches." if n else f"You do not show in the top map spots on these {searches} searches yet."}]
    if rating is not None and rating >= 4.7 and mine is not None:
        fewer = sum(1 for b in rows if b.get("reviews") is not None and b["reviews"] < mine)
        out.append({"ok": True, "text": f"{rating:g} stars from {mine} reviews" + (f", more reviews than {fewer} of the {len(rows)} other businesses shown." if fewer else ".")})
    top = rows[0]
    if top["top3"] > n:
        out.append({"ok": False, "text": f"{top['title']} holds {top['top3']} of {searches} top spots and has {top.get('reviews')} reviews. They are the ones to catch." if top.get("reviews") is not None else f"{top['title']} holds {top['top3']} of {searches} top spots."})
    for p in pillars:
        for st in p["steps"]:
            if st["key"] in STEP_CHECKS:
                out.append({"ok": st["done"], "text": st["label"] + (f": {st['detail']}" if st.get("detail") else "")})
    return sorted(out, key=lambda x: not x["ok"])[:7]


if __name__ == "__main__":
    def biz(t, rank, rating, reviews, lat, lng, addr):
        return {"title": t, "rank": rank, "is_lead": False, "rating": rating, "reviews": reviews, "address": addr, "lat": lat, "lng": lng}

    happy = biz("Happy Tree Service of Austin", 1, 4.9, 408, 30.27, -97.75, "1 Lavaca St, Austin, TX")
    canopy = biz("Canopy & Root Tree Company", 2, 5.0, 8, 30.27, -97.74, "9 Red River St, Austin, TX")
    serp = [{"query": f"q{i}", "checked": True, "maps_top3": False, "map_leader_details": [happy, canopy],
             "ai_overview_text": "For emergencies, Happy Tree Service of Austin is often recommended."} for i in range(5)]
    out = build(serp, {"rating": 4.9, "review_count": 166, "address": "12407 N Mopac Expy, Austin, TX", "lat": 30.42, "lng": -97.70}, "Capitol Tree Care")
    assert out["rows"][0]["title"].startswith("Happy") and out["rows"][0]["top3"] == 5
    assert out["you"]["top3"] == 0 and out["median_miles"] and out["median_miles"] > 9
    assert {"ok": False, "text": "You do not show in the top map spots on these 5 searches yet."} in out["points"] and any("Happy Tree" in x["text"] and not x["ok"] for x in out["points"]), out["points"]
    assert out["ai_named"]["q0"] == ["Happy Tree Service of Austin"]
    assert street("12407 N Mopac Expy, Austin, TX 78758") == "N Mopac Expy"
    assert build([], {}, "X")["points"] == []
    txt = [{**r, "map_leader_details": [{**d, "rating": str(d["rating"]), "reviews": f"{d['reviews']:,}"} for d in r["map_leader_details"]]} for r in serp]
    assert build(txt, {"rating": 4.9, "review_count": 166}, "Capitol Tree Care")["rows"][0]["reviews"] == 408, "text review counts must be read as numbers"
    assert _num("(1,234)") == 1234 and _num("4.9") == 4.9 and _num("n/a") is None and _num(None) is None
    win = build([{**serp[0], "maps_top3": True} for _ in range(5)][:3] + serp[3:], {"rating": 4.9, "review_count": 89}, "Capitol Tree Care", [{"steps": [{"key": "r_replies", "label": "Replies to your reviews", "detail": "1 of your 10 newest", "done": False}]}])
    t = win["points"]
    assert t[0]["ok"] and t[0]["text"].startswith("You hold a top map spot on 3 of 5") and t[1]["ok"] and not t[-1]["ok"] and t[-1]["text"] == "Replies to your reviews: 1 of your 10 newest", t
    print("ok", out["points"])
