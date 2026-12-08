# Next to do

Ideas discussed on 2026-10-27, not built yet. Nothing here changes Chris's report design until he or Ridwan approves it (CLAUDE.md rule 1).

## A. Start a report from company name + phone

Goal: receive a company name and phone number, find the business, fill the form, run the report.

- **Match the business:** Google Maps listing (DataForSEO, already used) returns website, address, rating and phone in one result. Accept automatically only when the phone matches. Otherwise stop and ask which business. Never guess.
- **Fills the form:** city, state and website come from the match. Owner name comes from the existing Find owner button (DataForSEO Google AI Mode).
- **Then the existing pipeline:** live checks (about $0.20) -> build -> `<name>-client.html`.
- **Rules to keep:** one lead per submission, stop at "ready for review" (no unattended batches, rule 2). Oregon skipped. Phone used only for matching, never stored in a report.
- **Open questions:** where do leads come from (typed form or a CRM webhook)? Should one lead run unattended or wait for review?

## B. Host on Render and send the link

- **Domain:** a custom domain fixes the ISP block on `onrender.com`.
- **Public reports:** keep the app private (password). Add a public route that serves only finished `-client.html` files, with a short random part in each link so links cannot be guessed (`treeroi.com/report/<name>-client-<random>`).
- **Storage:** Render needs a paid instance with a persistent disk (`cache.db`, `data/`, `Generated Reports/` are wiped on deploy otherwise) and enough memory for Chromium. The Docker image and Chromium inside it are not verified yet. Test that first.
- **Sending:** recommended plan is to automate up to "text + link ready, one click to send", through the tool already used (check GoHighLevel). Automatic SMS needs a provider and US carrier registration (10DLC, days to weeks, may be refused), carriers filter links from new domains, and cold texting has legal rules (consent, opt-out wording). Email alternative: create a Gmail draft, the person presses send.
- **Suggested order:** (1) phone-to-report intake, (2) hosting + public link, (3) send step.
- **Open questions:** what is texted from today, should the app send or only prepare, paid Render instance with disk vs small VPS.

## C. Businesses with no website

Today: the app refuses to run without a website (`app.py` "Enter name, website, city and state"), and nothing in the report says the site is missing. This is a lost chance for the website-building offer.

- **Find a site first:** check the Maps listing's website field, then a search by company name. Only if both are empty record **"No website found"** (a finding), kept separate from "Not checked" (could not tell). Skip the website, speed and Facebook-ad checks with that reason. `app.py` must stop requiring a website.
- **Decided: no percentage and no dollar figure.** There is no source we trust for "what share fills a website form instead of calling", and inventing one breaks the never-guess rule. Use plain statements instead:
  1. Many customers see a business with no website as small and less established.
  2. People like to see who runs the business, and a website is where they do that.
  3. Customers also search Google, Yelp and Nextdoor, and without a site there is less to find.
- **Keep it honest:** points 1 and 2 are general (worded as what customers do, not as a claim about this business) and go in the "claims to confirm (not measured)" list in the missing-data file. Point 3 can be measured: search for the company on Yelp and Nextdoor and report found / not found (a search each, under the live-checks box). Optional, not yet decided.
- **Where it goes (needs an answer):** locked details only (recommended, the open summary stays as Chris designed it; the rules allow additions in the details) or the open summary (a design change, needs Chris's approval).
- **Optional:** a line pointing to the website-building offer. Tone to confirm: "You don't have a website" is strong.

## D. Website status: not found, security warning, not loading (proposed 2026-10-31, talk to Chris first)

Extends C. Seen on Jose Tree Service (Austin TX): the Google profile's website address (josetreeservice.net) shows a browser security warning and redirects to an unrelated site. Ticking "Website not checked" (built 2026-10-31) keeps the tool from opening the site, but the report then drops every website item silently: no gap, no Website card. A broken site is a chance to sell a website, so it should be recorded as a gap.

**Proposed**
1. **Website status choice** next to the Website field, one at a time: *Check it* (default) / *No website found* / *Security warning* / *Not loading* (error, or redirects to an unrelated site). Plus a note box (e.g. "redirects to burritodelight.com"). Replaces the single "Website not checked" box. Any status except *Check it* means the site is never opened.
2. **"I opened it myself and saw this" tick, required** before a status counts as a gap (never-guess rule). Word it as "Chrome shows a warning", not as a claim about the owner.
3. **A Website gap in the report** (Website group, Marketing, Weeks 1-2, top of the fix order) with a card headline such as "Your website shows a security warning" or "We could not find a website". Speed, tap-to-call and quote form stay "Not checked", not rated.
4. **Why it matters, in plain words** (locked details, not the open summary): a warning scares visitors off; the page 1 and AI-answer gaps already in the report cannot be won without a working site; the Google profile links to the broken address. Call question: "What is your current website, and who built it?"
5. **Saved with the audit**, shown in the evidence panel, counted as a known gap (not "missing data"). The SMS text may use it only when the "I saw it myself" tick is set.

**Decisions needed**
- **Price it?** Recommended: unpriced, shown as "priced on the call", like the Operations card. A dead-site dollar figure would be invented (same reason as C). Alternative: price it with the share-of-current-leads method the other website fixes use, which changes the headline totals.
- **Chris:** the model is ported from his page and cross-checked against his code (`tests/chris_compute.js`). Add the gap in `model.py` only, firing only when a status is set, so every existing case gives identical numbers (tests prove it). His page design is untouched; tell him anyway.
- **One status or several:** one at a time, the note covers combinations.
- **Merge with C:** "No website found" here is the same finding as C. Build once; C's three plain statements apply to it.

**Files it would touch:** `templates/builder.html` (add-on script), `app.py`, `collect.py`, `model.py` (+ test), `templates/details.html.j2`, `missing.py`, `sms.py`.

**Also noticed in the Jose report:** the $247,500 a month upside and the "6.4-59.5x" payback look inflated for a 51-review business (known issue: the upside is inflated when leads a month is unknown). Check or soften before sending.
