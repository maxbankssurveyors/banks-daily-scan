# FETF / capital grant claim pack: dos and don'ts

Cleaned 2026-12-14 by the kit finisher from blind cases C1 to C3 (CS Capital Grants claims); tidied 2026-12-15 after round 2 (C4, C5 FETF 2025; C6 CS capital). Numbers are stable: other kit files cite them. Generic; no client data. Read with `../DOS_DONTS_ALL.md`; where this file is stricter, it wins. Question IDs refer to `questions.md`; playbook Failsafes override everything here.

## DO
### Agreement and claim lines
1. Read the agreement document (or GFA) first: every page, including free-text notes against items. Take item codes, parcels, quantities, rates and dates only from it.
2. Treat the question sheet as a source to check. If the agreement document contradicts an answer (e.g. number of items), follow the document and flag the conflict. (C1)
3. Check every item and parcel pairing against agreement s5 before any caption or claim line. A unit in a parcel with no such item line is a top Risk: leave it out, or enter it under the neighbouring agreement parcel if it sits on the boundary (O9). (C3)
4. For each item and parcel compute remaining = agreed minus earlier claims. Final claim only once the client confirms each remaining quantity is done. (C2)
5. Check the claim-by date and any extension. Put a late reduction band at the top of the handover.
6. Check the £500 minimum and both part-claim lists (AHG and RPS form; follow the stricter). Say per item whether the claim is final. (C1)
7. Count gates by opening: double gates are one FG12 unit. (C3)
8. On a further claim, ask the client to confirm every length and unit is new (K4). Left-over materials may be used; a length or unit may not be claimed twice. (C3)
9. Claim only on the agreement whose items were done. A client may have an older agreement being claimed and a newer application under way. (C2)

### Invoices, payment, consents
10. Check every invoice, order and payment date against the agreement start (capital) or GFA date (FETF).
11. Reconcile deposit plus balance to the invoice gross. List what is missing.
12. Check every attachment, invoices and statements alike, image pages included, for sort code, account number or IBAN. Write "REDACT before sending" against each. (C1, C2)
13. For standard-cost items the check is "paid before the claim date". Draft photo-only evidence; ask for invoices and bank proof in parallel to hold on file (K5). (C3)
14. Compare the consent's described use and building with the item, the invoice and the photos. Any mismatch is a fatal risk (O10). (C1)
15. List every document named by the agreement notes or the CSF approval form "Additional requirements" (e.g. EA SSAFO letter) in the evidence checklist; a missing one goes to the top of Risks. (C1)
16. Build the evidence checklist from the item page "Evidence you must keep" (or FETF spec) for the version in force at the cutoff.

### Photo document
17. Pick the layout from O5 (playbook A, B or C). Default and the reason go in the handover. (C2, C3)
18. Write "The works" (layout A) from the invoice spec line by line, then the measured quantity against the agreement maximum. (C1)
19. Order layout A photos general views, structure, then close-ups. Layouts B and C follow the client's file order. (C1, C3)
20. Captions name the funded item's visible parts (frame, sheets, gutters, posts, netting, gate, trough). Never name a use that differs from the consent. (C1)
21. In the working index describe only what is plainly in shot. Any posts, wire or netting in shot rules out "before" or "no fence". Stage comes only from K2. (C3)
22. Run an image-hash duplicate check over every photo batch together. List each pair; identical images get identical descriptions. (C3)
23. Count photos per unit against units agreed; ask K3 for any missing unit photo. (C2)
24. Flag part-done photos as "leave out" in the handover. (C2)
25. Put the current claim number on the cover or title slide and in the email subject. (C3)
26. Copy the farm name and address verbatim, line by line, from one named source. (C2)
27. Write only what the document contains: no "each photograph is numbered" unless it is. (C2)
28. Advise sending the photos as individual JPEGs as well as the PDF. (C1: RPA could not trace photos inside a PDF.)

### Email and handover
29. Let O4 (sender and attachment set) set the email form: short admin, short surveyor (photo-only), or long surveyor (with invoices, statements, consents). (C2, C3)
30. In the long form, list each attachment on its own numbered line with its key figure. (C1)
31. When K1 or K2 is open, draft the firm's numbered-photo client request in the handover. (C2)
32. Put the open questions and every judgement call in the handover, not the body.

### FETF claims (C4)
33. Job ref = the job folder code with its suffix (e.g. `Cnnn-n`), never the bare client number. Use it in the header and the email subject. (C4)
34. FETF: take the address, deadline and item-code year from the claim guidance for the GFA's own scheme year (law.md s2, s2a). (C4)
35. FETF: read every claimed item's spec. If it says "You must provide this item's serial number", a plate photo (or certificate of conformity) must go with the claim. None on file: top Risk, and ask the client the same day. A dealer stock number is not a serial number. (C4)
36. FETF: invoice addressed to anyone but the GFA business: Risk. Ask the supplier for a re-issued invoice to the GFA business before sending; if there is no time, draft a one-line explanation for the surveyor. RPA queries it. (C4)
37. FETF: invoice with no make or model: Risk. Get the make and model from the plate, photos or supplier spec sheet, give them on the form, and add a spec sheet or link showing the spec is met. A generic description ("heat recovery system") gets queried. (C4)
38. Redacted statements keep the name and the last four digits visible. Check the redacted copy itself. (C4)
39. Grant rate comes from the spec line "Percentage paid towards item" (or the GFA table). Never work it back from grant / cost. (C4)
40. The supplier's VAT number is in its letterhead or footer. A VAT number in the "invoice to" or account block is the customer's. Read it; do not leave a choice. (C4)
41. Read photo dates from EXIF DateTimeOriginal in the Exif sub-IFD (Pillow `getexif().get_ifd(0x8769)[36867]`), not only base tag 306, before writing "no EXIF date". (C4)
42. FETF: each GFA's email carries only that GFA's claim form, invoices and photos; the shared statement goes with each. (C4)
43. FETF claim form fill-in sheet mirrors the form: counts (invoices, statements, photos), then per item row make and model, serial ("—" if the spec needs none), invoice number, date on site or installed, date payment shown on statement. Removed items: row struck through. (C4)

