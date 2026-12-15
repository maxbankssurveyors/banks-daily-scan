# SOURCES — reliable free data for the drafter

Shared by every kit (Class Q, Part 6, planning statement, valuation, expert witness, sales particulars, SFI/CS/grant letters, accountant's letter, CSF request, claim packs, RLE1, fee proposal, terms of business, form of appointment). Free sources only: no sign-ups, no paid searches, no forms submitted, no CAPTCHA or login bypassed. Tested live 2026-12-10/11 unless marked "untested".

Merged 2026-12-11 from every `<type>/sources_notes.md`. Per-type notes stay in each kit; anything useful to more than one report type is here. Generic only: no client data.

Second merge 2026-12-14: the grant, claim, RPA, fee, terms and appointment kits, plus later blind-test notes (planning statement C4-C8, valuation C5-C8, particulars C4-C8, Class Q C6-C9, Part 6 C4-C6, expert witness C4-C5, SFI C5-C6). Shared tools: `agents/facts/*.py` (each has a `.md`).

Third merge 2026-12-15: round 2 notes (new jobs, C4-C6) from the accountant's letter, CS advice, CS revenue letter, CSF request, fee proposal, FETF/capital claim pack, form of appointment, grant award letter, RLE1 and terms kits.

Reliability: **A** = statutory/official register, quote it. **B** = official but incomplete or lagging, cross-check. **C** = indicative only, never the sole source of a fact.

Every fact in a draft carries its source and the date read. Respect the case cutoff: use only register entries, imagery and versions dated before it.

---

## 0. Inputs first (the job's own documents)

Read every input before any online source. They beat online data for job facts.

| Input | Use | Watch for |
|---|---|---|
| Instruction / advice / fee letter, terms of engagement | Who the client is, what is to be done, the surveyor's intended scheme, address line the firm uses | Areas in fee quotes are quick estimates, not the survey. Handwritten dates and names = `[check]`. A letter marked DRAFT: ask for the issued one. |
| Firm's earlier report for the same site (docx + PDF) | Business facts, narrative, earlier figures, style | python-docx misses text boxes and floating panels: also extract the PDF with fitz, or read `word/document.xml` including `w:txbxContent`. Carries legacy errors (superseded NPPF numbers, wrong policy codes, old limits, mistyped phone numbers, stale scheme text): re-source every fact. |
| Client's other job folders (files index) | Advisory reports dated before the cutoff (environmental review, nutrient plan, SFI, CSF visit, pre-app advice) | Case builders copy these into inputs. A pre-app on file means never write "no pre-application advice". |
| Drawings, title plans, measured surveys | Red line, grid ref, areas, building positions | Images: see §9. Survey labels can repeat or merge building numbers: use for areas, not for counts. Drawing and application form beat a statement on materials. |
| Title register (supplied, never bought) | Proprietors, charges, easements, covenants | Owners are not the applicant. Charges register: gas pipeline easements (see §2.5). The property description can name a different road from the postal address: lead only, `[check]`. |
| Emails (2026 only) | Instructions, client facts, decisions, grant agreement status | Read newest first. "By default" is not a decision. Earlier jobs have no email trail. |
| Site photos (with EXIF dates) | What exists, present use, visible hazards, dated condition | Never construction type, cladding, materials of hidden parts, boundaries, weather, ground condition or structural adequacy. Grass and stock in photos do not rule out arable: the enterprise comes from the client. |
| Final particulars / earlier brochures | Style, layout | Often image-only PDFs: render with PyMuPDF at 110–170 dpi and read by eye. |
| RPA scheme documents: agreement document, application summary, claim summary, offer email, "agreement is live" email | Agreement number, SBI, status, start/end dates, items or actions per parcel, quantities, rates, payment schedule, accept-by date, claim deadline and late-reduction bands | Text extracts split table cells onto separate lines: rebuild rows by parcel. A summary can carry older rates: the current agreement document wins. The agreement may hold a postcode only: take the address from the offer/award letter. Your own rate x quantity sum is a check only (it was pennies to £1 off). For a company holder the agreement p1 "Address" can be the registered office in another town or county: the firm's correspondence address wins for post. A summary PDF's creation date shows when it was saved, not submitted. A table drawn as graphics (e.g. "Agreement Items") extracts as headers only: render the page. An action-reduction email before the offer is already reflected in the agreement document. |
| Questionnaire answers (`answers.md`) | Facts the surveyor, office or client gave | Answers are fact and beat kit defaults. Law, thresholds and planning refs in an answer are pointers: re-read the source (an answer carried a wrong threshold; another a ref the register places at another property). "Probably" or "not in the extract" = unknown. |
| Client's own correspondence (email sign-off, letters) | Name spelling, postal address, who to address | Beats folder names, boards and earlier firm documents (typos). Partners and group companies appear on different documents: list each with its source. Never take an address from an introducer's or third party's signature, or build one from a farm name, land location or postcode. |
| Job folder printouts (MapSearch, land plans) | Location, area | Can belong to another property of the same client: check the street before use. |
| Firm's earlier emails and letters to the client | Sender, greeting, name form, who to copy | The person handling the job sends. Copy the greeting from the same thread first, then the firm's latest letter to the client on any scheme. The client's signed name beats the mailbox account name. Earlier firm forwards of RPA requests ("FW: <RPA subject>") show who to copy: take each contact's address from their latest email. |

---

## 1. Locating the site (fix: rural postcode centroids are km off)

A postcode centroid is never the site. Centroid errors were 20–60 m even in villages and km in the countryside. Measure every distance from the works on the site or location plan. Locate in this order and stop at the first that works.

| # | Source | Gives | How | Rel. |
|---|---|---|---|---|
| 1 | Title plan / drawings / OS grid ref in `inputs/` | Red line, NGR | Render PDFs to images and read by eye (§9). Note the grid ref or a clear landmark. | A |
| 2 | HMLR INSPIRE polygons via planning.data | Title boundary polygon + INSPIRE ID | `https://www.planning.data.gov.uk/entity.json?dataset=title-boundary&longitude=<lon>&latitude=<lat>` — tested, returns polygon and `reference` (INSPIRE ID). No title number or owner. Registered land only: check the polygon actually contains the building, not a neighbour's. Polygon start date is not the transfer date (C). | A (shape) |
| 3 | HMLR "Search for land and property information" map | Title number and tenure for a point | Free to view; click the building, not the plot. Never buy the register (£7). | A |
| 4 | OS Open UPRN | UPRN point, exact for addressed buildings | Bulk CSV, no key: `https://api.os.uk/downloads/v1/products/OpenUPRN/downloads` (tested; ~600 MB). UPRN from the EPC certificate page. | A |
| 5 | OSM Nominatim | Named farm/house/road coordinates | `https://nominatim.openstreetmap.org/search?q=<name>,<parish>&format=json&limit=3` — tested. Max 1 req/s, real User-Agent. Misses many farm names: try road + nearest hamlet from the title plan, then match the title plan's OS base to OSM tiles by eye. | C |
| 6 | OSM Overpass | Named buildings, footprints, tracks, watercourses, junctions, amenities near a point | `https://overpass-api.de/api/interpreter`, POST `data=`, headers `Accept: application/json` and a descriptive User-Agent (without them: 406). Worked for UK queries 11 Dec 2026. **`overpass.osm.ch` holds Swiss data only: returns empty for England.** Failed: `overpass.kumi.systems`, `overpass.private.coffee`, `maps.mail.ru`. | C |
| 7 | postcodes.io | Postcode centroid, E/N, LSOA, ward, district | `https://api.postcodes.io/postcodes/<PC>` — tested. Use only for council, ward (`admin_ward`) and parish. Not a post town (see §5). | A admin areas, C position |
| 8 | Drone or phone photo EXIF GPS in `inputs/` | Point to a few metres | Best free locator when drone shots are on file; check it falls inside an INSPIRE polygon. | B |
| 9 | Grid ref in a consultee reply (highways) or decision notice | NGR | Prefer over a grid ref in an FRA appendix (can be an EA asset, not the site). | A |
| 10 | postcodes.io reverse lookup | Nearest postcodes to a point | `https://api.postcodes.io/postcodes?lon=<lon>&lat=<lat>&radius=1000`. Checks a field-site postcode: the register and the firm's own letter can carry a neighbour's. | B |

`agents.facts.locate_site` falls back to the postcode centroid (low confidence), has picked a grid ref from a precedent document 4.5 km away and geocoded a street to the wrong country. Run it on the job's own grid ref, pass town and county, and check the result against the INSPIRE polygon or red line. Centroid offsets seen: 55–600 m.

`agents.facts.postcode_at` (`--en <E> <N>` or `--postcode "<pc>"`) gives the nearest postcode with district, ward and parish (tested 15 Dec 2026). Lead only, `[check]`. For land with no address record its post town and ward matched the RPA-style address where OSM gave a wrong road and town. Not needed when replying in the client's own thread.

**Fallback:** surveyor Q "Grid reference, what3words or marked plan of the site"; client Q "Please mark the land on a map or send the title plan". Until answered, mark every location-based fact (flood, designations, ALC, distances) `[check — site not located]` and raise no fatal issue from an unlocated site.

**Point vs polygon.** A point test only finds polygons the point sits in. For a farm, a large plot, a route or anything near a ditch: intersect the site polygon (INSPIRE or drawn red line) or use a bbox, not one point. A planning.data point test returned no Green Belt where the register recorded the whole site in it.

---

## 2. Planning history and constraints

### 2.1 planning.data.gov.uk (national)
- All datasets at a point: `https://www.planning.data.gov.uk/entity.json?longitude=<lon>&latitude=<lat>&limit=50` — tested.
- One dataset: add `&dataset=<name>`. Useful: `conservation-area`, `listed-building`, `listed-building-outline`, `article-4-direction-area`, `tree-preservation-zone`, `green-belt`, `ancient-woodland`, `scheduled-monument`, `site-of-special-scientific-interest`, `special-area-of-conservation`, `special-protection-area`, `ramsar`, `national-park`, `area-of-outstanding-natural-beauty`, `park-and-garden`, `flood-risk-zone` (field `flood-risk-level` 2/3), `agricultural-land-classification`, `title-boundary`, `planning-application`. Full list: `https://www.planning.data.gov.uk/dataset.json`.
- European sites (SPA, SAC, Ramsar) for Habitats Regs screening: query a ~10 km bbox and measure nearest-edge distance (untested); confirm on MAGIC.
- **Limits (tested):** `listed-building` returned 0 in a town centre with listed buildings: use Historic England (§2.3). `planning-application` held 0 records nationally in Dec 2026: not a fallback. Article 4 and TPO only where the council published them. Local-only designations (local gaps, Areas of Separation, landscape areas) are not held: use the Policies Map. HSE safety hazard zones are not held. **An empty result is never proof of no constraint.**
- Rel: A where present, B overall.

### 2.2 Council registers (fix: planning.data misses council records)
Search the site's own history, neighbours within ~500 m, the same main road, and similar uses in the parish and neighbouring councils (precedents 5 years; refusals and dismissed appeals 2 years before the cutoff).

| Council | Register | Test result |
|---|---|---|
| Wyre | `https://publicaccess.wyre.gov.uk/online-applications/` (Idox) | 200, works |
| Lancaster | `https://planning.lancaster.gov.uk/online-applications/` (Idox) | 200, works |
| West Lancashire | `https://pa.westlancs.gov.uk/online-applications/` (Idox) | 200, works |
| Chorley and South Ribble (shared) | `https://planning.chorleysouthribble.gov.uk/online-applications/search.do?action=simple&searchType=Application` (Idox). Old `planning.chorley.gov.uk` still linked. | 503 to scripts: browser, simple search by address. 1990s decisions are online. |
| Fylde | `https://pa.fylde.gov.uk/online-applications/` (Idox) | Timeout to scripts: browser |
| Ribble Valley | `https://webportal.ribblevalley.gov.uk/planningApplication/search` (own system). Pre-1989 history not online. | Timeout to scripts: browser |
| Preston | `https://www.preston.gov.uk/planning-applications` (ASP.NET: applications, appeals, enforcement, TPO); self-service at `selfservice.preston.gov.uk` (not Idox) | Search needs browser; `council_register` returns `unavailable / not_idox`; weekly lists as fallback |
| Craven (now North Yorkshire) | Legacy `publicaccess.cravendc.gov.uk` timed out. North Yorkshire Idox `https://publicaccess.northyorks.gov.uk/online-applications/` loads. | Untested for Craven records |

Some councils put self-service search behind a CAPTCHA, and one Idox returned 503 to scripts and browser on two days. Never bypass; use the fallbacks below.

**Idox method:**
1. Simple search: postcode, road name, farm/site name. Advanced: parish + date range + keyword ("agricultural", "barn", "Class Q", "prior", "midden", "manure store", "canopy"). Keyword-only search misses withdrawn and refused entries: also search by address and map.
2. Map search (`spatialDisplay.do?action=display&searchType=Application`) for unaddressed land.
3. Open each application. **Documents**: decision notice (decision, date, every condition, cited policies, "open countryside / outside settlement boundary"), officer/delegated report (policies, reasons, "Relevant site history" — the most complete free history list), consultee replies (highways, environmental health, LLFA, archaeology, ecology, water/sewer undertaker easements, CIL liability, HSE/pipeline operators). **Further Information**: officer, decision level (delegated / committee), appeal.
4. Record ref, description verbatim, decision, date, conditions quoted exactly, officer reasons in plain words. Pre-cutoff only.
5. Officer reports on neighbouring applications on the same farm (householder, lawful use) describe buildings, uses, PROWs, coal area and Green Belt. Expect bearings to disagree: check against the block plan.
6. An earlier refused application on the same building holds existing plans, the application form (materials, services, drainage) and consultee replies. Old areas are not the new survey.
7. Pre-1990s files are often paper only: `[check — paper file]`.
8. Search by property name as well as postcode: a name search found an older application that the postcode search missed. Site-name searches can mix in a neighbouring council's or another farm's records: check each record's address.
9. Part 6 prior notifications (`/NOT`, `/ADE` type refs) can sit under a neighbouring cottage or yard address on the same lane. Some are mislabelled (e.g. "Telecom Mast - No Consultation", decision "-"): read the proposal text, not the type.
10. `agents.facts.council_register`: Idox only; reads weekly lists for only about six months before the cutoff (older entries need the register by hand); filter by received date before the cutoff; decision notices are not fetched automatically, so fetch them for conditions. Some RTF documents return "document unavailable": record the failure for that document only.
11. Some Idox registers stop at a disclaimer page. If unsure whether accepting is allowed, don't click: use the fallbacks.

**Fallbacks, in order (all read-only):** (a) retry Idox `applicationDetails.do` and simple search at another time; (b) browser by eye; (c) council weekly lists of applications/decisions (often static HTML/PDF on the main council domain); (d) web search `"<site name>" "<permission type>"` and `site:<council domain> <site name>`; (e) planning.data `planning-application`; (f) Planning Inspectorate appeals casework portal `https://acp.planninginspectorate.gov.uk/` (outcome, date and decision PDF without sign-in; read every linked decision); (g) aggregators (planningsignal.co.uk, planwatch.co.uk, planning-records.uk) are **C**: only to find a ref, each marked `[check]` until confirmed on the council site; (h) client Q "Any planning applications, permissions, refusals or enforcement letters? Please send copies"; surveyor Q for the decision notice.

Rule: never write "no planning history" without a dated register search named in the draft. If every route fails, record it in the internal appendix (never the body), list the searches for the surveyor, and treat planning as an open fatal risk for that section.

### 2.3 Historic England — listed buildings, scheduled monuments
- NHLE ArcGIS, no key (tested): `https://services-eu1.arcgis.com/ZOdPfBS3aqqDYPUQ/arcgis/rest/services/National_Heritage_List_for_England_NHLE_v02_VIEW/FeatureServer/0/query?geometry=<lon>,<lat>&geometryType=esriGeometryPoint&inSR=4326&distance=500&units=esriSRUnit_Meter&outFields=Name,Grade,ListEntry&returnGeometry=false&f=json`. Layer 0 = listed buildings; other layers in `.../FeatureServer?f=json`.
- List entry text: `https://historicengland.org.uk/listing/the-list/list-entry/<ListEntry>`.
- Rel A. Fallback: council conservation officer; county HER needs an enquiry: surveyor action, never send.

### 2.4 Local plan and policy
- Adopted local plan and Policies Map PDF: read the plan, never a summary. Record plan name, adoption date, emerging plan stage and date as before the cutoff. Policies Map for Green Belt, settlement boundaries, local gaps, Areas of Separation, landscape areas, hazard consultation zones.
- County landscape character assessment PDF: quote the area descriptors.
- Council's own topic guidance (e.g. Class Q, validation local list, recreation-disturbance or nutrient packs).
- NPPF: `https://www.gov.uk/government/publications/national-planning-policy-framework--2` — follow redirects (`curl -L`), read "Updates to this page". The gov.uk content API returned empty details for this page. Tested 10/12/2026: new NPPF first published 17 Aug 2026 (policy codes, not paragraph numbers), updated 29 Sep 2026. Use the edition in force at the cutoff: Dec 2024 = paragraph numbers; Aug 2026 = policy codes. Aug 2026 PDF: linked from the publication page (assets.publishing.service.gov.uk); extract with PyMuPDF and search by policy code (`GB7: `, `F4: `). Tested 11 Dec 2026.
- PPG: `https://www.gov.uk/government/collections/planning-practice-guidance`. To get a Reference ID: curl the guidance page, strip HTML, find the sentence, read the next "Reference ID". IDs in earlier firm reports have differed from gov.uk: never cite from memory.
- An officer report older than a joint plan's adoption lists replaced policies: check the adopted plan's replaced-policies appendix.
- Emerging plan: name, stage at the cutoff and weight (NPPF DM4), from the council's local development scheme or plan page dated before the cutoff.
- Settlement boundary, plan tier and housing land supply: adopted Policies Map, Local Plan and the latest five-year supply statement before the cutoff (council website). A fee or advice letter on a housing site relied on all three (untested by script).

### 2.5 Safety hazard areas (HSE consultation zones)
HSE does not publish the zones; planning.data and MAGIC do not hold them. Free signals, in order:
1. Title charges register: easement or deed of grant to British Gas Corporation, Transco, National Grid, Cadent or National Gas over a strip = gas pipeline on the land. Presume inside the zone until disproved.
2. Council register: officer reports on the site or neighbours mentioning "HSE pipeline buffer zone", or Cadent / National Gas / HSE as consultees.
3. Local plan Policies Map: some show hazard or pipeline consultation zones.
4. National Gas transmission route data (free download; untested). Local high-pressure mains are not public.
5. OSM `man_made=pipeline`: C, a hint only.
Not allowed: Linesearch before u dig and similar asset searches (sign-up). Fallback: surveyor asks the council or checks the HSE Planning Advice Web App through the council.

### 2.6 Other safeguarding
- MOD safeguarding maps by council area on gov.uk (incl. explosives safeguarding): free, B. Not found for a non-military council in four Class Q runs: try `agents.facts.mod_safeguarding`, else take the surveyor's result and record how it was checked. None shown = "none shown on the MOD safeguarding map, read <date>" + `[check]`.
- Aerodromes: test the GPDO art 2(1) definition against the CAA licensed aerodromes list / UK AIP (NATS AIS, free; A). OSM `aeroway=aerodrome` lists private farm strips that are not aerodromes: geometry only (C). Measure to the aerodrome boundary, not the runway.
- Coal Authority (Mining Remediation Authority) interactive map: development high/low risk areas, quote with the date checked (A). Often down ("Site Maintenance"): use `agents.facts.coal`, the coalfield boundary open data or planning.data coal layers; outside the coalfield = say so with the read date. A CMRA quote in the job folder is a hint, not proof.
- Natural England SSSI Impact Risk Zones: the web page is JavaScript; read the attribute table ("residential" etc.) via the NE Open Data ArcGIS REST query or download.

---

## 3. Law, fees and rules (fix: summaries go stale)

Read the source every time a report quotes it. Never quote law from memory, a blog, an earlier firm report or an old kit note without checking the source date.

| Need | Source | How |
|---|---|---|
| Statutes and SIs | legislation.gov.uk | `https://www.legislation.gov.uk/<type>/<year>/<number>/contents/data.xml` — tested. Or `?view=plain`. One Part: e.g. `https://www.legislation.gov.uk/uksi/2015/596/schedule/2/part/6/data.xml` (tested; strip tags; crossheading URLs returned HTML). Check "changes to legislation"; use the point-in-time version at the cutoff (`/<YYYY-MM-DD>` suffix). |
| Planning fees | SI 2012/2920 as amended + gov.uk fee PDFs | Fees changed 1 Apr 2026 (indexation) and 8 Dec 2026 (national increases). Best: content API `https://www.gov.uk/api/content/government/publications/planning-application-fees`, `details.attachments` keeps every schedule PDF (1 Apr 2025, 1 Apr 2026, 8 Dec 2026) with `change_history` dates: no archive needed (tested 14 Dec 2026). Also `planning-fees-annual-indexation-from-1-april` (April 2025 table "250227_Indexation_fees_table.pdf"). The older "fees-for-planning-applications" URL returns 404. Use the table in force at the **application** date (or cutoff for a fee quote). The 8 Dec 2026 schedule was made by SI 2026/1192 (made 10 Nov 2026); permission in principle is charged per 0.1 ha, so the band needs the site area on file. |
| GPDO (Class Q, Part 6, etc.) | SI 2015/596 Sch 2 | Current and cutoff versions; note amending SIs. |
| Guidance and scheme pages | GOV.UK Content API | `https://www.gov.uk/api/content/<path>` — tested. JSON with `public_updated_at`, `details.body`, `details.change_history`, `details.attachments`. Search: `https://www.gov.uk/api/search.json?q=<terms>&count=10&fields=title,link,public_timestamp` — tested; use no `filter_format`. It sometimes returns unrelated results: prefer a known content path. |
| Page as at the cutoff | Web archive | `https://web.archive.org/web/<yyyymmdd>/<gov.uk URL>` whenever `public_updated_at` is after the cutoff (tested). Live pages are edited after rounds close and lose old text. |
| Case law | Find Case Law | `https://caselaw.nationalarchives.gov.uk/atom.xml?query=<terms>` — tested. Older cases may be missing: `[check — case not on free source]`. |
| Civil procedure (CPR 35, PD35) | justice.gov.uk procedure rules pages | Free, no login. Quote verbatim. |
| RICS standards | rics.org | Most need a login: never sign in. PDFs often refuse scripts (403). The CPO/compensation standard 2nd edition (in force 23 Dec 2024) is a free PDF. Cite title and edition in force at the report date; wording `[surveyor to confirm]`. Never use a public copy saved in a job folder after the cutoff in a blind test. Free: RICS monthly market survey headlines `https://www.rics.org/news-insights/market-surveys`. Red Book: "RICS Valuation – Global Standards", edition effective 31 Jan 2025; cite title and edition, mark re-verify. |
| HSE guidance | hse.gov.uk (e.g. INDG230 fertiliser storage) | Free PDF. A |
| Environmental rules | GOV.UK (Farming Rules for Water, small sewage general binding rules), NetRegs / GPP 13 (vehicle washing) | Free. A |
| Was a rule change made law, and when in force | legislation.gov.uk | Find the SI: `https://www.legislation.gov.uk/all/<year>?title=<words>`; then `/uksi/<year>/<n>/made/data.xml` for Made, Laid, Coming into force. Announced dates slip: hedge until made. Tested 14 Dec 2026. |
| One section at a date | legislation.gov.uk | `https://www.legislation.gov.uk/ukpga/<year>/<n>/section/<s>/<yyyy-mm-dd>` (HTML is easier to strip than `/data.xml`). Tested on WIA 1991 s155 and s159. |
| One regulation | legislation.gov.uk | `curl -A "Mozilla/5.0" https://www.legislation.gov.uk/uksi/<year>/<n>/regulation/<r>/data.xml`, strip tags. Tested 15 Dec 2026 on SI 2013/3134. |
| Consumer cancellation (off-premises / distance contracts) | SI 2013/3134 | Regs 29–38, Sch 2 and Sch 3 (model form). |
| BNG rules and reform status | GOV.UK `/guidance/biodiversity-net-gain` and the consultation page via content API (`change_history`) | Record whether a reform was in force or only announced at the cutoff. Tested. |
| NSIP / DCO status and promoter | Planning Inspectorate `https://national-infrastructure-consenting.planninginspectorate.gov.uk/` | Stage at the cutoff; the promoter (not its land agent) is the acquiring authority. |
| Material information (agency) | National Trading Standards material information page | Dec 2026: the Parts A–C guidance is no longer shown; DMCC Act 2024 ss226–227 still apply. Don't cite "NTSELAT Parts A–C" as current `[verify]`. |
| Version in force from change history | GOV.UK content API `details.change_history` | If every edit since before the cutoff is text or links only, the live rate was in force at the cutoff (worked for 10 capital items). Rate change or condition text edited after the cutoff: web archive; if unreadable `[check: text at cutoff not read]`. |

Each kit's `law.md` stores URL, version date and date read. Re-read if the date read is over 3 months before the cutoff.

---

## 4. Valuation comparables and property data

| Fact | Source | How | Rel. / limits |
|---|---|---|---|
| Sold prices | HMLR Price Paid (OGL) | `https://landregistry.data.gov.uk/data/ppi/transaction-record.json?propertyAddress.postcode=<PC>&_pageSize=50` — tested. Also `.street=` / `.town=`. SPARQL `https://landregistry.data.gov.uk/app/qonsole`. Bulk CSV `pp-complete.csv`. From 1995. Category B = "other" (plots, land). | A for price/date/address. No size or condition. Misses most bare land and company sales. ~2 month lag. Never stop at the same street: search neighbouring villages. |
| Floor area, EPC rating, UPRN | EPC register | `https://find-energy-certificate.service.gov.uk/find-a-certificate/search-by-postcode?postcode=<PC>&property_type=domestic` — tested. Certificate `/energy-certificate/<RRN>`. Named houses often sit under a number: scan all results. Non-domestic: `property_type=non-domestic`. Valid until = lodgement + 10 years − 1 day. | A. Bulk/API needs an account: **do not sign up**. |
| Council tax band | VOA `https://www.tax.service.gov.uk/check-council-tax-band/search` | Browser postcode lookup, read by eye (a read-only lookup, not a personal-data form). If not allowed in the run: client Q. Council "council tax charges <year>" page gives the annual amount per band and parish. | A |
| Business rates (RV) | VOA `https://www.tax.service.gov.uk/business-rates-find/search` | Browser, read only. None = "no current RV". VOA rating list also gives commercial sizes. | A |
| Asking/sold listings | Rightmove, Zoopla, OnTheMarket, landsale.co.uk, agents' sold/let pages, auction catalogues | **Never scrape; browser read only, no sign-in.** Mark "asking/guide, not a sale". Rightmove house-prices/<village> gives beds for PPD sales. In live drafting the surveyor selects comparables. | B/C |
| Farmland and commercial sales | No complete free source (firm uses paid platforms) | Surveyor's evidence. | Values never drafted. |
| House price index | UK HPI `https://landregistry.data.gov.uk/app/ukhpi` (untested) | Context only. | A |
| Market commentary | Bank of England monetary policy summary `https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes`; RICS Residential Market Survey (§3); GOV.UK "UK monthly property transactions" (HMRC) | Latest release before the cutoff, with date. | A |
| Buildings on a plot | OSM footprints (Overpass `way[building]` in ~100 m box); aerial imagery dated before the cutoff | Count and size every footprint; drafter's own measurements go in notes only. | B |
| Title, owner, charges | HMLR (paid) | **Not used.** Client/solicitor supplies official copies; INSPIRE (§1) shape only; free map search for title number. | — |
| Company details | Companies House `https://find-and-update.company-information.service.gov.uk` | Number, registered office, filing history, charges, PSC (public pages; the REST API needs a key: no sign-up). Only once the client names the entity. It lists group companies at one address but cannot say which owns the land: ask. An email-signature company is often not the landowner. | A |
| Dwelling built form | EPC certificate (expired ones too) | Property type and built form (detached, semi) before writing the dwelling type. Certificate existed at the cutoff if lodgement (valid until − 10 years + 1 day) is before it. | A |
| Council tax amount per band | Council "Council Tax rates payable" schedule PDF (per band, per parish) | Save the PDF itself (the `/media/<id>` URL can return an HTML wrapper), parse with PyMuPDF, check by eye. | A |

---

## 5. Agency / particulars and location facts

- Address line: copy the one the firm already uses for the job (email subject, advice letter heading). Else the title register address or Royal Mail address finder (browser, by eye). postcodes.io district is not a post town; a locality on a decision notice is not the post town.
- EPC (§4); none = `[check — EPC needed before marketing]`. Council tax (§4).
- Tenure, services, drainage, rights: client questionnaire, title and planning consultee replies only.
- Public rights of way: council online definitive map (Lancashire County Council; North Yorkshire for Craven; most metropolitan councils publish one) read by eye. OS base "Path (um)" = a physical path, not proof of public status: "a path is shown along …" + `[check — definitive map]`. rowmaps.com and OSM paths are C.
- Broadband/mobile: Ofcom checker is a postcode form (surveyor checks; indicative). Fallback Ofcom Connected Nations open data (untested).
- Distances, straight line: from the located site to OSM place nodes / `highway=motorway_junction` (`node(around:12000,<lat>,<lon>)[highway=motorway_junction];out;`). One interchange can carry two motorway numbers. Round to 0.5 mile, "approximately".
- Distances by road: OSRM `https://router.project-osrm.org/route/v1/driving/<lon1>,<lat1>;<lon2>,<lat2>?overview=false` (free, no key, tested; also `agents.facts.road_distance`) gives metres and seconds. Free-flow times: round minutes up, "approximately". OSRM differed from surveyor figures by 20–30% either way: an answered distance is printed; OSRM stays a cross-check. Straight-line figures ran 20–30% short of road miles: state the basis. Name the nearest junction of every motorway within about 3 miles.
- Rail: operator or National Rail journey planner (browser, read only) for destinations and times, dated before the cutoff.
- Parish population: ONS / Nomis Census 2021 parish tables.
- Highway adoption: county "adopted roads" map (browser); OS Open Roads "Unknown" is not proof of a private road. Road class: `agents.facts.road_class` (OS Open Roads; returned "Classified Unnumbered" correctly).
- Public rights of way: `agents.facts.prow` returns definitive routes near a point (county layer; Lancashire layer matched client answers): confirm the route crosses the site.
- Landmarks and amenities: Overpass within 5 km for `amenity=pub|school|supermarket`, `shop=convenience|supermarket`, `railway=station`, `historic`, `tourism=attraction`; NaPTAN for bus stops. School names: GIAS `https://get-information-schools.service.gov.uk/` (browser).
- Road classification (A/B/C/unclassified) and USRN: highway authority gazetteer via FindMyStreet `https://www.findmystreet.co.uk` (A, not script-tested) or OS Open Roads (free download, `roadClassification`; "Classified Unnumbered" = C road; B). **OSM `highway=*` is not the legal class** (C roads are often tagged unclassified); OSM `ref` only a hint.
- Lot or site area before a sale plan: sum INSPIRE polygon areas (indicative; not legal boundaries). Recompute conversions (1 ha = 2.471 ac). A match with an earlier figure does not make it printable when title doubts are open.
- Council phone and planning postal address: council website contact page.
- Photos and measurements: surveyor only.

---

## 6. Environment and land

| Fact | Source | How | Rel. |
|---|---|---|---|
| Flood zone (rivers/sea) | EA Flood Map for Planning `https://flood-map-for-planning.service.gov.uk/` (browser, free PDF) | Zoom to the frontage, ditches and each element. **The EA map wins** over planning.data. | A |
| Flood zone cross-check | planning.data `flood-risk-zone` | No polygon = Zone 1 only after the EA map agrees. Point checks missed FZ2 strips on ditches: download the polygon (GeoJSON) and measure the zone edge from the watercourse and each element. | B |
| Long-term risk: surface water, rivers and sea, reservoirs, groundwater | `https://check-long-term-flood-risk.service.gov.uk/` | **Mandatory alongside the flood zone.** Address result covers the address point only: open "view map", choose each layer, zoom to ~1:2,500 over the building or title polygon, read the highest band on any part and where it falls. Current data only (map changed 2025): give the read date; for an earlier cutoff add `[check — map updated 2025]`. Never default to "Very low"; if not read at plot scale, leave blank + `[check]`. | A |
| Flood data revised after the cutoff | EA Flood Zones (revised Oct 2026) and RoFSW (Nov 2026); `agents.facts.surface_water` serves the current revision only | In a blind test a pre-cutoff source (council memo, FRA, planning.data entry dated before the cutoff) beats the current layer; current data = notes with its release date. The tool gives shares of the polygon by band, not where: read the map and name the features. Clip shared footprints to the subject. Read rivers/sea too. | B |
| Flood warning areas | EA API `https://environment.data.gov.uk/flood-monitoring/id/floodAreas?lat=<lat>&long=<lon>&dist=2` | Tested. Warning areas, not zones. | A |
| ALC grade | 1) Natural England post-1988 detailed survey (MAGIC "Land-based classification" / NE open data) gives 3a/3b where surveyed; 2) planning.data `agricultural-land-classification` (provisional 1:250k) | Provisional grade disagreed with firm documents in several cases. State only as "provisional Grade N [check 3a/3b]"; never build an argument on it; never override the firm's stated grade without a flag. | A (post-1988) / B (provisional) |
| SSSI, SAC, SPA, Ramsar, NNR, National Park, National Landscape | planning.data (§2.1); NE Open Data `https://naturalengland-defra.opendata.arcgis.com/` | NE ArcGIS rejects wrong field names: query `outFields=*` first. | A |
| SSSI impact risk zones, nutrient neutrality, GCN district licensing zones | NE Open Data / MAGIC | Untested by script. | A |
| Priority habitats, woodland, NVZ, CS Water Quality priority areas, climate change vulnerability, scheme agreements on land | MAGIC `https://magic.defra.gov.uk/` (browser by eye, no login). Same layers as free open data (NE Open Data Geoportal, Defra Data Services Platform) for a point/polygon query. NVZ: current 2025–2028 designations (name, S-number, type). | Layers are current: respect the cutoff. Firms list each hit for any land. | A |
| SDA / moorland line | Defra LFA (SDA/DA) and moorland line layers (MAGIC / Defra data services) | **Tool gap**: no facts tool yet. `[check: SDA / moorland line]` + client question. | A |
| Ancient woodland | planning.data `ancient-woodland` | | A |
| Radon | UKradon map `https://www.ukradon.org/information/ukmaps` | Read the band at the site; the pop-up often fails: read the swatch by eye + `[check]`. Never buy the address report. | B (C if by swatch) |
| Soils and drainage | Cranfield Soilscapes `https://www.landis.org.uk/soilscapes/` | Soil type (peat, slowly permeable). Was unreachable 11 Dec 2026. Fallback: Soilscapes class quoted in an FRA on file, land name (moss/fen), client. | B |
| Ground level m AOD | EA LIDAR composite DTM (Defra Data Services) or OS spot heights | Untested. Fallback: surveyor. | B |
| Catchment and receiving river | EA Catchment Data Explorer | Operational catchment. | A |
| Rainfall | Met Office UK climate averages 1991–2020 (nearest station; the page loads as a JavaScript shell to scripts: try the static averages page or historic station text files, else leave the figure out of the body; ERA5 / Open-Meteo is a model, never a source); UKCEH/BGS Hydrological Summary (nora.nerc.ac.uk); EA weekly rainfall and river flow summaries (provisional) | Annual rainfall × roof area = m³/yr kept off a store. Regional, not at the farm; respect the cutoff. | A/B |
| Crop yields | Defra "Agriculture in the United Kingdom" crops chapter; Defra cereal production survey (latest before cutoff); AHDB silage guidance (first cut ~5 t DM/ha, second ~80%) | Hay 6–8 t/ha/yr and straw:grain 0.4–0.5 are rules of thumb: label indicative. Pocketbook figures are paid: surveyor supplies. | A / B / C |
| Historic features | §2.3 | | A |

