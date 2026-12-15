# Planning statement: data-source notes

Additions and corrections to SOURCES.md learnt from blind tests. No client data.

| Source | Note | Learnt |
|---|---|---|
| Firm's previous statement (docx) | python-docx `paragraphs` misses text boxes and floating panels. In C1 it missed the planning-analysis bullets, the rainwater-collection line and the flood-risk panel. Always also extract the PDF with fitz. Or read `word/document.xml` including `w:txbxContent`. | C1 |
| Firm's previous statement | This is the primary source on a resubmission for business facts and narrative. Expect old errors in it (NPPF numbering, policy codes, Part 6 limits, "Royal Institute"). Correct them against the law sources. | C1 |
| Drawings vs statement | Where the materials differ (for example the roof sheet type), the drawing and the application form win. | C1 |
| GOV.UK check-long-term-flood-risk | Free. Gives surface water, rivers and sea, reservoirs and groundwater risk for a location. The firm quotes it in the flood section. The page shows the current data only, so note the read date and say "checked on <date>". | C1 |
| Planning Inspectorate appeals casework portal | Gives the outcome and date without sign-in. The decision letter is a PDF on the same case page. Read every linked decision, not only one. | C1 |
| planning.data.gov.uk ALC layer | Provisional ALC at 1:250,000 with no 3a/3b split. Use it only as a cross-check. Do not override the firm's stated grade without flagging it. | C1 |
| Officer report "Relevant site history" | The most complete free list of site history references. Table it in full. | C1 |
| Consultee responses (archaeology, highways, EP) | Use them for conclusions and suggested condition wording. Do not repeat adverse remarks in the statement. | C1 |
| planning.data.gov.uk flood-risk-zone points | A few point checks missed that Flood Zone 2 reached into the site. Download the polygon (GeoJSON) for the area and measure the zone edge's distance from the watercourse. Compare with each element. Then read the EA Flood Map for Planning for the same location and note the read date. | C2 |
| Natural England ALC post-1988 detailed survey | Free on MAGIC (Land-based classification layer) and the Natural England open data portal. Gives 3a/3b where surveyed. Try it before using the provisional grade. If there is no coverage, write "provisional Grade 3 [check 3a/3b]". | C2 |
| HMLR "Search for land and property information" | Free. Shows the title number and tenure for an address or map point without buying the register. Use it for the title number only. Never pay £7. | C2 |
| Planning Inspectorate appeals portal and council register | Search the parish and the same main road for decisions in the 2 years before the cutoff, including dismissed appeals for commercial schemes in the countryside. Respect the cutoff date of each decision. | C2 |
| Precedent permission (decision notice and officer report) | The firm models its conditions offer and its comparison section on these. Extract: site area, distance to the business served, access distance, trip estimate, highway response, nearest-dwelling distance, conditions list. | C2 |
| Site photos | Good for surface and present use only. Never use them for construction type, cladding material or which boundaries are hedged. | C2 |
| Pre-app reports in related job folders | If any exist for the same site, the statement must not say "no pre-application advice has been sought". | C2 |
| NetRegs / GOV.UK GPP 13 | Free guidance on vehicle washing. The firm cites it for wash-water containment. | C2 |
| Council decision notice and official letters | Use their spelling of the site name. The firm's older statement may differ. | C3 |
| Client's other job folders (files index) | Search every job folder of the client for reports dated before the cutoff: environmental reviews, nutrient plans, SFI, CSF visits. A recommendation in one strengthens the need. Case builders: copy these into inputs. | C3 |
| Met Office UK climate averages 1991–2020 | Free. Annual rainfall for the nearest station. Use with the roof area to quantify rain kept off a store. | C3 |
| Cranfield Soilscapes viewer | Free. Soil type and drainage (for example slowly permeable, seasonally wet). Use for soakaway feasibility and run-off risk. | C3 |
| Council definitive map / OS rights of way | Free online map for most councils. Measure the nearest public footpath from the works. OSM footpath tags are a fallback only. | C3 |
| Natural England Priority Habitat Inventory | Free (MAGIC or NE open data). Check adjoining woodland and hedges. State the habitat and that it lies outside the site. | C3 |
| Coal Authority interactive map | Free. Development high risk and low risk areas. Quote the result with the date checked. | C3 |
| Defra NVZ maps (MAGIC) | Free. State whether the holding is in an NVZ. | C3 |
| EA Catchment Data Explorer | Free. Operational catchment and river the watercourse drains to. | C3 |
| Neighbouring council registers | Search descriptions ("midden", "manure store", "canopy") for precedents, not only this council. | C3 |
| Distances | Measure from the works on the location or site plan, not from the postcode centroid; centroid errors were 20–60 m in C3. | C3 |
| Coal Authority interactive map | Host can be down ("Site Maintenance"). Fallback: planning.data coal-related layers or the Coal Authority open data downloads; a CMRA quote in the job folder hints at a high risk area but is not proof. Never leave the bullet blank without trying a fallback. | C4 |
| locate_site | Picked the coordinates from a precedent document 4.5 km away. Run it on the job's own grid reference first (eDNA or ecology reports give one), then check the polygon against the red edge. | C4 |
| council_register | Council not in the built-in list: add it (Idox URL) before the run. Search worked; decision notices were not fetched, so conditions on earlier approvals stayed unknown. Fetch the decision notice PDFs. | C4 |
| OS Open Roads, EA RoFSW, planning.data | Current releases post-date past cutoffs. Use them, say the release date, and flag. | C4 |
| Officer reports as a policy source | A report older than a joint plan's adoption lists replaced policies. Read the adopted plan's replaced-policies appendix. | C4 |
| Consultant reports (BNG vs drainage) | They can contradict on drainage features. Quote the drainage engineer for drainage facts; list the conflict on the handover sheet. | C4 |
| council_register (Idox) | Returned HTTP 503 for a whole run. Fallbacks: the site history in the firm's own valuation or earlier reports; aggregator sites (for example planning-records.uk) for nearby decisions, marked for checking. Never write "register unavailable" in the body. | C5 |
| locate_site | Postcode centroid was about 600 m off a rural site. Working method: match the title plan shape to the planning.data INSPIRE polygon (area check), then measure from the polygon. | C5 |
| Coal Authority interactive map | Down again ("Site Maintenance"). If the parish is clearly outside the coalfield, use the Coal Authority open data coalfield boundary or planning.data coal layers and state "outside the coalfield" with the read date; if no fallback works, leave the bullet out of the body and flag it. | C5 |
| HMLR official copy in the solicitor bundle | Shows the proprietor at its date. During a family transfer it may lag the answers: flag certificate A or B on the handover, never in the body. | C5 |
| Family tax and gift documents | Useful for who lives where. They can describe rent and exclusive use, which reads as a separate dwelling. Handover only. | C5 |
| NPPF Aug 2026 PDF | GOV.UK publication page links the PDF (assets.publishing.service.gov.uk); extract with pymupdf and search by policy code ("GB7: ", "F4: "). Quotes verified 11 Dec 2026. | C6 |
| EA RoFSW | The layer read in Dec 2026 was revised in Nov 2026, after the cutoff. State the footprint result; flag the release date on the handover sheet only. | C6 |
| Postcode centroid as a grid-ref check | Centroid sat about 120 m from the building, on the farmhouse. Fine as a check on a derived grid ref; never measure distances from it. | C6 |
| Coastal and moss land near estuary SPAs | Fields on the lowland mosses can be functionally linked land for SPA wintering birds (geese, swans). For a building next to a farmstead the loss is negligible; for larger field-edge schemes check Natural England advice and flag an HRA screening risk. | C6 |
| Advisor forms (CSF support form) | Gave catchment, waterbody, pollutant pressure and quotable lines. Quote them; the grant item area on the form may be smaller than the drawn bays (handover only). | C6 |
| council_register (Idox), site-name search | South Ribble search by farm name returned the full farm history back to the 1970s. Some prior notifications are mislabelled ("Telecom Mast - No Consultation", decision "-"): read the proposal text, not the type, and take the decision from the firm's own file. | C7 |
| Application form vs answers | The form can carry two different red-line areas (site area and BNG section). Compare them and flag on the handover. | C7 |
| Met Office UK climate averages (1991–2020) | The station page loaded by script only as an empty shell (JavaScript). A distant station is no substitute, and reanalysis (ERA5 via Open-Meteo) is a model, not a source to sign: it gave a figure noticeably higher than nearby station averages. If the page cannot be read, leave the rainfall figure out of the body and flag it. Try the station's static climate-averages page or the Met Office historic station data text files before giving up. | C8 |
| Policies Map (adopted local plan) | Officers check every designation; the firm's final stated "not within safeguarded land". Read the map layer or PDF for each designation on farmland near settlements. | C8 |
