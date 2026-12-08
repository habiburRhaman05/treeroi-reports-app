"""Playwright website check: load speed, tap-to-call, estimate form, booking, crane/emergency pages, trust details."""
import re
import time
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright

import cache
import config
import scrappey_check

NAMESPACE = "site_check_v2"  # v2 adds form_state and h1_text; free to re-check

TRUST_WORDS = ["isa certified", "certified arborist", "isa ", "insured", "licensed and insured", "licensed & insured"]
BOOKING_WORDS = ["book now", "book online", "schedule online", "schedule service", "book an appointment"]
EMERGENCY_WORDS = ["24/7", "24 hour", "24-hour", "emergency tree", "emergency service"]
CRANE_EMERGENCY_HREF = ["crane", "emergency"]

SCHEMA_TYPES = ["localbusiness", "homeandconstructionbusiness", "landscapingbusiness", "professionalservice"]
MOBILE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"


def _load_timed(playwright, url: str, mobile: bool):
    browser = playwright.chromium.launch(headless=True, args=config.LAUNCH_ARGS)
    try:
        if mobile:
            context = browser.new_context(viewport={"width": 390, "height": 844}, user_agent=MOBILE_UA)
        else:
            context = browser.new_context(viewport={"width": 1366, "height": 768})
        page = context.new_page()
        start = time.monotonic()
        page.goto(url, wait_until="load", timeout=20000)
        elapsed = time.monotonic() - start
        html = page.content()
        text = page.inner_text("body").lower()
        hrefs = [a.get_attribute("href") or "" for a in page.query_selector_all("a")]
        return elapsed, html.lower(), text, hrefs
    finally:
        browser.close()


def _has_tel_link(hrefs: list) -> bool:
    return any(h.strip().lower().startswith("tel:") for h in hrefs)


def _has_any_word(text: str, words: list) -> bool:
    return any(w in text for w in words)


def _has_any_href(hrefs: list, needles: list) -> bool:
    return any(any(n in (h or "").lower() for n in needles) for h in hrefs)


FORM_EMBEDS = ["wpforms", "gform", "gravityforms", "jobber", "hsforms", "hubspot", "leadconnector", "msgsndr", "jotform", "typeform", "formstack", "housecallpro", "servicetitan", "ninja-forms", "wpcf7", "elementor-form"]
FORM_PAGE_WORDS = ["contact", "quote", "estimate"]


def _has_lead_form(html: str) -> bool:
    """A contact/quote form or an embedded form tool. Search boxes do not count."""
    forms = [f for f in re.findall(r"<form\b.*?</form>", html, re.DOTALL) if 'role="search"' not in f and "search" not in f[:200]]
    real = [f for f in forms if "type=\"email\"" in f or "type=\"tel\"" in f or "<textarea" in f]
    return bool(real) or any(e in html for e in FORM_EMBEDS)


def _h1(html_raw: str) -> str:
    m = re.search(r"<h1\b[^>]*>(.*?)</h1>", html_raw, re.DOTALL | re.IGNORECASE)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip() if m else ""


def _form_one_click(playwright, url: str, hrefs: list) -> bool:
    """Follows contact/quote/estimate links one level deep before ever calling the form missing."""
    base = urlparse(url)
    seen = []
    for h in hrefs:
        full = urljoin(url, h or "")
        if urlparse(full).netloc.replace("www.", "") != base.netloc.replace("www.", "") or full in seen:
            continue
        if any(w in urlparse(full).path.lower() for w in FORM_PAGE_WORDS):
            seen.append(full)
    browser = playwright.chromium.launch(headless=True, args=config.LAUNCH_ARGS)
    try:
        page = browser.new_page()
        for link in seen[:3]:
            try:
                page.goto(link, wait_until="load", timeout=20000)
                if _has_lead_form(page.content().lower()):
                    return True
            except Exception:  # noqa: BLE001 - one broken link does not decide the result
                continue
    finally:
        browser.close()
    return False


def _check(url: str) -> dict:
    result = {
        "url": url,
        "load_seconds_desktop": None,
        "load_seconds_mobile": None,
        "load_under_3s": None,
        "tap_to_call": None,
        "estimate_form": None,
        "form_state": None,  # form_on_home | form_one_click | none (only form_on_home scores)
        "h1_text": None,
        "online_booking": None,
        "emergency_mention": None,
        "crane_or_emergency_page": None,
        "trust_details": None,
        "schema_markup": None,
        "tel_links": None,
        "mailto_links": None,
        "click_to_email": None,
        "checked": False,
        "error": None,
    }
    try:
        with sync_playwright() as pw:
            d_elapsed, d_html, d_text, d_hrefs = _load_timed(pw, url, mobile=False)
            m_elapsed, m_html, m_text, m_hrefs = _load_timed(pw, url, mobile=True)
            on_home = _has_lead_form(d_html) or _has_lead_form(m_html)
            one_click = False if on_home else _form_one_click(pw, url, d_hrefs + m_hrefs)

        result["load_seconds_desktop"] = round(d_elapsed, 2)
        result["load_seconds_mobile"] = round(m_elapsed, 2)
        result["load_under_3s"] = m_elapsed < 3.0  # info only: the score uses PageSpeed (one measurement everywhere)
        result["tap_to_call"] = _has_tel_link(m_hrefs) or _has_tel_link(d_hrefs)
        result["estimate_form"] = on_home
        result["form_state"] = "form_on_home" if on_home else "form_one_click" if one_click else "none"
        result["h1_text"] = _h1(d_html)
        result["online_booking"] = _has_any_word(d_text, BOOKING_WORDS)
        result["emergency_mention"] = _has_any_word(d_text, EMERGENCY_WORDS)
        result["crane_or_emergency_page"] = _has_any_href(d_hrefs, CRANE_EMERGENCY_HREF)
        result["trust_details"] = _has_any_word(d_text, TRUST_WORDS)
        links = scrappey_check.contact_links(d_html + " " + m_html)  # same parser Scrappey results use
        result.update(links, click_to_email=bool(links["mailto_links"]))
        # display only (not scored): does the site tell Google it is a local business?
        result["schema_markup"] = "application/ld+json" in d_html and any(t in d_html for t in SCHEMA_TYPES)
        result["checked"] = True
    except Exception as exc:  # noqa: BLE001 - failure rule: record "not checked", never guess
        result["error"] = str(exc)
        result["checked"] = False
    return result


def check(url: str, use_cache: bool = True) -> dict:
    if use_cache:
        hit = cache.get(NAMESPACE, url)
        if hit is not None:
            return hit
    result = _check(url)
    if use_cache and result["checked"]:
        cache.set(NAMESPACE, url, result)
    return result


if __name__ == "__main__":
    import json
    import sys

    urls = sys.argv[1:] or [
        "https://www.davey.com",
        "https://www.arborcare-experts.com",
        "https://sunvalleytree.com",
    ]
    for u in urls:
        print(u)
        print(json.dumps(check(u, use_cache=False), indent=2))
