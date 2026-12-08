"""Fills the audit for one business from the checks in checks/ (rankings, demand, Maps listing, website, PageSpeed, Facebook ads, review themes, market).
Used by app.py and new_report.py. Paid calls (DataForSEO, Scrapingdog, Scrappey) are blocked unless spend=True, so anything not saved shows as "Not checked"."""
import json
import re
from datetime import date

from dotenv import load_dotenv

import paths

load_dotenv(paths.HERE / ".env")

import competitors  # noqa: E402
import constants  # noqa: E402
import demand  # noqa: E402
import geo  # noqa: E402
import local_market  # noqa: E402
import matching  # noqa: E402
import market  # noqa: E402
import pagespeed  # noqa: E402
import profile_reviews  # noqa: E402
import serp  # noqa: E402
import site_check  # noqa: E402
import themes  # noqa: E402
import volume  # noqa: E402
import ads_check  # noqa: E402
import ai_search  # noqa: E402

TYPES = {"emergency tree removal": "emergency", "crane tree removal": "crane"}
# searches with their own demand that the older checks priced but never ranked: counted now, so the demand is not understated
EXTRA_TEMPLATES = ["arborist near me", "stump grinding near me", "stump removal near me", "tree pruning near me"]


def _block_paid():
    import dataforseo_client
    import scrapingdog_serp
    import scrappey_check

    def no(*a, **k):
        raise RuntimeError("not saved, and paid calls are blocked (use --spend)")

    saved = (dataforseo_client.post, dataforseo_client.post_task, scrapingdog_serp.run, scrappey_check.check)
    dataforseo_client.post = dataforseo_client.post_task = no  # get_task stays: re-reading a review request that was already paid for is free
    scrapingdog_serp.run = lambda *a, **k: {"checked": False, "error": "paid call blocked"}
    scrappey_check.check = lambda *a, **k: {"checked": False}

    def restore():  # the block lasts for one run only: a later run with live checks on must be able to spend
        dataforseo_client.post, dataforseo_client.post_task, scrapingdog_serp.run, scrappey_check.check = saved

    return restore


def yn(v, ok=True):
    return "nc" if v is None else "yes" if bool(v) == ok else "no"


def evidence(lead, domain, loc, serp_res, vol, prof, site, ps, ads, mk, dem, pm, bm, th, llm=None, aid=None) -> dict:
    """Everything the checks looked at, saved inside the report so it can be reopened and updated later. No phone numbers or emails."""
    pid = prof.get("place_id")
    keep = lambda d, ks: {k: d.get(k) for k in ks}  # noqa: E731
    return {
        "collected_at": date.today().isoformat(), "lead": keep(lead, ("name", "url", "city", "state", "owner_name")), "domain": domain,
        "location": loc and keep(loc, ("location_name", "location_code")),
        "website": keep(site, ("url", "checked", "error", "h1_text", "load_seconds_mobile", "load_seconds_desktop", "tap_to_call", "estimate_form", "form_state", "online_booking", "emergency_mention",
                               "crane_or_emergency_page", "trust_details", "schema_markup")),
        "pagespeed": keep(ps, ("checked", "error", "score", "lcp_s", "fcp_s", "tbt_ms", "cls", "field_lcp_s")),
        "google_profile": {**keep(prof, ("checked", "error", "rating", "review_count", "address", "lat", "lng", "cid", "place_id", "hours_present", "address_present", "open_24_7",
                                         "reviews_last_12_months", "reviews_per_month", "owner_replies_in_newest_10")),
                           "maps_url": f"https://www.google.com/maps/place/?q=place_id:{pid}" if pid else None},
        "llm_search": llm, "ai_demand": aid,
        "ai_search": ai_search.analyze(serp_res, lead["name"]),  # per search: AI answer shown? names the business? who it names instead? (read from the ranking results, no extra call)
        "searches": [{**keep(r,("query", "checked", "error", "checked_at", "maps_position", "maps_top3", "organic_position", "organic_page1", "ai_overview_names_lead", "map_leaders")),
                      "map_leader_details": r.get("map_leader_details")} for r in serp_res],
        "volume": vol.get("breakdown") if vol.get("checked") else None,
        "facebook_ads": keep(ads, ("checked", "error", "facebook_ads_active", "advertiser_name_match", "advertisers_seen", "ads_found")),
        "market": mk,
        "demand": {k: dem.get(k) for k in ("checked", "error", "months", "peak", "low", "top3_share_pct", "search_value_month", "avg_cpc", "terms")},
        "paid_market": pm, "benchmark": bm, "review_themes": th,
        "sources": ["DataForSEO Google Maps and organic results (live)", "DataForSEO Google Ads keyword data (volume, 12-month history, cost per click)", "DataForSEO business profile and reviews",
                    "DataForSEO Labs SERP competitors", "Google PageSpeed (phone)", "Browser check of the website", "Facebook Ad Library", "Review themes read by an AI writer from the newest Google reviews", "DataForSEO AI search volume", "ChatGPT and Claude answers (DataForSEO LLM Responses)", "Google AI Overview"],
    }