---

## 7. Grants (RPA / Defra)

| Need | Source | How |
|---|---|---|
| Scheme rules, rates, dates | GOV.UK "Funding for farmers" `https://www.gov.uk/api/content/guidance/funding-for-farmers`; scheme publications via Content API (`details.change_history`, `details.attachments`). SFI26: `/api/content/government/publications/sustainable-farming-incentive-2026-sfi26`. Capital Grants: `/api/content/government/publications/capital-grants-2026`; collection `/api/content/government/collections/capital-items-guidance-for-applicants-and-agreement-holders`. All tested. | Record `public_updated_at` and version. Use the version in force at the letter/application date (web archive if later). |
| SFI action page | `https://www.gov.uk/api/content/find-funding-for-land-or-farms/<slug>`; find the slug with the search API (`q=<CODE> <title words>`, `document_type` = `farming_grant`). | h2 sections: Duration; How much you'll be paid; Action's aim; Where you can do this action; What to do; When to do it; How to do it; Evidence to keep; Other actions; Advice. Copy wording verbatim. |
| Capital item page | `/countryside-stewardship-grants/<slug>` (e.g. `hedgerow-laying-bn5`), not `/find-funding-for-land-or-farms/`. Newer items, including no-works items (e.g. educational access visits), are at `/api/content/capital-grant-finder/<slug>`; the older path may 404. Find slugs with the search API `q=<CODE>`. | Quote exact code and rate. Never carry a rate across rounds. Read "How much you'll be paid" and "Evidence you must keep" (photo stages per item) from `details.body`. |
| CS revenue option pages | `gov.uk/countryside-stewardship-grants/<option>` | Content API returned no body for an option page (15 Dec 2026). CS rates were uplifted from 2024: old agreement summaries carry old rates. Derive a current rate from last year's RPS figure, `[check]`. C |
| Open/close windows | GOV.UK body text; Defra Farming blog day archive `https://defrafarming.blog.gov.uk/<yyyy>/<mm>/<dd>/` (blog search returns nothing) | **Change-history timestamps date the page edit, not the window.** Blog is B: confirm on GOV.UK. |
| CSF support / capacity | Applicant's guide (CSF section, item table) at the cutoff (web archive); `https://www.gov.uk/guidance/catchment-sensitive-farming-reduce-agricultural-water-pollution` | A CSF office statement to the firm is not online: ask the surveyor. |
| RPA helpline | `https://www.gov.uk/api/content/government/organisations/rural-payments-agency` (grep `03000`) | Never from an earlier letter. |
| Agreement status | RPA emails in inputs ("agreement is now live": number, start/end) | Read every grant email before the cutoff, newest first. Live-agreement email beats a draft agreement. Grant schedules' lengths/areas differ from drawn routes. |
| RPA track spec | RPA RP4 item page | Peaty-soils spec for moss/peat/fen land, else standard. Minimum trench width is not the track width. |
| Land parcels, SBI, agreements | Rural Payments service | Login only: **never sign in**. Client Q for SBI, parcel map and list, existing agreements. MAGIC shows scheme agreements on land. |
| Land App | Account needed: **not used**. | |
| Capital Grants applicant's guide at the cutoff | `https://web.archive.org/web/<yyyymmdd>/https://www.gov.uk/government/publications/capital-grants-2026/applicants-guide-capital-grants-2026` (snapshot 11 Jun 2026 tested); live page via content API (edited after the round, `public_updated_at` 2026-09-01) | Strip tags; search "4.1.1 Check you have sufficient funds" (accountant's letter), "4.2 Catchment Sensitive", "Table 1: Items that require CSF support" (Annex 2), "5.4 Send us your evidence", "funding limit", "2.4.1". Some snapshots are JSON-escaped (`\u003c`, `\n`, `\"`): unescape before searching. |
| Capital Grants 2025 applicant's guide | `https://www.gov.uk/api/content/government/publications/capital-grants-2025/applicants-guide-capital-grants-2025` | Strip tags; search "4.3 Business viability", "4.4.6". Live copy updated 5 Jan 2026: archive copy for earlier cutoffs. Tested 15 Dec 2026. A |
| Offer facts before the guide (19 Mar to 28 May 2026) | Defra Farming blog 19 Mar 2026 "The 2026 Capital Grants offer" | Opening month, groups, caps, budget, the 24-item CSF list, CSF capacity line. Only dated source before the guide. A |
| Agreement holder's guide (claims) | `https://www.gov.uk/api/content/government/publications/agreement-holders-guide-capital-grants-higher-tier-capital-grants-and-protection-and-infrastructure-grants-<year>/agreement-holders-guide-capital-grants-higher-tier-capital-grants-and-protection-and-infrastructure-grants-<year>` | Use the agreement's year (2023–2026 exist). Claim rules, photo standard, late reductions, part-claim bans. Item "Evidence you must keep" on each item page. Tested 14 Dec 2026. The 2026 guide was first published 5 Jan 2026; edits 28 May 2026 (photos 6.3.5, period 7.1) and 30 Jul 2026 (s4.7 acceptance changed from 20 working days to 30 calendar days): use the period in force at the letter date. s6.3.2 lists items needing during-construction photos. Find the guide with the search API (`q=capital grants 2026 agreement holder`); the `/guidance/...` slug 404s. |
| FETF claim | `/api/content/government/publications/farming-equipment-and-technology-fund-fetf-2026-closed/claim-your-farming-equipment-and-technology-fund-fetf-2026-grant-payment` | Claim, invoice, payment and photo rules (updated 12 May 2026). Each scheme year has its own page: use the GFA's year. FETF 2025: `/api/content/government/publications/farming-equipment-and-technology-fund-fetf-2025/claim-your-farming-equipment-and-technology-fund-fetf-2025-grant-payment` (tested 15 Dec 2026). Item lists: `.../fetf-2025/<theme>-items-and-specifications-farming-equipment-and-technology-fund-fetf-2025` give average cost, "Percentage paid towards item" and serial-number need; search the body for `<code> - ` to land on the item. |
| CS revenue/capital claim rules | `/api/content/guidance/how-to-make-a-capital-or-revenue-claim-for-countryside-stewardship`; annual declaration `/api/content/guidance/create-an-annual-declaration-for-a-countryside-stewardship-revenue-claim-online` | `change_history` dates the 2026 window events; the live page was edited after the window closed: use the claim summary text or the archive. No GOV.UK page states the CS revenue payment month: `[check]`. |
| CSF support process and form editions | `/api/content/guidance/catchment-sensitive-farming-reduce-agricultural-water-pollution` | `change_history` dates form editions (5 and 12 Mar 2026). For a form date before March 2026, a web archive snapshot of the page gives the June 2025 form link (tested 15 Dec 2026). |
| SFI26 publication | `/api/content/government/publications/sustainable-farming-incentive-2026-sfi26` | `change_history` (windows, rules version per date) and `details.attachments` (rules, actions print version, T&Cs). Rules at the cutoff via archive of `.../sfi26-scheme-rules-and-guidance`. |
| RPA land registration and maps | `/api/content/guidance/register-rural-land-on-the-rural-payments-service`; `/guidance/rural-payments-service-how-to-register-land-and-update-digital-maps`; `/guidance/creating-a-sketch-map-to-register-land-or-update-your-digital-maps`; RLE1 form `/government/publications/tell-the-rural-payments-agency-about-land-changes-and-entitlement-transfers` | All tested 14 Dec 2026. |
| EIA (Agriculture) screening | `/api/content/government/publications/changing-uncultivated-semi-natural-and-rural-land-when-you-need-permission/check-if-you-need-a-screening-decision` | Tested; updated 12 May 2026. |
| Parcel ID at a point | MAGIC "Where Am I" (browser, "National Grid Field No") | Fallback by calculation: 2 letters + 4-digit 1 km square + field number (2 digits easting, 2 northing, 10 m units). Fits RPA-issued IDs; not the firm's estimated IDs for new land. RPA re-references parcels after mapping: take current IDs from the latest RPA letter. B |
| RPA Land Parcels / Land Covers open data | Defra Data Services Platform | Untested: no working query found 14 Dec 2026. |
| RPA accepted attachment formats | RPA "We are unable to accept your email - please resend it" notice | Word, PDF, Excel, JPEG, PNG, GIF, Zip. Other formats (e.g. .odp, HEIC) are deleted: convert first. A |
| Existing RPA land covers per parcel | BPS or claim submission PDF in inputs, Part C subparcel covers | Cover codes per parcel (WF.. water, HS.., WO.., ST..) show which features are new to the record. IDs and areas of small parcels outside any scheme (yards) are only on Land View: surveyor. B |
| Wales schemes (SFS Universal Layer) | gov.wales rules booklet and addenda PDFs | Extract text (PyMuPDF), check PDF dates and later addenda against the cutoff. England rules (RPA thresholds, deadlines) never apply to a Welsh scheme. Tested 15 Dec 2026. A |
| Firm items-and-rates sheet | Templates `_Capital Grant Options <year>.pdf` | Check its file date is before the cutoff; re-check each rate on GOV.UK. B |
| Payment figure to the penny | Rural Payments service | Staff only: ask the office. Never computed into a letter. |
| Generic RPA notices ("We need a quick update on your Capital Grants agreement", "make a claim" cards) | Forwarded emails | Not a query on a claim and not a claim fact: one line in the handover. |

