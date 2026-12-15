# Fee proposal / quote letter to client after first meeting: question sheet

Template. One sheet per proposal, filled before drafting. Ids (S = surveyor or office, C = client) are the ids used in facts.md, dos_donts.md, playbook.md and coverage.md. Ids are kept from earlier kit versions, so there are gaps. Generic; no client data. Rewritten 2026-12-14 by the kit finisher from the source tags in the C1-C3 answers; S16, S17 added in round 2 (C5, C6); tidied 2026-12-15. Round 2 pre-fill: 20 of 21 AGENT rows right.

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs (emails, files, master spreadsheet, free public data) and names the email or file it used. Staff confirm by ticking the box, or correct the answer.
- **OFFICE** rows: the surveyor (or admin) answers. The agent may suggest a value from the inputs, but the row is not complete until staff tick it.
- **CLIENT** rows: asked only when the row applies to this proposal. Otherwise tick N/A. The proposal email may ask them itself instead (playbook "What we need from you").
- No draft until every row is ticked or marked N/A (question sheet gate).
- **Fee figures are human-set only.** The agent never fills S5 from its own sums, another job, a template table or an earlier year. S5a is the only figure the agent may pre-fill, and only when a staff member already wrote it to this client on this matter. Blank S5 and S5a mean `£[surveyor to set]` in the draft.
- When the sheet is filed as `answers.md`, keep the id at the start of each question cell, and also write each answer as a line `- <id>: <answer>` under the tables, so `python -m agents.facts.answers_check` can read it.

## AGENT (pre-filled, staff confirm)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S2. Job ref (C<n>-<m>), client first name (formal name only if the client writes formally), and the email address to send to. Ref from the assignment email, terms prepared for the client or earlier subject lines; name and address from the client's own emails or admin's booking email. No ref on file: staff supply it. Also: reply in the client's own thread (give its subject) or a new email? (An advice letter or drawings enclosed: new email with the ref subject.) Surveyor's salutation in any earlier email to this client (e.g. "Hi"). | | AGENT | [ ] |
| [ ] | S3. Meeting: date, time and form (site visit, office, phone call), and who attended (only if an input names them; otherwise "not on file"). From admin booking emails, the surveyor's arrangement email and the client's reply. Never inferred from the calendar, a later document or whose land it is. | | AGENT | [ ] |
| [ ] | S15. Last contact with the client before this email: date and form (call or email), with the source line (e.g. "I have spoken to ..."). Sets the opening line. | | AGENT | [ ] |
| [ ] | S14. Has the surveyor already emailed the client (or copied them in) on this matter today? Which email, and when. (Yes: the fee email is a short follow-on that opens straight with the fee.) | | AGENT | [ ] |
| [ ] | S5a. Human-set fee already on file for this job: a figure, range or hourly rate a staff member wrote to this client on this matter, or the master spreadsheet fee. Quote it word for word with sender and date, or "none found". Client-quoted figures and other firms' quotes do not count. | | AGENT | [ ] |
| [ ] | S9. Is the client a business (farm partnership, company, trading name) or a private individual? Evidence: signature, trading name, terms prepared for the client. Private + contract by email or at home = consumer cancellation risk (handover only). | | AGENT | [ ] |
| [ ] | C1. Site name and address with postcode, for the subject line. Only from the client's own emails or a plan in the inputs, never from an introducer's or third party's signature. If not on file, ask the client. | | AGENT | [ ] |

## OFFICE (staff answer)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S1. Service the client asked for, in one line (e.g. planning application for a farm building; tenancy advice; grant application). Sets the shape: A fixed fee, B two routes, C time engaged, D grant tariff, E fees section of an advice letter. | | OFFICE | [ ] |
| [ ] | S4. Route: one route, or price two (e.g. prior approval and full application)? If one, which. | | OFFICE | [ ] |
| [ ] | S5. Fee: the figure (or range, per route) exactly as it should be written, and the basis (fixed, per route, hourly, firm grant tariff). For hourly work, your view on likely time input. Grants: confirm which tariff applies to this client, and give the £ result of the £10,000 worked example yourself; claim fees in or out. What the fee includes, item by item. **The draft carries no figure you do not give here or in S5a.** | | OFFICE | [ ] |
| [ ] | S10. List what is not included (council fee, Planning Portal charge, specialist reports, Land Registry copies) or a scope limit (e.g. no overseas tax or currency advice)? If yes, which items, word for word. Default: no list in the body. | | OFFICE | [ ] |
| [ ] | S11. What goes with this email besides the Standard Terms: draft drawings (which), site location plan, an advice letter? (An advice letter makes the email a short cover; the subject then names the enclosures.) | | OFFICE | [ ] |
| [ ] | S6. Do you attach the Standard Terms of Business, or will admin issue them? (Admin issues: who to cc.) | | OFFICE | [ ] |
| [ ] | S12. What did you already tell the client (at the meeting or since) about the fee, an estimate, timing, cost savings or next steps? The email recalls it rather than presents it as new. | | OFFICE | [ ] |
| [ ] | S13. When will this go out? If more than about a week after the meeting: the one-line reason for the delay (the email apologises; the reason is never invented). | | OFFICE | [ ] |
| [ ] | S8. Any timing point to raise (rule change, grant window, council deadline), and does it apply to this site? The agent reads the public date and status at the cutoff (grants: open/closed from the GOV.UK change history) and suggests it here. | | OFFICE | [ ] |
| [ ] | S7. Any other service raised at the meeting to offer (no fee), as a reply in the same thread? | | OFFICE | [ ] |
| [ ] | S17. (Valuation quotes only) Valuation date and basis; purpose and who will rely on the report (e.g. an overseas tax authority); inspection basis. Which items from the playbook "Retrospective valuation information list" still need asking (agent pre-ticks those already answered in the client's emails)? Does an answer change anything you told the client earlier? | | OFFICE | [ ] |
| [ ] | S16. (Shape E only) Your site view for the advice body, one line each: access (adequate? ransom strip?), settlement boundary in or out, lettings, order of sale, other matters to flag (ecology, drainage, ground, flood, tax), sales options to compare. The fee run puts these in SURVEYOR boxes; it does not write the advice. | | OFFICE | [ ] |

## CLIENT (only if the row applies)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C2. (Building proposals) Use and rough size of the proposed building (length x width, eaves height), or a sketch or photos. | | CLIENT | [ ] |
| [ ] | C4. (Only if S10 asks for the council fee) Gross floor area of the proposed building and the site (red line) area. Sets the council fee band and size-based exemptions (e.g. BNG 0.2 ha). | | CLIENT | [ ] |

Not asked (no fee proposal in C1-C6 relied on them): earlier council submissions, total area farmed. They belong to the advice letter, prior approval and planning statement kits. Who owns each title (shape E) is asked of the client in the covering email, not on this sheet.
