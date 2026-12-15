# CSF support request: facts the form needs

Source = where to read it first. Fallback = what to use if missing. Question = the questions.md row that settles it (tag in brackets). Generic; no client data.

| Fact (form field) | Source | Fallback | Question |
|---|---|---|---|
| Contact name and title | Earlier CSF forms, RPA letters, client emails, master spreadsheet. Staff confirm (C1): new clients often have none on file. | Client name from job folder `[check]`; title `[check: Mr/Mrs]` | C1 (AGENT) |
| Form date | Office on the day | `[check: form date]` | S1 (OFFICE) |
| Address and postcode | RPA or agreement documents, earlier CSF forms, earlier Banks letters, master spreadsheet, client email signature. Never a planning site description (planning documents may spell the farm name differently). A Land Registry title register property description is a lead only: its road can differ from the postal address. | Farm name (map label) and postcode (`agents.facts.postcode_at`, ward and post town as leads) `[check: address]`. Never OSM or map place names as the postal locality. | C1 (AGENT) |
| Telephone, email | Earlier forms, client emails, RPA letters (cc), master spreadsheet | `[check]` | C1 (AGENT) |
| Farm business name | RPA agreement documents, capital grant application summary, RPA letters | Earlier forms `[check]` | C1 (AGENT) |
| SBI | RPA letters, application or agreement summaries, earlier forms, master spreadsheet | `[check: SBI]` | C2 (AGENT) |
| CPH | Not used | Left off (firm gives SBI only) | - |
| Area farmed | Client. Suggest from: earlier CSF form for the same farm (repeat request: reuse its wording), latest planning report or advice letter, agreement summaries. Land plans show fields but usually no total. | `[check: area]` | C3 (CLIENT) |
| Enterprise | Earlier forms, planning reports, advice letters, emails. Photos are a lead only: grass and stock do not rule out arable (mixed). | `[check: enterprise]` | C4a (AGENT) |
| Current livestock numbers | Client. Repeat request: the earlier CSF form's figure as written, unless the client gives a new one (flag its age). Never planning reports. | Leave the number out `[check: head count]` | C4 (CLIENT) |
| Earlier CSF contact (evidence) | Earlier CSF forms, CSF support or approval forms, CSF visit dates, emails with naturalengland.org.uk addresses, EA emails | None on file | A1 (AGENT) |
| RPA "more information" letter | RPA emails or letters in the inputs | None | S2b (AGENT) |
| Non-Table 1 codes | Land plans, grant plans, application summary, checked against Annex 2 Table 1 (law.md) | None | S2a (AGENT) |
| Capital items needing CSF support (codes), or the building or yard needing a visit | Surveyor. Suggest from: RPA letter (only its named items), application summary, land plans marked with codes, earlier CSF form for the same item. The item may not be in any application on file yet. | `[surveyor to decide: items]` | S2 (OFFICE) |
| Problem and how the item helps | Surveyor, in their words, with extent (some or all). Repeat request: the earlier CSF form's line, word for word. A finished S3 line (starts with the code) goes on as one block, no lead-in. | Item + purpose in one sentence `[check]`; no added cause-and-effect | S3 (OFFICE) |
| CSF history (five Yes/No answers) | Office answer only. A1 evidence goes to the handover. | `[check: CSF history]` | C5, C5a (OFFICE) |
| "Date" box | Office answer | `[check: date box]` | C5b (OFFICE) |
| Advice tick boxes | Item-type rule (playbook field 15); never an earlier form's ticks | 1, 3, 5 | S5 (AGENT) |
| Agent details | Fixed (playbook fields 16 to 18) | - | - |
| Further information | Surveyor | Blank | S4 (OFFICE) |
