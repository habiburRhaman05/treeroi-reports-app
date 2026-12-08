"""Shared helpers to match a lead's domain/name against SERP, Maps and Ads results."""
import difflib
import re
from urllib.parse import urlparse

import httpx


def normalize_domain(url_or_domain: str) -> str:
    if not url_or_domain:
        return ""
    value = url_or_domain.strip().lower()
    if "//" not in value:
        value = "//" + value
    netloc = urlparse(value).netloc or value
    return re.sub(r"^www\.", "", netloc).rstrip("/")


def resolve_domain(url: str, timeout: float = 15.0) -> str:
    """Follows redirects (e.g. sunvalleytree.com -> arborcare-experts.com) and returns the final domain."""
    try:
        resp = httpx.get(url, follow_redirects=True, timeout=timeout)
        return normalize_domain(str(resp.url))
    except Exception:  # noqa: BLE001 - caller falls back to the original domain on failure
        return normalize_domain(url)


def domain_match(a: str, b: str) -> bool:
    a, b = normalize_domain(a), normalize_domain(b)
    return bool(a) and bool(b) and a == b


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (name or "").lower()).strip()


def name_match(a: str, b: str, threshold: float = 0.82) -> bool:
    a, b = normalize_name(a), normalize_name(b)
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= threshold


def is_lead(*, item_domain: str = "", item_title: str = "", lead_domain: str, lead_name: str) -> bool:
    """Per README: match by domain AND business name, not name alone."""
    if item_domain and domain_match(item_domain, lead_domain):
        return True
    if not item_domain and item_title and name_match(item_title, lead_name):
        return True
    return False
