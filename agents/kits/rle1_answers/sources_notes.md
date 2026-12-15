# RLE1 land change answers: data source notes

Additions to SOURCES.md for this kit. Read 2026-12-14. No client data.

| Need | Source | How | Rel. |
|---|---|---|---|
| RPA rules: register land, covers, boundaries | GOV.UK content API | `https://www.gov.uk/api/content/guidance/register-rural-land-on-the-rural-payments-service` (tested; `details.body` HTML; page dated 8 Aug 2024) | A |
| RPS change request types and screen order | GOV.UK content API | `https://www.gov.uk/api/content/guidance/rural-payments-service-how-to-register-land-and-update-digital-maps` (tested) | A |
| Sketch map rules, parcel ID format | GOV.UK content API | `https://www.gov.uk/api/content/guidance/creating-a-sketch-map-to-register-land-or-update-your-digital-maps` (tested) | A |
| Paper RLE1 form and when it applies | GOV.UK publication | `https://www.gov.uk/api/content/government/publications/tell-the-rural-payments-agency-about-land-changes-and-entitlement-transfers` (tested; form v4.0 2024 attached; updated 4 Apr 2025) | A |
| Find RPA guidance pages | GOV.UK search API | `https://www.gov.uk/api/search.json?q=RLE1%20land%20change&count=8&fields=title,link,public_timestamp` (tested) | A |
| Estimated parcel ID | MAGIC "Where Am I" tool | `https://magic.defra.gov.uk/` by eye in a browser, no login: shows "National Grid Field No" (e.g. SP 4178 2432) at a clicked point. Untested by script. | A |
| Parcel ID by calculation (fallback) | OS grid | Parcel ID = 2 letters + 4-digit 1 km square + 4-digit field number of the parcel centre: 2 digits easting, 2 digits northing, in 10 m units within the square. Confirmed C1 (5 of 5 IDs placed on the right fields by these digits). Not reliable for the firm's own estimated IDs on new land (C2: 4 of 4 did not fit). Verify on MAGIC / Land View; mark `[check]`. | B |
| Parcel outline and area | HMLR INSPIRE polygon via planning.data | SOURCES.md §1 (title-boundary dataset). Title extent is not the parcel: split by permanent boundaries. | B |
| Existing RPA parcels and land covers (open data) | Defra Data Services Platform, RPA Land Parcels / Land Covers | Not yet tested (ArcGIS root URL returned "Invalid URL" 2026-12-14; data.gov.uk API search returned no JSON). Learner to find a working query. | untested |
| Land cover evidence | Aerial imagery dated before the cutoff; client photos | Imagery date must be before the cutoff (SOURCES.md). | B |
| Rural Payments service | Login only | **Never sign in.** | - |
| EIA (Agriculture) screening rules | GOV.UK content API | `https://www.gov.uk/api/content/government/publications/changing-uncultivated-semi-natural-and-rural-land-when-you-need-permission/check-if-you-need-a-screening-decision` (tested 2026-12-14; `details.body` HTML; updated 12 May 2026) | A |
| Current parcel IDs after RPA re-reference | RPA letters / scheme documents in inputs; RPS Land View (surveyor only) | IDs on the firm's own registration plan can be superseded once RPA maps the land (C1). Never take IDs from the registration plan alone. | B |
| Client's name spelling | Client's own email sign-off (inputs) | Prefer over folder names, boards or the firm's earlier documents, which can carry typos (C2). | A |
| Upload file name and map layout | Firm's earlier RLE1 PDFs in the client folder (file names) | File names seen: `<client code>RLE1.pdf` (C2), `<client code><initials>RLE1.pdf` (C3). Layout and caption vary by job; follow S12 / S13. | B |
| Existing RPA water / feature covers per parcel | BPS or claim submission PDF, Part C subparcel covers (in inputs) | Read the cover codes per parcel (WF.. water, HS.., WO.., ST..). Confirmed C4: lets the drafter say which features are new to the record. Old (2023-style) record: `[check on Land View]`. | B |
| RPS route for recording ponds / features | GOV.UK search API | `https://www.gov.uk/api/search.json?q=ponds%20land%20cover%20rural%20payments%20digital%20map` (tested 2026-12-15): no pond-specific guidance; register-land page mentions water only as a boundary. Route stays surveyor's choice. | C |
| Upload file name | Firm's RLE1 PDFs | Also seen (C4): `<client code>RLE1<feature>.pdf`, caption `RLE1- <client code>`. | B |
| Grant items on parcels being changed | Grant application summary (item, parcel, area), adviser support form, CS agreement annex in inputs | List items per old parcel. Which new parcel holds each is only known after the change (C5: an item was split over two new parcels). Never infer it from an options map. | B |
| Split layout and IDs | Firm's RLE1 PDFs in the client folder | Seen (C5): `<client code>RLE1.pdf`, no caption, OS base cropped, `n – ID areaha CODE` list; old IDs not listed. | B |
| Merge layout, file name and base | Firm's RLE1 PDFs in the client folder | Seen (C6): RPS Land View screenshot base, kept ID handwritten, removed boundaries x-marked, caption `RLE1- <client code>`, one text line, `<client code>RLE1Merge.pdf`. | B |
| IDs and areas of parcels merged in | RPS Land View (surveyor only) | Not in scheme applications or agreements before the change (C6: yard parcels outside SFI). Only Land View has them. | B |
| Counts stated in a draft (file name length, totals) | Python one-liner | `python -c "print(len('<name>'))"`. Never count by eye (C6). | A |
