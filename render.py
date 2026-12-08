"""Builds the three versions of the report from one audit file: prospect (client, details locked), call (client-safe full detail) and review (call version with every gap marked MISSING DATA)."""
import json
import math
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

import lock
import missing as miss
import model

HERE = Path(__file__).resolve().parent
LOGO = "data:image/png;base64," + __import__("base64").b64encode((HERE / "static" / "Logo.png").read_bytes()).decode()  # treeroi.com/Logo.png, embedded so a report works offline
AREAS = [("Google", "Showing up on Google", "to show up for more of the searches already happening in your area"),
         ("Reviews", "Reviews", "to turn more of the people who find you into callers"),
         ("Website", "Website", "for calls and quote requests your site loses today"),
         ("Operations", "Calls, estimates and follow-up", "where jobs slip between the first call and the signed estimate"),
         ("Paid", "Paid ads (optional)", "for paid placements that sit above the map")]
START_WITH = {"Google": "showing up on Google", "Reviews": "your reviews", "Website": "your website", "Operations": "your calls and estimates", "Paid": "paid ads"}
WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
# Chris's design words two of the model's win lines differently
WIN_TEXT = {"Quote form near the top of the home page": "A quote form on the home page", "Card payments from the invoice": "Customers can pay by card"}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
TRI = {"yes": "Yes", "no": "No", "nc": "Not checked"}
PROOF_LABELS = {"google": "Showing up on Google", "reviews": "Reviews", "website": "Website", "ops": "Operations"}


SLOT_TITLES = {"seasonality": ("Demand through the year", "When the searches happen"), "value": ("What this traffic is worth", "What these searches are worth"),
               "ads": ("Who pays for these searches", "Who is buying ads"), "ai": ("AI search", "What AI is telling about you"), "questions": ("What people ask", "Questions homeowners search for"),
               "benchmark": ("The wider market", "How the business compares with the market"), "themes": ("What customers say", "What reviewers praise, and what they raise")}


def _sections(S: dict) -> dict:
    """Data for the market sections, only where the check ran and found something: a section with nothing to say is left out."""
    ev, out = S.get("evidence") or {}, {}
    d = ev.get("demand") or {}
    if d.get("checked") and d.get("peak"):
        out["seasonality"] = {"months": d["months"], "peak": d["peak"], "low": d["low"], "top3_share_pct": d["top3_share_pct"],
                              "n_terms": sum(1 for k in S["keywords"] if model.num(k.get("searches")) is not None)}
    if d.get("checked") and d.get("search_value_month"):
        rows = sorted(({"kw": k, "volume": t["volume"], "cpc": t["cpc"]} for k, t in d["terms"].items() if t.get("volume") and t.get("cpc")), key=lambda r: -r["volume"] * r["cpc"])
        out["value"] = {"avg_cpc": d["avg_cpc"], "search_value_month": d["search_value_month"], "rows": rows}
    pm = ev.get("paid_market") or {}
    if pm.get("checked"):
        out["ads"] = {"advertisers": pm.get("advertisers") or [], "client_runs_ads": pm.get("client_runs_ads"), "lsa_present": pm.get("lsa_present"), "client_in_lsa": pm.get("client_in_lsa"),
                      "queries": [x["query"] for x in pm.get("searches") or []]}
        if pm.get("questions") or pm.get("related"):
            out["questions"] = {"questions": pm.get("questions") or [], "related": pm.get("related") or []}
    bm = ev.get("benchmark") or {}
    if bm.get("checked") and bm.get("listings") and bm.get("median_reviews") is not None:
        out["benchmark"] = bm
    ai_g, ai_l, ai_d = ev.get("ai_search") or {}, ev.get("llm_search") or {}, (ev.get("ai_demand") or {}).get("keywords") or {}
    top_kw = max(ai_d.items(), key=lambda kv: kv[1].get("volume") or 0, default=None)
    if (ai_g.get("checked") and ai_g.get("shown")) or ai_l.get("checked"):
        out["ai"] = {"google": ai_g if ai_g.get("checked") else None, "llm": ai_l if ai_l.get("checked") else None, "date": ev.get("collected_at") or "the day it was checked",
                     "demand": {"keyword": top_kw[0], "volume": round(top_kw[1]["volume"], -2)} if top_kw and top_kw[1].get("volume") else None}
    th = ev.get("review_themes") or {}
    if th.get("checked") and th.get("praise"):
        out["themes"] = th
    return {k: out[k] for k in SLOT_TITLES if k in out}


