"""Texts to the owner: the audit's real numbers are picked here in code, the AI writer only words them (so no figure can be invented)."""
import json
import re

import paths  # noqa: F401 - puts checks/ on the import path

import llm_client
import model

STYLE = ("1) Hi Mike, congrats on the new website, it looks great. But in 5 of 8 searches, customers see Angelo Tree Experts (4.6 stars, 70 reviews) before you. "
         "Don’t you think you should be at least above them? Let’s figure out why: book 15 min with me and we’ll diagnose it together. {link}\n"
         "2) Hi Sam, 4.8 stars on 120 reviews is great. But your site takes 7.9 seconds to load on a phone, and Google’s target is 2.5. "
         "Don’t you think it should be bringing you more calls? Let’s find out why together, 15 min with me: {link}")

# what kind of gap the report's biggest fix is, by its id; a rival only makes sense for Google visibility and reviews
KINDS = (("map-", "Google Maps"), ("page1", "Google search"), ("ai", "Google AI answers"), ("gbp-", "Google profile"), ("rev-", "reviews"),
         ("web-", "website"), ("city", "website"), ("ops-", "calls and estimates"))
RIVAL_KINDS = ("Google Maps", "Google search", "Google AI answers", "reviews")


def kind_of(opp_id: str) -> str:
    return next((k for p, k in KINDS if opp_id.startswith(p)), "other")


def focus_and_rival(S: dict, mine: int, n: int):
    """The report's biggest priced fix (what to talk about) and, for Google visibility and reviews, a business that beats them on the map."""
    try:
        R = model.compute(S)
    except Exception:  # noqa: BLE001 - an incomplete audit just has no focus
        return None, None
    top = next((o for o in R["core"] if not o.get("optional")), None)
    focus = top and {"kind": kind_of(top["id"]), "title": top["title"], "saw": top["saw"]}
    if not (focus and focus["kind"] in RIVAL_KINDS and n):
        return focus, None
    mine_reviews = (S.get("reviews") or {}).get("count")
    beat = []  # (searches where customers see them before this business, searches checked, competitor)
    for c in S.get("competitors") or []:
        bc = before_count(S, c.get("name")) or ((c.get("spots") or 0, n) if mine == 0 else None)  # no saved search detail: with no top-3 spot of its own, every spot they hold is before it
        if c.get("name") and bc and bc[0] * 2 >= bc[1] > 0:  # only a rival that shows first in half the searches or more: "1 of 9" is no hook
            beat.append((*bc, c))
    weaker = [b for b in beat if mine_reviews is not None and b[2].get("reviews") is not None and b[2]["reviews"] < mine_reviews]
    x, total, c = max(weaker or beat, key=lambda b: b[0], default=(0, 0, None))
    if not c:
        return focus, None
    bits = [f"{c['rating']} stars" if c.get("rating") is not None else "", f"{c['reviews']} reviews" if c.get("reviews") is not None else ""]
    detail = f" ({', '.join(b for b in bits if b)})" if any(bits) else ""
    return focus, f"In {x} of {total} searches, customers see {c['name']}{detail} before this business" + (", and it has fewer reviews than this business" if (x, total, c) in weaker else "")


def before_count(S: dict, name: str):
    """(searches where this competitor shows above the business on the map, searches checked), from the saved search detail; None when there is none."""
    ss = [s for s in (S.get("evidence") or {}).get("searches") or [] if s.get("checked")]
    if not ss:
        return None
    x = 0
    for s in ss:
        lead = s.get("map_leaders") or []
        p = s.get("maps_position")
        if name in lead and (p is None or p > lead.index(name) + 1):
            x += 1
    return x, len(ss)


