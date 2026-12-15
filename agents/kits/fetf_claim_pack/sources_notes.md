# FETF / capital grant claim pack: source notes

Free sources only. Seeded 2026-12-14. Read with `../SOURCES.md`.

| Source | Use | How | Notes |
|---|---|---|---|
| GOV.UK "Agreement holder's guide: Capital Grants, Higher Tier capital grants, and Protection and Infrastructure grants <year>" | Claim rules, photo standard, late reductions, part-claim bans | Content API: `https://www.gov.uk/api/content/government/publications/agreement-holders-guide-capital-grants-higher-tier-capital-grants-and-protection-and-infrastructure-grants-<year>/agreement-holders-guide-capital-grants-higher-tier-capital-grants-and-protection-and-infrastructure-grants-<year>` (tested 2026-12-14 for 2026) | Use the guide for the agreement's year (2023/2024/2025/2026 exist). `public_updated_at` gives the version date; check against the cutoff. |
| GOV.UK Capital Grant Finder item pages | Item rules and "Evidence you must keep" | `https://www.gov.uk/api/content/countryside-stewardship-grants/<slug>-<code>` (tested). Find slugs with `https://www.gov.uk/api/search.json?q=<code>&count=5` | Pages describe the current scheme year; check `change_history` for edits after the cutoff. |
| GOV.UK "Claim your FETF 2026 grant payment" | FETF claim, invoice, payment and photo rules | `https://www.gov.uk/api/content/government/publications/farming-equipment-and-technology-fund-fetf-2026-closed/claim-your-farming-equipment-and-technology-fund-fetf-2026-grant-payment` (tested 2026-12-14; updated 2026-05-12) | Deadline 11.59pm 20 January 2027 on this page. |
| FETF 2026 item and specification list | Item codes, serial plate need | GOV.UK FETF 2026 collection | Not yet tested. |
| Agreement document, options map, GFA (inputs) | All agreement facts | Render image-only PDFs to png | Section 5 holds completion and claim-by dates. |
| Council planning register | Consent for the works (decision notice) | Council online register (free search) | Use only entries dated before the cutoff. |
| RPA standard letters (seen in the firm's mailbox, Nov 2026) | What RPA chases after a capital claim: "missing information" letter lists, per parcel and item, photographs of completed work, consents incl. SSAFO evidence, planning consent or proof none needed; "Contains Bank Details" rejection | Read-only from the mailbox export when grading | Generic rules copied to law.md; no client data. |
| CSF approval form (inputs) | "Additional requirements" binding on the claim (e.g. EA SSAFO letter of support) | Render image pages if needed | RPA quotes this form by name when asking for evidence. |
| Rural Payments service | Claim creation, claim number, claim history | Login needed: never used by the drafter | Surveyor only. |
| RPS "Capital Claims Document" print (CSHTCF) | Claim lines as RPS pre-prints them (remaining quantity per parcel), part-claim list, other questions | Surveyor prints from RPS after creating the claim; read-only copy in the job folder | Added after C2. Drafter never logs in; use the print if on file before the cutoff. |
| Client's reply to the numbered photo PDF | Photo to parcel, photos to leave out, completion confirmation | Email from client after the firm's request | Added after C2: the firm's standard way to get parcels for unlabelled photos. |
| Award / offer letter address block | Farm postal address | Copy verbatim | Added after C2: agreement document s1 may carry postcode only. |


## Added after blind case C3 (2026-12-14)
| Source | Use | How | Notes |
|---|---|---|---|
| Capital Grant Finder `change_history` | Date each item rule (e.g. FG12 double gates, 21/01/2026) against the cutoff | `https://www.gov.uk/api/content/countryside-stewardship-grants/wooden-field-gate-fg12` → `details.change_history` (tested 2026-12-14) | Use only changes dated before the cutoff. |
| Image-hash duplicate check | Find repeated photos within and across WhatsApp batches | Python + Pillow: resize to 16x16 greyscale, mean-centre, correlate; 1.00 = same image (also try 90/180/270 rotations). No numpy needed. | Clients resend whole batches; one image must not evidence two units. |
| RPA "We need a quick update on your Capital Grants <year> agreement" notice (ref "CG24 sur nc") | Generic RPA email to holders with no claim received yet on a Capital Grants agreement, asking for a claim or an update | Read-only in the mailbox; holders forward it to the firm | Not a query on a specific claim. Note once in "For you to do"; no separate risk. |
| Earlier Banks claim packs on file | Layout ideas only | Read the PDF text | Often carry stale claim numbers, option codes and caption typos: never copy facts or format from them. |

## Added after blind case C4 (R2, first FETF case, 2026-12-15)
| Source | Use | How | Notes |
|---|---|---|---|
| GOV.UK "Claim your FETF 2025 grant payment" | FETF 2025 deadline, address, invoice, payment, photo rules | `https://www.gov.uk/api/content/government/publications/farming-equipment-and-technology-fund-fetf-2025/claim-your-farming-equipment-and-technology-fund-fetf-2025-grant-payment` (tested 2026-12-15; `public_updated_at` 2026-03-02) | Address FETFClaims@rpa.gov.uk; midday 31 March 2026. Each scheme year has its own page: use the GFA's year. |
| GOV.UK FETF 2025 item and specification lists (Slurry, Productivity, Animal health and welfare, etc.) | Expected average cost, "Percentage paid towards item", spec lines, serial number requirement | `.../farming-equipment-and-technology-fund-fetf-2025/<theme>-items-and-specifications-farming-equipment-and-technology-fund-fetf-2025` (tested for slurry and productivity) | Search the body for "<code> - " (with the dash) to land on the item, not a worked example. |
| GFA / GFA amendment email (inputs) | Item table: cost per item, grant rate, grant per item, quantity original and final | Render or read text | Amendment table shows removed items with quantity final 0; print it behind the form. |
| RPA FETF "need more information for your claim" and "payment is on its way" emails | What RPA queries after a claim; actual vs average cost used | Read-only mailbox, grading only | Generic rules copied to law.md s2a. |
| Pillow EXIF | Photo dates | `Image.open(p).getexif().get_ifd(0x8769).get(36867)` | Base IFD tag 306 is often empty on phone JPEGs. |

## Added after blind case C5 (R2, FETF query reply, 2026-12-15)
| Source | Use | How | Notes |
|---|---|---|---|
| RPA FETF "we need more information for your claim" email (inputs) | The brief for a query reply: points, address, deadline | Read verbatim; quote the points in the reply | Re-queries come as the same letter with "Thank you for your previous email". |
| New client evidence files (photos, invoices, payment pages) | Answer each RPA point | Staff open each file before sending (O11); the drafter never sees files received after the cutoff | Client file labels have been wrong (part of a system mixed up). |
| Supplier's written statement | Serial number where no plate is fitted | Client asks the supplier; quote it in the reply | RPA accepted a hand-marked number plus a dealer statement (2026). |

## Added after blind case C6 (R2, CS capital first claim, 2026-12-15)
| Source | Use | How | Notes |
|---|---|---|---|
| RPA "Countryside Stewardship (CS) capital claim: missing information - <claim no.>" letter | What RPA queries per claim line (parcel, option, missing item) | Read-only mailbox, grading only; rules copied to law.md s1 | Queried every claim line with no completed photo in its own parcel; RP1 label/parcel mismatch; RP1 PROW confirmation; FG12 "each gate in full, close up from the front". Deadline about 2 weeks, then the item is removed. |
| RPA "We are unable to accept your email - please resend it" notice | Accepted attachment formats | Read-only | Word, PDF, Excel, JPEG, PNG, GIF, Zip. An .odp deck was deleted. |
| Client HEIC photos | Per-unit photos (client labels often name the unit) | Needs a HEIC decoder (pillow-heif not installed 2026-12-15); else staff convert in Windows Photos | Tool gap: blind drafter could not view them, so per-gate photos were missed. |
| `agents.facts.prow` | Nearest recorded path to the gateway | Run on the gateway point, not the parcel centroid, when known | Support only: RPA wants the holder's confirmation or Highways advice. |
