"""DataForSEO Business Data: Google profile (rating, hours, address) and newest ~30 reviews."""
import time
from datetime import datetime, timezone

import cache
import dataforseo_client

NAMESPACE = "profile_reviews"
REVIEWS_DEPTH = 30
REVIEWS_POLL_SECONDS = 6
REVIEWS_POLL_MAX_TRIES = 40  # up to ~4 minutes: queued tasks can take a while


def _is_24_7(work_time: dict) -> bool:
    timetable = ((work_time or {}).get("work_hours") or {}).get("timetable") or {}
    if len(timetable) < 7:
        return False
    for day_slots in timetable.values():
        if not day_slots:
            return False
        slot = day_slots[0]
        opens = slot.get("open") or {}
        closes = slot.get("close") or {}
        is_full_day = opens.get("hour") in (0, None) and opens.get("minute", 0) == 0 and closes.get("hour", 0) >= 23
        if not is_full_day:
            return False
    return True


def _profile(lead_name: str, location_name: str) -> dict:
    info = {
        "rating": None,
        "review_count": None,
        "hours_present": None,
        "address_present": None,
        "open_24_7": None,
        "cid": None,
        "place_id": None,
        "checked": False,
        "error": None,
    }
    try:
        results = dataforseo_client.post(
            "business_data/google/my_business_info/live",
            {"keyword": lead_name, "location_name": location_name, "language_code": "en"},
        )
        item = (results[0].get("items") if results else None) or []
        item = item[0] if item else None
        if item:
            rating = item.get("rating") or {}
            info["rating"] = rating.get("value")
            info["review_count"] = rating.get("votes_count")
            info["hours_present"] = bool(((item.get("work_time") or {}).get("work_hours") or {}).get("timetable"))
            info["address_present"] = bool(item.get("address"))
            info.update(address=item.get("address"), lat=item.get("latitude"), lng=item.get("longitude"))
            info["open_24_7"] = _is_24_7(item.get("work_time") or {})
            info["cid"] = item.get("cid")
            info["place_id"] = item.get("place_id")
        info["checked"] = True
    except Exception as exc:  # noqa: BLE001 - failure rule: "not checked", never guess
        info["error"] = str(exc)
    return info


def _epoch(ts):
    """DataForSEO review timestamps are text like '2026-09-23 17:19:35 +00:00'."""
    if isinstance(ts, (int, float)) or ts is None:
        return ts
    try:
        return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S %z").timestamp()
    except ValueError:
        return None


def _reviews(lead_name: str, location_name: str, cid: str = None) -> dict:
    out = {"newest_reviews": [], "checked": False, "error": None}
    try:
        # priority 2 (high) so the queued task finishes in about a minute instead of several; one task per lead
        payload = {"location_name": location_name, "language_code": "en", "depth": REVIEWS_DEPTH, "sort_by": "newest", "priority": 2}
        payload["cid"] = cid if cid else None
        if not cid:
            payload["keyword"] = lead_name
        payload = {k: v for k, v in payload.items() if v is not None}

        # remember the task: a retry keeps polling the same (already paid) task instead of posting and paying again
        task_key = f"{lead_name}|{location_name}"
        task_id = cache.get("reviews_task", task_key)
        if not task_id:
            task_id = dataforseo_client.post_task("business_data/google/reviews/task_post", payload)
            cache.set("reviews_task", task_key, task_id)

        items = []
        for _ in range(REVIEWS_POLL_MAX_TRIES):
            time.sleep(REVIEWS_POLL_SECONDS)
            fetched = dataforseo_client.get_task(f"business_data/google/reviews/task_get/{task_id}")
            if fetched and fetched[0].get("items"):
                items = fetched[0]["items"]
                break

        for r in items:
            out["newest_reviews"].append(
                {
                    "rating": (r.get("rating") or {}).get("value"),
                    "timestamp": _epoch(r.get("timestamp")),
                    "time": r.get("time"),
                    "has_owner_reply": bool(r.get("owner_answer")),
                }
            )
        if not items:  # task never finished: a silent empty list would score 0 as if the business had no reviews
            raise RuntimeError("reviews were not ready after polling, try again")
        out["checked"] = True
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)
    return out


def _derive_review_metrics(newest_reviews: list) -> dict:
    now = datetime.now(timezone.utc).timestamp()
    one_year = 365 * 24 * 3600
    last_12mo = [r for r in newest_reviews if r.get("timestamp") and (now - r["timestamp"]) <= one_year]
    newest_10 = newest_reviews[:10]
    replies_in_newest_10 = sum(1 for r in newest_10 if r.get("has_owner_reply"))
    dated = [r["timestamp"] for r in newest_reviews if r.get("timestamp")]
    truncated = bool(dated) and len(last_12mo) == len(dated) and len(newest_reviews) >= REVIEWS_DEPTH
    if truncated:
        # we only fetch the newest 30: if all of them are inside the year, dividing by 12 would understate the pace.
        span_months = max((now - min(dated)) / (30.4 * 24 * 3600), 1.0)
        per_month = round(len(last_12mo) / span_months, 2)
    else:
        per_month = round(len(last_12mo) / 12, 2)
    return {
        "reviews_last_12_months": len(last_12mo),
        "reviews_last_12_months_is_minimum": truncated,
        "reviews_per_month": per_month,
        "owner_replies_in_newest_10": replies_in_newest_10,
    }


def _cached_part(part: str, key: str, fn) -> dict:
    """Profile and reviews are cached separately so a failed half is the only half re-fetched."""
    hit = cache.get(f"{NAMESPACE}_{part}", key)
    if hit is not None:
        return hit
    result = fn()
    if result["checked"]:
        cache.set(f"{NAMESPACE}_{part}", key, result)
    return result


def run(lead_name: str, location_name: str) -> dict:
    key = f"{lead_name}|{location_name}"
    profile = _cached_part("profile", key, lambda: _profile(lead_name, location_name))
    reviews = _cached_part("reviews", key, lambda: _reviews(lead_name, location_name, cid=profile.get("cid")))
    metrics = _derive_review_metrics(reviews["newest_reviews"])
    errors = [e for e in (profile.get("error"), reviews.get("error")) if e]
    return {**profile, **reviews, **metrics, "checked": profile["checked"] and reviews["checked"], "error": "; ".join(errors) or None}


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 3:
        print("usage: python profile_reviews.py <lead_name> <location_name e.g. 'Austin,Texas,United States'>")
        sys.exit(1)
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=2))
