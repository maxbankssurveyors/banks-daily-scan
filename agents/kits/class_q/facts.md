# Class Q: facts the report needs

Cleaned 11 Dec 2026 by the kit finisher. Generic; no client data.
One row per fact: fact | source (best first) | fallback | who answers if no source. Questionnaire numbers point to questions.md (C = client, S = surveyor). What to write while a fact is missing: playbook.md "Failsafes".

Reliability as SOURCES.md: A quote it; B cross-check; C hint only, never the sole source.

## People and title
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Applicant name(s) | Instruction / advice letter / signed terms (A) | Title proprietors as [check] only | Client (C1) |
| Registered owners, title no., charges (easements, pipelines, restrictions) | Title register in the job folder (A; never buy one) | Client's deeds | Client (C1, C8) / surveyor |
| Date a developer client acquired the buildings | Client; transfer in the job folder | HMLR INSPIRE polygon start date as a hint only (C) | Client (C14) |
| Tenancy, licence, grazing agreement; any termination in last year | Client (Q.1(e), (f)) | Registered leases on the title | Client (C4) |

## Site and location
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Site address and position | Job drawings, title plan, surveyor's marked plan (A) | Base map in job folder; never the postcode centroid | Surveyor |
| Site postcode | Client (post/bills); postcodes.io reverse lookup at the building point (B) | Register address postcode as [check] only; it can be a neighbour's | Client (C16) |
| Grid reference | Point on the building from drawings or base map | Leave blank | Surveyor |
| Access road name, classification, number | OS Open Roads (B); OSM `ref` (C) | Name only + [check] | Surveyor (S7) |
| Access adopted status, visibility splays | Surveyor's site measure; county adopted-roads map | [check] | Surveyor (S7) |
| Positions and bearings (barn vs farmhouse, side of lane) | Block / site plan | Leave out | Surveyor |
| Council postal address (short letter form) | Council website contact page | [check] | Drafter |

## Designations and constraints (Q.1(k)-(n), Q.2)
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Safety hazard area (HSE pipeline or installation zone) | Title charges (pipeline deed of grant); delegated reports on nearby sites naming an HSE buffer/consultation zone; local plan policies map | Presume barred if a pipeline is on the title; surveyor confirms with the council | Surveyor (S5) |
| Military explosives storage area | gov.uk MOD safeguarding map for the council (B, still untested: not read in C5 or C6) | "none shown, read <date>" + [check]; ask council | Surveyor (S19) |
| SSSI, SSSI impact zone | MAGIC; planning.data.gov.uk (B) | Council | Surveyor |
| Article 2(3) land (conservation area, National Landscape, National Park, WHS) | planning.data.gov.uk; MAGIC | Council | Surveyor |
| Listed building / scheduled monument | Historic England NHLE (A) | Council conservation officer | Surveyor |
| Flood zone | EA Flood Map for Planning at the building, as at the cutoff | planning.data.gov.uk flood-risk-zone | Surveyor |
| Surface-water risk band | check-long-term-flood-risk.service.gov.uk at the building (current map only; changed 2025) | State current band + date read + [check — as at submission] | Surveyor |
| Conditions on the barn's own permission | Decision notice and officer report on the council register (A); the report often says why a use condition was imposed | Client copies | Surveyor / client (C10, S21) |
| Existing upper floor / mezzanine: date, lawfulness, headroom, stair | Approved plans of the barn's permission (register); surveyor's measure | [check]; SCHEME-DETERMINING flag | Surveyor (S20) |
| Planning history (site and neighbours) | Council register: notices, officer reports, consultee replies (A) | Weekly lists; client copies; surveyor search | Surveyor / client (C10) |
| Earlier refusal reasons and figures | Old decision notice and officer report; old drawings labelled by year | Never as current figures | Surveyor (S14) |
| Part 6 A(a)/B(a) works in last 10 years | Council register (prior notifications) | Client | Client (C5) |
| Pre-application advice sought | Job file / client | Ask | Surveyor (S11) |
| CIL liability | Council CIL page / charging schedule | [check] | Surveyor |
| NPPF version for W(10)(b) | GPDO article 2(1) as at submission (legislation.gov.uk point-in-time) | [check] | Drafter |

## Agricultural use (Q.1(a)/(b), EAU)
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| EAU on or before 20 Mar 2013 / 10 years | Client declaration; older officer reports describing the farm ("no existing business", "undeveloped field" = red flag) | Earlier planning files; INSPIRE polygon date as a hint only | Client (C2, C3, C17) |
| Use of each building and each part on 24 Jul 2023 (farm store vs leisure stables, kennels, livery) | Client declaration; dated photos; historic aerial imagery before 24 Jul 2023 | [check]; flag Q.1(a) risk | Client (C3, C11); surveyor picks the limb (S16) |
| Any non-agricultural use since leaving the unit (Q.1(b)(iii)) | Client; former farmer's statement | [check] | Client (C14, C15) |
| Leases or licences of land or yard to other businesses | Client; register | [check] | Client (C12) |
| Enterprise, stock, holding size | Client | Client record hint only (C) | Client (C2) |

