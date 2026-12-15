# RLE1 land change answers: playbook

What the drafter produces, in what order, and how the firm sets it out. Seeded 2026-12-14 from GOV.UK guidance (law.md) and firm RLE1 plans from 2022-25; refined by blind cases C1 to C6 (round 1: C1-C3; round 2: C4-C6). Tidied by the kit finisher 2026-12-15. No client data.

Question ids (C, S) refer to the question sheet in questions.md. Live modes per section are in coverage.md: the live drafter writes only WRITE sections, and WRITE AFTER ANSWERS sections when their rows are ticked. Everything else goes in a "SURVEYOR TO WRITE" box.

## What the firm produces
Since 2024 the firm makes land changes online in the Rural Payments service (RPS), as an "eRLE1". There is no firm template: the RPS screens set the questions. The firm keeps one short document per change, which is also the sketch map uploaded to RPS:
- one page: a caption, a base map with the land outlined, and a numbered list or table under the map;
- exported to PDF with a short file name (letters and numbers only, under 20 characters): `<client code>[initials]RLE1[what].pdf`, e.g. `C123RLE1.pdf`, `C123ABRLE1.pdf` or `C123RLE1Ponds.pdf`. Not the job ref.
Older paper RLE1s (to 2024) were the official RLE1 PDF form plus a separate "RLE1 PLAN" document, both named with the SBI. Paper is now only for the cases in law.md.

The RPS screen answers (effective date, schemes, declaration) are typed online and are not on the document.

## The drafter's output: answers in RPS order
Write `draft.md` in this order. Every value sourced; `[check]` where unsure; `[surveyor to decide]` for judgement. The live mode of each section (coverage.md, 2026-12-15) is in brackets; blind test runs attempt every section.

0. **Caption / title** of the map document (see layouts below; S13). [WRITE AFTER ANSWERS: S13]
1. **Handover sheet** (PROGRAM.md): done for you / for you to do / risks. Always written; removed before issue. [WRITE: programme rule]
2. **Business**: business name as registered with RPA (spelled as the client signs or as on RPA documents), SBI (9 digits), agent access (S1). Never record a CRN-and-password pair or any password. [WRITE]
3. **Change type** (S2; one RPS request per type; law.md table): Register new land / Add land (already registered elsewhere) / Merge / Split / Full land cover change / Multiple land covers in one parcel / Change a permanent boundary / Edit hedgerows / Record features (ponds) on existing parcels (RPS path untested, `[surveyor to decide]`). Several types = several requests: list each. Register vs add land stays a handover check (C4). [WRITE AFTER ANSWERS: S2]
4. **Parcels table**, numbered as on the map (S3, C5, S12). [SURVEYOR: put the gathered IDs, areas and covers, with sources, in the box]

| No. | Parcel ID (source) | Area ha | Land cover now | Land cover after | Note |
|---|---|---|---|---|---|

   - Register new land: estimated ID, estimated area, land cover code.
   - Full land cover change: existing ID and the new cover only (area not needed).
   - Split: old IDs and the total area changing; the new IDs, areas and one main code per new parcel from S11 / S12. No after-areas for old IDs.
   - Merge: the kept ID and its area now; merged-in IDs and areas from Land View (S11).
   - Boundary change: old IDs and areas, new IDs and areas, boundary type and measurements (C8).
   - Label each ID by its source; call it "estimated" only for new land or when the answers say so.
   - Notes only if checked parcel by parcel. No blanket location lines.
