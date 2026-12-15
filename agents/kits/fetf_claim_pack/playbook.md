# FETF / capital grant claim pack: playbook

Finished 2026-12-14 by the kit finisher after blind cases C1 to C3 (CS Capital Grants: one roofing item; fencing and troughs over several parcels; fencing and gates, further claim). Tidied 2026-12-15 after round 2: C4 (FETF 2025 claim, two GFAs), C5 (FETF 2025 reply to an RPA query), C6 (CS capital first claim, gates, fencing and a gateway over several parcels). FETF 2025 lines are tested in C4 and C5; FETF 2026 lines (claims due 20 January 2027) are from GOV.UK, untested. Generic; no client data. Question IDs (A, O, K) refer to `questions.md`. Live modes are in `coverage.md`; the Failsafes at the end override them.

## What the pack is
A capital or FETF payment claim has three parts:
1. **The claim**: made by the surveyor in the Rural Payments service (CS capital) or on the claim form sent with the GFA (FETF). The drafter never creates, submits, signs or dates it. It drafts the **claim summary** (lines to key in).
2. **The evidence**: photo document, invoices, redacted proof of payment, consents, condition documents. Photos cannot be drafted. The drafter writes the **photo document text and caption list**, the **invoice and payment checklist** and the **evidence checklist**.
3. **The covering email to RPA** that sends the evidence. Drafted, never sent by the drafter.

There is no firm template file. Each photo document is built by hand (.pptx/.odp then PDF). `Templates/Capital Grants - Claim Options Outline 2026.odt` lists item groups and caps only. `Templates/FETF Pro-Forma.docx` is the application pro-forma, not a claim form.

## Which pack
| Scheme | Claim made by | Pack contents |
|---|---|---|
| CS Capital Grants (any agreement year) | Surveyor online in RPS | Claim summary for RPS; photo document; invoice and payment checklist; evidence checklist; covering email |
| FETF (2025 tested twice: C4 claim, C5 query reply; 2026 untested) | Claim form sent with the GFA, filled in by hand, emailed with the evidence | Claim form fill-in sheet (one per GFA, mirrors the form); invoice-to-GFA match table; evidence checklist (serial plates where the spec needs them); photo list (raw JPEGs, no photo document unless O5 says); covering email per GFA |

Decide the scheme and its year from the agreement document or GFA cover (A1), never from the job name: C1 to C3 were filed as grant claim work but were CS capital, not FETF. FETF rules change by year (law.md s2, s2a).

## Draft order
0. **Handover sheet** (removed before issue; PROGRAM.md): Done for you / For you to do / Risks found. Possible fatal issues at the top of Risks (see Failsafes). Include the questions still open and the duplicate-photo list.
1. **Scheme check**: one line naming the scheme, agreement year and why (FETF rules or roofing rules ruled in or out).
2. **Claim header**: holder (exact, A1), SBI, agreement number and version, scheme and year, start and end dates, completion and claim-by dates (A4), items claimed (codes), claim number (O3), farm name and postal address copied verbatim from the named source (A2).
3. **Claim summary** (one row per claim line):
   | Item code | Item | Parcel (OS sheet + parcel) | Agreed qty | Already claimed | Remaining | Claimed now | Unit | Rate | Value | Completion date | Claim-by date | Final for item? |
   Agreed qty, rate and dates from agreement s4/s5 (A3). Already claimed from A5/O2. Claimed now from K1/O1, never from a photo count. Total the value; check the £500 minimum and the part-claim lists (law.md s1, s5: follow the stricter). Under the table: claim profile text (or "none"), other public funding Yes/No (K7), supporting-documents ticks (O7).
4. **Invoice and payment checklist** (one row per invoice):
   | Invoice no. | Supplier | Date | Addressed to | Items / code | Net | VAT | Gross | Paid (date, amount, source) | After agreement start? | Bank details shown? | Gaps |
   Reconcile deposit + balance to the gross. Mark "REDACT before sending" on every file showing a sort code, account number or IBAN (A12). Standard-cost items: invoices are held on file, not sent; the check is "paid before the claim date". FETF: one row per GFA item with make, model, FETF code and serial plate need.
