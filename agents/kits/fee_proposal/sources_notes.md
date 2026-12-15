# Fee proposal: data source notes

Additions to SOURCES.md for this kit. Seeded 2026-12-14; sources marked "untested" were not fetched by the kit builder.

| Need | Source | How | Rel. |
|---|---|---|---|
| Human-set fee for the job | Inputs: staff emails (surveyor, admin) before the cutoff; master spreadsheet row | Search inputs for "£", "plus VAT", "per hour", "fee". Only figures written by staff for this job count. Client-quoted figures and other firms' quotes do not. | A |
| Firm fee tariffs (grants, claims) | law.md s5 | Use the row in force at the cutoff | A |
| Standard Terms (what they already cover) | Firm template "Standard Terms of Business 2026" | Fees cl. 3, payment cl. 4. Do not repeat in the body. | A |
| Planning application fee at the cutoff | Planning Portal fee calculator / fee schedule PDF; GOV.UK planning fees guidance | Live pages show the current schedule: for a cutoff before 8 Dec 2026 use a web archive snapshot dated before the cutoff (`https://web.archive.org/web/<yyyymmdd>/<url>`). Untested. | A |
| BNG rule status at the cutoff | GOV.UK BNG guidance and its change history (content API `https://www.gov.uk/api/content/<path>`, `details.change_history`) | Record whether the reform was in force or only announced at the cutoff. Untested. | A |
| Consumer cancellation rules | legislation.gov.uk SI 2013/3134 | Regs 29-38 (cancellation), Sch 2 and Sch 3 (information, model form). Untested. | A |
| RICS rules on terms of engagement | RICS Rules of Conduct 2022 PDF (rics.org) | Site blocked automated fetch in research: cite via research notes, mark re-verify. | B |
| Meeting date | Inputs: admin booking emails; surveyor's meeting-arrangement emails and the client's reply | Calendar is read-only and not in inputs: never infer a date. | A |

## Tested in blind case C1 (2026-12-14)
| Need | Source | How | Rel. |
|---|---|---|---|
| Planning fee schedule at a past date | GOV.UK content API `https://www.gov.uk/api/content/government/publications/planning-application-fees` | `details.attachments` lists each schedule PDF (1 Apr 2025, 1 Apr 2026, 8 Dec 2026) with `change_history` dates. Older schedules stay attached, so no web archive needed. Works. | A |
| Whether a rule change was made law, and when in force | legislation.gov.uk: `https://www.legislation.gov.uk/all/<year>?title=<words>` to find the SI, then `/uksi/<year>/<n>/made/data.xml` for "Made", "Laid", "Coming into force". Works. | A |
| BNG reform status | GOV.UK content API on the consultation page (`/government/consultations/improving-the-implementation-of-biodiversity-net-gain-for-minor-medium-and-brownfield-development`) and on `/guidance/biodiversity-net-gain` (`change_history`). Works. | A |
| GOV.UK site search API | `https://www.gov.uk/api/search.json?q=...` returned unrelated results: use the content API with a known path instead. | C |
| Web archive | web.archive.org timed out in C1 drafting: not needed when GOV.UK keeps older attachments. | C |

## Tested in blind case C2 (2026-12-14)
| Need | Source | How | Rel. |
|---|---|---|---|
| Part 6 Class A thresholds and prior approval fee at the cutoff | `agents/kits/part6_prior_approval/law.md` (verified Dec 2026), then legislation.gov.uk point-in-time for SI 2015/596 Sch 2 Part 6 | Use the kit row; check the point-in-time view if the cutoff is before 21 May 2024. | A |
| answers.md law notes | Simulated questionnaire | Can carry wrong thresholds (C2: 1,000 m² for a building). Treat law in answers as a pointer, re-read the source. | C |

## Tested in blind case C3 (2026-12-14)
| Need | Source | How | Rel. |
|---|---|---|---|
| Human-set hourly rate | Inputs: surveyor's own first reply to the client | Search "per hour", "plus VAT". A rate quoted to this client on this matter counts. | A |
| Whether the fee email follows another email | Inputs: surveyor's sent emails on the cutoff day, same thread | If one was sent shortly before the cutoff, the fee email is a follow-on; "On a side note" refers to it. | A |
| answers.md notes on content "not in the extract" | Simulated questionnaire | Inference, not fact (C3: wrongly implied an opening matter). Leave to the handover. | C |
| `answers_check` | agents/facts | Does not flag `[surveyor: keep or delete]` blocks: never use that marker in the body. | B |

## Tested in blind case C4, round 2 (2026-12-15)
| Need | Source | How | Rel. |
|---|---|---|---|
| Grant offer open/closed at the cutoff | GOV.UK content API `https://www.gov.uk/api/content/government/publications/<grant-page>` | `details.change_history` notes and `public_timestamp`; take the last entry before the cutoff. Works (Capital Grants 2026 page). | A |
| Thread, salutation, signed name | Inputs: client's email (sign-off) and the surveyor's earlier reply in the same thread | Client's signed name beats the account name; surveyor's own salutation in the thread beats the playbook default. | A |
| Postcode for land with no address | `python -m agents.facts.postcode_at --en <E> <N>` | Nearest centroid is a lead only; not needed when replying in the client's thread. | B |

## Tested in blind case C5, round 2 (2026-12-15)
| Need | Source | How | Rel. |
|---|---|---|---|
| PiP fee at the cutoff and the 8 Dec 2026 change | GOV.UK content API `/government/publications/planning-application-fees` attachments; legislation.gov.uk SI 2026/1192 `/made/data.xml` | Works. 1 Apr 2026 PDF gives £531 per 0.1 ha; 8 Dec 2026 PDF £825; SI made 10 Nov 2026. | A |
| PiP process (major development excluded, 5 weeks) | GOV.UK PPG "Permission in principle" | Works; the major-development site-area limb not read. | A |
| Title numbers | HMLR free map search ("Search for land and property information") | Title number and tenure free, no register. Not tried in C5 (final quoted three title numbers). Untested. | B |
| Settlement boundary, plan tier, housing land supply | Council's adopted policies map, Local Plan and latest five-year supply statement (council website) | Not read in C5; the final relied on all three. Untested. | B |
| NPPF version in force | GOV.UK NPPF page and its change history | Not read in C5; read the decision-making policies and the PDL glossary at the cutoff. Untested. | B |
| answers.md "staff completes" notes | Simulated questionnaire | Gave thread, subject and salutation correctly; did not say who attended the meeting, so the drafter must not name anyone. | B |

## Tested in blind case C6, round 2 (2026-12-15)
| Need | Source | How | Rel. |
|---|---|---|---|
| Valuation date and purpose | Inputs: client's answer email vs the surveyor's earlier questions email in the same thread | Compare every date or basis the surveyor proposed with the client's answers; a change is the main issue of the quote. Works (caught in C6). | A |
| Retrospective information still missing | Inputs: client's answers, numbered against the surveyor's questions | Tick each item of the playbook "Retrospective valuation information list" answered; ask the rest. C6 missed two (purchase date/price, use at the date) because the kit had no list. | A |
| Red Book edition and retrospective rules | RICS Valuation – Global Standards (rics.org) | Not fetched (site blocks automated fetch); cite by title, edition effective 31 Jan 2025, mark re-verify. | B |
| Postcode check | `python -m agents.facts.postcode_at --postcode "<pc>"` | Works; confirms district and parish. | A |
| answers.md OFFICE rows (S1, S4, S5, S10, S6) | Simulated questionnaire | Gave scope, fee, scope limit and terms right; did not list the information questions, so the drafter needs the kit list. | B |
