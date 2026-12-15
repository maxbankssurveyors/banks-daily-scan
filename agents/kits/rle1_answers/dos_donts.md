# RLE1 land change answers: DO and DON'T

Generic rules. Seeded 2026-12-14 from GOV.UK guidance and RPA practice letters; rules learnt from blind cases carry the case code (C1 to C6). Tidied by the kit finisher 2026-12-15 (regrouped by topic; no rule dropped; one C5 pre-fill rule added for S2). Row ids (C, S) refer to questions.md. No client facts.

## DO: general
- DO pick the change type first (law.md table). One RPS request per type.
- DO read every input before any online source: the client's marked plan or photos, earlier firm land plans and RLE1s, scheme agreements and maps, RPA letters.
- DO give areas in hectares and say where each came from (client plan, title / INSPIRE polygon, MAGIC measure). Mark drawn areas "estimated".
- DO use the RPA land cover codes the firm uses (PG01 permanent grassland, TG01 temporary grassland, AB09 farmyard...) and say why each was chosen.
- DO apply the TG01 rule: temporary grassland only after an arable crop in the last 5 years; otherwise permanent grassland.
- DO list other covers RPA will see on imagery (woodland, scrub, ponds, watercourses, yards) and ask whether to keep them.
- DO check the land is not already on another SBI ("add land" instead) and flag overlap risk with neighbours' parcels.
- DO respect the cutoff for imagery and online data.
- DO (C2) write the client's name exactly as the client signs it or as registered on RPS. Never copy a variant spelling from a folder name, a board or an old document.
- DO (C6) compute any count you state (characters in a file name, number of parcels, area totals) with a tool, e.g. `python -c "print(len('...'))"`, or state only the rule it meets ("under 20 characters"). A count by eye that is wrong is a wrong fact and fails the section.

## DO: pre-fill (AGENT rows)
- DO (C4) when inputs hold no request or marked plan, still give the surveyor leads: the full holding parcel list with areas from the latest RPA record, and, for an SFI job, fields where the OS base shows a pond or other feature that the RPA record does not hold. Candidates only; never the scope.
- DO (C6) put those leads under a separate "Leads" heading. Leave the S2, C3 and S3 answer cells blank ("scope not on file"). A candidate list in an answer cell reads as an answer.
- DO (C4) write C8, S9, S10 as "N/A once S2 is set" rather than blank when they depend only on the change type.
- DO (C5) when an officer's note asks to bring an area into another parcel, offer both "change a permanent boundary" and "split / re-parcel" in S2 `[check]`. The firm may re-parcel the whole area into new parcels.

## DO: parcels
- DO (C1) check every location statement parcel by parcel against the plan. Never write a blanket line ("all beside the road / motorway / river") unless every parcel fits. One wrong location note fails the section.
- DO (C1) take current parcel IDs from the latest RPA letter, scheme document or answers. RPA re-references parcels after it maps newly registered land, so IDs on the firm's own registration plan may be out of date. Flag `[check on Land View]`.
- DO (C1) place RPA-issued IDs on the map by the field number: 2 digits easting then 2 digits northing, in 10 m units within the 1 km square (field `4562` = 450 m E, 620 m N). Higher northing = further north.
- DO (C2) use the field-number rule only for RPA-issued IDs, not to judge the firm's estimated IDs for new land. Estimates are rough and RPA re-maps the land. Flag a mismatch once, low priority; never block or rewrite.
- DO (C3) keep flagging an estimated ID whose 1 km square differs from all the other parcels (likely typo), low priority. The firm may submit it unchanged.
- DO (C4) compare each parcel ID in the answers with the latest RPA record in inputs digit by digit. If an ID differs but the area matches, keep the answered ID and flag `[check on Land View]` with both IDs. Never silently swap either way.
- DO (C5) label each parcel ID by its source ("from the office list", "RPA letter of <date>"). Call an ID "estimated" only for new land or when the answers say so. On a split the office list may carry IDs the firm uses as live parcels at once.
- DO (C1) merge the client's crop mark-ups into RPA covers: whole crop, maize, cereals = one cover "Arable". Fields marked for grass (hay, grazing, low-input grass) stay grassland and are not in a change to arable.
- DO (C2) for register new land, propose which number goes on which field from the client's marked plan, `[surveyor to decide]`. No fixed numbering order. The list order must match row S3.