5. **Evidence checklist**: per item, what the item page (or FETF spec), the agreement's free-text notes and the CSF approval form require, against what is on file: on file / missing / not required. Include consents (A10) and named condition documents such as an EA SSAFO letter (A11).
6. **Photo document**: layout from O5 (below). The drafter writes the cover or title slide text, the caption list (file | caption) from the client's K2 answer, counts per parcel / code / stage, and the handover list of photos to leave out and duplicates. It never places photos and never assigns a parcel or stage itself.
7. **Map**: only if O6 says a map page is wanted: put it under "For you to do". Otherwise omit. Never a blank map column.
8. **Covering email to RPA**: form set by sender and attachment set (O4), below. No open markers in the email.
9. **Client request** (only when K1 or K2 is open): the firm's numbered-photo request, below. Drafted into the handover, never sent.

## Fixed points
- Holder name exactly as on the agreement or GFA, in full (a deck title slide included). Item codes, parcels, units exactly as the agreement.
- Address verbatim, line by line, from one named source (award or offer letter). The invoice addressee is not a source.
- Dates: dd/mm/yyyy in tables, "31 October 2026" in prose.
- Current claim number only (O3). Never from an earlier pack.
- No Banks fee anywhere in the pack.

## Photo document layouts (pick from O5)
**A. Surveyor document** (single building or structure item, built by the surveyor):
- House style: Banks letterhead strip, footer "Page n of N", running header "CS CAPITAL CLAIM · <ITEM> PHOTOGRAPHS". PDF.
- **Cover**: BANKS CHARTERED SURVEYORS; "PHOTOGRAPHIC EVIDENCE OF COMPLETED WORKS"; "Countryside Stewardship Capital Grants – payment claim"; farm name and address; block: holder · SBI · agreement (scheme, version) · item / parcel · quantity claimed (units, imperial if the drawings use it, "agreement maximum <x>") · completion / claim-by dates · our ref ("<n> photographs, files dated <date>").
- **1 Purpose of this document**: "This document brings together the photographs of the completed <works> at <farm>, funded under capital item <code> (<name>) of Countryside Stewardship Capital Grants agreement <n>. The works are located within land parcel <OS ref>. It is submitted with the payment claim as the photographic evidence of completed work." Add "Each photograph is numbered, and the schedule in section 3 states what it shows." only if it does.
- **2 The works**: "The works were supplied and erected by <supplier> under invoice <n>. The invoice describes them as follows:" then bullets from the invoice spec line by line (frame and member sizes; bases; secondary members, cladding, rooflights; gutters and where roof water goes; plant, labour, safety). Then measured quantity with dimensions = total; "This is the area claimed under <code>; the agreement allows up to <max>." Then layout facts plain in the photos.
- **3 Schedule of photographs – land parcel <OS ref>**: Photo | Parcel | What it shows. Order: general views, structure, junctions and drainage, close-ups. Captions name the funded item's parts, never a use that differs from the consent. Close: "All <n> photographs were taken within land parcel <OS ref>, the agreement land for <code> shown on the Agreement Map, and show the works as completed."
- **4 Photographs**: four per page, "Photo <n>  Parcel <OS ref>".

**B. Deck, 2 per page, no stage** (admin-built; multi-parcel linear items or several units):
- Title slide: holder; "Capital Claim"; "Codes: <code>, <code>". No cover table, Purpose, Works or schedule.
- Two photos per slide, caption `<sheet><parcel> – <code>` (sheet and parcel run together). Completed-work photos only. Order follows the client's marked set.