## Scheme (surveyor only)
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Surveyor's intended scheme (Q(b), dwelling count, fallback plan) | Advice letter / fee quote / instruction notes | [surveyor to decide]; never a kit default | Surveyor |
| Number of buildings in the scheme | Surveyor's existing site plan | Survey labels as [check] only | Surveyor (S1) |
| Number of dwellings, GIA each, total GIA vs 1,000 m² | Proposed floor plans (internal areas, all floors, incl. extensions) | Blank. Never an advice-letter estimate or footprint total | Surveyor (S2, S13, S18) |
| Footprint and curtilage per building | Proposed site plan | Blank table | Surveyor (S3) |
| Q(b) extension used or not; Q.1(i) limits; hard-surface date | Surveyor's scheme | Blank line in sections 1, 5, 6, 10 | Surveyor (S4) |
| Rooms, space standard, glazing per habitable room | Proposed floor plans and elevations | Blank table | Surveyor (S2) |
| Existing floor space (GIA) per building and which dwelling it becomes (pre-May-2024 law: existing floor space to larger dwellings max 465 m²) | Surveyor's measured survey / existing plans | Row open, [check] | Surveyor (S22) |
| Parking spaces per dwelling, turning | Proposed site plan | Blank | Surveyor (S7) |
| Materials now (roof, walls) | Surveyor's dated photos; earlier application form | [check] | Surveyor (S15) |
| Materials proposed (windows, doors, rainwater goods) | Surveyor | Blank | Surveyor (S10) |
| Response to each earlier refusal reason | Surveyor's proposed plans | Blank list + [surveyor to decide] | Surveyor (S14) |

## Condition, reports and services
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Structural condition | Surveyor's inspection or engineer's report per building | Photo description only | Surveyor (S6) |
| Structural report conclusions | Engineer's report | Blank line | Surveyor / consultant |
| Contamination history (fuel, chemicals, asbestos, burial pits) | Client; Phase 1 desk study | [check] | Client (C9) / consultant |
| Bats, birds, newts | PEA / PRA; past consultee letters on the register | [check] | Consultant (S8) |
| Historic building recording likely | County archaeology replies on nearby barn conversions | Note as a likely condition | Surveyor (S8) |
| Nearby livestock, slurry, silage | Base map, photos, register | [surveyor to decide] | Surveyor / client (C6, S9) |
| Services (water, power, foul drainage) | Client; earlier application form | [check] | Client (C7) / surveyor (S10) |
| Photograph date | Surveyor / file metadata | [check] | Surveyor (S12) |
| Which photographs show the scheme buildings (appendix) | Surveyor | "Appendix 1 – Photographs [check — selection]" | Surveyor (S23) |
| Law in force (Class Q version) | Submission or cutoff date vs 21 May 2024; legislation.gov.uk point-in-time text | law.md section 11 for pre-May-2024 | Drafter |
| Fee | gov.uk schedule in force on the submission date | Form only, never the report | Surveyor |

## Added after C8
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| SSSI Impact Risk Zone at the point (does a new rural dwelling trigger NE consultation?) | Natural England Open Data "SSSI Impact Risk Zones (England)" (B); MAGIC | Nearest SSSI/SPA/Ramsar distance from planning.data.gov.uk + [check — IRZ not read] | Surveyor |
| Local plan recreational-disturbance policy (home owners' pack, contribution) near coastal SPA/Ramsar | Council local plan policies (A); officer reports on nearby new dwellings (B) | [check — local plan policy] in 9.0 | Surveyor |
| FRA recommendations (FFL m AOD, resilience, warning/evacuation) | Site-specific FRA (A); earlier FRA on the register for the same farm (B, label year) | "FRA recommendations: [S24]" | Surveyor (S24) |
| Earlier own-statements on building use (old applications, letters) | Council register: covering letters, forms, officer reports (A) | Ask client | Client (C18) |
| CIL status | Council CIL page (A) | sources_notes "CIL status by council" + [check — as at submission] | Surveyor |

## Added after C9
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Building operations per building (roof kept/replaced, new openings, walls, services, partial demolition) | Proposed elevations and floor plans (A); surveyor's brief | Fixed text 6.12 (works as shown on the drawings, within Q.1(i)); never an assumed list | Surveyor (S25) |
| Asbestos in roof or cladding; survey commissioned | Surveyor's site note; asbestos survey | Fixed text 6.13; "[check — asbestos survey: commission?]" in the internal appendix | Surveyor (S15, S25) / client (C9) |
| Addresses within the farm unit; Part 6 notifications under them | Client (C19); council register searched by lane and postcode, not only the farm address (A) | FATAL flag on any Part 6 match until resolved | Client (C5, C19) |
| Resulting floor space per dwelling and total for larger dwellings (pre-May-2024 (ba), (d)(i)) | Proposed floor plans, all floors incl. new first floor (A) | Row (d): "Complies: the larger dwellinghouses together have ___ m² [S26]" | Surveyor (S26) |