### Query replies and photo viewing (C5; holds for CS queries too)
44. Query reply (and any photo list): someone opens every new client image before it goes and writes what it shows (item, make, plate). Match each file to one RPA point and one item code. A client's file name or label is not evidence of what the image shows. (C5)
45. Where two GFA items are parts of one system (a weigh head or indicator and weigh bars or a platform; a reader and its software), the photo must show the part RPA queried. A photo of the part already sent is the commonest wrong file. Name the look of each part in the client request. (C5)
46. Count the serial items in the query and the serial images received. One image evidences one plate unless both are readable in it. (C5)
47. No plate fitted: photograph the number wherever the maker put it (stamped, engraved, hand-written on the casing) and get the supplier's short written statement that no plate is fitted; quote it in the reply. RPA's letter allows "state and show". (C5)
48. Reply to the address the RPA query names (FETF 2025: FETFClaims@rpa.gov.uk), with RPA's FETF ref, business name and SBI in the subject. Check the job ref against the folder code. (C5)
49. Write "attached evidence of all of the above" only when every point is ticked against a viewed file. Otherwise hold (deadline allowing), or say in one line what follows and when. (C5)

### Claim lines, parcels, gateways and file formats (C6)
50. RP1 (and any gateway or track item whose agreement note names a public right of way): the claim needs either the Highways Authority's advice or a written confirmation that no public right of way passes through each claimed gateway. Ask the client where each gateway is and whether a footpath or bridleway crosses it (K12). Once confirmed, put one line in the covering email: "The <code> work in <parcel> was not carried out on a public right of way." A PROW tool result is support only, never the confirmation. Never write "likely not required" in the evidence checklist. (C6)
51. Take each claim line's parcel from the RPS claim as keyed (O1), never from a client's photo label. The caption parcel for an item must equal its claim-line parcel. A mismatch is a top Risk: RPA queries "a different parcel number". (C6)
52. Every claim line (item + parcel) needs at least one completed-work photo captioned with that parcel and code. List each line with none as a top Risk; RPA queries every one. (C6)
53. FG12: one photo per gate, the whole gate, close up from the front, captioned with its parcel. A gate seen in a fence photo or from across a field does not count. Use these words in the client request. (C6)
54. RP1: the completed photo must show the finished surface in the gateway (gate or opening in shot). Stockpiled hardcore is not completed work. (C6)
55. Send RPA only formats it accepts: PDF, Word, Excel, JPEG, PNG, GIF, Zip. Export a deck (.odp, .pptx) to PDF and convert HEIC to JPEG first. RPA deletes an email with any other format. (C6)
56. Convert client HEICs to JPEG and view them before counting photos per unit or leaving them out. Client-labelled HEICs are often the only per-unit photos. No decoder: say "HEIC not viewed" in the handover and ask staff to convert. (C6)
57. When the invoice and bank page arrive after the pack, the firm forwards them as a reply on the same claim thread ("Invoice and bank statement attached."), redacted. Draft that reply in the handover. (C6)
58. On any query reply, use the business name RPA prints in its letter; it may differ from the agreement holder name. (C6)

## DON'T
1. Don't describe, caption or count photos that are not in the inputs.
2. Don't assign a parcel or stage to a photo from your own reading. `[client to confirm]` until K2. Never write "before photos are x to y". (C3)
3. Don't invent a claim number, RPS date or quantity. A photo count is not a quantity.
4. Don't copy a claim number, option code, caption or caption format from an earlier pack. (C3)
5. Don't treat a requested extension as granted without RPA's written reply.
6. Don't let one image evidence two units. (C3)
7. Don't put any Banks fee in the pack.
8. Don't submit, send, sign or upload anything.
9. Don't give VAT advice; refer to the client's accountant.
10. Don't use file-sharing links for RPA evidence (attach; 32 MB per email).
11. Don't claim FETF delivery or installation costs.
12. Don't leave a blank map column, or list a marked map as an attachment, unless O6 says one will be made. (C1)
13. Don't put `[check]`, `[surveyor: keep or delete]` or any other marker inside the email. (C1, C2)
14. Don't name a vehicle, base or material in a caption unless it is plain in the image ("vehicle", "ground" are enough). (C2)
15. Don't hold the claim for standard-cost invoices unless the client says the work is unpaid. (C3)
16. Don't add a risk for a generic RPA notice you cannot read; one line in "For you to do". (C3)
17. Don't apply FETF 2026 rules (address, deadline) to an earlier year's GFA. (C4)
18. Don't treat a dealer stock number or order number as the serial number. (C4)
19. Don't let the pre-fill's job ref, rate or "no EXIF" stand without reading the source; the simulated staff check passed all three wrong in C4. (C4)
20. Don't map a client-labelled image to an RPA point, or describe it, until someone has viewed it (O11). In the photo list write "client says: <label>; not yet viewed". (C5)
21. Don't send an item photo taken off site (worktop, office, still in the box). (C5)
22. Don't assert "no clash" between a photo label and the agreement: the clash that matters is photo label v the RPS claim line. (C6)
23. Don't draft the evidence checklist or email as complete while any claim line has no completed-work photo in its own parcel. (C6)
