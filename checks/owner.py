"""Finds the owner's name the way a person would: ask Google's AI Mode "<company> <city state> who owns it" (DataForSEO, about $0.004), then have the AI writer
pull the name out of the answer. Never guessed: no clear name = "Not found". One search per business, saved in cache.db."""
import json
import re

import cache
import dfs_ai
import llm_client

NAMESPACE = "owner"
PROMPT = """Below is Google's AI answer to "who owns <company>". Say who owns or runs the company named. Answer with JSON only:
{"owner_name": "<full name, or null if the text does not clearly name an owner, founder or operator of THIS company>", "evidence": "<the short phrase that says so>"}
Do not guess. If the text is about a different company, or names no person, use null.

Company: %s, %s

"""


def run(name: str, city: str, state: str) -> dict:
    out = {"checked": False, "error": None, "owner_name": None, "source_title": None, "source_url": None, "evidence": None}
    key = f"{name.lower()}|{city.lower()}|{state.lower()}"
    hit = cache.get(NAMESPACE, key)
    if hit is not None:
        return hit
    try:
        ans = dfs_ai.ai_mode(f"{name} {city} {state} who owns it")
        text = ans["text"]
        if not text:
            raise RuntimeError("Google gave no AI answer for this search")
        reply = llm_client.chat([{"role": "user", "content": PROMPT % (name, f"{city} {state}") + text[:3000]}], temperature=0)
        found = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
        out.update(checked=True, owner_name=(found.get("owner_name") or None), evidence=found.get("evidence"))
        if out["owner_name"]:
            last = out["owner_name"].split()[-1].lower()
            ref = next((x for x in ans["references"] if last in ((x.get("text") or "") + (x.get("title") or "")).lower()), None)
            if ref:
                out.update(source_title=ref.get("title"), source_url=ref.get("url"))
        cache.set(NAMESPACE, key, out)  # a failed run is not saved, so it can be tried again
    except Exception as exc:  # noqa: BLE001 - shown as "Not checked" with the reason
        out["error"] = str(exc)[:200]
    return out


if __name__ == "__main__":  # python owner.py <company> <city> <state>   (one AI Mode search, about $0.004, the first time)
    import sys

    print(json.dumps(run(*sys.argv[1:4]), indent=1) if len(sys.argv) == 4 else "usage: python owner.py <company> <city> <state>")
