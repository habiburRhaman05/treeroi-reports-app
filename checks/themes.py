"""What customers say: the newest Google reviews (text), summarised by the writer LLM into what they praise and what they complain about.
The review request is the one the profile check already paid for (its task id is saved), so reading it again adds no review cost.
Only what is in the reviews is reported; with no reviews, no saved task or no LLM key it is "not checked", never made up."""
import json
import re

import cache
import dataforseo_client
import llm_client

NAMESPACE = "review_themes_v1"
PROMPT = ("Below are the newest Google reviews for a tree service company. Report only what the reviews actually say. Reply with JSON only, no other text: "
          '{"praise": [up to 3 short phrases customers praise], "complaints": [up to 3 short phrases customers complain about, empty list if none], "summary": "one plain sentence"}. '
          "Do not invent anything, do not name customers.\n\nREVIEWS:\n")


def run(lead_name: str, location_name: str) -> dict:
    out = {"checked": False, "error": None, "reviews_read": 0, "praise": [], "complaints": [], "summary": None}
    try:
        task_id = cache.get("reviews_task", f"{lead_name}|{location_name}")
        if not task_id:
            raise RuntimeError("no saved review request for this business")
        hit = cache.get(NAMESPACE, task_id)
        if hit is not None:
            return hit
        fetched = dataforseo_client.get_task(f"business_data/google/reviews/task_get/{task_id}")
        texts = [(r.get("review_text") or r.get("original_review_text") or "").strip() for r in ((fetched[0].get("items") if fetched else None) or [])]
        texts = [t[:400] for t in texts if t]
        if not texts:
            raise RuntimeError("the newest reviews have no text")
        reply = llm_client.chat([{"role": "user", "content": PROMPT + "\n".join(f"- {t}" for t in texts)}], temperature=0.1)
        data = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
        out.update(checked=True, reviews_read=len(texts), praise=[str(x) for x in data.get("praise", [])][:3], complaints=[str(x) for x in data.get("complaints", [])][:3], summary=str(data.get("summary") or "")[:300])
        cache.set(NAMESPACE, task_id, out)
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)[:200]
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    store = {}
    cache.get = lambda ns, k: {"reviews_task": "T1"}.get(ns) if ns == "reviews_task" else store.get((ns, k))
    cache.set = lambda ns, k, v: store.__setitem__((ns, k), v)
    dataforseo_client.get_task = lambda p: [{"items": [{"review_text": "Fast crew, fair price"}, {"review_text": ""}, {"original_review_text": "Slow to call back with the quote"}]}]
    llm_client.chat = lambda m, **k: 'Sure:\n{"praise": ["fast crew", "fair price"], "complaints": ["slow quote"], "summary": "Customers like the speed."}'
    r = run("A", "Austin,Texas,United States")
    assert r["checked"] and r["reviews_read"] == 2 and r["praise"][0] == "fast crew" and r["complaints"] == ["slow quote"], r
    llm_client.chat = lambda m, **k: (_ for _ in ()).throw(RuntimeError("no key"))
    store.clear()
    assert run("A", "Austin,Texas,United States")["checked"] is False
    cache.get = lambda ns, k: None
    assert "no saved review request" in run("B", "x")["error"]
    print("ok")