def facts(S: dict) -> dict:
    """Positives and gaps, each a plain sentence built from measured numbers only. Not-checked values ('nc' / None) are skipped, never guessed."""
    pos, gaps, simple = [], [], {}  # simple: the gap for each kind in plain words, for the text
    kws = S.get("keywords") or []
    r = S.get("reviews") or {}
    if r.get("rating") and r["rating"] >= 4.5:
        pos.append(f"{r['rating']} stars on {r.get('count')} Google reviews")
    if r.get("replied") is not None and r["replied"] >= 9:
        pos.append("replies to every review" if r["replied"] >= 10 else "replies to almost every review")
    ms = [k for k in kws if k.get("map") not in (None, "nc")]
    top3 = 0
    if ms:
        top3 = sum(1 for k in ms if str(k["map"]) in ("1", "2", "3"))
        if top3 > len(ms) / 2:
            pos.append(f"holds {top3} of {len(ms)} top-3 Google Maps spots")
        else:
            gaps.append(simple.setdefault("Google Maps", f"not in the top 3 map spots in {len(ms) - top3} of {len(ms)} searches"))
    p1 = [k for k in kws if k.get("page1") in ("yes", "no")]
    miss = sum(1 for k in p1 if k["page1"] == "no")
    if p1 and miss >= len(p1) / 2:
        gaps.append(simple.setdefault("Google search", f"not on the first page of Google in {miss} of {len(p1)} searches"))
    ai = [k for k in kws if k.get("ai") in ("yes", "no")]
    if ai and all(k["ai"] == "no" for k in ai):
        gaps.append(simple.setdefault("Google AI answers", f"Google's AI answers do not name them in any of {len(ai)} searches"))
    if r.get("new12") is not None and r["new12"] < 24:
        gaps.append(f"{r['new12']} new reviews in the last 12 months")
    lcp = (S.get("web") or {}).get("lcp")
    if lcp and lcp > 4:
        gaps.append(f"website takes {lcp} seconds to load on a phone")
    focus, rival = focus_and_rival(S, top3, len(ms))
    return {"positives": pos, "gaps": gaps, "focus": focus, "rival": rival, "simple": simple}


def make(S: dict, link: str, sender: str, note: str = "") -> list:
    f = facts(S)
    if not f["gaps"] and not f["positives"] and not f["focus"]:
        raise RuntimeError("No measured results in this audit yet. Run Fetch first.")
    owner = (S.get("biz") or {}).get("owner") or ""
    k = f["focus"] and f["focus"]["kind"]
    # Google gaps go in plain counts ("in 5 of 8 searches ..."), never the report's longer wording; website and review gaps keep the report's sentence
    focus = f["rival"] or f["simple"].get(k) or (f"{f['focus']['title']}: {f['focus']['saw']}" if f["focus"] else (f["gaps"] or [""])[0])
    prompt = f"""Write 3 different SMS texts from {sender} to a tree-service owner, to get them curious enough to book a 15-minute call where you diagnose the problem together.
Style examples (copy their shape and tone, not their names or numbers):
{STYLE}
Owner first name: {owner or '(unknown: start with "Hi,")'}
Company: {S['biz'].get('company')}
What the sender knows about them (true, from a real conversation; may be used as the opening compliment, add nothing beyond it): {note or '(nothing)'}
Good news (true, measured): {json.dumps(f['positives'])}
THE gap to talk about (true, measured, the biggest one in their report): {focus}
A business that beats them (true, measured, may use in the question): {f['rival'] or '(none: ask about the gap itself instead)'}
Other gaps (do not mention unless there is no THE gap): {json.dumps(f['gaps'])}
Rules: the owner reads it in 5 seconds: about 220 characters each, never over 280, short plain sentences, one idea. Plain, friendly, no hype, no emojis. Shape: (1) one genuine positive first: the sender's note if given, else one measured good news (skip if none); (2) the gap, in one sentence with its real number, about THE gap only (website, Google search, the map or reviews, whichever it is); (3) one pointed question that makes the owner curious, like "Don't you think you should be at least above <that business>?" when a business that beats them is given, otherwise a question about the gap itself; (4) "Let's figure out why", a 15-minute call to diagnose it together, then the link exactly as given. Use only the facts above; invent nothing, and do not say anything about how their business works that is not listed. The link is: {link}
Answer with JSON only: {{"options": ["...", "...", "..."]}}"""
    data = json.loads(re.search(r"\{.*\}", llm_client.chat([{"role": "user", "content": prompt}], temperature=0.7), re.S).group(0))
    good = [t.strip() for t in data.get("options", []) if isinstance(t, str) and link in t and len(t) <= 420]
    if not good:
        raise RuntimeError("The writer did not return a usable text. Try again.")
    return good
