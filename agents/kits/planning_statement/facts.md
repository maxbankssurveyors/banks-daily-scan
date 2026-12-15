# Planning statement: facts

Every fact the statement needs: source, fallback, who answers if no source. No client data.
"Who answers" = who fills the gap when no source has it (client questionnaire, surveyor questionnaire, or "—" where a public source always exists).
Respect the cutoff: only documents, register entries and data dated before it. Record every read with its date.

## Source order
- **Resubmission:** (1) firm's previous statement, PDF and docx; (2) appeal decision(s) and officer report; (3) third-party reports (needs assessment, DBA, BNG); (4) public data.
- **Retrospective:** (1) council enforcement emails; (2) occupation agreements; (3) drawings made for the application; (4) precedent decision notice and officer report; (5) public data.
- **Small works:** (1) latest council decision notice for the holding; (2) firm's last statement for the holding; (3) grant agreement and CSF approval (never caps or values); (4) advisory reports in any of the client's job folders; (5) public data measured from the works.

## Core facts (every frame)

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Frame (new, resubmission, retrospective, small works) | job instruction, emails | — | surveyor |
| Site name and spelling | latest council decision notice, RPA/council letters | firm's last statement (flag differences); OS | surveyor |
| Site position / grid ref (E/N) | drawings, previous statement, application form | HMLR INSPIRE polygon via planning.data; OS | surveyor (marked plan) |
| Applicant name and form ("the Applicants" for a partnership) | grant agreement parties, last decision notice, form | — | surveyor |
| Council (LPA) | postcodes.io, decision notices | — | — |
| Development description | application form, drawings | — | surveyor |
| Dimensions, GEA, eaves, ridge, materials, cladding | drawings (these win), form | previous statement — never photos | surveyor |
| Red-line area (ha) | location plan | — | surveyor |
| Drawing numbers and revisions | drawings | — | surveyor |
| Holding size owned / rented (ha and acres) | firm's previous statement | needs assessment, landholding plan | client |
| Stock numbers by type | firm's latest statement (`[check: client]`) | grant/CSF forms, needs assessment | client |
| Uses of the building / structure | previous statement | needs assessment | client |
| Planning history (site) | officer report "relevant site history" | council register; PINS portal | — |
| Pre-app requests or reports on the site | job folders, emails | — | surveyor |
| Nearby dismissed appeals and refusals (2 years) | PINS portal; council register (parish, same road) | — | surveyor if search fails |
| Same-type precedent (5 years, this LPA and neighbours) | council registers (description keywords) | — | surveyor if search fails |
| Development plan policies, full text | adopted Local Plan PDF; Policies Map | officer report policy list | — |
| NPPF edition and numbering at the cutoff | GOV.UK NPPF and its history | cite by topic + flag | — |
| Countryside / Green Belt / settlement designation | Local Plan Policies Map; planning.data green-belt | officer report | — |
| Flood zone of each element (measured) | planning.data flood-risk-zone polygons, measured from the watercourse; EA Flood Map for Planning (dated) | previous statement | — |
| Long-term flood risk (all sources) | GOV.UK check-long-term-flood-risk (dated) | omit + flag | — |
| ALC grade (3a/3b) | NE post-1988 detailed survey (MAGIC / open data) | provisional ALC, flagged; firm's earlier wording on a resubmission | surveyor |
| Listed buildings and scheduled monuments, distance from the works | Historic England NHLE | planning.data | — |
| Conservation area, battlefield, park and garden | planning.data; Historic England | officer report | — |
| Nearest third-party dwellings: street, direction, distance | OS base / site plan, measured from the works | OSM buildings (flag) | surveyor |
| Nearest public right of way and distance | council definitive map | OSM footpaths (flag) | — |
| Woodland, priority habitat, TPO | NE Priority Habitat Inventory; council TPO map; planning.data ancient-woodland | — | — |
| Watercourse, distance, river and catchment | OS map; EA Catchment Data Explorer | OSM waterways | — |
| Soils (permeability) | Cranfield Soilscapes | BGS | — |
| NVZ | Defra/EA NVZ map (MAGIC) | — | — |
| Coal mining risk area (date checked) | Coal Authority interactive map | planning.data coal layer | — |
| Surface / roof water disposal | previous statement PDF panel; form; drawings | — | client |
| Highways: access, movements, visibility | previous statement; consultee conclusion | — | client (movements) |
| BNG: metric date and scope, or exemption ground | BNG report; red-line area; s73A status | — | surveyor |
| Condition offer list and strategy | precedent decision notice (model) | — | surveyor (never drafted as agreed) |
| LPA validation-checklist annexes | council local validation list | — | surveyor |

## Resubmission facts

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Which reference this resubmits | application form, emails | — | surveyor |
| Parallel or companion application | previous statement, emails | — | surveyor |
| Appeal outcome, reasons, paragraph numbers | every decision letter on the PINS case page | PINS portal (outcome only) | surveyor |
| What the Inspector accepted (quotes) | decision letter | — | — |
| Answer to the dismissal reason (specialist report lines) | specialist report (DBA etc.) | — | surveyor (strategy) |
| Business-risk narrative | previous statement | — | client |
| s70A risk (within 2 years of a dismissed appeal) | decision date | — | surveyor |

