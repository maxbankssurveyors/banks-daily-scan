# facts — Part 6 agricultural prior approval

Every fact the statement needs: source, fallback, who answers if no source. Reliability: A official at the site point; B official but coarse; C indicative. Codes refer to questions.md. Cleaned 2026-12-11.

## All variants
| Fact | Source (reliability) | Fallback | Who answers |
|---|---|---|---|
| Variant (building full / short form, track) | Inputs: drawings, client email | Draft short form, flag | Surveyor S0 |
| Applicant legal name, type, company no., registered office | Client; Companies House once named (A) | `[check — applicant legal name/entity]`; never the contact name | Client C1 |
| Tenure (freehold owner and occupier / tenant; owned + rented) | Client; title / tenancy in inputs (A) | `[check — client]` | Client C2 |
| Site point (grid reference) | Site plan, marked map, title plan (A) | All location facts `[check — site not located]` | Surveyor S1 / Client C3 |
| Unit area; each block; any parcel under 1 ha | Landholding plan / client (A); RPA land parcels (B) | `____ ha [check]` | Client C4 |
| Total holding now (owned + all rented, ha and acres) | Client (A) | Never sum stale report figures | Client C18 |
| Trade or business use | Client: accounts, invoices, grant letters (A) | `[check — client]` | Client C5; surveyor confirms |
| Land use, cropping per block, cuts a year, livestock or none | Client (A); grant land-cover summary cross-check (B) | `[check — client]` | Client C7, C17, C18 |
| What the building stores; sold off or used on farm | Client (A) | Need case headings only | Client C17 (ask first) |
| Need calculation inputs (yields, bales, bale weight) | Client yields (A); AHDB, Defra AUK (A/B); hay 6–8 t/ha (C) | Benchmarks labelled illustrative | Client C7; Surveyor S8 |
| Current storage and what goes wrong | Client | `[check — client]` | Client C19 |
| Existing buildings; Class Q/R/S in last 10 years | Client; council register (A) | `[check]` | Client C10 + register |
| Buildings/works in last 2 years within 90 m (any permission) and area (A.1(e) aggregate) | Register decisions + client build dates + emails (A) | `[check — recent buildings]` | Client C20; Surveyor S13 |
| Dimensions (L, W, bays, eaves, ridge, pitch, GEA); materials, colours, doors, open sides, floor, roof water | Drawings (A) | `____ [check — drawings]`; never invent | Surveyor / Client C12, C15 |
| Hardstanding / apron extent | Site plan (A) | `[check]` | Surveyor; Client C13 |
| Road legal classification and USRN; m to metalled part; nearest A/B road | FindMyStreet gazetteer (A); OS Open Roads (A). **Not OSM** | `[check — road class]` | Surveyor S2 |
| Access: existing gate, altered or not | Client; site plan | `[check]` | Client C14 |
| Nearest art 2(1) aerodrome and km to boundary | CAA licensed list / UK AIP (A); OSM polygon geometry (C) | `[check]`; private strips excluded | Surveyor S14 |
| ALC grade of the land the argument relies on | MAGIC at the plotted point; firm documents (B); planning.data provisional (B) | `[check — ALC]`; not a basis for need | Surveyor S15 |
| Planning history of the farm (incl. withdrawn, refused, appeals) | Council register by address and map; PINS appeals (A) | `[check — register]` | Surveyor S17 |
| Earlier council decision cutting/refusing a building on "reasonably necessary" | Register: officer reports (A) | `[check]` | Surveyor S12 |
| European sites within ~10 km, distances; functionally linked land | planning.data SPA/SAC/Ramsar bbox; MAGIC (A) | Paragraph always; conclusion `[surveyor to decide]` if linked land possible | Surveyor S16 |
| Visual-amenity / siting sentence (short form conclusion too) | Surveyor (A) | `[surveyor to decide]` | Surveyor S9 |
| Need form: calculation or narrative | Surveyor (A) | Narrative only, flag | Surveyor S8 |
| Appendix list (landholding plan exists?); title wording | Surveyor | Kit default, flag | Surveyor S0 |
| Agri-environment actions (e.g. SFI cover crops) | Client (A) | Omit | Client C18 |
| Signatory and author paragraph wording | Surveyor | Default Luke Banks, flag | Surveyor S10 |
| Closing ask wording | Surveyor | Variant default, flag | Surveyor S0 |
| GPDO text, PPG IDs | legislation.gov.uk point-in-time; gov.uk PPG page (A) | Quote; ID `[check]` | — |
| NPPF version and policy codes | gov.uk NPPF page at submission (A) | `[check — NPPF version]` | Surveyor S11 |
| Fee | Fee table in force at submission (A) | `£____ [check]` | Surveyor S11 |