5. **Effective date** of the change (S6; default: date of submission). [WRITE AFTER ANSWERS: S6]
6. **Schemes the update relates to** (S7: SFI, Capital Grants, CS, other) from the job. [WRITE AFTER ANSWERS: S7]
7. **Sketch map**: base (S8), what to mark (law.md "Sketch map rules"), caption, list layout (S12, S13), file name and type. The drafter describes the map; it does not draw it. Never state a count (characters, parcels) unless computed by a tool. [SURVEYOR: give the layout default for the change type and S8, S12, S13 in the box]
8. **Declaration**: "Read and agree the declaration, review and submit" (agent action on RPS). [WRITE]
9. **After submission**: watch for an RPA LPIS letter (overlap with another customer's parcel, TG01 evidence, extra covers, re-referenced IDs). Reply by the deadline (about 7 days). After a split or merge for a grant or SFI, re-point the application and adviser support form to the new IDs or area. Tell the client. [WRITE]

## Layout: full land cover change (C1)
- One page. Caption `RLE1 – <client's personal name>` (the person, not the company) unless S13 says otherwise.
- Base: the firm's existing OS-based land plan for the holding. Every field of the holding stays outlined in blue; only the changing parcels get a number box.
- Table under the map: `Number | Parcel ID | Land Cover`. Parcel ID without a space (`AB12345678`). Land cover in words as picked on RPS (e.g. `Arable`), no code, no area, no "cover before".
- No effective date, SBI or schemes on the document.

## Layout: register new land (C2, C3)
- One page. Base: the firm's mapping-subscription OS large-scale map. All the land outlined in red, split along existing permanent features (watercourses, fences, hedges, field lines).
- Caption: default `<job ref> - <client name> RLE1` above the map, `[check]` (S13). Seen also: client name only under the map.
- Numbered list under the map: `1. <ID> – <area>ha – <code>` (ID without spaces, area to 3 dp or as measured). Code on each line by default when the request sets covers; the surveyor may delete.
- Numbers on the map: boxed numbers on each field, or none (list only). Surveyor's choice (S12). Propose which number goes on which field from the client's marked plan, `[surveyor to decide]`. No fixed numbering order.
- No total area, SBI, effective date or schemes on the document (keep them in the answers).

## Layout: record features on existing parcels (C4)
- One page. Caption `RLE1- <client code>` `[check]` (S13).
- Base: the firm's land plan for the holding (OS base, fields outlined in blue). Cropped extracts, one per block of fields; the table may sit between extracts.
- Boxed number on each field in scope; a boxed "POND" label by each pond; "POND xN" where a field has more than one.
- Table: `No. | Parcel ID | Ha | Land Cover | Land Use | Ponds`. ID without spaces; Ha to 2 dp; land cover in words (e.g. `Grassland`); Land Use left empty; Ponds = count.
- No pond areas or measurements; no SBI, total area, date or schemes on the document.
- File name `<client code>RLE1<feature>.pdf` (e.g. `...RLE1Ponds.pdf`).

## Layout: split / re-parcel an existing area (C5)
- One page. No caption unless S13 gives one. Base: mapping-subscription OS base, cropped to the area changing.
- Each new parcel outlined in red with a boxed number; numbers in map order (C5: north to south). Old IDs are not listed.
- List under the map: `n – <ID> <area>ha <code>` (ID without spaces, area 3 dp, one main cover code per parcel).
- New boundary lines drawn only; the firm gave no boundary types or measurements (GOV.UK asks for them: handover check, row C8).
- No SBI, total area, date or schemes on the document. File name `<client code>RLE1.pdf` `[check]` (S13).

## Layout: merge parcels / remove boundaries (C6)
- One page. Caption `RLE1- <client code>` `[check]` (S13).
- Base: an RPS Land View screenshot of the area (RPA parcel boundaries shown), cropped to the parcels changing (S8). Not the firm's land plan or OS subscription base.
- Mark by hand: the kept parcel ID written inside the kept parcel; each boundary to go crossed through with x marks. No numbers, no list, no areas, no cover codes.
- One line of text under the map: `Boundaries removed, all parcels to be put into <kept ID>`.
- File name `<client code>RLE1Merge.pdf` `[check]` (S13). Uploaded even when the up-to-5 "Merge land parcels" route needs no sketch map.
- GOV.UK merge guidance asks for all existing IDs and areas and the new area on the map; the firm gives the kept ID only. Flag once in the handover, do not block.
- Merged-in IDs and areas go on the RPS screens from Land View (S11); they are often in no scheme document (small yard parcels are left out of SFI).

## How to work out each answer
- **Parcel ID (existing, RPA-issued)**: take it from the latest RPA letter, scheme summary or agreement before the cutoff. To place it on the map: field number = 2 digits easting + 2 digits northing, in 10 m units within the 1 km square. Mark `[check on Land View]`.
- **Parcel ID (new parcel)**: OS 1 km square sheet ref + National Grid field number of the parcel's centre (MAGIC "Where Am I"). The firm's own estimates are rough and need not obey the field-number rule; RPA assigns real IDs after mapping. Flag a mismatch once, low priority; never block.
- **Area**: client's plan, title plan / INSPIRE polygon, or a measured outline on MAGIC; hectares. GOV.UK asks for 2 dp; the firm writes 3 dp or drops a trailing zero. Mark drawn areas "estimated" `[check]`.
- **Land cover code**: from the client's description, mark-ups and photos, earlier firm plans and agreements, dated aerial imagery. Grass with no arable crop in the last 5 years = PG01. TG01 only after an arable crop in the last 5 years (C6). Any crop (maize, cereals, whole crop) = "Arable". Woodland, scrub, ponds, yards, buildings are separate covers if 0.01 ha or more (C7).
- **Which parcels**: only land the client farms with management control (C3, C9). Land already on another SBI: "Add land", not "Register" (C4).

## Failsafes: what to do when a key fact is missing
Never invent. Each missing fact gets the fallback below, a `[check]` or `[surveyor to decide]` tag, and its question id in the handover.

| Missing fact | Failsafe |
|---|---|
| Business name spelling | Client's own email sign-off, then RPA letters. Never a folder name, board entry or old document. `[check spelling]`. Row C1. |
| SBI | RPA letters, agreements, earlier firm documents. New business: `[check: SBI awaited]`. Row C1. |
| Agent access / land permissions | Block the submission in the handover: "Confirm on RPS that we have land permissions". Row S1. |
| Change type unclear | List the likely type and the alternative (e.g. register vs add land), `[surveyor to decide]`. Row S2. |
| Which land | Ask for a marked plan or title plan. Do not draft parcels from a title extent alone. Row C3. |
| Previously registered by someone else | Draft as register new land, flag "Add land route if previously claimed" in the handover. Row C4. |
| Parcel ID (existing) | Latest RPA document before the cutoff; else RPA Land Parcels open data or MAGIC, `[check on Land View]`. Never the firm's own registration plan alone (RPA re-references after mapping). Rows S3, S11. |
| Parcel ID (new) | MAGIC "Where Am I" field number at the parcel centre; else compute from the OS grid, `[check]`. Row S3. |
| Parcel area | `____ ha [check]`. Never estimate by eye. Row S3. |
| Land cover after | `[surveyor to decide]` with the evidence found. Row C5. |
| Crop history for TG01 | Default PG01, `[check]`; say TG01 needs an arable crop in the last 5 years. Row C6. |
| Other covers inside a parcel | List what imagery or the OS base shows (woodland, scrub, ponds, watercourses), ask whether to keep them. For a full land cover change, flag any multi-cover parcel. Rows C7, S9. |
| Change type not in the law table (e.g. record ponds) | Describe the change in words, RPS path `[surveyor to decide]` (likely All other land changes with a sketch map), flag "route untested" in the handover. Row S2. |
| No instruction on file (scope blank) | Give the holding parcel list from the latest RPA record, plus candidate fields (feature on OS base or imagery, not on RPA record) `[check]`. Never pick the scope. Rows S2, C3, S3. |
| Answer ID differs from the RPA record | Keep the answered ID, flag `[check on Land View]` with both IDs and areas. Row S11. |
| Feature size or position | Never drafted. Count per parcel from C3; positions from the client's marked plan. |
| Which new parcel holds a grant item or agreement action after a split | Never drafted. List the items on the old parcels (grant summary, support form, agreement) and write "re-point to the new IDs: `[surveyor to decide]` which parcel(s)". An item may be split over parcels. Row S14. |
| ID status on the office list (estimated or live) | Say where the ID came from; never call it "estimated" unless new land or the answers say so. Row S11. |
| After-areas of old parcels in a split | Not drafted; total of the changed area only. RPA recalculates. Row S3. |
| Boundary type and measurements (split / boundary change) | `____ [check]`; never invent measurements. Row C8. |
| Grass to arable | Flag EIA (Agriculture) screening risk in the handover with the crop history found. Never decide it. Row S10. |
| Effective date | Date of submission, `[surveyor to decide]`. Row S6. |
| Schemes | From the job purpose (grant, SFI, CS); else `[check]`. Row S7. |
| Base map | Layout default for the change type: firm's land plan (land cover change, feature record), mapping-subscription OS base (new land, split), RPS Land View screenshot (merge), `[check]`. Row S8. |
| Number placement and list order | Propose from the client's marked plan, `[surveyor to decide]`. Row S12. |
| Caption, file name | Layout default above; file name `<client code>[initials]RLE1[what].pdf` `[check]`. Row S13. |
| Tenure | Ask. If leased or owned less than 100% and land is being transferred or removed, flag the paper RLE1 / tenure form route (law.md). Row C9. |
| Merge: how many parcels go in (sets the route) | Ask (row S3). Up to 5 adjacent: "Merge land parcels"; more than 5: "All other land changes" with a sketch map. Until answered: `[surveyor to decide]` with both routes. |
| Merge: IDs and areas of the parcels merged in | From Land View only (S11). Never take candidates from the scheme parcel list: small yard parcels merged in are often in no scheme document. One low-priority `[check]` flag at most for a nearby scheme parcel. Row S3. |
| Any count you state (characters in a file name, parcels, hectares, totals) | Compute it with a tool (e.g. `python -c "print(len('...'))"`) or do not state it. "Meets the under-20 rule" is enough. One wrong count fails the section. |
| Fee | Never drafted. The RLE1 answers carry no fee. |

## Style
Short. Answers only, as a form: no letter, no narrative. Table first, then the few fields.
