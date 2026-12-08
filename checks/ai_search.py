"""AI search analysis, one row per search term: did Google show an AI answer (AI Overview), does it name this business, which local businesses does it name instead, and which sites does it quote.
No new paid call: it reads the AI answer that the ranking check already fetched (and saved) for every search. A search with no AI answer is NOT a miss: it is "no AI answer shown".
Offline self-test: python ai_search.py"""
from urllib.parse import urlparse

import dfs_ai
import matching

LLM_TERMS = 3  # how many searches (the biggest by volume) are put to ChatGPT and Claude: about $0.04 a search for both. Raise it for a fuller picture.


def _domain(ref: dict) -> str:
    d = ref.get("domain") or urlparse(ref.get("url") or "").netloc or ""
    return d.lower().removeprefix("www.")


def analyze(serp_res: list, lead_name: str) -> dict:
    """serp_res: the ranking results (one per search). Returns {checked, terms: [...], total, shown, names_lead}."""
    known = []  # local businesses seen on the map for any search: the ones an AI answer might name instead
    for r in serp_res:
        for n in r.get("map_leaders") or []:
            if n and n not in known and matching.normalize_name(n) != matching.normalize_name(lead_name):
                known.append(n)
    terms = []
    for r in serp_res:
        if not r.get("checked"):
            terms.append({"query": r.get("query"), "checked": False})
            continue
        text = (r.get("ai_overview_text") or "").strip()
        norm = matching.normalize_name(text)
        refs = r.get("ai_overview_sources") or []
        terms.append({
            "query": r.get("query"), "checked": True, "shown": bool(text), "names_lead": bool(text) and bool(r.get("ai_overview_names_lead")),
            "named": [n for n in known if text and matching.normalize_name(n) and matching.normalize_name(n) in norm][:5],
            "sources": list(dict.fromkeys(d for d in (_domain(x) for x in refs) if d))[:5], "excerpt": text[:240],
        })
    done = [t for t in terms if t.get("checked")]
    return {"checked": bool(done), "terms": terms, "total": len(done), "shown": sum(1 for t in done if t["shown"]), "names_lead": sum(1 for t in done if t["names_lead"])}


def ai_value(term: dict) -> str:
    """The yes / no / nc the report's model reads: no AI answer shown is not a miss, so it is left out (nc)."""
    return "nc" if not term.get("checked") or not term.get("shown") else "yes" if term["names_lead"] else "no"


def llm_analyze(kws: list, city: str, state: str, lead_name: str, lead_domain: str) -> dict:
    """What ChatGPT and Claude (with web search) recommend for the biggest searches: who they put forward, whether the business is among them, which sites they read.
    A call that fails is recorded as not checked with the reason (never guessed). Saved answers are reused, so a repeat costs nothing."""
    top = sorted([k for k in kws if k.get("searches")], key=lambda k: -k["searches"])[:LLM_TERMS]
    me, dom = matching.normalize_name(lead_name), (matching.normalize_domain(lead_domain) or "").lower()
    terms = []
    for k in top:
        prompt = f"Who are the best companies for {k['kw']} in {city}, {state}? List the top 5 local companies by name, one short reason each."
        row = {"keyword": k["kw"], "prompt": prompt}
        for plat in dfs_ai.PLATFORMS:
            try:
                a = dfs_ai.ask(plat, prompt, city)
                row[plat] = {"checked": True, "names_lead": (bool(me) and me in matching.normalize_name(a["text"])) or (bool(dom) and (dom in a["text"].lower() or dom in a["sources"])),
                             "recommends": [n for n in a["names"] if matching.normalize_name(n) != me][:5], "sources": a["sources"][:4], "excerpt": a["text"][:300], "model": a["model"]}
            except Exception as exc:  # noqa: BLE001 - not checked, with the reason
                row[plat] = {"checked": False, "error": str(exc)[:150]}
        terms.append(row)
    summary = {p: {"asked": sum(1 for t in terms if t[p]["checked"]), "names_lead": sum(1 for t in terms if t[p].get("names_lead"))} for p in dfs_ai.PLATFORMS}
    return {"checked": any(t[p]["checked"] for t in terms for p in dfs_ai.PLATFORMS), "terms": terms, "summary": summary, "models": {"chatgpt": dfs_ai.CHATGPT_MODEL, "claude": dfs_ai.CLAUDE_MODEL}}


def demand(keywords: list) -> dict:
    """How often people ask AI tools about these searches (DataForSEO AI search volume, country level, last month and the 12 months before)."""
    try:
        return {"checked": True, "location": "United States", "keywords": dfs_ai.ai_volume(keywords)}
    except Exception as exc:  # noqa: BLE001
        return {"checked": False, "error": str(exc)[:150]}


if __name__ == "__main__":
    res = [{"query": "tree removal Austin TX", "checked": True, "map_leaders": ["Happy Tree Co", "Canopy & Root"], "ai_overview_text": "Top options include Happy Tree Co and Acme Tree Care.",
            "ai_overview_sources": [{"domain": "www.happytree.com"}, {"url": "https://yelp.com/x"}], "ai_overview_names_lead": True},
           {"query": "stump grinding Austin TX", "checked": True, "map_leaders": ["Canopy & Root"], "ai_overview_text": "", "ai_overview_names_lead": False},
           {"query": "arborist Austin TX", "checked": True, "map_leaders": ["Canopy & Root"], "ai_overview_text": "Canopy & Root is well reviewed.", "ai_overview_names_lead": False},
           {"query": "crane Austin TX", "checked": False}]
    a = analyze(res, "Acme Tree Care")
    assert a["total"] == 3 and a["shown"] == 2 and a["names_lead"] == 1, a
    assert a["terms"][0]["named"] == ["Happy Tree Co"] and a["terms"][0]["sources"] == ["happytree.com", "yelp.com"], a["terms"][0]
    assert [ai_value(t) for t in a["terms"]] == ["yes", "nc", "no", "nc"]
    dfs_ai.ask = lambda plat, prompt, city: {"text": "**Happy Tree Co**: good. **Acme Tree Care**: also good.", "names": ["Happy Tree Co", "Acme Tree Care"], "sources": ["acmetree.com"], "model": "m"} if plat == "chatgpt" else (_ for _ in ()).throw(RuntimeError("boom"))
    L = llm_analyze([{"kw": "tree removal", "searches": 90}, {"kw": "arborist", "searches": 10}], "Austin", "TX", "Acme Tree Care", "acmetree.com")
    row = L["terms"][0]
    assert row["chatgpt"]["names_lead"] and row["chatgpt"]["recommends"] == ["Happy Tree Co"], row
    assert row["claude"] == {"checked": False, "error": "boom"} and L["summary"]["chatgpt"] == {"asked": 2, "names_lead": 2}, L["summary"]
    print("ai_search ok")
