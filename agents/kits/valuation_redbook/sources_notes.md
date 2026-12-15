# Source notes: valuation_redbook (additions and corrections to SOURCES.md)

From C1 grading. Use these with SOURCES.md. Do not edit SOURCES.md itself.

| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Surface water and rivers/sea long-term risk | https://check-long-term-flood-risk.service.gov.uk/ | **Mandatory.** Browser: enter postcode, pick the address. Record both bands. C1 missed a HIGH surface water result because only flood zones were checked. | A |
| Flood zone | EA Flood Map for Planning (browser); planning.data `flood-risk-zone` as cross-check | No polygon on planning.data means Zone 1. Confirm on the EA map. | A/B |
| Radon | https://www.ukradon.org/information/ukmaps (free interactive map) | Read the band at the site. Do **not** buy the address report (paid). | B |
| Council tax band | https://www.tax.service.gov.uk/check-council-tax-band/search | Browser. A postcode search is a read-only lookup, not a form submission of personal data. Read the band by eye. | A |
| Planning history, Chorley/South Ribble shared Idox | per SOURCES.md | Scripts get 503. **Use the browser** (simple search by address, then "Planning applications"). Older decisions (1990s) are on the register. | A |
| Adopted / emerging Local Plan | Council planning-policy pages | Record the plan name, adoption date, and the emerging plan's stage and date as they stood before the cutoff. | A |
| National Park / National Landscape | planning.data datasets `national-park`, `area-of-outstanding-natural-beauty`; MAGIC map | Point query at the site. | A |
| Location amenities | Overpass mirror (SOURCES.md) for `amenity=school|pub|supermarket`, `shop=convenience|supermarket`, `railway=station` near the site; NaPTAN for bus stops and stations | Straight-line distances. State "approximately". Road distance by browser map if possible. | C (distances) |
| Schools (names) | GIAS https://get-information-schools.service.gov.uk/ | Browser search by postcode. | A |
| Current comparables | PPD (SPARQL/CSV) + EPC register floor areas; portal sold/SSTC pages (browser, read only, no sign-in) | Same type (e.g. semi-detached bungalow) within ~3 miles. Work out £/m². | B |
| Historic comparables (pre-2000) | PPD from 1995; portal sold history (browser); EPC of the same or a neighbouring house for area | State the source per comp. | B/C |
| Valuation report template | No Red Book template at `output/templates/` (REPORT TEMPLATE.docx is the planning layout). Follow the playbook layout learnt from finals. | — | — |

## Added from C2 grading

| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Surface water across land | https://check-long-term-flood-risk.service.gov.uk/ map view | The address result covers the address point only. Open "view map", choose surface water, zoom to the title polygon (INSPIRE from planning.data `title-boundary`) and read the highest band on any part of the land. Repeat for rivers and sea. Data is current only (no history): say so in notes.md. | A |
| Flood zones on ditches | EA Flood Map for Planning (browser), zoomed to the frontage and ditches | planning.data `flood-risk-zone` intersect returned none while the EA map showed a Zone 2 strip on a frontage ditch. The EA map wins. | A |
| Planning register behind a CAPTCHA (some councils' self-service search) | Do not bypass. Fallbacks in order: (1) decision notices and drawings in inputs; (2) council published weekly/validated lists (PDF/HTML) for the date range; (3) planning.data `planning-application` dataset; (4) aggregator (planning-records.uk etc.) only to find refs, each marked [check]; (5) client question. Search older refs (1990s) by address on the aggregator too. | B/C |
| Policies, settlement boundary | Reasons section of each decision notice; Local Plan policies map | Quote the policy numbers cited. | A |
| NVZ | MAGIC map or environment.data.gov.uk NVZ 2021 dataset | Point/polygon check. | A |
| Business rates RV | https://www.tax.service.gov.uk/business-rates-find/search (browser, read only) | Postcode search. None = "no current RV". | A |
| Plot, barn and land comparables | Rightmove/OnTheMarket "land" and "plots" searches (browser, read only, no sign-in); landsale.co.uk; local agents' land pages; Auction House regional catalogues (guide prices) | List asking/guide price, date, size (ac or m²), consent ref, £/plot or £/acre. Mark "asking/guide, not a sale". Sold: PPD category B "other". | B |
| Sold house history by village | Rightmove house-prices/<village>.html (browser) | Gives beds for PPD sales. Read only. | B |
| Overpass | overpass-api.de with headers `Accept: application/json` and a descriptive UA | Without them: 406. overpass.osm.ch holds Swiss data only. | A |
| UKradon map pop-up | Often returns no data; read the swatch by eye and mark [check] | — | C |

## Added from C3 grading

| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Buildings on the plot | OSM building footprints (Overpass `way[building]` in a ~100 m box); aerial imagery dated before the cutoff | List every footprint with its area. A large shed behind a house is a commercial component. Do not rely on the CoE count. | B |
| Registered or not | HMLR "Search for land and property information" map (free to see the title number; do not buy) | Click the dwelling, not the plot. INSPIRE polygons cover registered land only: check one actually contains the house. | A |
| Surface water when the map will not zoom | Long-term flood map in a visible browser tab, zoomed to about 1:2,500 over the plot | If not possible, leave the band blank with [check]. Never default to "Very low". | A |
| Bank Rate / MPC | https://www.bankofengland.co.uk/monetary-policy-summary-and-minutes | Latest summary before the report date. | A |
| RICS Residential Market Survey | https://www.rics.org/news-insights/market-surveys | Monthly; free headline report. Latest month before the cutoff. | A |
| HMRC transactions | GOV.UK "UK monthly property transactions" | Published monthly. | A |
| EPC for named houses | find-energy-certificate by postcode; scan all results for the number and the house name | Named houses often appear under a number. | A |
| Commercial/industrial sale comps | Free fallbacks: agents' sold/let pages; VOA rating list for sizes; PPD category B | Firm uses Edozo (paid): selection stays with the surveyor. | C |
| Ward | postcodes.io `admin_ward` | For the Situation demographic line. | A |

## Added from C4 grading

| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Rivers and sea long-term band | EA NaFRA2 "Risk of Flooding from Rivers and Sea" OGC collection (same service family as the surface water tool), or the long-term flood map (browser) | `surface_water` tool reads surface water only; rivers/sea was left blank in C4. Read both every case. | A |
| Surface water tool: data date | Tool output `dataset_dates.revision` | C4 read data revised after the cutoff and the final differed. When revision > cutoff, say so in the body [check] and read the browser map's history if any. Clip the footprint to the subject (a shared building footprint inflated the band). | B |
| Radon | UKradon map (browser) | Unread in C4 (second case). Mandatory; the band drives the IRR 2017 line for workplaces. | A |
| Tenant covenant | Companies House company page, filing history, charges, people/PSC (browser or public pages, read only). The REST API needs a key: no sign-up. | Number, incorporation date, parent, accounts type and year end, charges. Third-party turnover data: mark "not verified". | A |
| Road distances | Free routing (OSRM public demo) or browser map; else straight line stated as such | C4 guessed motorway junction distances ("general knowledge") and got one wrong. | B |
| Local Plan policies | Council "about the local plan" page and the adopted DPD policy lists | Record original adoption and re-adoption dates, policy numbers for town centre, frontages, shopfronts/adverts, heritage; emerging plan stage. | A |
| Investment comps | National and regional auction houses' past-lot results for the town (3 years); agents' investment pages | Price, rent, NIY published, lease term left. Mark guides "guide, not a sale". | B |

## Added from C5 grading

| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Surface water: location of the band | Long-term flood map (browser), surface water layer | The `surface_water` tool gives shares of the polygon by band, not where. C5 put HIGH "on the paddock" when it lay on ditches, field boundary, pond and track entrance. Read the map by eye and name the features. | A |
| Planning register 503 (shared Idox) | Browser, read only | C5 drafter stopped at the 503 again (third time this kit names the browser fallback). Search by road name to pick up nearby decisions; read ownership certificates and site areas on the application forms. | A |
| Site locator without a postcode | `locate_site` | Geocoded a street name to the wrong country. Always pass town and county; check the result against INSPIRE. | B (tool bug) |
| Listed buildings near the site | Historic England NHLE map search | planning.data `listed-building` missed a closer listed milestone. Use NHLE. | A |
| Highways adoption | County highways "adopted roads" map (browser) | Road number, NSG USRN, adopted extent. OS Open Roads "Unknown" is not proof of a private road. | A |
| Public rights of way | County definitive map viewer (browser) | Footpath number and line. | A |
| Coal mining | Mining Remediation Authority interactive map (browser) | Free; no paid report. | A |
| TPOs, Article 4 | Council TPO map / policy pages | Check both every land case. | A |
| NVZ | EA NVZ map (2025–2028 designations) | Record the name, S-number and type. Layer read in C5 carried the right number but the kit said "2021". | A |
| Radon | UKradon map | Unread again in C5 (C3, C4, C5). Script cannot read it: open the map in the browser and read the swatch. | A |
| Road distances | Free router (OSRM demo) or browser map | Firm gives road miles; straight-line figures were 20–30% short in C5. | B |
| Parish population | ONS / Nomis Census 2021 parish tables | Firm cites it in Situation. | A |
| Rural land market | No section in the firm's land finals so far | Don't add an empty heading. | — |
| Planning refs from answers or old finals | Council register, search by address | C6: the answer (copied from the final) gave a ref that the register shows at another property. Check each ref; use the register entry and flag. | A |
| Motorway junctions | Free router to each junction within about 3 miles | C6 named only one motorway; the final led with the other. | B |

## Added from C7 grading
| Need | Source | How / notes | Rel. |
|---|---|---|---|
| MAGIC land designations | https://magic.defra.gov.uk/ map (browser, read only); same layers on the Defra Data Services Platform (environment.data.gov.uk) as free ArcGIS/OGC services | Point/polygon query on farmstead and each field: water-quality priority areas / Catchment Sensitive Farming, climate change vulnerability, SSSI impact risk zones, agri-environment agreements. The firm lists each designation hit. | A |
| Planning register by name | Idox simple search by property name as well as postcode | C7: the name search found an old application at the address that the postcode search, the answer and the final missed. Open the details tab and check the address. | A |
| Business rates (rural) | VOA find-business-rates (browser, read only) | Read before writing Taxation Outgoings; if unread, drop VOA from Investigations and say so on the handover sheet. | A |
| Market outlook for a retrospective date | BoE MPS, RICS survey, HMRC transactions archives | Pick the last release at or before the valuation date, not the cutoff. | A |

## Added from C8 grading
| Need | Source | How / notes | Rel. |
|---|---|---|---|
| Council register behind a disclaimer page (Idox) | Some council Idox registers | The script got an SSL error; the browser stopped at a disclaimer. Clicking "accept" on a public register's terms is not a sign-up or data form, but this workflow forbids form submission: if unsure, do not click. Fallback: planning.data `planning-application` dataset, council weekly lists, or a search engine for "<ref> <council>". If all fail, list the answer's refs, mark register not read on the handover sheet, and never write "no other records found". | B |
| Rail services and journey times | Operator or National Rail journey planner (browser, read only); Wikipedia station page for the line and destinations | Give destinations and approximate times; firm cites both. | B |
| Business rates multipliers | gov.uk policy paper "Effects of the business rates RHL multipliers and high-value multiplier", Table 2.A | Read for the rating year at the valuation date. | A |
| Domestic MEES 2030 | gov.uk consultation outcome "Improving the energy performance of privately rented homes: 2025 update" (Jan 2026) | EPC C from 1 Oct 2030 confirmed. | A |
| Renters' Rights Act dates | gov.uk "Renters' Rights Act overview for tenants" and implementation roadmap | Tenancy reforms from 1 May 2026. | A |
