# dos_donts — Sales particulars

Rules learnt from blind tests C1-C4. Generic only. No client data here. Cleaned 2026-12-11. Numbers are kept stable because other kit files cite them; the case code shows which test taught the rule.

## DO

### Before drafting
- **1. DO** fix what is for sale first. Read every input for the lot: agency agreement description, adviser or valuer letters, the surveyor's own emails, client plans, job folder and file names. If any name buildings or land beyond the consented building, the lot includes them unless an input says otherwise. (C1)
- **3. DO** put the full lot in the headline, opening paragraph and Description. If the area is unknown write "circa [check] acres". Never drop the land. (C1)
- **16. DO** locate the site before any constraint check (SOURCES.md §1). A postcode centroid result carries `[check - site not located]` and the surveyor question for a grid ref or what3words. (C1)
- **19. DO** ask the surveyor which format to use (questions S10): long land, short photo brochure, or residential and development. With no answer, see playbook section 1. (C2, C3)
- **29. DO** ask who the lead agent is whenever another agent prepares sales material, supplies photos or wrote the planning statement. If the firm is sub-agent: "Sole agents: <lead>" on the cover, an Agency section, lead agent first under Enquiries, viewings and offers through the lead, both agents named in the notice. (C3)
- **26. DO** treat a pending planning application named in the inputs as a fact to retrieve. A decision issued before the cutoff is a public record. If every route fails (sources_notes C3), mark Planning, the headline and Rights & Easements **fatal-blocking** in the notes. (C3)
- **27. DO** read the planning register's consultation responses as well as the decision notice. Utility easements, covenants, CIL, highways and drainage points come from there. (C3)
- **10. DO** put every legal or title problem (pre-emption, unregistered strips, joint ownership needing a deal) in the "Notes for the surveyor" block, not in the brochure text. (C1)
- **18. DO** flag pre-emption rights, options or rights of first refusal as fatal for marketing timing: notices may need serving before marketing. (C1)

### Address, area, price
- **5. DO** use the address line the firm already uses for this job (job email subject or marketing advice letter heading), copied exactly, even if it names the council district. Only with no job address line, use the Royal Mail post town. A locality on a decision notice is not the post town. (C1, C2)
- **17. DO** leave the guide price blank, even when an adviser letter gives a value. (C1-C3)
- **22. DO** make the acreage `[surveyor to decide - print or omit]` when title discrepancies, boundary doubts or a missing sale plan are flagged. (C2)
- **24. DO** leave the property reference `[surveyor]`. (C2)
- **36. DO** give the site area in acres and hectares to 3 decimal places in the residential format. Recompute conversions in planning statements (1 ha = 2.471 ac). (C3)

### Wording and content
- **8. DO** use house wording verbatim for Services, Health and Safety, Enquiries, Photographs/Plans/Measurements, Boundaries, Wayleaves & Easements and the misrepresentation notice (playbook section 5). (C1)
- **9. DO** keep Planning (long format) to one paragraph: building, Class/Part/Order, council, ref, date, what it permits, "in accordance with the plans and conditions set out within the decision notice", plus the "(Subject to planning)" line for other buildings. (C1)
- **28. DO** quote the decision description verbatim. Add "under delegated powers" or "by committee", the red-line area, and which parts of the lot are outside it. (C3)
- **21. DO** print positive building or service facts stated in the firm's own inspection or marketing advice letter (e.g. an electricity supply). Written client confirmation is needed only for facts from no firm document. (C2)
- **11. DO** list every title number forming the lot in Title & Tenure (long format). If others are implied, write `<known title>[check - further titles]`. In Title & Tenure state only "some of which are jointly owned" if inputs show it. (C1)
- **12. DO** give the council phone number in Local Authority (council website). (C1)
- **34. DO** print Local Authorities as three lines in the residential format: Planning & Council Tax; Highways; Parish. (C3)
- **13. DO** check public rights of way on every lot with land: definitive map first, OS base paths second; state any path and its position. (C1, C3)
- **15. DO** describe Access in one sentence: route from the road, and whether the track is owned, jointly owned or a right of way. Inputs conflict: `[check]`. (C1)
- **35. DO** print Green Belt, settlement area, listed and conservation status as the planning register or decision records them. (C3)
- **37. DO** print the full EPC line: rating and score, potential, certificate number, valid until (lodgement + 10 years - 1 day), source, and the F/G letting note. (C3)
- **30. DO** print hazards seen in photos (collapsed roofs, derelict glasshouses) in Viewing & Health and Safety. The house H&S text alone is not enough for a derelict lot. (C3)
- **31. DO** use the no-plan Boundaries clause when there is no sale plan. (C3)
- **38. DO** add the stock General Remarks in the residential format (playbook section 4, item 13). (C3)

