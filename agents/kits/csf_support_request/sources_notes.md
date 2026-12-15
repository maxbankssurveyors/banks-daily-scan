# CSF support request: data source notes

Additions to SOURCES.md for this kit. Tested 2026-12-14; rows added 2026-12-15 (case C4, round 2).

| Need | Source | How | Rel. |
|---|---|---|---|
| CSF process, form link, local mailboxes | GOV.UK content API | `https://www.gov.uk/api/content/guidance/catchment-sensitive-farming-reduce-agricultural-water-pollution`; `details.body` (strip tags); `details.change_history` dates the form editions (5 and 12 Mar 2026). Tested. | A |
| Page at the cutoff | Web archive | `https://web.archive.org/web/<yyyymmdd>/https://www.gov.uk/guidance/catchment-sensitive-farming-reduce-agricultural-water-pollution` | A |
| Items needing CSF support | Capital Grants applicant's guide s4.2 and Annex 2 Table 1 | See sfi_advice_letter/sources_notes.md (archive URL for the guide). | A |
| Item names and codes | GOV.UK capital item pages | `/countryside-stewardship-grants/<slug>`; find with the search API `q=<CODE>`. | A |
| Field names and layout | The form PDF | PyMuPDF: `page.widgets()` gives field names, values and rects. Render the page to read Yes/No. | A |
| Area and parcels | Client land plans, agreement summaries in inputs | RPA land data needs a login: do not use. | B |
| Reading a filled form back | pypdf `get_fields()` plus widget `/Rect` and `/AP /N` keys | Radios: left widget = Yes, right = No; on-state names differ per question (`CSF contact` No = /1; others No = /0). Tested on a filled March 2026 form, Dec 2026 (blind case C1). | A |
| Current head count | Client only | Planning reports and earlier CSF/RPA forms gave conflicting, outdated figures in case C1. Do not use them for the form. | C |
| CSF history | Office answer | Documents on file (old-form request, CSF approval) did not match the firm's answer in case C1. Documents are evidence for the handover sheet only. | C |
| Item codes on client plans | Land plans and SFI plans in inputs (often image-only PDFs: render to PNG and read) | Codes and building sizes are marked by hand. Check each code against Table 1; only Table 1 codes go on the form. Seen in blind case C2 (Dec 2026). | B |
| Area farmed | Client (C3) | Land plans gave fields but no total in case C2; area came from the client. | C |
| Earlier unsent drafts | Office answer (C5a) | An unsent draft on an older form edition in the job folder is not CSF contact (case C2). | C |
| Repeat request (earlier CSF form on file) | Earlier CSF form in the job folder | Firm reused its farm description and item line word for word on the new edition (case C3). Reuse facts and wording, not the old layout. | B |
| Items for an RPA re-request | RPA "more information" email in inputs | The letter names the items; only those went on the form (case C3). | A |
| CSF history after a visit and signed support | Office answer (C5a) | Signed CSF support form and visit within 24 months on file, yet the firm answered Yes / No / No / No / No (case C3). Documents are evidence only. | C |
| Form at a pre-March 2026 date | Web archive snapshot of the GOV.UK CSF page | Snapshot before the form date gives the June 2025 form link (assets.publishing.service.gov.uk PDF). Read its fields with PyMuPDF. Tested case C4 (Dec 2026). | A |
| Postal locality with no address record | `agents.facts.postcode_at` forward lookup | OSM gave the road and a nearby town, both wrong for the postal address (case C4). The postcode's ward and its post town matched the RPA-style address. Leads only: `[check]`. | B |
| How the firm names the farmer | Filled firm forms | "Mr <Surname>" in both prose boxes even when the RPA name is initials (case C4). Title comes from C1. | B |
| Postal address vs title register | Land Registry official copy (register) in inputs | Property description gave a different road from the postal address the firm used (case C5, Dec 2026). Lead only, `[check]`. | C |
| Enterprise from photos | Farm photos in inputs | Showed grass and stock only; the farm was mixed with arable (case C5). Ask the client. | C |
| S3 wording on a repeat request | Office S3 answer | Staff wrote a finished line starting with the item code; the firm put it on the form exactly, one block, no lead-in (case C6, Dec 2026). | B |
| Ticks on a repeat request | Item-type rule | Earlier same-item form ticked one box; the firm ticked 1, 3, 5 (case C6). Do not copy earlier ticks. | B |
| CSF history on a repeat request | Office answer (C5) | Earlier forms within 24 months said EA Yes; the firm answered Yes / No / No / No / No (case C6). Fourth case where the office answer beat the file. | C |
