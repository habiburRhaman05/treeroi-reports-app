"""The Growth Report model, ported from Chris's TreeROI Growth Report Builder page (compute() and checks()).
Input: the audit data as a dict (see data/arbor-services.json). Output: priced opportunities, wins, questions for the call, and everything that was not checked."""
import re
from math import floor

TIERS = [{"price": 2495, "name": "Starter", "upTo": 1_000_000}, {"price": 4995, "name": "Growth", "upTo": 3_000_000}, {"price": 7500, "name": "Scale", "upTo": float("inf")}]
WHEN = ["Weeks 1–2", "Weeks 3–6", "Weeks 7–12", "Months 4–6"]


def num(v):
    """None for blank or non-numeric, else a float (same as the page's num())."""
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fmt(n):
    """JavaScript-style number text: 110 not 110.0, 4.64 stays 4.64."""
    n = float(n)
    return str(int(n)) if n == int(n) else repr(round(n, 10))


def plural(n, one, many=None):
    return f"{fmt(n)} {one if n == 1 else (many or one + 's')}"


def js_round(x):
    return floor(x + 0.5)  # JS Math.round rounds halves up


def money(n):
    if n is None:
        return "—"
    r = js_round(n / 100) * 100 if n >= 1000 else js_round(n / 10) * 10
    return "${:,}".format(int(r))


def leads_txt(a, b):
    def f(x):
        return fmt(js_round(x * 10) / 10) if x < 10 else str(js_round(x))
    return f(a) if f(a) == f(b) else f"{f(a)}–{f(b)}"


def norm(s):
    return "".join(c for c in str(s or "").lower() if c.isalnum() and c.isascii())