---

## 8. Firm records (weak; verify)

| Source | Use | Weakness | Verify against |
|---|---|---|---|
| Master spreadsheet | Job list, status, surveyor | Enterprise, land acres and address often wrong | Title plan, drawings, correspondence, register |
| Client master record / job card | Enterprise and holding-size hints (live only; post-cutoff in blind tests) | C: choose questions, never state as fact | Client |
| Mailbox | Instructions, client facts | **2026 mail only.** Earlier jobs have no email trail. | Job folder letters, file notes; surveyor |
| Client folders (synced SharePoint) | Instructions, plans, earlier reports | Read-only. Check file dates against the cutoff (`files_index.csv`). | Dates |
| Earlier Banks reports and letters | Background, style, the firm's figures and line | Law, fees, phone numbers, scheme text and facts may be stale or wrong | Re-source every fact |
| Planning statements by applicants | Business narrative | Holding areas include rented land | Title plans, client |
| Firm templates folder | Fixed text and current masters | Some "templates" are filled letters for another client; some scans carry an old firm address; older copies of masters lack clauses. Check the file date and use the current master. A master re-saved after the cutoff may have unchanged text: compare word for word with a dated snapshot, never decide on the file date alone | Fixed wording only; never names, addresses or figures |
| Mail export (`output/messages_index.csv`, `messages.jsonl`) and admin/surveyor Sent Items | The firm's sent request or letter, attachments list, who sent | Search by job ref, by subject words and by client email (subjects vary). Forwarded emails often lose attachments: list them as missing and ask. Anything after the cutoff is for grading only | Read-only |
| Monday export (`output/monday_tasks.csv`, `monday_updates.csv`) | Instruction to act, job ref, trading name, send route | Hints only; a fee in an item name may be for another service | Office answer |
| Office answers vs documents | Firm practice (CSF history, claimant, filing, heading, layout) | Documents on file (old forms, unsent drafts, signed support forms) contradicted the firm's answer in several cases. An unsent draft is not contact | Office answer wins on practice; flag the conflict |
| Earlier firm claim packs, forms and letters | Layout and repeat-job wording | Stale claim numbers, option codes, salutations and caption typos | Re-source every figure and number |
| Accounts-system statements and reminders | Billing contact | Address may differ from the correspondence email and still be right | Client |
| E-signature audit trail (signed PDF last page) | Who filled fields and when | Values in a signed copy may be the client's typing; date line in MM.DD.YYYY | — |
| `output/files_index.csv` folder names | Job ref with its suffix (`C<n>-<m>`), the firm's job name (folder name after the prefix), the firm's client-file name | Metadata only, no file opened; use folders dated before the cutoff. A letter heading is not the job name; a bare client number is not the job ref | Office answer |
| Folder and file prefixes | Which agreement or job a file belongs to | Prefixes can be mixed between a client's agreements | Agreement number on page 1 |
| Outstanding fee balance | Debt paragraph, if the office asks | Chase emails and statements before the cutoff go stale before issue | Xero (read-only) or office on the date of issue |

