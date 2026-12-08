"""Call notes for Chris: one card per business from leads.db, in plain language: who they are (researched, each fact with its source), how they show up on Google, where the website lets them down,
and what to bring up. No prices, estimates, reviews or emails. Run: python call_sheet.py  ->  Call Sheet for Chris.html next to this file (private: it holds phone numbers).
`python call_sheet.py --research` first looks up any business that has no background yet (about $0.01 each through DataForSEO, saved, never repeated)."""
import html
import json
import re
import sqlite3
import sys
from collections import Counter
from datetime import date
from urllib.parse import urlparse

import db

TZ = {"NH": "ET", "NJ": "ET", "NY": "ET", "FL": "ET", "TN": "CT", "TX": "CT", "LA": "CT", "MO": "CT", "MN": "CT", "UT": "MT", "WY": "MT", "CA": "PT"}  # east first: the early calls
FULL = {"NEW HAMPSHIRE": "NH", "TEXAS": "TX", "NEW JERSEY": "NJ", "NEW YORK": "NY", "FLORIDA": "FL", "TENNESSEE": "TN", "LOUISIANA": "LA", "MISSOURI": "MO", "MINNESOTA": "MN",
        "UTAH": "UT", "WYOMING": "WY", "CALIFORNIA": "CA"}
ORDER = ["ET", "CT", "MT", "PT"]
WEB_GAPS = {"tapCall": "no tap-to-call button", "formAbove": "no quote form near the top of the home page", "trust": "no license, insurance or certification shown",
            "booking": "no way to book an estimate online", "emergencyPage": "no emergency tree removal page", "cranePage": "no crane removal page"}
WEB_GOOD = {"tapCall": "a tap-to-call button", "formAbove": "a quote form near the top", "trust": "license or insurance details", "booking": "online booking"}
e = html.escape