## Full form only (siting, design, other matters)
| Fact | Source (reliability) | Fallback | Who answers |
|---|---|---|---|
| Countryside / Green Belt / local gap / Area of Separation | Council Policies Map (A); planning.data lacks local-only layers | `[check — Policies Map]` | Surveyor S5 |
| Landscape character area and descriptors | County landscape character assessment (A) | `[check]` | Surveyor |
| Nearest dwelling not in the unit (m); context buildings (m) | OS map / site visit | `[check]` | Surveyor S4 |
| Flood zone and surface water risk; site under 1 ha | EA Flood Map for Planning; EA long-term flood risk (A) | `[check]` | Surveyor S6 |
| GCN zone; ponds within 250 m | Natural England GCN DLL layers / MAGIC (A); OS/aerial for ponds | `[check]` | Surveyor S7 |
| Nearest listed building and distance; scheduled monument | NHLE from the site point (A) | `[check]` | — |
| Conservation area, TPO, Article 4 | planning.data + council (empty result is not proof) | `[check]` | Surveyor |
| Comparable local decisions and officer wording | Council register (A) | Omit, flag | Surveyor S9 |
| Hedges, trees, ponds affected; external lighting | Client | `[check]` | Client C16 |

## Track only (Class A(b))
| Fact | Source (reliability) | Fallback | Who answers |
|---|---|---|---|
| Route start, end, length, width, area, deviations and why, offsets | Site plan (A) | `____ [check — site plan]`; not grant schedules | Surveyor T-S1 / Client T-C1, T-C2 |
| Existing farm track length and access point | OS map / aerial dated before cutoff (B) | `[check]` | Surveyor |
| Soil type (peat / mineral) and RP4 spec | Land name, Soilscapes viewer (B), client | `[surveyor to decide]` | Surveyor T-S2; Client T-C5 |
| Ground level (m AOD) | OS spot heights / EA LIDAR (B) | `[check]` | Surveyor T-S5 |
| Gates; ditch crossing, culvert, outfall | Client | `[check]` | Client T-C7 |
| Track users and frequency | Client | `[check]` | Client T-C3 |
| Capital grant agreement number and dates (live) | RPA "agreement is now live" email (A) | `[check]` | Client T-C8 |
| Stock numbers and trend | Client (A) | Not from older reports | Client T-C9 |
| Parallel applications | Client / surveyor | `[check]` | Client T-C10 |
| Flood zone along route and at drains | EA Flood Map for Planning (A) | `[check]` | Surveyor |

## Produce store (short form) extras
| Fact | Source (reliability) | Fallback | Who answers |
|---|---|---|---|
| Grain yields (winter/spring) | Defra "Agriculture in the United Kingdom", crops chapter, latest before cutoff (A) | `[check]` | Surveyor confirms |
| Straw:grain ratio, bale weights | Rule of thumb 0.4–0.5 (C); client bale weights | Say "rule of thumb" | Client C7 |
| Hay yield | 6–8 t/ha/yr two-cut meadow benchmark (C) | Label indicative | Client yields preferred |
| Existing structure: height, cubic content, build date, earlier PD alterations (works to an existing structure) | Client; photos; drawings (A) | `[check — existing height]`; still state "exceeds the height of the existing walls" if the drawings show it | Client C23 |
| Reason for eaves/ridge height (machinery clearance) | Client; surveyor (A) | `[check — what sets the eaves height]`; never claim it matches neighbours without heights | Client C22 |
| CPH / SBI as business evidence | Client (A) | Leave out unless S0 says include (building only; never in a track) | Client C5; Surveyor S0 |
| Track surface type (hardcore / sleepers) and whether to state the RP4 spec (C6) | Client T-C5; surveyor T-S2 (A). Grant item name is not proof | "materials commonly and widely used on farms" in body; question in handover | Client T-C5; Surveyor T-S2 |