def _ai_card(S: dict):
    """The open summary of the AI search results: how many AI answers named the business. Only counts answers that exist (a search with no Google AI answer is not a miss). None when there is nothing to say."""
    ev = S.get("evidence") or {}
    g, L = ev.get("ai_search") or {}, ev.get("llm_search") or {}
    asked = named = 0
    lines = []
    if g.get("checked"):
        lines.append(f"Google’s AI answer appeared on {g['shown']} of {g['total']} searches" + (f" and named you on {g['names_lead']}." if g["shown"] else "."))
        asked, named = asked + g["shown"], named + g["names_lead"]
    if L.get("checked"):
        parts = []
        for key, label in (("chatgpt", "ChatGPT"), ("claude", "Claude")):
            m = (L.get("summary") or {}).get(key) or {}
            if m.get("asked"):
                parts.append(f"{label} names you in {m['names_lead']} of {m['asked']}")
                asked, named = asked + m["asked"], named + m["names_lead"]
        if parts:
            lines.append(" and ".join(parts) + " answers.")
    if not asked:
        return None
    return {"headline": f"Named in {named} of {asked} AI answers", "lines": lines}


def _area_rollup(R):
    rows = []
    for g, label, teaser in AREAS:
        it = [o for o in R["opps"] if o["group"] == g]
        if it:
            rows.append({"g": g, "label": label, "teaser": teaser, "n": len(it), "optional": g == "Paid",
                         **{k: sum(o[k] for o in it) for k in ("revLo", "revHi", "gpLo", "gpHi", "lo", "hi")}, "items": it})
    rows.sort(key=lambda a: (a["optional"], -a["revHi"]))
    return rows


def _words(n):
    return WORDS[n] if n < len(WORDS) else str(n)


def _who_headline(comp):
    me = next(c for c in comp if c["you"])
    others = [c for c in comp if not c["you"]]
    best_spots = max([model.num(c["spots"]) or 0 for c in others] or [0])
    spots = ("You share the top map spots." if best_spots == me["spots"] else "You hold the most top map spots." if me["spots"] > best_spots else "The others hold more of the top map spots.")
    mine, top = model.num(me["reviews"]), max([model.num(c["reviews"]) or 0 for c in others] or [0])
    revs = ("" if mine is None else " The others have far more reviews." if top >= 2 * mine else " You have the most reviews." if mine > top else " Review counts are close.")
    return spots + revs


