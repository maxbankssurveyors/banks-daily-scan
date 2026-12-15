# FETF / capital grant claim pack: question sheet template

One sheet per claim or RPA query reply. Written 2026-12-14 by the kit finisher from the blind-test answer files (C1 to C3, CS Capital Grants claims); tidied 2026-12-15 after round 2 (C4 FETF 2025 claim, C5 FETF 2025 query reply, C6 CS capital first claim). Only what the pack (or its handover sheet) needs. Generic; no client data.

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs (agreement document, award letter, CSF form, invoices, statements, photos, earlier packs, emails, item pages) and names the file or page used. Staff tick to confirm, or correct.
- **OFFICE** rows: the job surveyor or admin answers. The agent may suggest a value, marked "suggested".
- **CLIENT** rows: ask the client, using the firm's numbered-photo request (playbook) where K1 to K3 are open. Tick N/A when the row does not apply.
- No draft until every row is ticked or N/A (question sheet gate).
- Staff check each AGENT row against its source, not only its `[check]` flag. In round 2 the simulated staff check passed every wrong pre-fill (job ref, grant rate, "no EXIF", a "no clash" read from a photo label).
- No fee row: the pack carries no Banks fee. A claim fee is invoiced separately from a human-set value only.
- For `answers_check`, save the filled sheet as `answers.md` with the ID (A1, O2, K1) as the first cell of each row.

## AGENT (pre-filled, staff confirm)
| ID | Done | Question | Answer | Source | N/A |
|---|---|---|---|---|---|
| A1 | [ ] | Scheme and agreement year (CS Capital Grants 20xx or FETF <year> theme), agreement number and version (or FETF reference), holder name in full as on the agreement, SBI, start and end dates, job ref (job folder code with suffix, not the client number). Any other agreement or application for this SBI on file? Which one is this claim on? | | AGENT | [ ] |
| A2 | [ ] | Farm name and postal address, copied verbatim from the award or offer letter. Name the source. Do other sources differ? | | AGENT | [ ] |
| A3 | [ ] | Agreed items schedule (s4/s5): code, parcel, quantity, unit, rate, completion and claim-by dates. Free-text notes against any item. Part-claim-barred items (AHG and RPS lists). | | AGENT | [ ] |
| A4 | [ ] | Extension: requested? Granted in writing? Current completion and claim-by dates. Is the claim late (band)? | | AGENT | [ ] |
| A5 | [ ] | Earlier claims on this agreement found on file (claim no., date, items, parcels, quantities). Remaining quantity per item and parcel (agreed minus earlier). | | AGENT | [ ] |
| A6 | [ ] | Invoices on file: number, supplier, date, addressee, VAT no., lines, net, VAT, gross. FETF: make, model, FETF code per item; addressed to the GFA business? Supplier VAT no. from its letterhead/footer. Grant rate from the spec "Percentage paid towards item"; actual or average cost? | | AGENT | [ ] |
| A7 | [ ] | Payments on file: date, payee, amount, deposit and balance. Do they reconcile to the invoice gross? Paid before the claim? | | AGENT | [ ] |
| A8 | [ ] | Is every invoice, order and payment date after the agreement start (or GFA date)? List any earlier. | | AGENT | [ ] |
| A9 | [ ] | Does the invoice cover all labour, or was own labour used? | | AGENT | [ ] |
| A10 | [ ] | Consent: did the work need planning or another consent? Decision notice on file? Does its described use and building match the item as built? | | AGENT | [ ] |
| A11 | [ ] | Evidence the item page, the agreement notes and the CSF approval form require (e.g. EA SSAFO letter, before or during photos). On file or missing? | | AGENT | [ ] |
| A12 | [ ] | Which attachments show a sort code, account number or IBAN (invoices and statements, image pages included)? | | AGENT | [ ] |
| A13 | [ ] | Photos held: count per batch and date; duplicate pairs (image-hash); photos per unit vs units agreed; photos showing work part-done. Photo dates from EXIF DateTimeOriginal (Exif sub-IFD). | | AGENT | [ ] |
| A14 | [ ] | Any unit placed (by photos, map or messages) in a parcel with no such item in s5? Any paired gates in one opening? Any claim line (item + parcel) with no completed photo labelled for it? Never say "no clash" from a photo label alone: the claim-line parcel is O1. | | AGENT | [ ] |

