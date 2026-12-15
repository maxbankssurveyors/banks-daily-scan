# Expert witness report: data-source notes

Additions and corrections to SOURCES.md for this report type. Generic only.

| Need | Source | Notes (from blind test C1) |
|---|---|---|
| CPR 35 / PD35 text | justice.gov.uk procedure rules pages | Readable without login. Part 35 page dated 31.05.2021; PD35 dated 01.10.2023. Quote PD35 3.3 verbatim. |
| RICS PS expert witnesses | rics.org | Behind login. Cite title and edition by report date (5th from 30.11.2026); wording `[surveyor to confirm]`. A public copy saved in a job folder after the cutoff must not be used in a blind test. |
| Title facts | HMLR official copies supplied by the solicitor | Primary source for proprietors and dates. Never buy titles. Prefer over dates in letters or other experts' reports. |
| Neighbour's planning history | LPA public planning register | Free, but the search page usually needs a browser. Was the missed fact in C1 (application and decision for the works said to cause the harm). If no browser: `[check — planning register not searched]` and ask the surveyor. Other expert reports often quote the ref: use them only once supplied. |
| Scheme agreements on the land | MAGIC map (magic.defra.gov.uk) | Free, no login. Final report used it to state whether scheme payments could be affected. |
| Regional rainfall for the loss period | UKCEH/BGS Hydrological Summary (nora.nerc.ac.uk); EA weekly rainfall and river flow summaries (GOV.UK) | Free. Regional, not at the farm; EA weekly figures are provisional. Respect the cutoff. |
| Parish / ward / LPA from postcode | postcodes.io; planning.data.gov.uk | Works, but not used in the final; only for locating the LPA. |
| ALC, flood zone | planning.data.gov.uk | Not relevant to a crop-loss report; do not include unless an issue needs it. |
| Small sewage discharge rules | GOV.UK general binding rules | Compliance is outside a land surveyor's expertise in a loss report. Do not include. |
| Farm benchmark costs and yields | Pocketbook (paid book) | Surveyor supplies extracts. Never drafted; opinion data. |
| Company details of a party | Companies House (free) | Confirms name and number. |

## Added after C2
| Need | Source | Notes |
|---|---|---|
| Planning history of the holding | LPA public register (Fylde: pa.fylde.gov.uk) | Timed out to scripts in C2. Use the browser; if impossible, mark the planning section `[check — not searched]` and treat as an open fatal risk. Search by address and by neighbouring addresses; list every app with outcome. |
| Land area by parcel | HMLR INSPIRE Index Polygons (free OGL download) and supplied title plans | Gives registered freehold polygons. Do not use applicant planning statements (they include rented land). |
| Statutory designations, schemes | MAGIC (magic.defra.gov.uk) | Firm valuation template quotes CS Water Quality priority areas, SSSI Impact Risk Zones, agri-env schemes. Respect the cutoff (layers are current). |
| Flood zone | EA Flood Map for Planning (free) | Firm template states the zone and annual probability. |
| Radon | UKradon map (free postcode check) | Firm template states the % band. |
| Council tax band | VOA "Find your council tax band" (GOV.UK, free) | Missed in C2 though free. |
| EPC | find-energy-certificate.service.gov.uk | Worked in C2; floor area used where the house was not accessed. |
| Photos as evidence | Inspection photos with EXIF dates | Good for date and what exists; not for weather or ground condition. |

## Added after C4 (answers-in rerun)
| Need | Source | Notes |
|---|---|---|
| Neighbour's planning history (Preston) | selfservice.preston.gov.uk | `council_register` returns `unavailable (not_idox)` for Preston. Search by hand in a browser; weekly lists at preston.gov.uk as fallback. Until searched: `[check — planning register not searched]`. |
| Planning applications by point | planning.data.gov.uk `planning-application` dataset | Holds 0 records nationally (Dec 2026). Not a fallback. |
| Surface water screen | EA RoFSW via `surface_water` | Current release only, not cutoff-dated. Handover only in a Variant A loss report. |
| Silage unit conversion | Pocketbook forage schedule | The fresh-to-preserved ratio is in the same schedule as the cost per preserved tonne; surveyor supplies the extract. |

## Added after C5 (Variant B answers-in rerun)
| Need | Source | Notes |
|---|---|---|
| Dwelling built form | EPC register (find-energy-certificate.service.gov.uk) | Certificate shows property type and built form (e.g. semi-detached) even when expired. Use it before writing the dwelling type. |
| MAGIC designations and schemes | MAGIC map; layers are also published as free open data (Natural England Open Data Geoportal: SSSI Impact Risk Zones; Defra Data Services Platform: CS Water Quality priority areas, NVZ) | C5 drafter had no tool and left `[check]` (3 fails). Build a point/polygon query tool over the open layers, or send Admin question 3. Layers are current: say so, and respect the cutoff. |
| Radon band | UKradon free interactive map (1 km grid band) | The individual address report is paid: never buy. Free map gives the band the firm template quotes ("less than 1%"). Otherwise Admin question 2. |
| Council tax band | VOA "Check your council tax band" (GOV.UK) | Free public lookup. If the drafter cannot use it, Admin question 1. Missed in C2 and C5. |
| Site point | Planning location plan OS grid | `locate_site` gave the postcode centroid on the wrong side of a trunk road in C5; reading the grid off a supplied location plan worked. |
| Fylde planning register | `council_register` fylde | Connection reset again in C5. Planning history came from the answers. |
