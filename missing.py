"""Finds everything the report is missing, so it can be marked on the page and listed for whoever fills it in.

Each item says where it shows up and who or what can supply it:
  AUTO     our existing tool already collects this (DataForSEO, site check, PageSpeed, Ad Library): wire it in
  NEW      could be collected automatically, but no check for it exists yet
  PERSON   only a person can supply it (the owner on the call, or Chris)
"""
import model

AUTO, NEW, PERSON = "AUTO", "NEW", "PERSON"
HOW = {AUTO: "our tool already collects this", NEW: "can be collected, needs a new check built", PERSON: "needs a person to supply it"}


def find_missing(S: dict) -> list:
    """List of {key, section, item, why, who}. `key` is what the report page uses to put a marker in the right place."""
    out = []

    def add(key, section, item, why, who):
        out.append({"key": key, "section": section, "item": item, "why": why, "who": who})

    biz, city = S["biz"], S["biz"]["city"]
    if not (biz.get("website") or "").strip():
        add("biz.website", "Business", "Website address", "Needed to run the website, speed and ads checks.", AUTO)
    if model.num(biz.get("annualRevenue")) is None:
        add("biz.annualRevenue", "Business", "Annual revenue", "Picks the plan shown on the report. Without it the report shows Starter, $2,495 a month.", PERSON)
    if model.num(biz.get("knownLeads")) is None:
        add("biz.knownLeads", "Business", "Leads a month the owner gets today", "Website and operations fixes are sized from this. Without it they are sized from an estimate based on map and page-1 searches.", PERSON)
    if not S.get("volumesVerified"):
        add("volumes", "Google searches", "Search volumes verified", "The volumes in the file are typed estimates. Our DataForSEO volumes are real numbers.", AUTO)

    for i, k in enumerate(S["keywords"]):
        q = f"“{k['kw']} {city}”"
        if model.num(k.get("searches")) is None:
            add(f"kw.{i}.searches", "Google searches", f"Searches a month for {q}", "A term with no volume is left out of every total.", AUTO)
        if k["map"] == "nc":
            add(f"kw.{i}.map", "Google searches", f"Map position for {q}", "Not in the totals until checked.", AUTO)
        if k["page1"] == "nc":
            add(f"kw.{i}.page1", "Google searches", f"Page 1 of Google for {q}", "Not in the totals until checked.", AUTO)
        if k["ai"] == "nc":
            add(f"kw.{i}.ai", "Google searches", f"Named in Google’s AI answer for {q}", "Not in the totals until checked.", AUTO)

    if model.num(S.get("nearbySearches")) is None:
        add("nearbySearches", "Google searches", "Searches a month in the towns they serve", "Ask the owner which towns they serve, then total those towns’ searches. Sizes the town-pages fix.", PERSON)
    if model.num(S.get("cityPages")) is None:
        add("cityPages", "Website", "Pages for nearby towns on their site", "Needs a site crawl; not collected today.", NEW)

    rv = S["reviews"]
    for key, label in (("count", "Review count"), ("rating", "Google rating"), ("new12", "New reviews in the last 12 months"), ("replied", "Replies on the 10 newest reviews")):
        if model.num(rv.get(key)) is None:
            add(f"reviews.{key}", "Reviews", label, "Not in the totals until checked.", AUTO)
    for i, c in enumerate(S["competitors"]):
        if not c.get("name"):
            add(f"competitors.{i}", "Reviews", "Competitor name", "A competitor row is blank.", AUTO)
        else:
            for key, label in (("reviews", "reviews"), ("rating", "rating"), ("spots", "top-3 spots")):
                if model.num(c.get(key)) is None:
                    add(f"competitors.{i}.{key}", "Reviews", f"{c['name']}: {label}", "Shown as a dash on the report.", AUTO)

    w = S["web"]
    if model.num(w.get("lcp")) is None:
        add("web.lcp", "Website", "Phone load time", "Google PageSpeed did not run.", AUTO)
    web_labels = {"tapCall": ("Tap-to-call button", AUTO), "formAbove": ("Quote form near the top of the home page", AUTO), "trust": ("License, insurance or ISA shown", AUTO),
                  "booking": ("Online booking for estimates", AUTO), "photos": ("Before-and-after job photos", NEW), "emergencyPage": ("Emergency tree removal page", AUTO), "cranePage": ("Crane removal page", AUTO)}
    for key, (label, who) in web_labels.items():
        if w[key] == "nc":
            add(f"web.{key}", "Website", label, "Not in the totals until checked.", who)

    gbp_labels = {"hours": ("Business hours on Google", AUTO), "address": ("Address or service area on Google", AUTO), "services": ("Services and categories on Google", NEW), "photos90": ("New photos on Google in the last 90 days", NEW)}
    for key, (label, who) in gbp_labels.items():
        if S["gbp"][key] == "nc":
            add(f"gbp.{key}", "Google profile", label, "Not in the totals until checked.", who)

    p = S["paid"]
    if p["lsa"] == "nc":
        add("paid.lsa", "Paid ads", "Google Local Services Ads", "Read from the Local Services results on the biggest searches; not available for this business (no such ads shown, or the check did not run).", AUTO)
    if p["gads"] == "nc":
        add("paid.gads", "Paid ads", "Google Ads running", "Read from the ads shown on the biggest searches; the check did not run.", AUTO)
    if p["fb"] == "nc":
        add("paid.fb", "Paid ads", "Facebook ads running", "Facebook’s Ad Library check works from a normal computer but is blocked on the Render server.", AUTO)

    ops = {"afterHours": "Every call answered", "fastReply": "Web forms answered in 5 minutes", "itemized": "Itemized estimates", "followup": "Estimate follow-up", "cardPay": "Card payments", "crm": "One place for calls, forms and estimates"}
    for key, label in ops.items():
        if S["ops"][key] == "ask":
            add(f"ops.{key}", "Operations", label, "Cannot be seen from outside. The report turns it into a question for the call.", PERSON)

    if not (S["chris"].get("booking") or "").strip():
        add("chris.booking", "Signature", "Calendar booking link", "Without it the report has no booking button.", PERSON)
    return out


