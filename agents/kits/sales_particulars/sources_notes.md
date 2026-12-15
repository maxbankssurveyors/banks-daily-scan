# sources_notes — Sales particulars

Corrections and additions to SOURCES.md learnt from blind tests. Generic only. No client data here.

## From C1 (2026-12-10)
- **Overpass mirror overpass.osm.ch is Swiss-only**: returns empty for England. SOURCES.md §1 row 5 lists it as the working mirror; do not rely on it for UK sites. Fall back to Nominatim, then OS/OSM map by eye.
- **Nominatim misses farm names** in upland areas. Try the road name + nearest hamlet from the title plan; then read the title plan's OS base by eye against OSM map tiles to fix a point.
- **Post town**: postcodes.io gives admin district and ward, not the Royal Mail post town. Use the title register address, the firm's earlier particulars for nearby land, or Royal Mail address finder (browser, free, by eye). The post town is not necessarily the locality or village named on a decision notice.
- **Public rights of way**: the firm's final used a paid land-data platform. Free routes: (1) the council's online definitive map (most metropolitan councils publish one; read by eye, untested); (2) OS base map on the sale plan or OS OpenData/OSM tiles — paths marked "Path (um)" are physical paths, not proof of public status: say "a path is shown along …" and `[check — definitive map]`; (3) rowmaps.com (aggregates council PROW data, indicative, untested).
- **Lot area before a sale plan exists**: sum INSPIRE title-boundary polygon areas from planning.data for the parcels in the lot (indicative only; INSPIRE polygons are not legal boundaries). Earlier adviser figures can differ by more than 5% from the final sale plan.
- **Council phone number**: council website contact page. Firm's earlier particulars give the address but may omit the phone.
- **Distances**: compute straight-line miles from the located site to the town centre (OSM place node) and motorway junction (OSM `motorway_junction` node or Wikipedia list of junctions); round to 0.5 mile and say "approximately".
- **Title numbers**: other titles in a lot are often not in inputs. HMLR official copies are paid (not allowed). INSPIRE polygons give shape only. Fallback: client/solicitor question; mark `[check — further titles]`.
- **Final particulars PDFs are image-only** (designed in a publisher): no text layer, and no OCR installed. Render pages with PyMuPDF at 110–170 dpi and read by eye.

## From C2 (2026-12-11)
- **Overpass**: `https://overpass-api.de/api/interpreter` answered UK queries on 11 Dec 2026 (send a User-Agent). `overpass.kumi.systems` and `overpass.private.coffee` returned HTML error pages. For motorway junctions use `node(around:12000,<lat>,<lon>)[highway=motorway_junction];out;` and compute the straight-line distance. Junction refs and names come back (e.g. one interchange with two motorway numbers).
- **Address line**: the job's own email subject or marketing advice letter heading gives the address the firm prints. Prefer it over postcodes.io or Royal Mail (dos_donts 5).
- **Lot area before a sale plan**: INSPIRE polygon area matched the firm's letter exactly in C2, but the final still left the area off because of open title discrepancies. Matching INSPIRE does not mean it can be printed (dos_donts 22).
- **Final particulars PDFs** can have a text layer (C2 short format, PyMuPDF `get_text`). Render the pages anyway to see the layout and the logos.
- **Council planning register**: the council planning site returned 503 to scripts. Use a browser, read only; never submit a search form that needs sign-up.

## From C3 (2026-12-11)
- **Council Idox planning register**: it returned 503 to scripts and to the browser for one council, both on the drafting day and at grading. The decision had been made weeks before the cutoff. Try these in order, all read-only:
  1. Retry Idox `applicationDetails.do` and the simple search at a different time.
  2. The council's "weekly list of decisions" pages, which are often static HTML or PDF on the main council domain.
  3. A web search for `"<site name>" "permission in principle"` and `site:<council domain> <site name>`.
  4. planning.data `planning-application` (it returned nothing for this council in Dec 2026).
  5. Free aggregator sites that mirror registers without sign-up. Treat them as indicative and confirm the ref.
  If all fail, the Planning section is fatal-blocking: ask surveyor question S14 for the decision notice. Never draft "submitted".