## DO: by change type
- DO (C1) full land cover change: flag any parcel that may still hold a second cover (woodland, scrub, watercourse kept by RPA). Full land cover change fits single-cover parcels only.
- DO (C1) grassland to arable: flag whether EIA (Agriculture) screening could apply (law.md). Do not decide it.
- DO (C4) feature record (ponds on existing parcels): use the feature layout in the playbook (count column, POND labels, land cover in words). Check whether each parcel already holds an RPA water cover (WF codes in the BPS / claim subparcel covers) and say which features are new to the record.
- DO (C5) split: expect the firm to re-parcel the whole changed area into new parcels with new IDs. Do not predict after-areas for the old IDs; give the total area of the changed land and leave the new list to S11 / S12.
- DO (C5) split: one land cover code per new parcel in the list (the main cover, e.g. farmyard for a yard with sheds) unless S13 says otherwise. Other covers RPA holds (buildings, hard standing) go in the handover only.
- DO (C6) merge: use the merge layout in the playbook (Land View screenshot, kept ID inside the kept parcel, removed boundaries x-marked, one text line, no list).
- DO (C6) merge: ask how many parcels go in (S3); it sets the RPS route.
- DO (C6) merge: say the kept parcel's area will change and that SFI / grant applications using it must be updated once RPA maps the change.

## DO: grant items on changed parcels
- DO (C5) when a land change is made for a grant, flag first that the grant application and any adviser support form must be re-pointed to the new parcel IDs once RPA maps them.
- DO (C5) list the grant items and agreement actions on the old parcels (grant summary, support form, agreement annex), with sources.

## DO: the map document
- DO (C2, C3, C4) name the upload file `<client code>[initials]RLE1[what].pdf`: client code from the client folder, optionally the client's initials, then `RLE1`, then an optional short word for the change (e.g. `RLE1Ponds`, `RLE1Merge`). Letters and numbers only, under 20 characters. Not the job ref. Mark `[check]`.
- DO (C3) put the land cover code after each list line (`n. <ID> – <area>ha – <code>`) when the request sets covers. The surveyor may delete.
- DO (C3) treat map layout as the surveyor's choice: numbers on the map or list only; caption form. Use the layout default for the change type (playbook); follow rows S8, S12, S13 when ticked.
- DO (C4) leave unused table cells empty, not "—".

## DON'T
- DON'T record, copy or repeat a client's RPS password or CRN-and-password pair. The agent signs in as itself.
- DON'T sign in to RPS, submit anything, or contact RPA. The drafter writes answers only.
- DON'T invent parcel IDs, areas, measurements or crop history. Missing = `____ [check]` plus the row id.
- DON'T map anything that is not on the ground, or shape a parcel to suit a scheme.
- DON'T treat ownership lines, temporary electric fences or cropping splits as parcel boundaries.
- DON'T draft any fee.
- DON'T (C1) add location prose to the parcels table unless it is checked; parcel ID + map number is enough for RPS.
- DON'T (C2, narrowed C3) put total area, SBI, effective date or schemes on the map document. They go on the RPS screens (keep them in the answers).
- DON'T (C3) treat `HA` vs `ha`, or `3.18` vs `3.180`, as an error. Firm style varies.
- DON'T (C4) draft pond areas, sizes or positions. The firm records a count per parcel; positions come from the client's marked plan.
- DON'T (C5) say which new parcel will hold a grant item, in the parcels table or the handover. An item may be split over several new parcels. Write "which new parcel(s) hold each item: `[surveyor to decide]`" (row S14). Never read it off a hatched area on an options map or a description in the answers.
- DON'T (C6) look for merged-in parcels in SFI or grant parcel lists. Small yard parcels are often in no scheme document. IDs and areas come from Land View (S11). One low-priority flag at most for a nearby scheme parcel.