## OFFICE (staff answer)
| ID | Done | Question | Answer | Source | N/A |
|---|---|---|---|---|---|
| O1 | [ ] | Items, parcels and quantity in this claim as keyed on RPS (one line per item + parcel), and part or final for each item. The parcel comes from RPS, not a photo label. (Suggested from K1 and A5.) | | OFFICE | [ ] |
| O2 | [ ] | Already claimed and paid per RPS on this agreement. Is the A5 remaining quantity right? | | OFFICE | [ ] |
| O3 | [ ] | Claim number (current, from RPS) and date submitted on RPS. Query reply: business name exactly as RPA prints it in the letter. | | OFFICE | [ ] |
| O4 | [ ] | Who sends the evidence email (surveyor or admin), and what is attached (photo PDF only, or with invoices, statements, consents, condition documents)? | | OFFICE | [ ] |
| O5 | [ ] | Photo document layout: surveyor document (A), deck 2 per page no stage (B), or deck 4 per page with stage (C)? | | OFFICE | [ ] |
| O6 | [ ] | Map page (client's marked map or options map) in the photo document? | | OFFICE | [ ] |
| O7 | [ ] | RPS form: claim profile text (items not fully claimed, and why), supporting-documents ticks. FETF: claim form hand entries per item (make and model, serial, invoice no., date on site/installed, payment date) and counts. | | OFFICE | [ ] |
| O8 | [ ] | Duplicate images in A13: keep one of each, or keep all? (N/A if none.) | | OFFICE | [ ] |
| O9 | [ ] | Unit in a parcel with no such item (A14): leave out, or claim under the neighbouring agreement parcel it sits on the boundary of? (N/A if none.) | | OFFICE | [ ] |
| O10 | [ ] | Consent mismatch (A10) or missing condition document (A11): what is the plan (new consent, council letter, ask EA, hold)? (N/A if none.) | | OFFICE | [ ] |
| O11 | [ ] | (Query reply, FETF or CS) Staff have opened each new file: for each RPA point, which file answers it and what it shows (item code, make, serial readable)? Any point not met? (N/A unless replying to an RPA query.) | | OFFICE | [ ] |

## CLIENT
| ID | Done | Question | Answer | Source | N/A |
|---|---|---|---|---|---|
| K1 | [ ] | Here is the remaining quantity for each field. How much of each item is now finished, in which fields? | | CLIENT | [ ] |
| K2 | [ ] | For each numbered photo: which field (last 4 digits), and is it before, during or after the work? Is any photo not part of this claim? | | CLIENT | [ ] |
| K3 | [ ] | We have <n> photo(s) of <item>. Please send one photo of each other <item> (each gate in full, close up from the front; each trough; each finished gateway surface), with its field. Every field with a claim line needs its own completed photo. (N/A if every unit and every claim line has a photo.) | | CLIENT | [ ] |
| K4 | [ ] | Are all the lengths and units in this claim new, and none of them in the earlier claim? (Using left-over materials is fine.) (N/A if first claim.) | | CLIENT | [ ] |
| K5 | [ ] | Has every invoice for this work been paid in full? On what date? Please send any invoice and bank page not already sent. When was the work ordered or started? (N/A if A6 to A8 show it all.) | | CLIENT | [ ] |
| K6 | [ ] | Did you or your staff do any of the work? If so, please send signed timesheets. (N/A if A9 shows contractor labour only.) | | CLIENT | [ ] |
| K7 | [ ] | Has any of this work had other public funding or another grant? | | CLIENT | [ ] |
| K8 | [ ] | (FETF) Please send photos of each item out of its packaging, in place, and a clear photo of the serial number plate (or the certificate of conformity) for <items whose spec asks>, one photo per item. If an item has no plate, a photo of the number where it is marked (stamped or written on the casing) and a short note from the supplier saying no plate is fitted. Where an item is one part of a system (e.g. weigh bars, not the weigh head), the photo must show that part. No people in shot; photographed where it is used, not indoors on a table. (N/A unless FETF.) | | CLIENT | [ ] |
| K9 | [ ] | (Roofing over a store or yard) Is the floor under the new roof concrete or another impermeable surface, and when was it laid? Please send a photo. (N/A unless roofing.) | | CLIENT | [ ] |
| K10 | [ ] | (FETF) The invoice for <item> is not addressed to <GFA business> / has no make and model. Can the supplier re-issue it, with make, model and FETF item code, before the deadline? (N/A if invoices are complete.) | | CLIENT | [ ] |
| K11 | [ ] | (FETF query reply) For each file you send, which item and which RPA point is it for? (N/A unless replying to an RPA query.) | | CLIENT | [ ] |
| K12 | [ ] | (RP1 or any gateway/track item) Where is each gateway you have done (field and which side)? Does a public footpath or bridleway pass through it? If yes, we need the Highways Authority's advice. (N/A if no such item claimed.) | | CLIENT | [ ] |

## Old IDs (blind tests C1 to C3)
S1 = A1; S3 = A4; S4 = A5/O2; S2 = O1; S5 = O3; S6, S10 = A10 (decision O10); S7 = O4; S9 = A11; S11 = A12; S12 = O6; S13 = O5; S14 = O7; S15 = A14/O9; S16 = A13/O8.
C1 = K1; C2 and C2 (firm form) = K2; C3, C4, C5, C12 = A6/A7/A8 then K5; C6 = A9/K6; C7 = K8; C8 = K9; C9 = K3; C10 = K7; C11 = K4.
Dropped: S8 (Banks fee): the pack never carries a fee. Added: A2 (address), A3 (schedule), A13, A14 (photo checks found as facts in C2, C3).
