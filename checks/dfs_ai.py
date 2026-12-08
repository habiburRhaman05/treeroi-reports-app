"""DataForSEO's AI endpoints in one place: Google AI Mode answers, ChatGPT and Claude answers (LLM Responses), and AI search volume.
Every call goes through dataforseo_client.post, so the spend guard in collect applies, and every answer is saved in cache.db (asking again is free; a fresh run bypasses it).
Prices (published): AI Mode $0.004 a search; LLM Responses $0.0006 a task plus what the model charges (about $0.03 ChatGPT mini, $0.012 Claude Haiku, with web search);
AI keyword volume $0.01 a task plus $0.0001 a keyword. Offline self-test: python dfs_ai.py"""
import re
from urllib.parse import urlparse

import cache
import dataforseo_client

US = 2840
CHATGPT_MODEL = "gpt-4.1-mini"  # cheapest ChatGPT model that has no reasoning step; both models can search the web
CLAUDE_MODEL = "claude-haiku-5-5"
PLATFORMS = {"chatgpt": ("chat_gpt", CHATGPT_MODEL), "claude": ("claude", CLAUDE_MODEL)}


def domain(u: str) -> str:
    return (urlparse(u or "").netloc or "").lower().removeprefix("www.")


def ai_mode(keyword: str, location_code: int = US) -> dict:
    """Google's AI Mode answer: {text, references: [{title, url, domain, text}]}. Saved per keyword and place."""
    key = f"{keyword.lower()}|{location_code}"
    hit = cache.get("dfs_ai_mode", key)
    if hit is not None:
        return hit
    res = (dataforseo_client.post("serp/google/ai_mode/live/advanced", {"keyword": keyword, "location_code": location_code, "language_code": "en"}) or [{}])[0]
    text, refs = [], []
    for it in res.get("items") or []:
        if it.get("type") != "ai_overview":
            continue
        for ch in it.get("items") or []:
            if ch.get("text"):
                text.append(ch["text"])
            refs += ch.get("references") or []
        if not text and it.get("markdown"):
            text.append(it["markdown"])
        refs += it.get("references") or []
    out = {"text": " ".join(text).strip(), "references": [{"title": r.get("title"), "url": r.get("url"), "domain": r.get("domain") or domain(r.get("url")), "text": r.get("text")} for r in refs]}
    if out["text"]:
        cache.set("dfs_ai_mode", key, out)
    return out


def names_in(text: str) -> list:
    """Business names an AI answer puts forward: the bold or linked names in its list (the way these answers are formatted). Heuristic: shown as 'recommends', not as fact."""
    found = []
    for m in re.finditer(r"\*\*\s*\[?([^*\]\n]{3,70}?)\]?(?:\([^)]*\))?\s*:?\s*\*\*", text or ""):
        n = m.group(1).strip(" :-")
        if n and n.lower() not in ("note", "tip", "tips", "summary") and n not in found:
            found.append(n)
    return found[:8]


def ask(platform: str, prompt: str, city: str) -> dict:
    """One question to ChatGPT or Claude with web search on: {text, names, sources, model, cost}. Saved, so the same question is never paid for twice."""
    path, model = PLATFORMS[platform]
    key = f"{path}|{model}|{city.lower()}|{prompt}"
    hit = cache.get("dfs_llm", key)
    if hit is not None:
        return hit
    payload = {"user_prompt": prompt, "model_name": model, "web_search": True, "web_search_country_iso_code": "US", "web_search_city": city}
    payload.update(max_output_tokens=500, temperature=0.2) if platform == "chatgpt" else payload.update(max_output_tokens=1100)  # Claude's models reason, so they need the larger minimum
    r = (dataforseo_client.post(f"ai_optimization/{path}/llm_responses/live", payload, timeout=130) or [{}])[0]
    text = " ".join(s.get("text", "") for it in r.get("items") or [] if it.get("type") == "message" for s in it.get("sections") or []).strip()
    if not text:
        raise RuntimeError(f"{platform} gave no answer")
    srcs = list(dict.fromkeys(d for d in (domain(x.get("url")) for x in r.get("search_results") or []) if d))[:6]
    out = {"text": text, "names": names_in(text), "sources": srcs, "model": r.get("model_name"), "cost": r.get("money_spent")}
    cache.set("dfs_llm", key, out)
    return out


def ai_volume(keywords: list, location_code: int = US) -> dict:
    """How often people use AI tools for these searches: {keyword: {volume, months: [12 monthly numbers, oldest first]}}. Country level."""
    key = f"{location_code}|{','.join(sorted(k.lower() for k in keywords))}"
    hit = cache.get("dfs_ai_volume", key)
    if hit is not None:
        return hit
    res = (dataforseo_client.post("ai_optimization/ai_keyword_data/keywords_search_volume/live", {"keywords": keywords, "location_code": location_code, "language_code": "en"}) or [{}])[0]
    out = {}
    for it in res.get("items") or []:
        ms = sorted(it.get("ai_monthly_searches") or [], key=lambda m: (m.get("year") or 0, m.get("month") or 0))
        out[it["keyword"]] = {"volume": it.get("ai_search_volume"), "months": [m.get("ai_search_volume") for m in ms][-12:]}
    cache.set("dfs_ai_volume", key, out)
    return out


if __name__ == "__main__":
    t = "**[Tree Express](https://x.com)**\n_San Angelo_\n1. **Angelo Tree Experts**: licensed. 2. **Flynn Tree Service** has 22 years. **Tip**"
    assert names_in(t) == ["Tree Express", "Angelo Tree Experts", "Flynn Tree Service"], names_in(t)
    assert domain("https://www.treeexpress.net/a?utm=1") == "treeexpress.net"
    print("dfs_ai ok")
