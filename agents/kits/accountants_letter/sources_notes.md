# Accountant's letter: data source notes

Additions to SOURCES.md for this kit. Generic.

| Need | Source | How | Rel. |
|---|---|---|---|
| Accountant letter rule (threshold, 4 points, deadline) | Capital Grants 2026 applicant's guide | `https://www.gov.uk/api/content/government/publications/capital-grants-2026/applicants-guide-capital-grants-2026`; strip tags from `details.body`; search "4.1.1 Check you have sufficient funds" and "5.4 Send us your evidence". Live `public_updated_at` 2026-09-01: for earlier cutoffs use the web archive copy (see SFI kit sources_notes for JSON-escaped archive text). Tested 2026-12-14. | A |
| Item rates | GOV.UK item pages `/api/content/countryside-stewardship-grants/<slug>` (e.g. `planting-new-hedges-bn11`) | See sfi_advice_letter/sources_notes.md. Check `public_updated_at` vs cutoff. | A |
| Quantities applied for | Application summary PDF (RPA print) in inputs | Text extracts: parcel-level tables list code, sheet, parcel, quantity; "Total Applied for" per item. | A |
| Firm's own valuation | Capital grant table (.xlsx) in inputs | Rows per item with rate and Value; "Total" row. Lengths are mapped, may differ from the summary quantities. | B |
| Earlier accountant letters | Client folder `Accountants Letter*.pdf` | Often image-only: render pages and read. | A |
| Firm template | `Templates/Accountants Letter - Example.pdf` (image-only scan, 1 page) | Render at 110 dpi. Old firm address on it. | B |
| Firm's request (the final) | Admin Sent Items email, subject "<job ref> - Capital Grant <year>"; often no file in the job folder | Search the admin mailbox Sent Items by job ref. An internal draft may go to the surveyor first. Tested C1 2026-12-14. | A |
| Firm address for addressee block | Current email signature / letterhead (facts.md default) | The template scan carries an old address: never use it. | A |
| Quantity changes after submission | Plan PDFs in the job folder with later modified dates; "<job ref> Capital Grant <year> evidence" emails to RPA | Compare file modified dates with the summary "Date:". Later revisions mean the summary total may be out of date. Tested C2 2026-12-14. | B |
| Firm's request (alt subject) | Admin Sent Items, subject "Accountants Letter" (no job ref) | Search Sent Items by subject and client email as well as job ref. Tested C2 2026-12-14. | A |
| Accountant's professional body | Earlier returned accountant's letter (letterhead footer, signature line) | Image-only: render and read the footer. Compare with the guide 4.1.1 list. Tested C3 2026-12-14. | B |
| Why the firm table total differs | Capital grant table (.xlsx) rows with "Common line" and no Value; mapped areas versus the summary quantities | Sum the summary quantities x the table rates, then compare. Tested C3 2026-12-14. | A |
| Outcome of a request | Admin Sent Items chasers and RPA missing-information emails after the request | Use for grading only, never as drafter input. Tested C3 2026-12-14. | A |
| Form 4 recipients and sender | Sent Items: earlier firm forwards of RPA requests on the job (subject "FW: <RPA subject>"); client replies saying who to copy | Read To and From lines of every earlier RPA-request forward; take each contact's latest address from their most recent email. Tested R2 2026-12-15. | A |
| FIF accounts query rule | The RPA request email itself | Bodies list, "independent", reply address and date are in the email; no separate guide read needed. Tested R2 2026-12-15. | A |
| Wales SFS 550 hours rule (3 ha test, reference year, deadline, late penalty) | gov.wales SFS Universal Layer rules booklet and addendum PDFs (URLs in law.md) | Download, extract text (pymupdf), search "550", "accountant", "L11", "Annex 6". Check PDF creation dates and later addenda against the cutoff. Tested R2 2026-12-15. | A |
| Which application the request is for | Latest firm emails to the client before the request; job folder files modified just before (maps, plans) | Order applications by submission date; take the latest. Tested R2 2026-12-15. | A |
| Sender and greeting | From line and opening of the firm's earlier emails to the client on the job | The person handling the application sends; copy their greeting. Tested R2 2026-12-15. | A |
| Capital Grants 2025 accountant rule | GOV.UK applicant's guide CG 2025 | `https://www.gov.uk/api/content/government/publications/capital-grants-2025/applicants-guide-capital-grants-2025`; strip tags; search "4.3 Business viability" and "4.4.6". Live updated 5 Jan 2026: archive copy for earlier cutoffs. Tested R2 2026-12-15. | A |
| No-works item rates (e.g. VED1 educational access visits) | GOV.UK capital grant finder `/api/content/capital-grant-finder/<slug>` (e.g. `ved1-educational-access-visits`); find slugs via `/api/search.json?q=<code>` | Read `details.body` ("How much you'll be paid") and `change_history` against the cutoff. The older `/countryside-stewardship-grants/<slug>` path may 404 for newer items. Tested R2 2026-12-15. | A |
| Agreement-level items on the summary | Application summary PDF page with "Agreement Items" | Text extract shows only headers when the table is empty or drawn: render the page (pymupdf, 80 dpi) and read it. Status "Application Created" = early print; items may have been added before submission (check firm emails). Tested R2 2026-12-15. | A |