def context(S: dict, version: str) -> dict:
    R = model.compute(S)
    items = miss.find_missing(S)
    mk = {m["key"] for m in items}
    biz, chris = S["biz"], S["chris"]
    y, m, d = (int(x) for x in biz["date"].split("-"))
    areas, core = _area_rollup(R), R["core"]
    kw_rows = [{"kw": k["kw"], "searches": None if model.num(k.get("searches")) is None else model.fmt(model.num(k["searches"])),
                "map_txt": "Not checked" if k["map"] == "nc" else "Not in top 3" if k["map"] == "out" else f"Spot {k['map']}",
                "p1_txt": TRI[k["page1"]], "ai_txt": TRI[k["ai"]],
                "searches_miss": f"kw.{i}.searches" in mk, "map_miss": f"kw.{i}.map" in mk, "p1_miss": f"kw.{i}.page1" in mk, "ai_miss": f"kw.{i}.ai" in mk}
               for i, k in enumerate(S["keywords"])]
    comp = []
    for i, c in enumerate(S["competitors"]):
        if c.get("name"):
            comp.append({"name": c["name"], "reviews": c.get("reviews"), "rating": c.get("rating"), "spots": c.get("spots"), "you": False,
                         "reviews_miss": f"competitors.{i}.reviews" in mk, "rating_miss": f"competitors.{i}.rating" in mk, "spots_miss": f"competitors.{i}.spots" in mk})
    comp.append({"name": biz["company"], "reviews": S["reviews"].get("count"), "rating": S["reviews"].get("rating"), "you": True,
                 "spots": sum(1 for k in S["keywords"] if k["map"] in ("1", "2", "3")), "reviews_miss": "reviews.count" in mk, "rating_miss": "reviews.rating" in mk, "spots_miss": False})
    comp.sort(key=lambda c: (-(model.num(c["spots"]) or 0), -(model.num(c["reviews"]) or 0)))
    proofs = [(PROOF_LABELS[k], S["proof"][k]) for k in PROOF_LABELS if (S["proof"].get(k) or "").strip()]
    booking = (chris.get("booking") or "").strip()
    booking = booking if booking.lower().startswith(("http://", "https://")) else ""
    T, tier, E = R["T"], R["tier"], R["E"]
    call, review = version in ("call", "review"), version == "review"
    groups = [(miss.AUTO, "Our tool already collects these (wire them in)"), (miss.NEW, "Can be collected, but no check exists yet"), (miss.PERSON, "Needs a person to supply")]
    return dict(
        S=S, R=R, T=T, E=E, tier=tier, core=core, optional=[o for o in R["opps"] if o.get("optional")], areas=areas, call=call, review=review,
        co=biz["company"], owner=biz.get("owner"), city=biz["city"], state=biz["state"], first=chris["name"].split()[0], chris=chris,
        initials="".join(w[0] for w in chris["name"].split())[:2], gift=model.num(chris.get("gift")) or 100000, booking=booking, phone=(chris.get("phone") or "").strip(),
        logo=LOGO, month_year=f"{MONTHS[m - 1]} {y}", day_text=f"{MONTHS[m - 1][:3]} {d}, {y}", kw_rows=kw_rows, comp_all=comp, map_checked=sum(1 for k in S["keywords"] if k["map"] != "nc"),
        by_when=[{"wk": wk, "items": [o for o in core if o["when"] == wk]} for wk in model.WHEN if any(o["when"] == wk for o in core)],
        proofs=proofs, proofs_missing=[PROOF_LABELS[k] for k in PROOF_LABELS if not (S["proof"].get(k) or "").strip()],
        ai_card=_ai_card(S), top=core[0] if core else None, top_area=next((a for a in areas if not a["optional"]), None), ops_open=bool(R["asks"]) and not any(a["g"] == "Operations" for a in areas),
        be_lo=model.js_round(R["be"]["bench"]), be_hi=model.js_round(R["be"]["cons"]),
        jobs_lo=model.js_round(T["jobsLo"]), jobs_hi=model.js_round(T["jobsHi"]), words=_words, start_with=START_WITH.get(areas[0]["g"], "your biggest area") if areas and not areas[0]["optional"] else "your biggest area", exact=lambda n: "${:,}".format(int(n)), near10=lambda n: "${:,}".format(model.js_round(n / 10) * 10), who_headline=_who_headline(comp),
        yr_lo=model.money(model.js_round(T["revLo"] * 12 / 1000) * 1000), yr_hi=model.money(model.js_round(T["revHi"] * 12 / 1000) * 1000),
        wins=[WIN_TEXT.get(x, x) for x in R["wins"]], book_href=booking or "#book",
        fmtn=lambda v: "—" if model.num(v) is None else model.fmt(model.num(v)), rating=lambda v: "—" if model.num(v) is None else f"{model.num(v):.1f}",
        covers_lo=model.fmt(model.js_round(T["gpLo"] / tier["price"] * 10) / 10), covers_hi=model.fmt(model.js_round(T["gpHi"] / tier["price"] * 10) / 10),
        tier_assumed=S.get("tier", "auto") == "auto" and model.num(biz.get("annualRevenue")) is None, gads_checked=S["paid"]["gads"] != "nc",
        missing=items, missing_groups=[(w, label, [x for x in items if x["who"] == w]) for w, label in groups], claims=miss.claims_to_confirm(S), checks=model.checks(S, R),
        money=model.money, leads_txt=model.leads_txt, plural=model.plural, pct=lambda x: model.js_round(x * 100),
    )


def render(S: dict, version: str, password: str = "") -> str:
    """prospect = what is sent: details are encrypted inside the page and the password opens them. call = the same page with details shown. review = call plus MISSING DATA marks."""
    if not password:
        raise ValueError("Set REPORT_PASSWORD in .env: it locks the report details.")
    env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=True)
    ctx = context(S, version)
    mod = env.get_template("details.html.j2").make_module({"money": model.money, "co": ctx["co"], "city": ctx["city"]})
    details = {f"fix-{a['g']}": str(mod.fixes(a["items"])) for a in ctx["areas"]}
    if ctx["ops_open"]:
        details["ops-questions"] = str(mod.opsq(ctx["R"]["asks"]))
    sections = _sections(S)
    for sid, d in sections.items():
        details[sid] = str(getattr(mod, sid)(d))
    ctx.update(details=details, slot_ids=list(details), section_ids=set(sections), slot_titles=SLOT_TITLES, lock_iter=lock.ITER, unlock_form=False,  # False: no password box or script in the page; the details stay encrypted and are opened on the call
              
               locked_blob=lock.encrypt(json.dumps(details, ensure_ascii=False), password) if details else "",
               embed=lock.encrypt(json.dumps({"treeroi_audit": 1, "audit": {**S, "biz": {k: v for k, v in S["biz"].items() if k not in ("phone", "email")}}}, ensure_ascii=False), password))  # phone and email stay in data/ and leads.db, never inside a report file
    return env.get_template("report.html.j2").render(**ctx)
