# sources_notes — Part 6 agricultural prior approval

Corrections and additions to SOURCES.md from blind tests. Generic; no client data.

| Need | Source | Note | Grade |
|---|---|---|---|
| Road legal classification (A/B/C/unclassified) and USRN | Highway authority street gazetteer via FindMyStreet (`https://www.findmystreet.co.uk`, free; not yet script-tested); OS Open Roads (free download, field `roadClassification`, "Classified Unnumbered" = C road; not yet tested) | **OSM `highway=unclassified` is wrong for this**: C roads are often tagged unclassified in OSM (C1). Record the USRN. | A (gazetteer) |
| Aerodrome distance for A.1(f) | OSM Overpass `way[aeroway=aerodrome]` polygon (boundary); measure from the building point to the nearest edge | Runway geometry overstates risk. Indicative; surveyor confirms on OS map. | C |
| NPPF version | `https://www.gov.uk/government/publications/national-planning-policy-framework--2` — follow the redirect (`curl -L`), read "Updates to this page" | Tested 10/12/2026: first published 17 Aug 2026; updated 29 Sep 2026. The gov.uk content API returned empty details for this page. | A |
| Local-only designations (Area of Separation, local gaps, landscape areas) | Council Policies Map | Not on planning.data.gov.uk. An empty planning.data result is not proof of no constraint. | A |
| Landscape character | County landscape character assessment PDF | Quote the character area descriptors. | A |
| Great Crested Newt zones | Natural England GCN District Level Licensing layers (MAGIC / Natural England Open Data ArcGIS) | Not yet script-tested. | A |
| Surface water flood risk | EA "Check long term flood risk" / Risk of Flooding from Surface Water layer | Rivers/sea flood zone alone is not enough. | A |
| Hay yield benchmark | AHDB "Ensuring silage supply meets demand" | First cut about 5 t DM/ha; second about 80%. Illustrative. | B |
| Fertiliser storage | HSE INDG230 | Cite when fertiliser is stored. | A |
| Applicant entity | Companies House free search (`https://find-and-update.company-information.service.gov.uk`) | Only after the client names the entity; never guess. | A |
| Council planning register | Some council registers time out to scripts and refuse in the browser pane | Fallback: surveyor search, or Claude in Chrome. Mark `[check]`. | — |
| PPG prior approval IDs | `https://www.gov.uk/guidance/when-is-permission-required` (curl, strip HTML, find the sentence, read the next "Reference ID") | Tested 11/12/2026: 13-026 (cannot consider other matters), 13-028 (light-touch), 13-022 (other regimes), 13-115 (farm tracks, no size limit). 13-114 revised 02/12/2026. | A |
| GPDO Part 6 text | `https://www.legislation.gov.uk/uksi/2015/596/schedule/2/part/6/data.xml` | Tested 11/12/2026: returns the Part as XML; strip tags and search. The crossheading URL returned an HTML page instead. Use point-in-time for the cutoff. | A |
| European sites (SPA, SAC, Ramsar) distances for reg 75 screening | planning.data datasets `special-protection-area`, `special-area-of-conservation`, `ramsar` (bbox query around the site, then nearest-edge distance); MAGIC to confirm | A point query only finds sites the route is **inside**. Use a ~10 km bbox. Not yet script-tested. | A |
| ALC grade | planning.data `agricultural-land-classification` | C2: returned Grade 1 at the drafter's and grader's points; the signed report said Grade 3. Unresolved. Treat as Grade B; confirm on MAGIC at the plotted route. | B |
| Soil type (peat) for RP4 spec choice | Cranfield Soilscapes viewer (free, `https://www.landis.org.uk/soilscapes/`) | Not yet tested. Fallback: land name (moss/fen), client. | B |
| Ground level m AOD | EA LIDAR composite DTM (free, Defra Data Services Platform) or OS spot heights | Not yet tested. Fallback: surveyor. | B |
| Capital grant status | Inputs: RPA "agreement is now live" email (agreement number, start and end dates) | Read all grant emails before the cutoff, newest first. | A |
| Council planning history incl. appeals | Council register by address and by map; Planning Inspectorate appeals casework portal (free) | Keyword-only search misses withdrawn and refused entries. | A |
| Aerodrome for A.1(f) (C3) | CAA list of licensed aerodromes / UK AIP (NATS AIS, free) to test the GPDO art 2(1) definition; OSM `aeroway=aerodrome` only for geometry | OSM lists private farm strips that are **not** aerodromes under art 2(1). Not yet script-tested. | A (CAA) / C (OSM) |
| Cereal yields for need calc (C3) | Defra "Agriculture in the United Kingdom" (gov.uk statistics), crops chapter; Defra cereal production survey | Use the latest year published before the cutoff. Straw:grain about 0.4-0.5 is a rule of thumb (say so). Not yet script-tested. | A |
| Hay yield (C3) | No official statistic; industry benchmark 6-8 t/ha/yr two-cut meadow | Label as indicative. | C |
| ALC grade (C3 update) | planning.data `agricultural-land-classification` | Again disagreed with firm documents (point read Grade 2; firm said Grade 3). Give the grade only for the land the argument relies on, from MAGIC / client documents, marked `[check]`. | B |
| Recent buildings for A.1(e) (C3) | Council register decisions (date) + emails to council/enforcement about build completion | Completion is often only in emails or discharge-of-condition / enforcement files. | A |
| Site point when no plan is on file (C4) | `locate_site` (OSM farmyard) | Gives the farmyard, not the building (medium confidence, a few hundred m from the postcode centroid). Every location check is then indicative; rerun at the building once drawn. | C |
| Road class at the frontage (C4) | `road_class` on OS Open Roads | Worked: returned `Classified Unnumbered` (C road). Distance needs the building footprint (`--polygon`). | A (class) |
| Dataset dates vs cutoff (C4) | `surface_water` (EA RoFSW) and planning.data `green-belt` | Both served versions dated after the cutoff. Say so; long-standing designations (Green Belt) are still usable with `[check]`. | B |
| Council register with cutoff filter (C4) | `council_register` (Idox, by postcode and address) | Worked for one council; filter by received date before the cutoff. Address search misses entries under field descriptions: add a map search. | A |
| Council register, non-Idox portals (C5) | `council_register` | Returned `unavailable / not_idox` for a non-Idox council; fallback gave Article 4 only. Planning history then rests on the surveyor (S17). Add a non-Idox adapter or use Claude in Chrome. | — |
| Site point with no plan and no farm geometry match (C5) | `locate_site` | Postcode centroid only (low). The drafter estimated the footprint from OSM buildings; every location check indicative, flagged in the handover. Rerun at the drawn footprint. | C |
| Supplier estimate photos (C5) | Inputs: steel-building supplier estimate | Can cover only part of the structure (fewer bays, lower eaves) than the final scheme. Use the drawings/answers; flag the mismatch in the handover. | B |
| GPDO significant alteration text (C5) | legislation.gov.uk Part 6 XML (as above) | Verified D.1(1) "significant extension/alteration" and A.2(3)-(4) on 11/12/2026. | A |
| Dated grant spec (C6) | gov.uk RPA capital item page (e.g. RP4) via web.archive.org snapshot dated before the cutoff | Worked; gives build-up options and the no-upgrade-of-manufactured-surface rule. Spec is a grant rule, not a planning fact: body only if the client confirms the option. | A |
| Distances for a track (C6) | `locate_site` farmyard point | Distances to heritage, woodland and road are from the yard point, not the route. Handover only; measure on the drawn route. | C |
