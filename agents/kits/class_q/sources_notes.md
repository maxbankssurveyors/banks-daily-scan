# Class Q: data-source notes from blind tests

Additions and corrections to SOURCES.md for Class Q. Do not edit SOURCES.md from here.

## Safety hazard area (Q.1(l)(ii)) – added after C3
- "Safety hazard area" = an area notified to the council by HSE (or ONR) as a consultation zone, e.g. round a major accident hazard pipeline or installation. HSE does not publish these zones openly. planning.data.gov.uk and MAGIC do not hold them. An empty result there proves nothing.
- Free signals, in order:
  1. Title charges register: a deed of grant or easement to British Gas Corporation, Transco, National Grid, Cadent or National Gas over a strip (often 20-80 ft) = a gas pipeline on the land. Treat as inside the zone until disproved.
  2. Council register: delegated reports on the site or on neighbouring sites often say "HSE pipeline buffer zone" or list Cadent / National Gas / HSE as consultees. Read them (pre-cutoff only).
  3. Local plan policies map: some show hazardous installation or pipeline consultation zones.
  4. National Gas publishes national transmission network route data (free download; untested). Cadent local high-pressure mains are not public.
  5. OSM man_made=pipeline: reliability C; only a hint.
- Not allowed: Linesearch before u dig and similar asset searches need sign-up.
- Fallback: surveyor asks the council planning officer or checks the HSE Planning Advice Web App through the council. Until then, write the flag and keep row (l) open.

## Surface-water risk – kit gap found in C3
- Already in SOURCES.md (check-long-term-flood-risk.service.gov.uk, browser by postcode, rel B). Class Q flooding paragraphs must use it as well as the flood zone. Read the risk at the building, not the postcode centroid; note the date read and that the map changed in 2025 when the cutoff is earlier.

## Consultee expectations – from a refused case's delegated report
- Highways: access plan with visibility splays, parking layout.
- Environmental health: contamination desk study.
- Ecology: Preliminary Ecological Appraisal.
- Building control: structural survey per building.
- County archaeology: level 2-3 historic building recording condition for traditional farm buildings.
- Read the delegated reports of nearby Class Q decisions in the same council to see which of these that council asks for.

## Applicant identity
- The title register gives owners, not the applicant. Use the instruction or advice letter for the applicant's name; list other proprietors as [check].

## Area estimates
- Advice letters and fee quotes may carry a quick measured area. It is not the survey. Do not carry it into the report.

## Added after C4
- **Road classification**: OS Open Roads (free download) or OSM `ref` tag on the highway gives the B-road number for the access paragraph. Reliability B (OS) / C (OSM).
- **Officer reports for neighbouring applications on the same farm** (householder extensions to the farmhouse, lawful-use certificates) describe the barn, its use, PROWs, coal mining area and green belt. Read them all, pre-cutoff only. Expect them to disagree on bearings: check against the block plan.
- **Earlier refused Class Q on the same building**: the register holds the old existing plans, the application form (materials, services, foul drainage), consultee replies (highways, environmental protection, LLFA). Use them for the Q.2 matters and the refusal response. Old areas are not the new survey.
- **Client master record / job card** (live drafting only; post-cutoff in blind tests): client_enterprise and client_land fields hint at enterprise (e.g. equestrian) and holding size. Reliability C. Use only to choose questions, never as a stated fact.
- **gov.uk fee PDFs** are linked from https://www.gov.uk/government/publications/planning-fees-annual-indexation-from-1-april ; the April 2025 table is "250227_Indexation_fees_table.pdf". The older "fees-for-planning-applications" URL returns 404.

## Added after C5
- **Advice or fee letter in the job file**: the best pre-cutoff source for the surveyor's intended scheme (Q(b) extension, fallback plans, the dwelling cap the client wants). Read it before drafting sections 1, 5 and 10. Its areas are still estimates (see Area estimates).
- **Measured survey labels**: topographic or measured surveys can repeat building numbers or count linked ranges as one. Use them for areas and levels, not for the building count.
- **MOD safeguarding maps** (Q.1(l)(iii)): gov.uk publishes MOD safeguarding maps by council area, including explosives safeguarding where it exists. Free, no sign-up; reliability B; untested in a blind run. If no explosives zone is shown for the council, record "none shown on the MOD safeguarding map, read <date>" with [check].
- **HMLR INSPIRE index polygons** (planning.data.gov.uk title-boundary): the start date can hint at when a developer client bought the site. Reliability C: it is the polygon's date, not the transfer date. Use it only to frame questions.
- **Surface water**: the long-term flood risk service shows only the current map. For a pre-2025 cutoff, state the current band with the date read and "[check — map updated 2025]". Do not leave it blank.
- **Council register unreachable from drafting tools**: record the failure in the internal appendix and list the searches (postcode, site name, map) for the surveyor. Do not fill the history table.