Never copy a spreadsheet fact into a report without a second source. On conflict, use the primary document and flag `[check — master says X]`.

---

## 9. Reading drawings and scans (fix: drawings are images)

- Text first: `fitz` `page.get_text()` or `pypdf`. Under ~50 characters a page = image.
- Render: `fitz` `page.get_pixmap(dpi=150)` (200–300 for small text). Save in the case folder; read by eye. No OCR installed.
- Read title block (number, revision, date, scale), dimensions, areas, north point, red line. Check the scale bar against a known dimension.
- Areas scaled off a raster: "scaled from drawing, approx." + `[check]`.
- `.docx`: `python-docx` for paragraphs and tables, plus `word/document.xml` `w:txbxContent` for text boxes; embedded images in `word/media/`.
- Photos: EXIF dates for when; content for what exists only.
- Fillable PDF forms: PyMuPDF `page.widgets()` gives field names, values and rects; pypdf `get_fields()` plus widget `/Rect` and `/AP /N` keys. Radio on-state names differ per question: read Yes/No from a rendered page or widget position, never raw values.
- `.docx` text boxes can appear twice in `w:txbxContent` (fallback copy): de-duplicate.
- Duplicate photos: Python + Pillow, resize to 16x16 greyscale, mean-centre, correlate (1.00 = same; also test 90/180/270 rotations). Clients resend whole batches.
- PDF overlays: issued forms are often FreeText annotations on the master, and white Square annotations can hide master labels that `page.get_text()` still returns. List `page.annots()` (type, fill, rect) and render the page before calling a field blank. Printed-to-PDF returns lose lines under box overlays: render.
- Tables drawn as graphics extract as headers only: render the page (80–110 dpi) and read.
- Photo dates: EXIF DateTimeOriginal is in the Exif sub-IFD, `Image.open(p).getexif().get_ifd(0x8769).get(36867)`; base tag 306 is often empty on phone JPEGs. Check both before writing "no EXIF date".
- HEIC photos: no decoder installed (pillow-heif missing, 15 Dec 2026). Write "HEIC not viewed" in the handover and ask staff to convert; client-labelled HEICs are often the only per-unit photos.
- Counts and sums you state (characters in a file name, parcels, totals): compute with Python, e.g. `python -c "print(len('<name>'))"`. Never by eye.
- Attachments may hold bank details (sort code, account, IBAN), image pages included: scan every page and mark "REDACT before sending".

