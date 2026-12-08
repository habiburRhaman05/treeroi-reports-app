"""Scrappey page fetch (handles sites that block our own browser) used to check for click-to-call and click-to-email links.
Display only, never scored: tel: links are already scored by site_check, mailto: links are the new signal."""
import os
import re

import httpx

import cache

NAMESPACE = "scrappey_contact_links"
API = "https://publisher.scrappey.com/api/v1"
HREF = re.compile(r"""(?:href\s*=\s*["']\s*|\]\(\s*)(tel|mailto):([^"'>\s)]+)""", re.I)  # HTML href or markdown link


def contact_links(html: str) -> dict:
    """Pure parser: unique tel:/mailto: targets found in anchor hrefs."""
    found = {"tel": [], "mailto": []}
    for kind, target in HREF.findall(html or ""):
        value = target.split("?")[0].replace("%20", " ").strip()
        if value and value not in found[kind.lower()]:
            found[kind.lower()].append(value)
    return {"tel_links": found["tel"], "mailto_links": found["mailto"]}


def _fetch(url: str) -> str:
    resp = httpx.post(f"{API}?key={os.environ['SCRAPPEY_API_KEY']}", json={"cmd": "request.get", "url": url}, timeout=120)
    if resp.status_code >= 400:
        raise RuntimeError(f"Scrappey: {resp.text[:200]}")
    data = resp.json()
    solution = data.get("solution") or {}
    if data.get("data") == "error" or not solution.get("response"):
        raise RuntimeError(data.get("error") or "Scrappey returned no page")
    return solution["response"]


def check(url: str) -> dict:
    hit = cache.get(NAMESPACE, url)
    if hit is not None:
        return hit
    out = {"checked": False, "error": None, "source": None}
    try:
        import fallback_fetch

        text, out["source"] = fallback_fetch.fetch(url)
        links = contact_links(text)
        out.update(links, click_to_call=bool(links["tel_links"]), click_to_email=bool(links["mailto_links"]), checked=True)
    except Exception as exc:  # noqa: BLE001 - failure rule: not checked, never guess
        out["error"] = str(exc).replace(os.environ.get("SCRAPPEY_API_KEY", "\0"), "***")
    if out["checked"]:
        cache.set(NAMESPACE, url, out)
    return out


if __name__ == "__main__":
    import json
    import sys

    assert contact_links('<a href="tel:+15129136833">Call</a> <a href=\'mailto:a@b.com?subject=x\'>m</a><a href="tel:+15129136833">')["mailto_links"] == ["a@b.com"]
    print(json.dumps(check(sys.argv[1] if len(sys.argv) > 1 else "https://www.arboristaustin.com"), indent=1))