- **Consultation responses** are on the same register (Documents tab). Water and sewer undertakers list their easements and covenants there, and the CIL team confirms liability there. Read them for Rights & Easements, Services and CIL.
- **Road distances**: `https://router.project-osrm.org/route/v1/driving/<lon1>,<lat1>;<lon2>,<lat2>?overview=false` returns the distance (m) and duration (s). It is free, needs no key, and worked on 11 Dec 2026. The durations are free-flow and a little shorter than consumer map apps, so round the minutes up and say "approximately".
- **Landmarks**: query overpass-api.de within 5 km for `amenity=pub`, `amenity=school`, `railway=station` and `historic` or `tourism=attraction`. Then route by road to each one.
- **Council tax**: the VOA band search is a form, so it is not allowed. Ask the client (Q11). The council's "council tax charges <year>" page is static and gives the annual amount for each band and parish.
- **Broadband**: the Ofcom checker is a postcode form, so the surveyor checks it. The fallback is Ofcom Connected Nations open data (downloadable postcode files; untested).
- **A Green Belt point test misleads**: planning.data `green-belt` at the house point returned nothing, but the register records the whole site in the Green Belt. Intersect the site polygon (INSPIRE) instead, and prefer the register wording.
- **INSPIRE area**: the polygon area (m2) gave the final's acreage to 3 dp. Planning statement conversions can be wrong, so recompute them.
- **Agency basis**: the inputs rarely hold the agency agreement. When the other agent supplies the photos or drafts the sales material, the firm is probably sub-agent. Ask before drafting (S15).

## From C4 r2 (2026-12-11, answers-in rerun)
- **OSRM vs surveyor distances**: OSRM road distance to a city centre node came out about 25% longer than the surveyor's quoted figure, and gave a different order for two towns. When the questionnaire answers S8, print the answer. Keep OSRM output in the notes as a cross-check only.
- **Council tax schedule**: a district council's "Council Tax rates payable" Schedule 2 PDF (per band, per parish) parsed cleanly with PyMuPDF and gave the right Band amount. The plain `/media/<id>` URL can return an HTML wrapper to scripts. Save the PDF itself, then check it by eye.
- **EPC register after the cutoff**: a postcode search at grading time shows certificates lodged after the cutoff. Use the lodgement date (valid until minus 10 years plus 1 day) to decide whether a certificate existed at drafting. If none existed, flag it (dos_donts 46).
- **PPG permission in principle**: https://www.gov.uk/guidance/permission-in-principle returns plain HTML to scripts (send a User-Agent). The duration is at para 013 (ID 58-013-20180615), not 014.
- **Flood data revised after the cutoff**: the EA RoFSW and Flood Zones were revised in Oct-Nov 2026. A pre-cutoff council memo that states the zone and surface-water band is the safer source for a cutoff-bound draft.

## From C5 r2 (2026-12-11, answers-in rerun)
- **`surface_water` tool and flood zones**: it returns only the current EA revision (Flood Zones revised Oct 2026, RoFSW Nov 2026). On a blind test it gave much of a plotted site as Zone 2-3 where the pre-cutoff final (and planning.data at the centre) said Zone 1. It cannot be pointed at an earlier revision. Use it for the notes only in blind tests; take the printed zone from planning.data `flood-risk-zone` at the centre (dos_donts 51). Fix wanted: an `as_of` option or a warning field when the dataset revision is after the cutoff.
- **Polygon tests overstate edge hits**: a hand-plotted polygon (accurate to a few metres) touched a zone along one edge. Report the centre result first and the edge share second.
- **`locate_site`**: no Nominatim match for a named cottage; returned the postcode centroid (low confidence). Plotting by eye from the 1:1,250 location plan against OSM road geometry worked (area within about 7% of the sale area).
- **`council_register`**: returns `unavailable` / `not_idox` for councils on other systems. Their self-service search is a form (not allowed). Fallbacks: decision notice in inputs; site-domain web search for the report; planning.data `planning-application`.
- **`title_reader`**: `not_found` when inputs hold only HMLR MapSearch printouts (no official copies). MapSearch still shows unregistered strips; read it by eye.
- **Final's PROW source** was SearchLand (paid). Free route unchanged: council definitive map, then OS base.

