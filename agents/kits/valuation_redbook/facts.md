# Facts: RICS Red Book valuation report

Every fact the report needs: where to get it, the fallback, and who answers if no source has it. Question codes (C = client, S = surveyor) refer to questions.md. Variant letters (A–F) refer to playbook.md section 2. Never invent: missing = `[check]` + the failsafe in playbook.md section 10.

## Instruction and parties
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Client name and capacity | CoE cl.1, copied exactly (C6: not "The Executors" when the CoE says "The Estate of") | Instruction emails | Client (C1, C2) |
| Solar PV / battery / EV charger ownership | Photos (presence); client | Assume owned outright; solicitors to confirm in Other Matters | Client (C23) |
| Planning decision (granted/refused) | Council register; decision notice | "Decision not shown on the online register"; never "approved" | Surveyor |
| Executors' names (probate) | Solicitor instruction email | CoE | Solicitor |
| Deceased's name | Emails, CoE, solicitor letters | Title proprietors (suggest only, notes.md, [check]) | Solicitor (C1) |
| Trust name / trustees (F) | CoE; emails | — | Client |
| Purpose and label | CoE cl.2; firm style "Capital Taxation Purposes" for probate/IHT | Emails ("probate") | Surveyor |
| Other intended users | CoE | "None" | Surveyor |
| Borrower; capacity of instruction (loan security) | Emails; CoE; compare client with title proprietors | Flag the mismatch in Background | Client (C20) |
| Valuation date (date of death) | Solicitor/client email; CoE cl.3(d) | — (never inferred) | Client/solicitor (C19) |
| Second / retrospective date and reason (E) | CoE; inspection notes ("value in <year>"); emails | — | Client (C3); surveyor scope (S3) |
| Interest; whole or share | CoE cl.3(b); title; notes ("as a whole") | — | Surveyor (S4) |
| Date CoE signed | Signed back page; email saying a new CoE will be signed at inspection = inspection date | Back-page date | Surveyor (S2, S19) |
| Lots to value and lot areas (D) | CoE; instruction emails; planning red lines | Sale particulars; planning site plan (scaled) | Client (C11); surveyor (S13; paid mapping) |
| Transferee connected to the client (F) | Emails; CoE | — | Client (C16) |

## Inspection and description
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Inspection date | Booking email; notes | — | Surveyor (S1) |
| Weather; inaccessible areas; roof voids | Inspection notes | — (never photos) | Surveyor (S1, S14) |
| Age; extension history | Notes; title conveyance dates; planning register | Historic OS maps (NLS, free); EPC age band | Client (C7) |
| Construction; heating | Notes; photos (only when clear) | EPC | Surveyor (S7) |
| Room names and dimensions | Inspection notes | — | Surveyor (S6, S18) |
| Adopted GIA (IPMS 2) | Surveyor | Computed room sum in notes.md; EPC area for comparison | Surveyor (S5) |
| Buildings on plot: count, footprint, likely use | OSM footprints; aerial imagery before cutoff; business letterhead/email at the address | CoE description (often incomplete) | Surveyor (S20); client (C17) |
| Outbuilding use and permission | Photos; council register | — | Surveyor |
| Condition issues | Notes; photos | — | Surveyor (S8) |
| Services; mains gas | Notes; EPC main fuel | — | Client |
| Septic tank outfall (watercourse or soakaway) | Client | — | Client (C13) |
| Approved dwelling size | Approved floor plans (scaled) | Design and access statement | Surveyor (S17) |
| Land use, boundaries, drainage works (B) | Notes; client | Photos | Client |
| Overhead lines, poles, wayleaves (B) | Photos; notes; OS map | — | Surveyor/client (S15) |
| ALC grade (B) | planning.data `agricultural-land-classification`; MAGIC | — | — |
| Situation: distances, amenities, schools | OSM Overpass; Nominatim; NaPTAN; GIAS | Browser map by eye | Surveyor |
| Ward | postcodes.io `admin_ward` | Omit the ward clause | — |

