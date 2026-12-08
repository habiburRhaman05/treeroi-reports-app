"""Background on one business for a phone call: who runs it, whether it is family owned, how long it has been going, what it does.
Two DataForSEO searches (plain Google results with the business panel, about $0.002, and Google AI Mode with its sources, $0.004), then the AI writer pulls out ONLY what the text says,
each fact with the address it came from. Never guessed: no clear statement = null. Saved in cache.db, so asking again is free."""
import json
import re

import cache
import dataforseo_client
import dfs_ai
import geo
import llm_client

NAMESPACE = "brief"
PROMPT = """You are helping prepare a phone call to a tree-service owner. Below is what Google shows about the company (search results and an AI answer, each with its web address).
Pull out ONLY what the text clearly says about THIS company in THIS city. If a result is about a different company (even with a similar name or another city), ignore it.
Never guess and never add anything from your own knowledge. Answer with JSON only:
{"owner": {"name": "<full name or null>", "evidence": "<short phrase from the text>", "url": "<address it came from>"},
 "family_owned": {"value": true | false | null, "evidence": "<short phrase, e.g. 'family owned and operated'>", "url": "<address>"},
 "years": {"text": "<e.g. 'in business since 2008' or '15 years', or null>", "evidence": "<phrase>", "url": "<address>"},
 "services": ["<services the text says they offer>"],
 "credentials": ["<certified arborist, licensed, insured, BBB, ISA, awards... only if stated>"],
 "other": [{"fact": "<anything else useful to say on a call, e.g. 24/7 emergency, veteran owned, serves a county>", "url": "<address>"}],
 "about": "<two plain sentences on what the company does, using only the text>"}
Use null or [] when the text does not say. Company: %s, %s, %s

"""


def _text(name: str, city: str, state: str):
    """What Google shows, as plain text for the writer, and the list of addresses it came from."""
    where = f"{city} {state}"
    try:
        lc = geo.location_for(city, state)["location_code"]
    except Exception:  # noqa: BLE001 - no saved place: search the whole country
        lc = dfs_ai.US
    items = ((dataforseo_client.post("serp/google/organic/live/advanced", {"keyword": f"{name} {where}", "location_code": lc, "language_code": "en", "depth": 10}) or [{}])[0]).get("items") or []
    ai = dfs_ai.ai_mode(f"{name} {where}: who runs it, is it family owned, how long in business, what services and certifications", lc)
    parts, links = [], []
    for it in items:
        if it.get("type") == "knowledge_graph":
            parts.append("GOOGLE BUSINESS PANEL: " + json.dumps({k: v for k, v in it.items() if isinstance(v, (str, int, float)) and k not in ("type", "rank_group", "rank_absolute", "position", "xpath")}, ensure_ascii=False)[:1500])
    for o in [i for i in items if i.get("type") == "organic"][:8]:
        parts.append(f"RESULT {o.get('url')}: {o.get('title')}. {o.get('description') or ''}")
        links.append(o.get("url"))
    if ai["text"]:
        parts.append("GOOGLE AI ANSWER: " + ai["text"][:3500])
    for x in ai["references"][:8]:
        parts.append(f"AI SOURCE {x.get('url')}: {x.get('title')}. {x.get('text') or ''}")
        links.append(x.get("url"))
    return "\n".join(parts)[:9000], [l for l in links if l]


def run(name: str, city: str, state: str) -> dict:
    out = {"checked": False, "error": None, "facts": None, "sources": []}
    key = f"{name.lower()}|{city.lower()}|{state.lower()}"
    hit = cache.get(NAMESPACE, key)
    if hit is not None:
        return hit
    try:
        text, links = _text(name, city, state)
        if not text.strip():
            raise RuntimeError("Google showed nothing for this business")
        reply = llm_client.chat([{"role": "user", "content": PROMPT % (name, city, state) + text}], temperature=0)
        facts = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
        out.update(checked=True, facts=facts, sources=links[:8])
        cache.set(NAMESPACE, key, out)  # a failed run is not saved, so it can be tried again
    except Exception as exc:  # noqa: BLE001 - shown as "Not checked" with the reason
        out["error"] = str(exc)[:200]
    return out


if __name__ == "__main__":  # python brief.py <company> <city> <state>   (two DataForSEO searches, about $0.006, the first time)
    import sys

    print(json.dumps(run(*sys.argv[1:4]), indent=1, ensure_ascii=False) if len(sys.argv) == 4 else "usage: python brief.py <company> <city> <state>")