### Distances
- **14. DO** (land formats) give miles to town centres and the nearest motorway junction, straight line from the located site, rounded to 0.5 mile, and the what3words for the main building. (C1)
- **25. DO** check motorway junctions against OSM `motorway_junction` nodes. One interchange can carry two motorway numbers. Quote the junction the surveyor names, or the nearest. (C2)
- **33. DO** (residential format) give road distances to 0.1 mile with drive times (OSRM) to stations, the motorway junction a driver would use, the nearest city and named landmarks. End "Distances and drive times are approximate." No what3words. (C3)

### From C4 (answers-in rerun)
- **41. DO** treat questionnaire answers as fact for printed figures. Where S8 gives distances or says no motorway junction, print those; router or OSM figures go in the notes only. (C4)
- **42. DO** omit a line or table row whose answer is "unknown" (gas, drainage, glazing, per-floor areas) unless the law needs it. Note the gap for the surveyor; do not print `[check]` rows. (C4)
- **43. DO** convert outbuilding areas to ft² from the measured dimensions (L x W unrounded, then x 10.764), not from rounded m². (C4)
- **44. DO** add an Outside paragraph when the house adjoins the consent land: garden, hardstanding, attached stores, and "The extent of the curtilage to be allocated to the house in any future scheme will be a matter for the purchaser." (C4)
- **45. DO** give the consent land area (ha and ac) in the cover paragraph about the consent, and use the banner "UP TO <n> ADDITIONAL DWELLINGS / In addition to the existing house" when a house is in the lot. (C4)
- **46. DO** flag "EPC needed before marketing" (blocking for a residential listing) when no certificate for the dwelling is on the register at drafting. Ask S21. (C4)
- **47. DO** flag as blocking an agency agreement that describes less than the lot now being sold. (C4)

## DON'T
- **2. DON'T** narrow the lot to the building with planning because the client said permission was only on one building. That limits the planning, not the sale. (C1)
- **4. DON'T** take an acreage from an old adviser letter as the sale area. Show it as `[check - earlier figure N acres from <doc, date>; surveyor to measure]`. (C1)
- **5a. DON'T** use the postcodes.io district as a post town. (C1)
- **6. DON'T** print register entry numbers, deed dates, owner names, applicant or agent names, or condition lists. (C1)
- **7. DON'T** add sections the firm does not print for the lot type: EPC, council tax, proposed accommodation, listed/conservation negatives, viewing, personal interest (unless one exists), grants for building-led lots. (C1)
- **8a. DON'T** add unverified extras to the Services or Health and Safety house sentences. (C1)
- **20. DON'T** write "The Sale Plan can be found on the reverse" or "shown on the Sale Plan" unless the surveyor confirms a sale plan goes with this issue. (C2)
- **23. DON'T** add a method-of-sale line when the sale is off-market. (C2)
- **26a. DON'T** write "an application has been submitted" when an email hints it is decided. An email saying "by default" is not a decision. (C3)
- **28a. DON'T** paraphrase a decision description (e.g. "up to N"). (C3)
- **29a. DON'T** assume a joint agency from an unsigned "joint agency?" email. (C3)
- **32. DON'T** print a title number in the residential format. Write "Title information will be made available by the Vendor's solicitor." (C3)
- **35a. DON'T** infer Green Belt or other designations from a planning.data point test on the house. (C3)
- **39. DON'T** add a misrepresentation notice to a short-format draft yourself. Note it for the surveyor. (C2)
- **40. DON'T** draft a value, guide price or opinion of any kind. (PROGRAM.md)
- **48. DON'T** print a PiP or TDC expiry date, or say a TDC must be "decided" by a date. Use the hedge in playbook section 5 (Planning, PiP duration). (C4)
- **49. DON'T** print consultee technical requirements, lapsed earlier permissions or the Inspector's design remarks in the brochure. Keep the Planning section to the consent, its area, what is outside it, the standard PiP paragraph and the duration hedge. Put the rest in the notes and the information pack. (C4)