## Title, tenure, statutory
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Proprietors, restrictions, covenants, charges | HMLR official copy in inputs | — (no paid titles) | Solicitor |
| Registered or unregistered | HMLR free map search (title number); INSPIRE polygon containing the dwelling | No polygon + no PPD sale since 1995: suspect unregistered [check] | Solicitor (C18) |
| Lot rights on a split (D) | Title; transfer; client | Appendix 3 assumption | Solicitor (C12) |
| Tenancies / occupation | Emails; client | Assume vacant possession [check] | Client (C5, C14) |
| Let dwelling status (C8) | Tenancy agreement; RRA 2025 (law.md section 8) | Assured periodic from 1 May 2026 | Client (C5, C25) |
| Rail services and times (C8) | Operator / National Rail timetable (dated before cutoff) | Station distance only | Surveyor |
| Lease terms (C) | Lease in inputs; earlier lease it incorporates; head lease | "Not confirmed. Assumed …" per term | Client (C21) |
| Tenant covenant (C) | Companies House company page and filing history (free, read only) | — | Surveyor view (S24) |
| VAT / option to tax (C) | Client; lease rent clause | "exclusive of VAT; TOGC assumed" | Surveyor (S25) |
| Listed / NHLE | Historic England NHLE map search | planning.data `listed-building` (incomplete) | — |
| National Park / National Landscape / conservation area | planning.data; MAGIC | Council conservation area list | — |
| NVZ (B) | MAGIC; environment.data.gov.uk NVZ 2021 | — | — |
| Flood Zone (incl. strips on ditches) | EA Flood Map for Planning (browser, zoomed) | planning.data `flood-risk-zone` (cross-check only) | — |
| Long-term flood risk: rivers/sea and surface water over the whole plot | check-long-term-flood-risk map view (browser, ~1:2,500) | — | Never blank and never defaulted |
| Radon band | UKradon interactive map (free) | UKHSA/BGS map | — |
| Grant schemes (SFI/CS) (B) | Client | — | Client (C14) |
| EPC rating and floor area | find-energy-certificate by postcode (scan number and name) | — | — |
| Planning history (all applications, back to the oldest) | Council register (browser if scripts blocked) | Weekly lists; decision notices in inputs; planning.data; aggregator (refs only) | Client (C9, C15) |
| Settlement boundary / policies | Decision notice reasons; Local Plan policies map | — | Surveyor |
| Local Plan adopted / emerging | Council planning-policy pages | — | — |
| CIL liability / self-build exemption | Council CIL notices; client | — | Client (C15) |
| Council tax band | VOA check-council-tax-band (browser) | — | Client (C8) |
| Business rates RV (B, C) | VOA find-business-rates (browser) | — | Client |
| Name and postcode for land with no postal address | Client | Title description; street postcode only as [check] | Client (C22) |
| Evidence for a claim to an unregistered part | Planning applications covering it (ownership certificate, applicant names) | Client; solicitor | Surveyor (S26) |
| Tree Preservation Orders; Article 4 Directions | Council TPO map / planning-policy pages | — | — |
| Coal mining | Mining Remediation Authority interactive map (free) | — | — |
| Adopted highway extent, road number, NSG ref | County highways map (browser, read only) | OS Open Roads (classification only) | — |
| Public rights of way crossing the access | County definitive map (browser, read only) | OSM `designation=public_footpath` [check] | — |
| Nearby planning decisions (planning hope) | Council register by road name (browser) | planning.data `planning-application`; aggregator refs [check] | Surveyor (S27) |
| Parish population | ONS Census 2021 parish/built-up area tables | — | — |
| Surface water: where the highest band falls | Long-term flood map, surface water layer, by eye at about 1:2,500 | — | — |

## Market and valuation
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| Residential comparables (current) | PPD + EPC floor areas; portal sold/SSTC pages (browser, read only) | Neighbouring villages | Surveyor selects (S10) |
| Historic comparables (pre-2000, E) | PPD from 1995; portal sold history; neighbour EPCs for area | — | Surveyor selects |
| Plot, barn and land comparables (B, D) | Portal land/plot listings; landsale; auction catalogues; PPD category B | — | Surveyor selects |
| Commercial comparables (C) | Free: agents' sold/let pages; VOA rating list for sizes; PPD category B | Paid tools (surveyor only) | Surveyor |
| Economic outlook | Bank of England latest Monetary Policy Summary before the cutoff | — | Surveyor if unread |
| Residential market outlook | RICS UK Residential Market Survey; HMRC UK monthly property transactions | — | Surveyor if unread |
| Proportion of fees | Firm standard (<5%) | — | Surveyor (S11) |
| Paid tools used (Investigations line) | — | — | Surveyor (S21) |
| Marketability view | — | — | Surveyor (S9, S22) |
| Value(s), MVU conclusion | — | — | Surveyor only (always blank) |
| Suitability as loan security and conditions | — | — | Surveyor (S23) |
| Investment yield evidence (C) | Free: national/regional auction results for the town (3 years); agents' investment pages | Paid tools (surveyor) | Surveyor selects (S10) |

## Added C7 (farm, IHT with APR, retrospective)
| Fact | Source | Fallback | Who answers |
|---|---|---|---|
| APR eligibility (s.115(2) agricultural property; s.117 occupation 2 yrs / ownership 7 yrs) | Client | — | Client (C24); surveyor opinion |
| MAGIC land designations (water-quality priority area, CSF, climate change vulnerability, SSSI IRZ) | MAGIC map (browser, read only) / Defra Data Services Platform layers | Say "not read" on the handover sheet; don't name MAGIC in Investigations | — |
| Mains water / electricity / gas to the house | Client | [check] on handover sheet only | Client (C13) |
| Room dimensions and size words | Surveyor notes | Names only, no adjectives | Surveyor (S6) |
| Field-by-field features, frontage, cropping history | Surveyor notes | Unassigned list; ask | Surveyor (S15) |
| Market statements for a retrospective date | BoE / RICS / HMRC releases dated at or before the valuation date | Omit | Surveyor (S28) |