---

## 10. Blocked automation: mirrors and workarounds

| Blocked (test days) | Use instead |
|---|---|
| overpass-api.de without headers (406/502) | Send `Accept: application/json` + descriptive UA; retry. Not `overpass.osm.ch` for England (Swiss only). Then Nominatim; then OSM map by eye |
| Idox 503/timeouts (Chorley/South Ribble, Fylde, Ribble Valley) | Browser by eye; retry later; weekly lists; web search; aggregator for the ref only, confirm on council |
| Council register behind CAPTCHA | Never bypass: inputs' decision notices; weekly lists; planning.data; aggregator [check]; client Q |
| Register refusing the browser pane | Surveyor search, or the other browser tool, read only |
| EPC API (account) | find-energy-certificate web search |
| VOA forms | Browser by eye; else client Q |
| Rural Payments, Land App, Linesearch, paid land platforms | Not used: client/surveyor questions |
| RICS standards behind login | Cite title/edition; surveyor confirms |
| HMLR titles (paid) | Client/solicitor supplies; INSPIRE polygon and free map search |
| gov.uk page edited after the cutoff | web.archive.org snapshot before the cutoff |
| gov.uk content API empty for a page (e.g. NPPF) | `curl -L` the HTML page, read "Updates to this page" |
| web.archive.org timeout or TLS failure (curl exit 35) | Retry with python urllib or later; GOV.UK `change_history` (text-only edits keep the rate); attachments kept on the publication; firm rates sheet dated before the cutoff. Item conditions edited after the cutoff: `[check: text at cutoff not read]` |
| GOV.UK search API unrelated results | Content API on a known path |
| Met Office climate page (JavaScript shell) | Static averages page or station text files; else leave the figure out of the body |
| Coal Authority map "Site Maintenance" | `agents.facts.coal`, coalfield boundary open data, planning.data coal layers |
| Soilscapes unreachable | FRA's quoted Soilscapes class; client |
| `council_register` `unavailable / not_idox` | Browser by eye; weekly lists; site-domain web search; decision notice in inputs; surveyor |
| Idox disclaimer page | Don't click if unsure: weekly lists, planning.data, web search for "<ref> <council>" |
| RICS PDFs 403 | Research notes; cite title/edition `[verify]` |
| Capital item `/countryside-stewardship-grants/<slug>` 404 | `/api/content/capital-grant-finder/<slug>`; slug from the search API |
| HEIC photos (no decoder) | Staff convert (Windows Photos); "HEIC not viewed" on the handover |
| CS option page content API empty | Last year's RPS figure less this year's change, `[check]` |