**C. Deck, 4 per page, with stage** (use when the client sent before or during photos):
- Title slide: holder in full; "Capital Claim"; "SBI: <SBI>"; "Claim Number: <current no.>"; "Option Codes: <code>, <code>".
- Page 2 "Map" (the client's marked map or the options map) if O6 says so, with the first photos beside it.
- Four per page in the client's file order (duplicates removed only if O8 says so). Caption `<sheet><parcel> – <code> – <Before/During/Completed> Works`; codes joined "FG2/FG12" where one photo shows both.

Default if O5 is blank: B for linear items or several units without stages, C if stages were sent, A for a single building item. Say which in the handover.

## Covering email (pick from O4)
Draft only. Every attachment named exists and is redacted. Anything extra (reconciliation, RPS date, options) goes to the handover.

| Form | When | Subject | Body |
|---|---|---|---|
| Short admin | Admin sender | `<job ref> - <holder> - SBI:<SBI> Claim number:<n>` | "Dear Sir/Madam" / "Please find attached the evidence for the Capital Claim of the above mentioned client." / "Should you require anything further please let me know." / "Kind Regards" / name / "Administration Assistant". Attachments: photo PDF, invoice(s), statement(s), redacted. |
| Short surveyor | Surveyor sender, photo-only evidence (standard-cost items) | `<job ref> - CAPITAL CLAIM - <holder> - SBI: <SBI> - Claim number: <n>` | "Dear Sir / Madam" / "Please see the attached photographic evidence in relation to the above-mentioned claim." / "If you require anything further then please do not hesitate to get in touch." / "Kind Regards" / signature. Attachment: photo PDF only (suggest the JPEGs as well in the handover, dos 28; never in the email). Where RP1 (or another item with a PROW note) is claimed and K12 confirms no path, add before the sign-off: "The <code> work in <parcel(s)> was not carried out on a public right of way." Invoices arriving later: reply on the same thread "Invoice and bank statement attached." (redacted). |
| Long surveyor | Surveyor sender with invoices, statements, consents or condition documents | `<job ref> - <farm> - CS Capital Grants claim <code(s)> - Agreement <n> - SBI <SBI> - Claim number: <n>` | Greeting; block (holder / SBI / agreement and scheme / item, parcel); "I act as agent for <holder>. The payment claim for the above agreement was submitted on the Rural Payments service on <date>. The <item> was completed within the agreement completion date of <date>."; per item "This is the final claim for <item>." where it is; "Please find attached the supporting evidence for the claim:" then one numbered line per attachment (photo document; each invoice with number, supplier, date, net + VAT, gross; each statement with date, payee, amount; each consent; each condition document); "The <n> payments total £<x>, which matches the invoice total." only if they reconcile; extension status in one sentence if relevant; "I would be grateful if you could confirm receipt and let me know if you need anything further to process the claim."; "Kind Regards". |

FETF (firm form, C4): one email per GFA, surveyor sender, to the claim address for the GFA year (2025: FETFClaims@rpa.gov.uk). Subject `<job ref> - <business> - FETF CLAIM - <FETF ref> - SBI: <SBI>`. Body: "Dear Sir / Madam" / "Please see the attached claim form and evidence relating to the above FETF Grant." / "If you require anything further, then please do not hesitate to get in touch." / "Kind Regards". Attachments: completed claim form PDF (where an item was removed, the RPA amendment email printed behind it), that GFA's invoice(s), redacted statement, raw JPEG photos. No photo document, no map.

FETF query reply (firm form, C5, admin sender): reply to the address in the RPA letter (2025: FETFClaims@rpa.gov.uk), one reply covering every point. Subject `Request for further information for FETF ref: <FETF ref>, <business as RPA prints it>. SBI:<SBI>`. Body: "Dear Sir/Madam" / "We received an email requesting more details for <holder>" / block (Business name / FETF reference number / SBI) / "Please see below" / RPA's points quoted in full / "Please find attached evidence of all of the above. Should you need any further information please let me know." (only when every point is ticked, dos 49) / "Kind regards" / sender's full name and title. Attachments: only the new client evidence as loose JPGs, named `<Surname> <what>.jpg` (invoice, invoice 2, payment confirmation, photo, serial number), each viewed and redacted. Nothing already sent; no claim form. Draft a pre-send table: RPA point | file | what the file shows (viewed by) | met?

## Client request for parcels and quantities (firm practice)
When photos lack parcels or quantities are unconfirmed: a numbered PDF of the photos received (file order); "please let me know which field parcel each photo relates to (last 4 digits), and whether any photo is not part of this claim"; the remaining quantity per field (agreed minus earlier claims) with "how much of each is now done?"; "we have <n> photo(s) of <item>; please send one of each other <item>". Gates: "each gate in full, close up from the front, one photo per gate, with its field". Gateways (RP1): "the finished surface in the gateway, with its field; is a footpath or bridleway through it?" (K12). Draft it in the handover as K1/K2/K3/K12.

## Failsafes
These override every live mode in `coverage.md`. When one fires, the section becomes a box "SURVEYOR TO WRITE: <section>" with the facts gathered (with sources) and exactly what is needed.

| # | Trigger | Do this |
|---|---|---|
| 1 | Any question row the section needs is neither answered nor N/A | No draft (question sheet gate). |
| 2 | Scheme is FETF (A1) | Whole pack SURVEYOR: 2 FETF cases tested (C4 claim, C5 query reply, both FETF 2025); 3 clean in a row needed. C4 header and emails failed (job ref); C5 photo list failed (image described from the client's label). Gather law.md s2 / s2a facts (for the GFA year) into the boxes. |
| 3 | Any attachment shows a sort code, account number or IBAN (A12) | Top of Risks: "REDACT before sending: <file>". Never list it unredacted in the email. RPA rejects the whole email unread. |
| 4 | Consent's described use or building differs from the item (A10), or a condition document named by the agreement or CSF form is missing (A11) | Top of Risks (fatal). Evidence checklist marks it missing. Email SURVEYOR until O10 is answered. |
| 5 | Any invoice, order or payment date before the agreement start (A8) | Top of Risks (fatal). Claim summary line SURVEYOR. |
| 6 | Claim-by date passed and no written extension (A4) | Top of Risks with the late reduction band (law.md s1). A requested extension is never treated as granted. |
| 7 | A unit sits in a parcel with no such item line in agreement s5 (A14) | Top of Risks. No caption or claim line for it until O9 is answered. |
| 8 | Duplicate images (A13) | List pairs in the handover. One image never evidences two units. Identical images get identical captions. Keep or drop per O8. |
| 9 | Paired gates in one opening | Count one unit per opening (law.md s6); flag in the handover. |
| 10 | Part-claim-barred item claimed below the agreed quantity | Mark "Final" in the claim summary; Risks line; the long email says the works are complete and this is the final claim. |
| 11 | Further claim on an agreement with an earlier claim and K4 open | Claim summary SURVEYOR; ask K4. |
| 12 | K2 (parcel and stage per photo) not answered | Caption list SURVEYOR. Never assign a parcel or stage from the drafter's own reading of a photo, and never write "before photos are x to y" anywhere. |
| 13 | A photo shows the work part-done | Handover: "leave out of the claim" unless K2 says it is a during-work photo the item needs. |
| 14 | Client says work is not yet paid (K5) | Top of Risks: the claim must wait (RPS: pay before claiming). Otherwise ask for invoices in parallel; never "hold the claim for invoices". |
| 15 | Earlier Banks claim pack on file | Layout ideas only. Never copy its claim number, option codes, captions or caption format. |
| 16 | Answer conflicts with the agreement document | Follow the document; flag the conflict in the handover. |
| 17 | Address sources disagree (A2) | Header and cover SURVEYOR; show both with sources. |
| 18 | Fee requested anywhere in the pack | Never. The pack carries no fee. A claim fee is invoiced separately from a human-set value only. |
| 19 | RPA generic "quick update" notice in the inputs | One line in "For you to do"; not a risk. |
| 20 | Any instruction to send, submit, upload or sign | Never. The surveyor claims on RPS and sends. |
| 21 | FETF item spec requires a serial number and no plate photo or number is on file | Top of Risks; client request (K8) the same day. A stock or order number is not a serial. |
| 22 | FETF invoice not addressed to the GFA business, or no make and model | Risk; K10 (re-issue) before sending; form make/model from plate or spec sheet. RPA queries both. |
| 23 | Job ref on file is the bare client number | Use the job folder code with suffix; header and subject SURVEYOR if unsure. |
| 24 | FETF GFA from an earlier scheme year than law.md s2 | Use that year's claim guidance (law.md s2a for 2025); address and deadline from the GFA emails. |
| 25 | Any photo list or caption that says what an image shows, and the image not viewed (O11 open on a query reply; K2 label only on a claim) | Photo list and email SURVEYOR. Handover: "view each file; match to point, item code and parcel". Never describe an image from the client's label. (C5) |
| 26 | Serial items queried > serial images received, or an item has no plate | Top of Risks. K8 (no-plate route: number where marked + supplier statement). Email may not say "all of the above". |
| 27 | Queried item is one part of a two-part system (head/indicator v bars/platform) | Risk: name both parts and their look in the client request; the photo must show the queried part. |
| 28 | A claim line (item + parcel, per RPS) has no completed-work photo captioned with that parcel and code | Top of Risks. Client request (K3) for that line. Email SURVEYOR until each line has a photo or the line is taken off the claim. (C6) |
| 29 | Caption parcel for an item differs from its RPS claim-line parcel, or the claim-line parcel is known only from a photo label | Top of Risks. Claim summary cell and caption `[check: O1]`. Never caption from the label alone. (C6) |
| 30 | RP1 (or a gateway/track item with a PROW note) and K12 not answered | Evidence checklist row "missing: Highways advice or written not-on-PROW confirmation (K12)". Risk. Email SURVEYOR until K12 answered; then the email carries the confirmation line (dos 50). (C6) |
| 31 | Any attachment not PDF, Word, Excel, JPEG, PNG, GIF or Zip (e.g. .odp, .pptx, .heic) | Convert before sending; RPA deletes the email. (C6) |
