# facts — Sales particulars

Every fact the particulars need: source, fallback, who answers. Generic only. No client data here. Cleaned 2026-12-11 after C1-C3. Question numbers refer to questions.md (Q = client, S = surveyor). "Never drafted" = always left to the surveyor. Failsafe text for each missing fact: playbook section 7.

| # | Fact | Formats | Primary source | Fallback | Who answers if no source |
|---|---|---|---|---|---|
| 1 | Brochure format | All | Surveyor | Off-market simple lot: short; dwelling: residential | Surveyor S10 |
| 2 | Agency basis (sole, joint, sub-agent); lead agent details | All | Agency agreement | Emails: who prepares material, supplies photos | Surveyor S15 |
| 3 | Lot components (buildings, land, yard) | All | Agency agreement description; adviser or valuer letters; client plans; surveyor emails | Title plans + aerial imagery before cutoff | Client Q1, Surveyor S2 |
| 4 | Lot area and land-use split | All | Sale plan measured by surveyor | INSPIRE polygons via planning.data `title-boundary` (indicative); earlier letters flagged as earlier | Surveyor S2 |
| 5 | Print the acreage or not | Short, long | Surveyor once title is checked | - | Surveyor S12 |
| 6 | Address line as printed | All | Job email subject or marketing advice letter heading | Royal Mail post town (not postcodes.io district) | Client Q9 |
| 7 | Guide price | All | Never drafted | - | Surveyor S1 |
| 8 | Method of sale; off-market or listed | All | Agency agreement; surveyor | "private treaty" with [surveyor] | Surveyor S1, S13 |
| 9 | Property reference | Short, residential | Firm numbering (<postcode district>-<number>) | - | Surveyor S11 |
| 10 | Site location (point) | All | Title plan / drawings / NGR in inputs | INSPIRE, Nominatim, OSM (SOURCES.md §1) | Surveyor S3 |
| 11 | what3words | Long | what3words map at the located point (browser, free) | - | Surveyor S3 |
| 12 | Distances, land formats | Long | Straight line from located site to OSM place and `motorway_junction` nodes (overpass-api.de), 0.5 mile | Wikipedia junction list | Surveyor S8 |
| 13 | Distances and drive times, residential | Residential | Surveyor answer S8 when given (prints as answered) | OSRM router (router.project-osrm.org), 0.1 mile, minutes rounded up | Surveyor S8 |
| 14 | Local landmarks (pub, school, station, heritage) | Residential | OSM via overpass-api.de within 5 km | - | - |
| 15 | Building descriptions | All | Firm's own inspection or advice letter (printable); photos; drawings | Adviser letters | Surveyor S4 |
| 16 | Land description (fencing, trees, position) | All | Aerial imagery before cutoff; OS base; photos | - | Surveyor S4 |
| 17 | Room list, room sizes, floor areas, outbuilding areas | Residential | Surveyor or lead agent floor plan | EPC total floor area (total only) | Surveyor S16 |
| 18 | Planning decision (ref, date, verbatim description, delegated or committee, red-line area) | All with a consent | Decision notice in inputs; council register | Weekly decided lists; site-domain web search; planning.data `planning-application`; aggregators (indicative) | Surveyor S14 (fatal-blocking if none) |
| 19 | Further potential of other buildings | Long | Default "(Subject to planning)" | - | Surveyor S5 |
| 20 | Easements, covenants, CIL liability, drainage advice | All with a consent | Consultation responses on the register | Title register in inputs (paid copies not allowed) | Client Q2, Surveyor S14 |
| 21 | Designations (Green Belt, settlement area, listed, conservation) | Residential | Register entry and decision notice; Historic England list; planning.data `conservation-area` | planning.data `green-belt` intersected with the site polygon | - |
| 22 | Flood zone | All | planning.data `flood-risk-zone` at the located site centre (blind test: only data dated before the cutoff) | EA Flood Map for Planning (current; live drafts) | Surveyor if sources conflict (notes only; line still printed, dos_donts 51) |
| 23 | Public rights of way | All with land | Council definitive map (online) | OS base paths ("a path is shown"); rowmaps (indicative) | Client Q8, Surveyor S9 |
| 24 | Services | All | House sentence; firm's inspection letter for positives | Client written confirmation | Client Q5, Q12 |
| 25 | Broadband maximum speed | Residential | Ofcom checker (surveyor, postcode form) | Ofcom Connected Nations open data | Surveyor S17 |
| 26 | Local authority name, address, phone | Long | Council website contact page | Firm's earlier particulars (check current) | - |
| 27 | Highways authority, parish council | Residential | County or unitary council; parish council list | planning.data `parish` | - |
| 28 | Council tax band | Residential | Client (VOA search is a form: not allowed) | - | Client Q11 |
| 29 | Council tax annual amount | Residential | Council's published band charges page for the year, with parish precept | - | - |
| 30 | EPC full line | Residential | gov.uk EPC register | None at drafting: flag "EPC needed before marketing" (blocking) | Surveyor S21 |
| 31 | Title numbers | Long | Official copies in inputs | INSPIRE (shape only); client or solicitor | Client Q2 |
| 32 | Joint ownership | Long | Register proprietorship entries in inputs; adviser letters | - | Client Q3 |
| 33 | Access (owned, jointly owned, right of way) | All | Title plans and registers in inputs; client plans | - | Client Q3 |
| 34 | Pre-emption, options, restrictions | All (notes only) | Charges register; deeds in inputs | - | Client Q2, solicitor, Surveyor S6 |
| 35 | Hazards for viewers | All | Photos read by eye | - | Client Q10, Surveyor S18 |
| 36 | Closing date for best and final offers | Residential | Surveyor | Reserve the right (stock text) | Surveyor S19 |
| 37 | Photos, drone shots, sale plan | All | Surveyor | - | Surveyor S7 |
| 38 | House outside space (garden, hardstanding, stores) and curtilage note | Residential | Client Q13; photos and drone shots before cutoff | Curtilage sentence (dos_donts 44) | Client Q13 |
| 39 | Outbuilding ft² | Residential | Measured dimensions, unrounded m² x 10.764 | - | Surveyor S16 |
| 40 | Local selling points (schools, shops, pubs, leisure, village character) | Short land, residential | Client Q14 | OSM via overpass-api.de; school and shop websites | Client Q14 |
| 41 | Vehicle access detail (entrance, set back, forward gear, own access per plot) | All with land | Surveyor S23; client Q3 | Photos and drone shots | Surveyor S23 |
| 42 | Bedroom count and building regulations status of each bedroom (loft or converted rooms) | Residential | Client Q15; surveyor decision | Emails (other agents' views), photos, building control records | Client Q15, surveyor |
| 43 | Site location for a house | Residential | Job address and postcode | Drone photo EXIF GPS; INSPIRE polygon; postcodes.io centroid | Surveyor S3 |
| 44 | Brochure address heading | All | Job address line (dos_donts 5) | Client Q9 | Surveyor S24 |
| 45 | Reason for development potential (hope value, no consent) | Short land, long land | Marketing advice letter; surveyor S5 | Adjacent recent development on OS/aerial imagery before the cutoff | Surveyor S25 |
| 46 | Overage retained on sale | All land | Client Q16; marketing advice letter | none | Client Q16 |
| 47 | Lot list with per-lot consent and guide | Short land, consented lots | Surveyor S1, S2; decision notice | Plot plan on the application | Surveyor S1, S2 |
| 48 | Land surface and topography (level, sloping) | All land | Surveyor S4; firm's advice letter | Topographical survey; none = don't print | Surveyor S4 |