## Retrospective facts

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Enforcement officer name, role, inspection month, concern | council email chain | — | surveyor |
| Elements, and one application or several | officer's advice, emails | — | surveyor |
| Freehold title number | HMLR free search (number only, never the £7 register) | sale particulars, completion emails | client |
| Area of each use and site (m², ha, acres) | block / location plan | occupation agreement plan (flag) | surveyor |
| Surface type, level, drainage | client | — | client |
| Vehicle arrival (driven or transporter), movements, security | client | — | client |
| Operator, customers, hours, staff of a building use | client, licence | — | client |
| Ancillary or separate; use class | — | — | surveyor |
| Wash-water disposal | client | GPP 13 scheme as an offer | client + surveyor |
| Occupier's premises and distance (locational need) | occupation agreement; OS / OSM measure | — | client |
| Precedent: area, distance to business, access, trips, highway response, conditions | precedent decision notice and officer report | — | — |

## Small agricultural works facts

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Grant item, agreement number, start date, CSF approval date | grant agreement, CSF approval | — | surveyor |
| What the store holds; what drains to it | — | — | client |
| Age of the existing structure (lawful status) | earlier statements, dated photos, aerial imagery before the cutoff | — | client |
| Complaints about odour or flies | — | — | client |
| Emptying and spreading routine | — | — | client |
| Average annual rainfall | Met Office 1991–2020 averages (nearest station) | — | — |
| Roof area, bays, open sides | drawings | — | surveyor |
| Roof water route and outfall | client, drawings | — | client |
| Last approved building on the holding (height, materials) | firm's last statement, decision notice | — | — |
| Advisory reports recommending the works | client's other job folders | — | client |
| Part 6 reason for full permission (limit and measured distance) | GPDO Sch 2 Part 6 (law.md); measured distance | — | surveyor |

## Engineering operations facts (pond infill, land raising, yard extension; learnt C4)

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Area of the feature filled (ha) | BNG metric baseline; topo survey | PEA habitat table (flag the difference) | surveyor |
| Existing water/ground level vs adjoining yard level (m AOD) | topo survey | — | surveyor |
| Inlet, outlet, culverts, link to ditch; flood storage role | drainage engineer's statement (quote it) | — | surveyor if reports conflict (handover) |
| Fill source, volume, tonnage, loads, filling period, hours | — | — | client (C25) |
| Finished surface and levels | drawings | BNG post-development plan (flag) | surveyor |
| Why full permission, not Part 6 | GPDO Part 6 limits; fill source | — | surveyor (S27) |
| Red-line area; created BNG habitat inside or outside | location plan; BNG plans | — | surveyor (S28) |
| Visibility from public viewpoints; screening | site visit | — | surveyor (S29) |
| GCN / amphibian survey result and date | eDNA report | PEA | — |
| Adjoining uses (caravan storage, commercial yards) | council register; OS / OSM | — | — |
| Coal risk area | Coal Authority map | planning.data coal layers; CMRA quote on file (hint only) | surveyor |
| Waste exemption or permit for imported fill | EA register; client | — | surveyor |

## Caravan annex facts (mobile home kept as an annex; learnt C5)

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Unit size (length, width), GEA | drawings; maker's plan | — | client (C28) / surveyor (S4) |
| Internal floor-to-ceiling height (3.05 m limit) | drawings; maker's plan | — | client (C29) |
| Cladding, roof, colour | drawings; maker's brochure | never photos | client (C28) |
| Two sections, assembled on site, movable | maker's or delivery details | — | client (C15) |
| Position in the garden, distance from the main dwelling | site plan | title plan scaled (flag) | surveyor |
| Visibility from road or footpath; screening | site visit | — | client (C30) / surveyor (S29) |
| Owner on the application date (certificate A or B) | title register; completed transfer | answers C3 / C31 | surveyor (S33) |
| Occupation terms (rent, lease, separate plot) | client; family documents (handover only) | — | client (C32) |
| Nearby same-type decision (static caravan certificate or annex permission) | council register; aggregator sites when the register is down | — | surveyor (S6) |
| Site history name used by the council | council decision notices | title register name | surveyor (S2) |

## New agricultural building facts (learnt C6)

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Ventilation and cladding of livestock bays | drawings; specification answer | never assume space boarding | client (C33) |
| Reason for eaves height | client; machinery used | — | client (C34) |
| Existing housing space vs stock housed at peak | client; earlier statements | — | client (C35) |
| Part 6 exclusions (A.1(h) 25 m classified road, A.1(i) 400 m protected building) | OS Open Roads road class; measured distance from the building outline | OSM highway tags (flag) | surveyor (S36) |
| Emerging local plan stage and weight | council local plan page / LDS dated before the cutoff | — | surveyor (S37) |
| Grid reference when not given | OS/OSM building outline plus siting answer | postcode centroid only as a cross-check | surveyor (S2) |
| Rainfall over the midden (m³ a year) | Met Office 1991–2020 station averages (station named) x midden roof area | none: if the Met Office page fails, leave the figure out of the body and flag it; never a model or reanalysis value (C8) | drafter (arithmetic shown in internal appendix) |
| Roof or cover size and build (length, width, bays, centres, GEA, frame, sheets, rooflights, walls, gutters) | drawings; client | cross-refer the drawing, flag | client (C38) |
| Local Policies Map designations the site is not in (safeguarded land, landscape areas) | adopted Policies Map | — | drafter; one "not within" line each |

## Retrospective agricultural building facts (learnt C7)

| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Welfare risks of the stock stage housed | client; vet or advisor note | generic five freedoms only (flag) | client (C36) |
| Building replaced (size, use, date removed) | client; earlier aerial imagery before the cutoff; register | — | client (C37) |
| Surfacing under and around the building | client; drawings | silence if unknown | client (C14) |
| Build start and completion dates | application form; client | — | client; handover only (DON'T 7) |
| Sister application on the holding | firm's job list; surveyor | — | surveyor (S38) |
| Red-line area consistency across the form (site area vs BNG section) | application form | — | surveyor; handover only |