def clean(t, n=160):
    t = re.sub(r"\s*\([^)]*\)", "", t or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def domain(u):
    return (urlparse(u or "").netloc or "").removeprefix("www.")


def who(R):
    f = (R or {}).get("facts") or {}
    if not f:
        return "I could not find anything reliable online about the owner or the history of this business.", []
    s, src = [], []
    o = f.get("owner") or {}
    if o.get("name"):
        ev = (o.get("evidence") or "").lower()
        s.append(f"{o['name']} is listed as the licensed operator, though no source calls them the owner." if ("not explicit" in ev or "does not explicitly" in ev) else f"{o['name']} is named as the owner or operator.")
        src.append(o.get("url"))
    fo = f.get("family_owned") or {}
    if fo.get("value") is True:
        s.append("It is family owned" + (f" (their own words: “{clean(fo.get('evidence'), 130).strip(chr(39) + chr(34))}”)." if fo.get("evidence") else "."))
        src.append(fo.get("url"))
    y = clean((f.get("years") or {}).get("text"), 140).rstrip(".")
    if y:
        s.append(y[0].upper() + y[1:] + ".")
        src.append(f["years"].get("url"))
    if f.get("about"):
        s.append(clean(f["about"], 400))
    cr = [clean(c, 110) for c in (f.get("credentials") or []) if not re.search(r"usdot|carrier|registered with", c, re.I)][:2]
    if cr:
        s.append("Mentioned online: " + "; ".join(cr) + ".")
    extra = 0
    for x in (f.get("other") or []):
        if extra >= 2 or re.search(r"review|rating|stars?|phone|address|hours|usdot|carrier|yahoo|listing|power units|employees|AI overview|google", x.get("fact", ""), re.I):
            continue
        s.append(clean(x["fact"], 150).rstrip(".") + ".")
        src.append(x.get("url"))
        extra += 1
    return "\n".join(s) or "Nothing clear turned up about them online.", src


def google(S):
    kws = S.get("keywords") or []
    ms = [k for k in kws if k.get("map") not in (None, "nc")]
    if not ms:
        return "We could not check their Google Maps position.", ""
    n = len(ms)
    first = sum(1 for k in ms if str(k["map"]) == "1")
    top3 = sum(1 for k in ms if str(k["map"]) in ("1", "2", "3"))
    p1 = [k for k in kws if k.get("page1") in ("yes", "no")]
    p1y = sum(1 for k in p1 if k["page1"] == "yes")
    below = [k["kw"] for k in ms if str(k["map"]) != "1"]
    names = Counter()
    for s in [s for s in (S.get("evidence") or {}).get("searches") or [] if s.get("checked")]:
        lead, p = s.get("map_leaders") or [], s.get("maps_position")
        if p != 1:
            names.update(lead[:(p - 1 if p and p <= 3 else 3)])
    top = [x for x, _ in names.most_common(3)]
    out = f"We checked {n} searches people use to find a tree service in {S['biz']['city']}. "
    if first == n:
        out += "They are first on Google Maps in all of them. "
    else:
        out += f"On Google Maps another company is on top in {n - first} of {n}" + (f" ({', '.join(top)})" if top else "") + f"; they are in the top 3 in {top3} of {n}. "
        if below and n - first <= 4:
            out += "Where others are on top: " + ", ".join(f"“{k}”" for k in below) + ". "
    if p1:
        out += f"On regular Google results they are on page 1 in {p1y} of {len(p1)}. "
    ai = (S.get("evidence") or {}).get("ai_search") or {}
    if ai.get("checked"):
        named = Counter(x for t in ai["terms"] for x in t.get("named") or [])
        out += (f"Google's AI answer showed up on {ai['shown']} of {ai['total']} searches" + (f" and named them on {ai['names_lead']}" if ai["shown"] else "")
                + (f"; it named {', '.join(x for x, _ in named.most_common(3))} instead" if named else "") + ". ")
    ev = S.get("evidence") or {}
    L = ev.get("llm_search") or {}
    if L.get("checked"):
        sm = L["summary"]
        out += f"ChatGPT names them on {sm['chatgpt']['names_lead']} of {sm['chatgpt']['asked']} questions and Claude on {sm['claude']['names_lead']} of {sm['claude']['asked']}. "
        pushed = Counter(x for t in L["terms"] for p in ("chatgpt", "claude") if t[p].get("checked") for x in t[p].get("recommends") or [])
        if pushed:
            out += "They most often recommend " + ", ".join(x for x, _ in pushed.most_common(3)) + ". "
    D = (ev.get("ai_demand") or {}).get("keywords") or {}
    if D:
        kw, v = max(D.items(), key=lambda kv: kv[1].get("volume") or 0)
        out += f"Across the US, people ask AI tools about “{kw}” about {round(v['volume'], -2):,.0f} times a month. "
    verdict = "fine" if top3 / n >= 0.75 else "mixed" if top3 / n >= 0.34 else "weak"
    return out.replace(". ", ".\n") + f"\nSo their map position is {verdict}" + (", but on regular Google results they are missing from most searches." if p1 and p1y / len(p1) < 0.5 and verdict == "fine" else "."), verdict


def website(S, note):
    if "FOR CHRIS" in (note or ""):
        return "Their website is compromised (see the note above), so it could not be checked."
    W = S.get("web") or {}
    lcp = W.get("lcp")
    gaps = [t for k, t in WEB_GAPS.items() if W.get(k) == "no"]
    good = [t for k, t in WEB_GOOD.items() if W.get(k) == "yes"]
    if lcp is None and not gaps and not good:
        err = (((S.get("evidence") or {}).get("website") or {}).get("error") or "").lower()
        if "skipped" in err:
            return "We did not open their website."
        why = "the address no longer exists" if "getaddrinfo" in err or "name or service" in err else "it blocked our check" if "403" in err else "the page was not found" if "404" in err else "it did not respond"
        return f"We tried to open their website and it did not load ({why})." if err else "We could not check their website."
    out = ""
    if lcp is not None:
        out += f"On a phone the site takes {lcp} seconds to show its main content; Google's target is 2.5. " if lcp > 2.5 else f"The site loads fast on a phone ({lcp} seconds). "
    if gaps:
        out += "It has " + ", ".join(gaps[:-1]) + (" and " if len(gaps) > 1 else "") + gaps[-1] + ". "
    if good:
        out += "On the plus side it has " + ", ".join(good) + "."
    return out.replace(". ", ".\n").strip()


def talk(S, note, verdict):
    W = S.get("web") or {}
    lcp = W.get("lcp")
    gaps = [t for k, t in WEB_GAPS.items() if W.get(k) == "no"]
    pts = []
    if "FOR CHRIS" in (note or ""):
        pts.append("Lead with the website: the link on their Google listing sends customers to a security warning page, so they are losing the people who click it.")
    elif lcp is None and not gaps and "did not load" in website(S, ""):
        pts.append("Their website did not load for us. Ask what happened to it and whether customers can reach them online.")
    elif (lcp and lcp > 2.5) or gaps:
        pts.append("The website is the clearest opening" + (f": it is slow on a phone ({lcp} seconds)" if lcp and lcp > 2.5 else "") + (f", and it has {gaps[0]}" if gaps else "") + ". Ask who built it and when.")
    if verdict in ("weak", "mixed"):
        pts.append("Ask why the companies above them on the map are getting those searches, and what they have been doing about it.")
    pts.append("What happens to a call that comes in after 5 pm or while they are up a tree?")
    return pts


def build():
    c = sqlite3.connect(db.DB)
    c.row_factory = sqlite3.Row
    rows = []
    for L in c.execute("SELECT * FROM leads"):
        a = c.execute("SELECT audit FROM audits WHERE slug=? ORDER BY id DESC LIMIT 1", (L["slug"],)).fetchone()
        S = json.loads(a["audit"]) if a else {"biz": {"city": L["city"]}}
        st = FULL.get((L["state"] or "").upper(), (L["state"] or "").upper())
        rows.append({**dict(L), "st": st, "tz": TZ.get(st, ""), "S": S, "R": db.get_research(L["slug"])})
    rows.sort(key=lambda r: (ORDER.index(r["tz"]) if r["tz"] in ORDER else 9, r["company"]))
    body = []
    for r in rows:
        S, n = r["S"], r["notes"] or ""
        note = n.replace("FOR CHRIS: ", "").split(" Phone supplied")[0] if "FOR CHRIS" in n else (n.replace(". Supplied by Ridwan", "") if re.search(r"Confirm|old campaign|Careful", n) else "")
        ro = (((r["R"] or {}).get("facts") or {}).get("owner") or {}).get("name") or ""
        if ro and r["owner"] and "first name" not in ro and ro.split()[-1].lower() not in r["owner"].lower() and ro.split()[0].lower() != r["owner"].lower():
            note = (note + " " if note else "") + f"Check the name: our list says {r['owner']}, web sources name {ro}."
        about, src = who(r["R"])
        g, verdict = google(S) if S.get("keywords") else ("We could not check their Google results.", "")
        digits = re.sub(r"\D", "", r["phone"] or "")
        phone = f'<a class="ph" href="tel:+1{digits}">{e(r["phone"])}</a>' if digits else '<span class="miss">no phone yet</span>'
        links = []
        for u in src:
            if u and "google.com/goto" not in u and u not in links:
                links.append(u)
        srcs = " &middot; ".join(f'<a href="{e(u)}">{e(domain(u))}</a>' for u in links[:4])
        pts = "".join(f"<li>{e(p)}</li>" for p in talk(S, n, verdict))
        body.append(f'''<tr><td class="n">{len(body) + 1}</td><td><b>{e(r["company"])}</b><div class="co">{e(r["owner"] or "owner not found")}<br>{e(r["city"] or "")}, {e(r["st"])} {f'<b>{r["tz"]}</b>' if r["tz"] else ""}</div>{f'<div class="note">{e(note)}</div>' if note else ""}</td>
<td>{phone}</td><td>{e(about).replace(chr(10), "<br>")}{f'<div class="src">Sources: {srcs}</div>' if srcs else ""}</td><td>{e(g).replace(chr(10), "<br>")}</td><td>{e(website(S, n)).replace(chr(10), "<br>")}</td><td><ul>{pts}</ul></td><td class="log">&#9744; Called<br><br>Notes:</td></tr>''')
    return f'''<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Call notes for Chris</title>
<style>body{{font:14px/1.45 Arial,sans-serif;margin:0;padding:12px;color:#0f1e33;background:#f3f5f8}}h1{{margin:4px 0}}.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;min-width:1180px;background:#fff}}
th{{position:sticky;top:0;background:#0f2742;color:#fff;text-align:left;padding:8px;font-size:12px;letter-spacing:.06em;text-transform:uppercase}}td{{border:1px solid #d8dee7;padding:8px;vertical-align:top;line-height:1.5}}tr:nth-child(even) td{{background:#f8f9fb}}
.n{{text-align:center;font-weight:700;color:#566377}}.co{{color:#566377;margin-top:2px}}.ph{{background:#1e8a4b;color:#fff;text-decoration:none;font-weight:700;padding:8px 12px;border-radius:8px;white-space:nowrap;display:inline-block}}
ul{{margin:0;padding-left:16px}}li{{margin-bottom:4px}}.note{{background:#fff3cf;border:1px solid #e7c26b;border-radius:6px;padding:6px 8px;margin-top:6px}}.src{{font-size:11px;color:#566377;margin-top:6px}}.miss{{color:#b4412e;font-weight:700}}.log{{color:#566377;white-space:nowrap}}
@media print{{th{{position:static}}tr{{page-break-inside:avoid}}}}</style>
<h1>Call notes for Chris</h1><p>From Ridwan &middot; {date.today():%A %b %d} &middot; {len(rows)} businesses, east to west (times are their local zone). Call all of them, whether or not they booked.
What each one does and who runs it comes from Google results and the pages linked under each; where nothing clear turned up, it says so.</p>
<div class="wrap"><table><thead><tr><th>#</th><th style="width:15%">Business</th><th>Phone</th><th style="width:25%">Who they are</th><th style="width:19%">On Google and AI</th><th style="width:15%">Their website</th><th style="width:16%">Worth bringing up</th><th>Called</th></tr></thead>
<tbody>{"".join(body)}</tbody></table></div>'''


def research_missing():
    from dotenv import load_dotenv

    load_dotenv(db.paths.HERE / ".env")
    import brief

    c = sqlite3.connect(db.DB)
    for slug, company, city, state in list(c.execute("SELECT slug, company, city, state FROM leads")):
        if not db.get_research(slug):
            r = brief.run(company, city, state)
            print(("ok  " if r["checked"] else "FAIL"), company, r["error"] or "")
            if r["checked"]:
                db.save_research(slug, r)


if __name__ == "__main__":
    if "--research" in sys.argv:
        research_missing()
    out = db.paths.HERE / "Call Sheet for Chris.html"
    out.write_text(build(), encoding="utf-8")
    print(out)