# the checks in the order they run: (id, what the builder shows). progress(id, detail) marks one as started; the one before it is then done
STEPS = [("rankings", "Google rankings: Maps, page 1 and AI answers"), ("demand", "Search volumes, seasonality and cost per click"), ("aidemand", "How often people ask AI tools about these searches"), ("listing", "Google Maps listing and reviews request"),
         ("website", "Website check (tap-to-call, quote form, booking, trust)"), ("speed", "Phone speed test (Google PageSpeed)"), ("fbads", "Facebook ad check"),
         ("themes", "What customers say (newest reviews)"), ("llm", "What ChatGPT and Claude recommend"), ("market", "Ads, questions people ask and the Maps top 20"), ("traffic", "Competitor search traffic")]


def collect(lead: dict, spend: bool = False, progress=lambda step, detail="": None) -> dict:
    restore = None if spend else _block_paid()
    try:
        return _collect(lead, spend, progress)
    finally:
        if restore:
            restore()


def _collect(lead: dict, spend: bool, progress) -> dict:
    city, state, name, url = lead["city"], lead["state"], lead["name"], lead["url"]
    skip_site = bool(lead.get("skip_site"))
    # skipped site: never opened, not even to follow redirects (an unsafe or taken-over address would give the wrong domain). The typed address is only used to spot the lead in search results.
    domain = (matching.normalize_domain(url) if url else "no-website.invalid") if skip_site else matching.resolve_domain(url)
    try:
        loc = geo.location_for(city, state)
    except Exception:  # noqa: BLE001 - no saved location: everything paid stays "not checked"
        loc = None
    lc = loc["location_code"] if loc else None
    templates = constants.SEARCH_TEMPLATES + EXTRA_TEMPLATES
    serp_res = []
    for i, t in enumerate(templates):
        progress("rankings", f"{t.replace(' near me', '')} ({i + 1} of {len(templates)})")
        serp_res.append(serp._run_search(t, city, state, lc, domain, name) if loc else {"query": t, "checked": False})
    progress("demand", "twelve months of searches and what a click costs")
    dem = demand.run(lc, constants.SEED_KEYWORDS) if loc else {"checked": False}
    vol = dem if dem.get("checked") else (volume.run(lc) if loc else {"checked": False, "breakdown": {}})  # an older saved volume check still gives the volumes, without the year view
    progress("aidemand", "AI search volume for the main searches")
    aid = ai_search.demand(constants.SEED_KEYWORDS)
    progress("listing", "asking Google for the listing, then the newest reviews (this one can take a minute)")
    prof = profile_reviews.run(name, loc["location_name"]) if loc else {"checked": False}
    progress("website", "opening the site on a phone and a computer")
    skipped = {"url": url, "checked": False, "error": "Website not checked: skipped on request (address unsafe or not loading)"}
    site = skipped if skip_site else site_check.check(url)
    progress("speed", "Google runs a phone speed test, about half a minute")
    ps = skipped if skip_site else pagespeed.check(url)
    progress("fbads", "searching the Facebook Ad Library")
    ads = ads_check.check(name)
    comp = competitors.build(serp_res, prof, name)
    progress("themes", "an AI writer reads the newest reviews")
    th = themes.run(name, loc["location_name"]) if loc else {"checked": False, "error": "no location"}

    kws = []
    ai_terms = ai_search.analyze(serp_res, name)["terms"]
    for t, r, at in zip(templates, serp_res, ai_terms):
        kw = t.replace(" near me", "").strip()
        ok = r.get("checked")
        pos = r.get("maps_position")
        kws.append({"kw": kw, "type": TYPES.get(kw, "core"), "searches": (vol.get("breakdown") or {}).get(kw) if vol.get("checked") else None,
                    "map": "nc" if not ok else str(pos) if pos in (1, 2, 3) else "out",
                    "page1": "nc" if not ok else "yes" if r.get("organic_page1") else "no",
                    "ai": ai_search.ai_value(at)})  # a search with no AI answer is not counted as a miss
    by_volume = sorted([k for k in kws if k["searches"]], key=lambda k: -k["searches"])
    progress("llm", f"asking ChatGPT and Claude about the {ai_search.LLM_TERMS} biggest searches")
    llm = ai_search.llm_analyze(kws, city, state, name, domain)
    progress("market", "ads and Local Services Ads on the biggest searches, then the top 20 on the map")
    if loc and by_volume:
        head = [f"{k['kw']} {city} {state}" for k in by_volume[:2]]
        pm = local_market.paid_market(head, lc, domain, name)
        bm = local_market.benchmark(head[0], lc, domain, name)
    else:
        pm = {"checked": False, "error": "no location or no volumes"}
        bm = {"checked": False, "error": "no location or no volumes"}
    if not comp["rows"]:  # results saved before the tool kept ratings and reviews only have the leaders' names
        from collections import Counter
        mine = matching.normalize_name(name)
        names = Counter(t for r in serp_res if r.get("checked") for t in (r.get("map_leaders") or []) if t and mine not in matching.normalize_name(t))
        comp = {"rows": [{"title": t, "top3": n, "reviews": None, "rating": None} for t, n in names.most_common(5)]}
    listed = {matching.normalize_name(r["title"]): r for r in bm.get("rows", []) if r.get("title")}
    for b in comp["rows"]:  # fill missing ratings and reviews from the top-20 Maps list
        hit = listed.get(matching.normalize_name(b["title"]))
        if hit:
            b["rating"] = b.get("rating") if b.get("rating") is not None else hit["rating"]
            b["reviews"] = b.get("reviews") if b.get("reviews") is not None else hit["reviews"]
    pc = prof.get("checked")
    sc = bool(site.get("checked"))
    cp = site.get("crane_or_emergency_page")
    page = "nc" if not sc or cp else "no"  # the old check merges crane and emergency pages: a "yes" can't say which
    fb = ads.get("facebook_ads_active") if ads.get("checked") else None

    S = json.loads(paths.DEFAULTS.read_text(encoding="utf-8"))  # defaults: Chris's assumptions, plan, signature
    owner = (lead.get("owner_name") or "").split()
    S["biz"].update(company=name, gbpName=name, owner=owner[0] if owner else "", city=city, state=state, date=date.today().isoformat(), website=url, annualRevenue=None, knownLeads=None)
    S.update(volumesVerified=bool(vol.get("checked")), keywords=kws, nearbySearches=None, cityPages=None)
    S["reviews"] = {"count": prof.get("review_count") if pc else None, "rating": prof.get("rating") if pc else None,
                    "new12": prof.get("reviews_last_12_months") if pc else None, "replied": prof.get("owner_replies_in_newest_10") if pc else None}
    S["competitors"] = [{"name": b["title"], "reviews": b.get("reviews"), "rating": b.get("rating"), "spots": b["top3"]} for b in comp["rows"][:5]]
    S["web"] = {"lcp": pagespeed.verdict(ps).get("seconds") if ps.get("checked") else None,
                "tapCall": yn(site.get("tap_to_call")) if sc else "nc", "formAbove": yn(site.get("form_state") == "form_on_home") if sc else "nc",
                "trust": yn(site.get("trust_details")) if sc else "nc", "booking": yn(site.get("online_booking")) if sc else "nc",
                "photos": "nc", "emergencyPage": page, "cranePage": page}
    S["gbp"] = {"hours": yn(prof.get("hours_present")) if pc else "nc", "address": yn(prof.get("address_present")) if pc else "nc", "services": "nc", "photos90": "nc"}
    S["paid"] = {"fb": yn(fb),
                 "gads": "nc" if not pm.get("checked") else "yes" if pm["client_runs_ads"] else "no",  # "no" means not seen in the ads on the searches checked
                 "lsa": "nc" if not pm.get("checked") or not pm.get("lsa_present") else "yes" if pm["client_in_lsa"] else "no"}
    S["ops"] = {k: "ask" for k in S["ops"]}
    progress("traffic", "how much search traffic the best local competitors get")
    mk = market.run(domain, [k["kw"] + f" {city} {state}" for k in kws[:5]], lc) if loc else {"checked": False, "error": "no location"}
    S["evidence"] = evidence(lead, domain, loc, serp_res, vol, prof, site, ps, ads, mk, dem, pm, bm, th, llm, aid)
    return S