### From C5 (answers-in rerun, short 3-page land format)
- **50. DO** use the short 3-page land layout (playbook section 3a) when S10 says short format with a sale plan. It carries the long-format headings, a sale plan and the house notice. (C5)
- **51. DO** always print a Flooding line. Take the zone at the site centre from the primary source (facts 22). If another source, a later data revision or one corner of the site shows a higher zone, keep the printed line and put the conflict in the notes with `[check]`. In a blind test, never let data revised after the cutoff replace a pre-cutoff source. Live drafts use the current EA zone; if any part of the site is Zone 2 or 3, print the zones (material information). (C5)
- **52. DO** use every detail an answer gives. In Access, say how vehicles enter and leave (existing or set-back entrance, turning in a forward gear) when the answer or photos show it. (C5)
- **53. DO** write the house two-regulation notice in full from playbook section 5. Never leave a placeholder for house wording the kit holds. (C5)
- **54. DO** in the short land format put the selling points in Location and Description: position between named villages, named schools, pub and farm shop "within walking distance", leisure "a short drive", towns for shopping; then "<village> benefits from:" with 4-5 bullets (character, nearby amenities, drive time to the city, motorway network, schools/pubs/walks). Ask client Q14. (C5)
- **55. DO** for plots carved from a retained house's garden: General = "The property is sold subject to a suitable access being provided to <retained house>. This will be discussed with interested parties on site."; "There may be additional land available by way of separate negotiation." under Boundaries; flag in the notes any plot that has no access of its own (blocking). (C5)
- **56. DON'T** copy the Order citation from earlier particulars. Cite the Order the decision notice names (PiP: "Town and Country Planning (Permission in Principle) Order 2017"). Raise a wrong house citation once as a template point. (C5)

### From C6 (answers-in rerun, short 2-page residential brochure)
- **57. DO** use the short 2-page residential layout (playbook section 3b) for an ordinary house resale: Description with a dash room list "over <n> floors", Externally paragraph, locality paragraph, then the short right-hand sections (Guide Price as its own section, EPC and Council Tax one line each). Don't add Location, Local Authority, Boundaries, Photographs or Fixtures sections to it. (C6)
- **58. DO** flag any room counted as a bedroom that may lack building regulations approval (loft or second-floor room, conversion, other agents' doubts in emails, roof lights on drone shots). Keep the surveyor's count in the body; put the risk and evidence in Risks found. Ask client Q15. (C6)
- **59. DO** when the marketing heading the answers give differs from the job's postal address (e.g. a neighbouring village name), print the job address and flag the difference for the surveyor; never silently swap localities. (C6)
- **60. DO** locate the house from drone photo GPS (EXIF) when the inputs hold drone shots; check it falls in an INSPIRE polygon and near the postcode centroid. Ignore MapSearch or land-plan printouts in the folder that show a different street: they may belong to another matter for the same client. (C6)
- **61. DO** describe only rooms and features the answers give or the input photos show; name a photo feature (stove, built-in ovens) only from a photo in the inputs, and drop it if the photo is years old and the answers don't confirm it. (C6)

### From C7 (answers-in rerun, short 2-page land brochure, hope value)
- **62. DO** use the short 2-page land layout (playbook section 3c) for a bare parcel with no consent and an aerial plan only. Don't carry the 3a sections (Flooding, Boundaries, Photographs, Access) into it; offer them in the notes. (C7)
- **63. DO** combine footpath and rights in one "Rights of Way, Wayleaves & Easements" section in the 2-page land layout. (C7)
- **64. DO** in a hope-value sale, give the reason for the potential in Planning (proximity to a named adjacent development or settlement edge) and close Description with the development-value line. Never claim a consent, allocation or settlement-boundary status; keep policy points in the notes. (C7)
- **65. DO** end Grants & Subsidies with the firm's advice offer (playbook 3c) when no agreement is in place. (C7)
- **66. DO** take land facts (shape, use, grade, soil wording, flood, footpaths) from the firm's own marketing advice letter first; it is the pre-cutoff source the final copies. Raise an overage the letter proposes in the notes, never in the body unless the answers confirm one. (C7)

### From C8 (answers-in rerun, short 2-page land brochure, consented lots)
- **67. DON'T** add topography or condition words (level, flat, gently sloping, well drained, good condition) unless an input or answer says so. A report stating no topographical survey was done means "level" is unknown. Description fails on one invented word. (C8)
- **68. DO** for land sold in lots that each carry a consent, use the 3c consented-lots variant (playbook): in Description list each lot as a dash line "Lot n - <ac> acre plot with full planning permission for <consent>. Guide: £[surveyor]", then the ALC grade line and any future-development line. No separate Lotting table, Land Grade or Soil Type heading. Put the access per lot in the Description opening ("fenced into <n> separate plots with <n> separate means of access"). (C8)
- **69. DO** in the 2-page land layouts put reserved rights and covenants from the register in Tenure ("There are various access rights reserved and a restrictive covenant from a previous conveyance over the land. Further information can be provided on enquiry."), not in a separate rights section, unless a public footpath crosses or bounds the land (then 3c Rights of Way section, dos_donts 63). Use the heading "Basic Payment Scheme" when the only line is the BPS one. (C8)
- **70. DO** still print the flood zone in land drafts when it is Zone 2 or 3 (material information), tagged `[surveyor to decide - print?]` in the 2-page layouts, and keep planning conditions that limit use (private use only, no livery) and the commencement time limit in the notes. (C8)