## From C6 r3 (2026-12-11, answers-in rerun, house)
- **Drone EXIF GPS** located the house to within a few metres; it fell inside one INSPIRE polygon about 55 m from the postcodes.io centroid. Best free locator when drone shots are in the inputs.
- **Job folder printouts can be for another matter**: a MapSearch and land-plan file showed a different street (same client, other property). Check the street name before using any plan.
- **planning.data `flood-risk-zone`** returned zone entries with an entry date before the cutoff: usable for a blind test. EA layers via `surface_water` are the 2026 revision: notes only (C5 note stands).
- **postcodes.io** gives parish and ward; use it to settle which village a street is in when the marketing heading names a neighbour.
- **Overpass (OSM)** named the village shop and schools within walking distance; fine for Location, but the short residential layout prints only general wording unless the client names them (Q14).
- **Council phone** not readable on the council site by script; keep `[check]`.

## From C7 r3 (2026-12-11, answers-in rerun, bare land)
- **Firm's marketing advice letter** carried every land fact the final printed (shape, use, ALC grade, Soilscapes wording, flood, surface water, adjacent estate). Read it first for land lots.
- **Old OS parcel plans** in the job folder (parcel number and acreage) locate the site and confirm the area; the INSPIRE polygon matched to within 0.05 ac.
- **Lancashire County Council PROW layer** returned definitive footpath refs crossing the site; matched the client answer. Good free check for any Lancashire lot.
- **council_register** reads weekly lists for only about the last six months before the cutoff; older applications need the council's online search by hand.
- **postcodes.io** gave the civil parish; the 2-page land layout does not print it.

## From C8 r3 (2026-12-11, answers-in rerun, consented lots)
- **Application documents saved from the planning portal** (decision notice, FRA, ecology report, highways responses, plot plan) held every land fact the final printed except prices. FRA gives flood zone and Soilscapes wording; ecology report gives boundaries and use; highways responses give the grid reference.
- **locate_site --dir inputs** picked a grid reference from an FRA appendix (an EA embankment), not the site. Prefer the grid reference in a highways consultation response or the decision notice location.
- **Soilscapes viewer** (BGS / LandIS) unreachable on 11 Dec 2026; use the FRA's quoted Soilscapes class as fallback.
- **Topography**: an FRA that says no topographical survey was done means level/sloping is unknown; ask S4/Q26.

## Video learning run (2026-12-12)
- **No video lessons added.** Six UK videos were picked (material information, DMCC Act 2024, misrepresentation in land sales). Every caption fetch by the agreed free method returned an empty body, so no transcript was read and nothing was learnt from video content. Details: output/video_learning/sales_particulars/summary.md (git-ignored).
- **Contradiction to check (lead from a video title, confirmed on the primary source, not from a video):** law.md and dos_donts cite "NTSELAT guidance, Parts A-C" for material information. The National Trading Standards material information page (nationaltradingstandards.uk/work-areas/estate-agency-team/material-information/, read 2026-12-12) no longer shows the Parts A-C guidance. It now only says MHCLG announced in June 2026 an intention to bring in homebuying sales packs. A YouTube title from 2025 also refers to the guidance being withdrawn. Until the surveyor confirms: keep the existing kit rules (they rest on DMCC Act 2024 ss226-227, which still apply), but stop citing "NTSELAT Parts A-C" as current guidance in any draft or note. Both sources: kit law.md (Material information, Bedroom count sections) vs NTS page above. [verify] whether a replacement guidance or sales pack rule has been published.