def claims_to_confirm(S: dict) -> list:
    """Statements the report makes that are not measured data. Not missing, but someone should confirm them before sending."""
    gift = model.money(model.num(S["chris"].get("gift")) or 100000)
    return [
        f"The {gift} gift: the report promises “at least one change that can bring {gift} over the next year”.",
        "Monkeyman’s benchmark: 66% close rate and a $3,000 average job, used for the high column of every estimate.",
        "Chris’s bio: “zero to $5M in under eight years”, ISA Certified Arborist, about 20 years in tree care and 20 in digital marketing.",
        "Plan prices shown on the report: Starter $2,495, Growth $4,995, Scale $7,500 a month.",
        "Click shares and uplift percentages used for every fix (for example 24%, 16% and 12% for map spots 1 to 3): these are Chris’s assumptions, not measured.",
        "Founding offer: first 20 customers get the TreeROI CRM free, with the $200 and $500 values shown.",
    ]


def as_markdown(S: dict, items: list, claims: list) -> str:
    by = {AUTO: [], NEW: [], PERSON: []}
    for m in items:
        by[m["who"]].append(m)
    lines = [f"# Missing data: {S['biz']['company']}, {S['biz']['city']}, {S['biz']['state']}", "", f"{len(items)} items are missing. Each is marked **MISSING DATA** in the review copy of the report.", ""]
    titles = {AUTO: "Our tool already collects these (wire them in)", NEW: "Can be collected, but no check exists yet", PERSON: "Needs a person to supply"}
    for who in (AUTO, NEW, PERSON):
        lines += [f"## {titles[who]} ({len(by[who])})", ""]
        lines += [f"- **{m['section']}: {m['item']}.** {m['why']}" for m in by[who]] or ["- none"]
        lines.append("")
    lines += ["## Claims to confirm before sending (not missing, but not measured)", ""] + [f"- {c}" for c in claims] + [""]
    return "\n".join(lines)