Scripts: real User-Agent, max 1 request/second, cache results in the case folder with the fetch date. Never bypass a CAPTCHA, login or block.

---

## Failsafes — when a fact cannot be sourced

1. **Never invent.** No figure, name, date, reference, condition, policy number, rate, PPG ID or phone number without a source. A plausible guess is a Fail; a tagged guess is still invented.
2. **Mark it.** `[check — <what> — tried: <sources>]`. Judgement: `[surveyor to decide]`. Values, compensation and expert opinions: always blank for the surveyor.
3. **Ask.** Add the matching question: client (documents, facts about their land and business) or surveyor (site observations, measurements, judgement, comparables, format).
4. **Fall back in order.** Primary document in `inputs/` > official register (A) > second official source (B) > indicative (C, labelled indicative). Never present C as fact.
5. **Empty is not "none".** Write "No entry found on <source> on <date>", never "there are none", unless the register is complete for that area.
6. **Conflicts.** State both, use the primary, flag `[check]`. Never average or pick silently.
7. **Cutoff.** No register entry, imagery, guidance or page version dated after the cutoff. Use the web archive for older versions. Date unknown: flag it.
8. **Stop rules.** Stop the section and hand it to the surveyor when:
   - the site cannot be located (§1);
   - the law or fee table in force at the relevant date cannot be read from source;
   - the section's main fact (planning history, scheme rate, flood zone) has only a C source;
   - over a third of the section's facts are `[check]`;
   - a possible fatal issue appears (enforcement, listed building, SSSI, Green Belt, flood zone 3, safety hazard area, pipeline easement, ineligible land, pre-emption): flag it at the top of the draft.
9. **Keep problems out of the body.** Source failures, register outages and drafter measurements go in the internal appendix / notes, never in the client-facing text.
10. **Log it.** Every failed source and its fallback goes in the case `grade.md`, so the Learner updates the kit's `sources_notes.md` and then this file.
