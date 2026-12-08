"""Playwright check: is the lead running active Facebook ads (exact business name, US, Ad Library)?"""
import re
from datetime import datetime
from urllib.parse import quote

from playwright.sync_api import sync_playwright

import cache
import config
import matching

NAMESPACE = "ads_check"
NO_RESULTS_TEXT = "No ads match your search"
RESULTS_PRESENT_TEXT = "Library ID"


def _library_url(business_name: str) -> str:
    phrase = quote(f'"{business_name}"')
    return (
        "https://www.facebook.com/ads/library/"
        f"?active_status=active&ad_type=all&country=US&q={phrase}&search_type=keyword_exact_phrase"
    )


def _check(lead_name: str) -> dict:
    result = {
        "facebook_ads_active": None,
        "advertiser_name_match": None,
        "checked": False,
        "error": None,
    }
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=config.LAUNCH_ARGS)
            page = browser.new_context().new_page()
            page.goto(_library_url(lead_name), wait_until="domcontentloaded", timeout=30000)
            text = ""
            for _ in range(15):  # poll up to ~30s for Facebook to render a result state
                text = page.inner_text("body")
                if NO_RESULTS_TEXT in text or RESULTS_PRESENT_TEXT in text:
                    break
                page.wait_for_timeout(2000)
            browser.close()

        if NO_RESULTS_TEXT in text:
            result["facebook_ads_active"] = False
            result["advertiser_name_match"] = False
            result["checked"] = True
        elif RESULTS_PRESENT_TEXT in text:
            # each ad card prints the advertiser name on the line just above "Sponsored"
            lines = [ln.strip() for ln in text.splitlines()]
            advertisers = sorted({lines[i - 1] for i, ln in enumerate(lines) if ln == "Sponsored" and i})
            match = any(matching.name_match(adv, lead_name) for adv in advertisers)
            count = re.search(r"~?(\d+)\s+results?", text)
            # an exact-phrase hit on someone else's ad copy is not the lead advertising
            result["facebook_ads_active"] = match
            result["advertiser_name_match"] = match
            result["advertisers_seen"] = advertisers[:5]
            result["ads_found"] = int(count.group(1)) if count and match else 0
            # earliest "Started running on Sep 24, 2026" on the page, so the report states the evidence, not a guess
            starts = sorted(datetime.strptime(s, "%b %d, %Y").date() for s in re.findall(r"Started running on ([A-Z][a-z]{2} \d{1,2}, \d{4})", text))
            result["ads_started"] = starts[0].isoformat() if starts and match else None
            result["checked"] = True
        else:
            # Ad Library returned its empty landing shell instead of search results
            # (consent wall, blocked, or needs JS interaction) - never guess.
            result["error"] = "Ad Library did not return a result state (no results text or result cards found)"
    except Exception as exc:  # noqa: BLE001 - failure rule: "not checked", never guess
        result["error"] = str(exc)
    return result


def check(lead_name: str, use_cache: bool = True) -> dict:
    if use_cache:
        hit = cache.get(NAMESPACE, lead_name)
        if hit is not None:
            return hit
    result = _check(lead_name)
    if use_cache and result["checked"]:
        cache.set(NAMESPACE, lead_name, result)
    return result


if __name__ == "__main__":
    import json
    import sys

    name = sys.argv[1] if len(sys.argv) > 1 else "Capitol Tree Care"
    print(json.dumps(check(name, use_cache=False), indent=2))
