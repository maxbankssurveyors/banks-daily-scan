# RLE1 land change answers: question sheet

Template. One sheet per land change request, filled before drafting. Ids (C = client-side fact, S = surveyor/office-side fact) are the ids used in facts.md, playbook.md, dos_donts.md and coverage.md. Source tags come from the blind-case answer sheets (C1 to C6). Generic; no client data. Tidied by the kit finisher 2026-12-15.

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs, the master spreadsheet or free public data (MAGIC, GOV.UK), and names the file, email or source it used. Staff confirm by ticking the box, or correct it. An AGENT row the agent cannot fill becomes a question to the client (C rows) or surveyor (S rows).
- **OFFICE** rows: staff answer. The agent may suggest a value, but the sheet is not complete until staff tick it.
- **CLIENT** rows: asked only when the row applies. Otherwise tick N/A.
- No draft until every row is ticked or marked N/A (question sheet gate).
- With no instruction on file, leave S2, C3 and S3 answer cells blank and put candidate parcels under a "Leads" heading below the sheet (never in an answer cell).
- Never ask for, or record, an RPS password or CRN-and-password pair.
- When the sheet is filed as `answers.md`, keep the id at the start of each question cell, and also write each answer as a line `- <id>: <answer>` under the table so `python -m agents.facts.answers_check` can read it.

## AGENT (pre-filled, staff confirm)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C1. Business name exactly as registered with RPA (and as the client signs it), and SBI (9 digits; or "awaited" for a new business). | | AGENT | [ ] |
| [ ] | S1. Is the business registered on RPS with the firm added as agent, with land permissions working? | | AGENT | [ ] |
| [ ] | S2. Change type(s): register new land, add land, merge, split (re-parcel an area into new parcels), full land cover change, multiple covers in one parcel, boundary change, hedgerows, record features (e.g. ponds) on existing parcels. One request per type. | | AGENT | [ ] |
| [ ] | C3. Which land: the fields to register or change, from the client's marked plan, photos or title plan (name the plan used). For a feature record: which features in which fields, and how many per field (e.g. 2 ponds). | | AGENT | [ ] |
| [ ] | S3. Parcel list in map order: parcel ID (RPA-issued, or estimated from MAGIC for new land) and area in ha, with the source of each. For a split: the parcels now and the total area changing; the new list comes from S11 / S12. For a merge: the parcel ID kept, and how many parcels go into it (up to 5 = Merge land parcels route; more = All other land changes). | | AGENT | [ ] |
| [ ] | C5. Land cover per parcel, now and after (permanent grass PG01, temporary grass TG01, arable, other), from the client's description, mark-ups, photos or earlier plans. | | AGENT | [ ] |
| [ ] | C7. Other covers inside any parcel (woodland, scrub, pond, watercourse, yard, building) seen on photos, OS base or imagery: keep as separate covers? | | AGENT | [ ] |
| [ ] | S7. Schemes the update relates to (SFI, Capital Grants, CS, other). | | AGENT | [ ] |
| [ ] | C8. Only for split or boundary change: each new or removed boundary, its type (fence, hedge, wall, ditch) and measurements in metres from a fixed point. | | AGENT | [ ] |
| [ ] | S9. Only for full land cover change: does any parcel still hold a second cover? (If yes, use "multiple land covers in one parcel" with a sketch map.) | | AGENT | [ ] |
| [ ] | S10. Only if grass goes to arable: evidence on cultivation in the last 15 years and area (2 ha or more). Surveyor decides on EIA (Agriculture) screening. | | AGENT | [ ] |

## OFFICE (staff answer)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S6. Effective date of the change (default: date of submission). | | OFFICE | [ ] |
| [ ] | S8. Base map for the sketch map: the firm's land plan for the holding, the mapping-subscription OS base, or an RPS Land View screenshot (seen for a merge)? | | OFFICE | [ ] |
| [ ] | S11. Only for existing parcels: are the parcel IDs still current on RPS Land View (RPA may have re-referenced them)? | | OFFICE | [ ] |
| [ ] | S12. Numbers on the map or list only? Which number goes on which field, and the list order (agent proposes from the client's plan). | | OFFICE | [ ] |
| [ ] | S13. Caption (default `<job ref> - <client name> RLE1`; `RLE1 – <name>` for land cover change; `RLE1- <client code>` seen for a feature record and a merge), upload file name (default `<client code>[initials]RLE1[what].pdf`; merge seen as `<client code>RLE1Merge.pdf` with one text line under the map), list columns, and land cover code on each list line (default yes)? | | OFFICE | [ ] |
| [ ] | S14. Only when grant items or agreement actions sit on a parcel being split or changed: which new parcel(s) will hold each item (an item may be split), and who amends the grant application and adviser support form? | | OFFICE | [ ] |

## CLIENT (only when the row applies)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C4. Was any of this land claimed or registered by someone else before you (previous owner or tenant)? Who? (Decides register new land vs add land.) | | CLIENT | [ ] |
| [ ] | C6. Only for fields to show as temporary grass: what crop was last grown and in which year? | | CLIENT | [ ] |
| [ ] | C9. Do you own or rent this land, wholly or in part, and from when? | | CLIENT | [ ] |

Retired ids (merged, do not reuse): C2 into S1; C5a and S4 into C5; S5 into C8.