def compute(S: dict) -> dict:
    M = S["model"]

    def pct(x):
        return (num(x) or 0) / 100

    share = {"1": pct(M["s1"]), "2": pct(M["s2"]), "3": pct(M["s3"]), "out": pct(M["sOut"])}
    c2l, org, ai_share = pct(M["c2l"]), pct(M["organic"]), pct(M["ai"])
    biz, city = S["biz"], S["biz"]["city"]
    kws = [k for k in S["keywords"] if num(k.get("searches")) is not None]
    map_clicks = org_clicks = 0.0
    for k in kws:
        s = num(k["searches"])
        if k["map"] != "nc":
            map_clicks += s * share[k["map"]]
        if k["page1"] == "yes":
            org_clicks += s * org
    map_leads = map_clicks * c2l
    est_leads = (map_clicks + org_clicks) * c2l
    cur_leads = num(biz.get("knownLeads")) if num(biz.get("knownLeads")) is not None else est_leads

    E = {}
    for key in ("cons", "bench"):
        e = S["econ"][key]
        E[key] = {"close": pct(e["close"]), "ticket": num(e["ticket"]) or 0, "margin": pct(e["margin"])}
        E[key]["perLead"] = E[key]["close"] * E[key]["ticket"]
        E[key]["gpLead"] = E[key]["perLead"] * E[key]["margin"]

    opps, wins, asks, not_checked = [], [], [], []

    def add_l(o, lo, hi):
        if hi <= 0:
            return
        o.update(lo=lo, hi=hi, unit="leads", jobsLo=lo * E["cons"]["close"], jobsHi=hi * E["bench"]["close"])
        opps.append(o)

    def add_j(o, j_lo, j_hi, lead_lo, lead_hi):
        if j_hi <= 0:
            return
        o.update(lo=lead_lo, hi=lead_hi, unit="jobs", jobsLo=j_lo, jobsHi=j_hi)
        opps.append(o)

    def opp(id_, group, owner, when, title, saw, **extra):
        return {"id": id_, "group": group, "owner": owner, "when": when, "title": title, "saw": saw, **extra}

    # ---- Google visibility ----
    for k in kws:
        s = num(k["searches"])
        q = f"“{k['kw']} {city}”"
        if k["map"] == "nc":
            not_checked.append(f"Map position for {q}")
        elif k["map"] == "1":
            wins.append(f"Spot 1 on the Google map for {q}")
        elif k["map"] == "out":
            add_l(opp("map-" + k["kw"], "Google", "Marketing", "Weeks 7–12", f"Get into the top 3 map spots for {q}", f"Not in the top 3 map results. About {fmt(s)} searches a month."),
                  s * (share["3"] - share["out"]) * c2l * 0.6, s * (share["3"] - share["out"]) * c2l)  # high end: a top-3 spot, not spot 1 on every search (changed 2026-11-04, same in the page script)
        else:
            add_l(opp("map-" + k["kw"], "Google", "Marketing", "Weeks 7–12", f"Move from spot {k['map']} to spot 1 for {q}", f"Map spot {k['map']} of 3. Spot 1 gets the most calls."),
                  s * (share["1"] - share[k["map"]]) * c2l * 0.5, s * (share["1"] - share[k["map"]]) * c2l)
        if k["page1"] == "nc":
            not_checked.append(f"Page 1 of Google for {q}")
        elif k["page1"] == "yes":
            wins.append(f"On page 1 of Google for {q}")

    p1_miss = [k for k in kws if k["page1"] == "no" and k["type"] not in ("emergency", "crane")]
    p1_checked = [k for k in kws if k["page1"] != "nc"]
    if p1_miss:
        s = sum(num(k["searches"]) for k in p1_miss)
        add_l(opp("page1", "Google", "Marketing", "Weeks 7–12", "Get on page 1 of Google below the map",
                  f"Not on page 1 for {len(p1_miss)} of {plural(len(p1_checked), 'search', 'searches')} we checked ({', '.join(k['kw'] for k in p1_miss)}). Many people skip the map and scroll."),
              s * org * c2l * 0.5, s * org * c2l)
    ai_checked = [k for k in kws if k["ai"] != "nc"]
    ai_miss = [k for k in ai_checked if k["ai"] == "no"]
    if ai_checked and ai_miss:
        s = sum(num(k["searches"]) for k in ai_miss)
        add_l(opp("ai", "Google", "Marketing", "Weeks 7–12", "Get named in Google’s AI answers",
                  f"Google’s AI answer does not name you on {len(ai_miss)} of {plural(len(ai_checked), 'search', 'searches')}."),
              s * ai_share * c2l * 0.5, s * ai_share * c2l)
    elif ai_checked:
        wins.append("Named in Google’s AI answers")

    gbp = [("hours", "Business hours on Google", "Hours are missing from your Google profile.", .05, .08),
           ("address", "Address or service area on Google", "Address or service area is missing from your Google profile.", .04, .07),
           ("services", "Services and categories on Google", "Services and categories are incomplete.", .03, .06),
           ("photos90", "Fresh photos on Google", "No new photos in the last 90 days.", .02, .05)]
    for key, label, saw, lo, hi in gbp:
        v = S["gbp"][key]
        if v == "nc":
            not_checked.append(label)
            continue
        if v == "yes":
            wins.append(label)
            continue
        add_l(opp("gbp-" + key, "Google", "Marketing", "Weeks 3–6" if key == "photos90" else "Weeks 1–2", f"Fix your Google profile: {label.lower()}", saw), map_leads * lo, map_leads * hi)

    cp, ns = num(S.get("cityPages")), num(S.get("nearbySearches"))
    if cp is None:
        not_checked.append("Pages for nearby towns")
    elif cp < 5 and ns:
        add_l(opp("city", "Website", "Marketing", "Weeks 3–6", "Add pages for the towns around you",
                  f"{'No' if cp == 0 else 'Only ' + fmt(cp)} town {'page' if cp == 1 else 'pages'} on your site. Nearby towns add about {fmt(ns)} tree searches a month."),
              ns * 0.03 * c2l, ns * 0.06 * c2l)
    elif cp >= 5:
        wins.append(f"{fmt(cp)} pages for nearby towns")

    # ---- Reviews ----
    R = S["reviews"]
    rc, rt, rn, rr = num(R.get("count")), num(R.get("rating")), num(R.get("new12")), num(R.get("replied"))
    comps = [c for c in S["competitors"] if c.get("name")]
    leader = None
    for c in comps:
        if (num(c.get("reviews")) or 0) > ((num(leader.get("reviews")) or 0) if leader else 0):
            leader = c
    if rc is not None and leader and num(leader.get("reviews")):
        lr = num(leader["reviews"])
        if rc < lr * 0.5:
            add_l(opp("rev-gap", "Reviews", "Marketing", "Weeks 3–6", "Close the review gap with the top competitor",
                      f"{plural(rc, 'review')} against {plural(lr, 'review')} for {leader['name']}. People compare counts before they call."), map_leads * .10, map_leads * .20)
        else:
            wins.append(f"{plural(rc, 'review')}, within range of the top competitor")
    if rn is None:
        not_checked.append("New reviews in the last 12 months")
    else:
        per_mo = rn / 12
        if per_mo < 4:
            saw = "No new reviews in the last 12 months." if rn == 0 else f"{plural(rn, 'new review')} in the last 12 months, about {fmt(js_round(per_mo * 10) / 10)} a month."
            add_l(opp("rev-vel", "Reviews", "Marketing", "Weeks 3–6", "Get 4 or more new reviews a month", saw), map_leads * .05, map_leads * .10)
        else:
            wins.append(f"About {js_round(per_mo)} new reviews a month")
    if rr is None:
        not_checked.append("Replies to reviews")
    elif rr < 8:
        add_l(opp("rev-reply", "Reviews", "Marketing", "Weeks 1–2", "Reply to every review", f"{fmt(rr)} of your 10 newest reviews have a reply."), map_leads * .02, map_leads * .05)
    else:
        wins.append(f"You reply to {fmt(rr)} of your 10 newest reviews")
    if rt is None:
        not_checked.append("Google rating")
    elif rt < 4.6:
        add_l(opp("rev-rating", "Reviews", "Marketing", "Weeks 3–6", "Lift your star rating", f"{fmt(rt)} stars. Most people filter for 4.5 and up."), map_leads * .05, map_leads * .15)
    elif rc is not None:
        wins.append(f"{fmt(rt)} stars from {plural(rc, 'review')}")

    # ---- Website ----
    W = S["web"]
    lcp = num(W.get("lcp"))
    if lcp is None:
        not_checked.append("Phone page speed")
    elif lcp > 2.5:
        lo, hi = min(.3, (lcp - 2.5) * .07), min(.35, (lcp - 2.5) * .12)
        add_l(opp("web-speed", "Website", "Marketing", "Weeks 1–2", "Make your site load fast on a phone",
                  f"Main content takes {fmt(lcp)} seconds to show on a phone. Google’s target is 2.5 seconds."), cur_leads * lo, cur_leads * hi)
    else:
        wins.append(f"Site loads in {fmt(lcp)} seconds on a phone")
    web = [("tapCall", "Tap-to-call button", "Add a tap-to-call button on every page", "No tap-to-call link, so calling from a phone takes extra steps.", .08, .15, "Weeks 1–2"),
           ("formAbove", "Quote form near the top of the home page", "Put the quote form near the top of the home page", "The quote form is not visible without scrolling.", .05, .10, "Weeks 1–2"),
           ("trust", "License, insurance or ISA certification shown", "Show your license, insurance and ISA certification", "No license, insurance or certification on the site.", .05, .10, "Weeks 1–2"),
           ("booking", "Online booking for estimates", "Let people book an estimate online", "No way to book an estimate online.", .03, .06, "Weeks 3–6"),
           ("photos", "Before-and-after job photos", "Add before-and-after job photos", "No job photos on the site.", .03, .06, "Weeks 3–6")]
    for key, label, title, saw, lo, hi, when in web:
        v = W[key]
        if v == "nc":
            not_checked.append(label)
            continue
        if v == "yes":
            wins.append(label)
            continue
        add_l(opp("web-" + key, "Website", "Marketing", when, title, saw), cur_leads * lo, cur_leads * hi)
    for key, t, label, title in (("emergencyPage", "emergency", "Emergency tree removal page", "Add an emergency tree removal page"), ("cranePage", "crane", "Crane removal page", "Add a crane removal page")):
        v = W[key]
        if v == "nc":
            not_checked.append(label)
            continue
        if v == "yes":
            wins.append(label)
            continue
        s = sum((num(x.get("searches")) or 0) for x in S["keywords"] if x["type"] == t)
        if s:
            add_l(opp("web-" + key, "Website", "Marketing", "Weeks 3–6", title,
                      f"No {'crane' if t == 'crane' else 'emergency'} page. These jobs pay more, and about {fmt(s)} people a month search for them."), s * org * c2l * 1.5 * 0.5, s * org * c2l * 1.5)

    # ---- Paid (optional, not in the total) ----
    P = S["paid"]
    if P["lsa"] == "no":
        s = sum(num(k["searches"]) for k in kws if k["type"] != "crane")
        add_l(opp("lsa", "Paid", "Marketing", "Weeks 3–6", "Get the Google Guaranteed badge (Local Services Ads)",
                  "No Local Services Ads. These show above the map. You pay per lead, and that cost is not taken out here.", optional=True), s * .03 * c2l * 2, s * .06 * c2l * 2)
    elif P["lsa"] == "yes":
        wins.append("Running Google Local Services Ads")
    else:
        not_checked.append("Google Local Services Ads")
    if P["gads"] == "nc":
        not_checked.append("Google Ads")
    if P["fb"] == "nc":
        not_checked.append("Facebook ads")

    # ---- Operations (TreeROI) ----
    O = S["ops"]
    ops_q = {"afterHours": "What happens to a call that comes in after 5 pm or while you are up a tree?",
             "fastReply": "How long does a web form usually wait before someone calls back?",
             "itemized": "Do your estimates list each line of work and price, and can customers sign online?",
             "followup": "Who follows up on estimates that have not been accepted, and when?",
             "cardPay": "Can customers pay by card from the invoice?",
             "crm": "Where do calls, forms and estimates live today? Can you see which source each job came from?"}
    for key, q in ops_q.items():
        if O[key] == "ask":
            asks.append(q)
    c, b = E["cons"], E["bench"]
    if O["afterHours"] == "no":
        add_j(opp("ops-calls", "Operations", "TreeROI", "Weeks 1–2", "Answer every call, including after hours", "Calls after hours or during jobs go to voicemail. Many of those callers try the next company."),
              cur_leads * .10 * c["close"], cur_leads * .20 * b["close"], cur_leads * .10, cur_leads * .20)
    elif O["afterHours"] == "yes":
        wins.append("Every call gets answered")
    if O["fastReply"] == "no":
        add_j(opp("ops-reply", "Operations", "TreeROI", "Weeks 1–2", "Reply to web forms within 5 minutes", "Forms wait more than an hour for a reply. The first company to call back usually gets the job."),
              cur_leads * c["close"] * .05, cur_leads * b["close"] * .10, cur_leads * .05, cur_leads * .10)
    elif O["fastReply"] == "yes":
        wins.append("Fast replies to web forms")
    if O["itemized"] == "no":
        add_j(opp("ops-est", "Operations", "TreeROI", "Weeks 3–6", "Send itemized estimates people can sign online", "Estimates are a single price with no line items and no online signing."),
              cur_leads * .03, cur_leads * .06, cur_leads * .03 / c["close"], cur_leads * .06 / b["close"])
    elif O["itemized"] == "yes":
        wins.append("Itemized estimates")
    if O["followup"] == "no":
        add_j(opp("ops-follow", "Operations", "TreeROI", "Weeks 3–6", "Follow up on every unsold estimate", "No set follow-up on estimates that have not been accepted."),
              cur_leads * (1 - c["close"]) * .05, cur_leads * (1 - b["close"]) * .10, cur_leads * (1 - c["close"]) * .05 / c["close"], cur_leads * (1 - b["close"]) * .10 / b["close"])
    elif O["followup"] == "yes":
        wins.append("Follow-up on unsold estimates")
    if O["cardPay"] == "yes":
        wins.append("Card payments from the invoice")
    if O["crm"] == "yes":
        wins.append("Calls, forms and estimates tracked in one place")

    for o in opps:
        o["revLo"], o["revHi"] = o["jobsLo"] * c["ticket"], o["jobsHi"] * b["ticket"]
        o["gpLo"], o["gpHi"] = o["revLo"] * c["margin"], o["revHi"] * b["margin"]
    opps.sort(key=lambda o: (bool(o.get("optional")), -o["revHi"]))
    core = [o for o in opps if not o.get("optional")]
    T = {k: sum(o[f] for o in core) for k, f in (("leadsLo", "lo"), ("leadsHi", "hi"), ("jobsLo", "jobsLo"), ("jobsHi", "jobsHi"), ("revLo", "revLo"), ("revHi", "revHi"), ("gpLo", "gpLo"), ("gpHi", "gpHi"))}
    rev = num(biz.get("annualRevenue"))
    if S.get("tier", "auto") == "auto":
        tier = TIERS[0] if rev is None else next(t for t in TIERS if rev <= t["upTo"])
    else:
        tier = next(t for t in TIERS if t["price"] == int(S["tier"]))
    be = {"cons": tier["price"] / c["gpLead"], "bench": tier["price"] / b["gpLead"]}
    return {"opps": opps, "core": core, "wins": wins, "asks": asks, "notChecked": not_checked, "T": T, "E": E, "tier": tier, "be": be,
            "mapLeads": map_leads, "curLeads": cur_leads, "estLeads": est_leads, "comps": comps, "leader": leader}


