"""Page text for sites our own requests and headless browser could not load. Free Jina Reader first, paid Scrappey second.
Returns (text, source). Jina gives markdown (links kept as [text](url)), Scrappey gives raw HTML; both parsers accept either."""
import os

import httpx


def _jina(url: str) -> str:
    headers = {"Authorization": f"Bearer {os.environ['JINA_API_KEY']}"} if os.environ.get("JINA_API_KEY") else {}
    resp = httpx.get(f"https://r.jina.ai/{url}", headers=headers, timeout=60)
    resp.raise_for_status()
    if len(resp.text) < 200:
        raise RuntimeError("Jina returned almost no content")
    return resp.text


def fetch(url: str):
    errors = []
    try:
        return _jina(url), "jina"
    except Exception as exc:  # noqa: BLE001 - fall through to the paid fallback
        errors.append(f"Jina: {str(exc)[:120]}")
    try:
        import scrappey_check

        return scrappey_check._fetch(url), "scrappey"
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc)[:160])
    raise RuntimeError(" | ".join(errors))