## Added after C6
- **Site postcode**: the council register and the firm's own advice letter can carry a neighbouring postcode for a field-site address. Reverse lookup on postcodes.io (`/postcodes?lon=&lat=&radius=1000`) at the building point lists the nearest postcodes; use it to check, then ask the client (C16). Free, no key. Reliability B.
- **MOD safeguarding map**: still not read in a blind run (C5, C6). Find the council's map on gov.uk ("MOD safeguarding maps" collection) before the next run; until then row (l)(iii) stays open.
- **OSM Overpass**: returned no JSON in C6 (pipeline / military query failed). Retry once, then record "tool failed" and keep the row open; reliability C anyway.
- **Barn's own permission**: read the delegated report as well as the decision notice. The report may state the reason for a use condition (e.g. "due to potential permitted development rights"), which decides whether article 3(4) bites. Compare the approved plans with the scheme (upper floors, stairs, openings).
- **Cutoff vs current data**: OS Open Roads release and EA flood datasets read in a blind run post-date the cutoff; keep "[check — as at submission]" on them (done correctly in C6).

## Added after C7
- **Preston planning register**: not Idox; the council_register tool returns `unavailable / not_idox`. Fallback needs a browser by eye (search by postcode, site name, map). planning.data.gov.uk planning-application dataset held 0 records for the council. Record as tool failed; list the searches in the internal appendix.
- **MOD safeguarding map**: searched again for a non-military-area council, not found on gov.uk. Third run without it. Until found, take the result from the surveyor (S19) and keep "how checked" in the internal appendix.
- **Point-in-time law**: legislation.gov.uk `/uksi/2015/596/schedule/2/part/3/<YYYY-MM-DD>` returns the text as at that date (free, no key, HTML). Reliability A. Use it for every cutoff or submission before 21 May 2024.
- **Site point with no drawings**: locate_site by address gave only the postcode centroid; reading the point off the blank base map against OSM lane geometry (about ±25 m) worked. The postcode centroid was about 60 m off. Tag the grid reference as estimated.
- **Listed buildings near the site**: planning.data.gov.uk `listed-building` with a 400 m box finds neighbours across a lane. Not a Q.1 bar; use for design/setting only.

## Added after C8
- **legislation.gov.uk Class Q crossheading** (`/uksi/2015/596/schedule/2/part/3/crossheading/class-q-agricultural-buildings-to-dwellinghouses`): returns the current Class Q text as HTML (strip scripts). Reliability A. Read Q(a)(i)/(ii) before writing section 4.
- **Natural England SSSI Impact Risk Zones**: free on the Natural England Open Data Geoportal and MAGIC. Not read in C8; the final relied on it. Read it at the building point every run; untested by tool.
- **Local plan recreational-disturbance policies**: coastal councils near SPA/Ramsar bays can ask for a home owners' information pack or contribution for each new dwelling within a set distance. Read the local plan policies list for "recreation", "disturbance", "SPA".
- **CIL status by council** (public; re-check at submission): Wyre – no CIL charging schedule adopted (per a firm report) [check]. Add councils as runs find them.
- **Wyre register (Idox)**: council_register worked by postcode. A farm address can carry other properties' applications (other lanes, another parish's farm of the same name). Check each record's site before listing it; list unrelated ones only as "relate to other properties".
- **Provisional ALC (planning.data.gov.uk)**: gives the 1:250,000 grade; reliability B. A firm report may state a different grade without source; keep the dataset grade with its name.

## Added after C9
- **South Ribble register (Idox, planning.chorleysouthribble.gov.uk, shared with Chorley)**: council_register worked by postcode and site name. Site-name search mixes Chorley records; check each. Pre-2000 records show the decided date but often no decision. Some officer-report and decision RTFs return "document unavailable": record as tool failed for that document only.
- **Part 6 notifications under other addresses**: an agricultural prior notification (Idox suffix /NOT, /ADE type refs) for new farm buildings can sit under a neighbouring cottage or yard address on the same lane and postcode. Search by postcode and lane, not only the farm name, and read each description for "agricultural" or "storage buildings" (Q.1(g)).
- **Nearby Class Q files in the inputs**: a delegated report on a nearby Class Q in the same council gives the council's consultee positions (e.g. precautionary contamination conditions) and its CIL rate statement. Cite ref and date; label as another site.
- **CIL status by council**: South Ribble charges CIL on new residential floor space (rate stated in a 2021 delegated report as £65/m² before indexation) [check — as at submission]. Central Lancashire councils share a charging basis [check].
- **Natural England SSSI IRZ**: point-in-polygon on the open data found the zone, but the consultation category answers were not readable (JavaScript page). Next run: read the IRZ attribute table (the "residential" field) from the Natural England Open Data Geoportal download or ArcGIS REST query, not the web page.
- **MOD safeguarding map**: fourth run without it (C9). Keep the S19 result in the row and "how checked" in the internal appendix.