def checks(S: dict, R: dict) -> list:
    """Pre-send checks (the page's checks())."""
    w, biz = [], S["biz"]
    if not biz.get("company"):
        w.append("Add the company name.")
    if not biz.get("owner"):
        w.append("Add the owner’s first name for the greeting.")
    if biz.get("gbpName") and biz.get("company") and norm(biz["company"])[:10] not in norm(biz["gbpName"]):
        w.append(f"The report name “{biz['company']}” does not match the Google listing “{biz['gbpName']}”. Check the spelling the owner uses.")
    if re.search(r"sevice|srvice|serivce|tree serivce", biz.get("company") or "", re.I):
        w.append(f"“{biz['company']}” looks misspelled.")
    if not S.get("volumesVerified"):
        w.append("Search volumes are estimates. Replace them with keyword tool numbers and tick “Volumes verified”.")
    names = {"google": "Google", "reviews": "Reviews", "website": "Website", "ops": "Operations"}
    miss = [v for k, v in names.items() if not (S["proof"].get(k) or "").strip()]
    if miss:
        w.append(f"Monkeyman’s result lines are empty for: {', '.join(miss)}. Empty lines are left off the report.")
    rv = S["reviews"]
    if (num(rv.get("count")) or 0) > 0 and num(rv.get("new12")) == 0:
        w.append(f"Confirm: {plural(num(rv['count']), 'review')} on Google but none in the last 12 months.")
    if not R["core"]:
        w.append("No priced opportunities yet. Fill in more checks.")
    gift = num(S["chris"].get("gift")) or 100000
    if R["core"] and R["T"]["revLo"] * 12 < gift:
        w.append(f"The cautious estimate is {money(R['T']['revLo'] * 12)} a year, below the {money(gift)} gift. Lower the gift in Settings or be ready to show where the rest comes from.")
    if not (S["chris"].get("booking") or "").strip():
        w.append("Add your calendar booking link in Settings, under Signature. Without it the report has no booking button.")
    if R["T"]["leadsHi"] > R["curLeads"] * 3 and R["curLeads"] > 0:
        w.append(f"The upside ({js_round(R['T']['leadsHi'])} leads a month) is more than 3 times the leads we estimate they get now ({js_round(R['curLeads'])}). Check the search volumes.")
    return w
