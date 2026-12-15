# RLE1 land change answers: facts the answers need

One row per fact. Source = where to read it first. Fallback = if the source is missing (see also playbook.md "Failsafes"). Row = question sheet id in questions.md (AGENT / OFFICE / CLIENT group shown). Seeded 2026-12-14; rows added from blind cases C1 to C6. Tidied by the kit finisher 2026-12-15. No client data.

| Fact | Source | Fallback | Row |
|---|---|---|---|
| Business name as registered with RPA, spelled as the client signs | RPA letters / scheme summaries in inputs; client's own email sign-off | `[check spelling]` | C1 (AGENT) |
| SBI (9 digits) | RPA letters, agreement documents, earlier firm documents | New business: `[check: SBI awaited]` | C1 (AGENT) |
| Business registered on RPS, agent added with land permissions | Emails (client registered business; firm added as agent; earlier firm submissions) | Block the submission in the handover | S1 (AGENT) |
| Change type(s) | Job purpose (grant, SFI), client request, earlier RPA letters | `[surveyor to decide]` | S2 (AGENT) |
| Land in scope | Client's marked plan or photos; title plan; tenancy; earlier firm land plans | Ask for a marked plan | C3 (AGENT) |
| Parcel ID (existing, current) | Latest RPA letter, scheme summary or agreement before cutoff | RPA Land Parcels open data / MAGIC `[check on Land View]` | S3 (AGENT), S11 (OFFICE) |
| Which field each RPA-issued ID is | Field number digits (easting, northing in 10 m units) against the plan | `[check on Land View]` | S3 (AGENT) |
| Parcel ID (estimated, new) | MAGIC "Where Am I" National Grid Field No at parcel centre | Compute from OS grid at the centre `[check]` | S3 (AGENT) |
| Parcel area (ha) | Client plan; title / INSPIRE polygon; MAGIC measure | `____ ha [check]` | S3 (AGENT) |
| Land cover now and after (crop / grass / other) | Earlier firm plans, scheme maps, RPA letters; client description, mark-ups, photos, crop invoices | Imagery before cutoff; `[surveyor to decide]` | C5 (AGENT) |
| Other covers inside a parcel (woodland, scrub, pond, watercourse, yard, building) | Photos, OS base, imagery, RPA mapping letters | Ask | C7 (AGENT) |
| Features to record per parcel (ponds: count) | Client's marked plan or instruction; OS base and imagery before cutoff for candidates | Ask; list candidates `[check]` | C3 (AGENT), S2 |
| Feature already held on the RPA record (water covers) | BPS / claim submission subparcel covers (WF codes), RPA mapping letters | Say "not on the 2023-style record, check Land View" | C7 (AGENT) |
| Second cover in a full-land-cover-change parcel | RPA mapping emails / letters (covers kept), imagery, photos | Flag in handover | S9 (AGENT) |
| New or removed boundaries: type, place, measurements | Client mark-ups, photos, site visit notes | `____ [check]` | C8 (AGENT) |
| EIA (Agriculture) risk when grassland goes to arable | Crop history (C6), imagery; law.md EIA rows | Flag; surveyor decides | S10 (AGENT) |
| Merge: parcel kept, and number of parcels merged in (sets the RPS route) | Staff / client instruction; Land View | `[surveyor to decide]` with both routes | S3 (AGENT), S2 |
| Merge: IDs and areas of parcels merged in | RPS Land View only (often in no scheme document: yard parcels left out of SFI) | `____ [check on Land View]`; never a scheme parcel by guess | S11 (OFFICE) |
| Grant items / agreement actions on parcels being changed | Grant application summary, adviser support form, agreement annexes in inputs | List per old parcel; which new parcel holds each: `[surveyor to decide]` | S14 (OFFICE) |
| Schemes the update relates to | Job purpose (capital grant, SFI, CS) | `[check]` | S7 (AGENT) |
| Effective date | Staff | Submission date `[surveyor to decide]` | S6 (OFFICE) |
| Sketch map base | Staff; firm's land plan or mapping-subscription OS base | `[check]` | S8 (OFFICE) |
| IDs still current on Land View | Staff only (RPS login) | `[check on Land View]` | S11 (OFFICE) |
| Which number goes on which field; list order | Client's marked plan; staff | Propose, `[surveyor to decide]` | S12 (OFFICE) |
| Caption and upload file name | Firm's earlier RLE1 PDFs in the client folder; client code | Default per playbook `[check]` | S13 (OFFICE) |
| Previously claimed by someone else (add land vs register) | Client; RPA overlap letter; parcel numbers on the client's old plan | Flag in handover | C4 (CLIENT) |
| Last arable crop and year (TG01) | Client; crop invoices | PG01 `[check]` | C6 (CLIENT) |
| Owned or rented, share, and from when | Client; tenancy or title in inputs | Ask | C9 (CLIENT) |
