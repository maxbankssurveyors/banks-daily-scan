# CSF support request: question sheet

Template. One sheet per request, filled before drafting. Question ids (C = client, A = file check, S = surveyor) are the ids used in facts.md, dos_donts.md, playbook.md and coverage.md. Generic; no client data.

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs and names the file or email it used. Staff confirm by ticking the box, or correct the answer.
- **OFFICE** rows: staff answer. The agent may suggest a value with its source, but the row is not complete until staff tick it.
- **CLIENT** rows: the agent may suggest a value from the file. Ask the client when nothing current is on file. Tick N/A only where the row says when.
- No draft until every row is ticked or marked N/A (question sheet gate).
- No fee goes on this form. There is no fee question.
- Staff must check C1 and C2 even when pre-filled: the applicant details on the form come only from these rows as ticked or corrected.
- When the sheet is filed as `answers.md`, keep the id at the start of each question cell, and also write each answer as a line `- <id>: <answer>` under the table so `python -m agents.facts.answers_check` can read it.

## AGENT (pre-filled, staff confirm)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C1. Contact name and title (Mr/Mrs/Ms, for "Mr <Surname>" in the text), postal address with postcode, phone, email, and farm business name as registered with the RPA. Take the address and farm name from RPA or CSF documents, not planning documents, map/OSM place names or a title register property description (lead only, `[check]`). No record: farm name and postcode only, the rest blank for staff. Name the file used. | | AGENT | [ ] |
| [ ] | C2. SBI (9 digits). SBI only: the CPH is left off. | | AGENT | [ ] |
| [ ] | C4a. Enterprise (dairy, beef, sheep, mixed, arable). Any arable as well as stock (mixed)? From photos only: `[check]`. | | AGENT | [ ] |
| [ ] | A1. Earlier CSF contact on file: earlier CSF request forms (date, edition, sent or never sent), CSF visits, signed CSF support or approval forms (date, items), Environment Agency emails. Is there an earlier CSF form for the same farm (repeat request)? Evidence for C5 and the handover only. N/A if nothing on file. | | AGENT | [ ] |
| [ ] | S2b. Is this form answering an RPA "more information" letter? If so: the letter date, its deadline (handover only) and the Table 1 items it names. N/A if no such letter. | | AGENT | [ ] |
| [ ] | S2a. Codes on the plans or in the application that are not in Annex 2 Table 1 (e.g. BE, BN, FG items). These stay off the form and go to the handover. N/A if none. | | AGENT | [ ] |
| [ ] | S5. Advice boxes to tick, by item type: 1, 3, 5 for yard, roof, track and concrete work (incl. roofing a livestock gathering area); add 2 for ammonia items (AQ codes, slurry store covers); add 4 for biobeds or sprayer washdown. Use this rule, not an earlier form's ticks. | | AGENT | [ ] |

## OFFICE (staff answer)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S1. Form date (dd/mm/yyyy). | | OFFICE | [ ] |
| [ ] | S2. Which Table 1 items (codes) go on the form? If answering an RPA letter, only the items it names (S2b). Or is this a site-visit request for a building or yard job with no item code yet? Say what the work is. | | OFFICE | [ ] |
| [ ] | S3. For each item: the problem now and how the item fixes it, in your words in full (they go on the form as written; abbreviations such as NVZ and GAEC are spelt out in full on the form), with the extent (some or all). On a repeat request: reuse the earlier CSF form's line for the item word for word, or new words? If you write the line as it should appear (starting with the code), it goes on the form as one block, no lead-in. N/A for a site-visit request (S2). | | OFFICE | [ ] |
| [ ] | C5. The five Yes/No answers: contacted CSF before; in the last 24 months; offered an advisory visit; letter of support received; recommended by the Environment Agency. (June 2025 form, dated before 12 Mar 2026: the EA question only.) | | OFFICE | [ ] |
| [ ] | C5a. The file shows earlier CSF contact (A1) that differs from C5: keep the C5 answers (e.g. a fresh request for RPA)? Was any earlier draft actually sent? Should an existing signed support form also go to RPA (handover)? N/A if A1 found nothing or matches C5. | | OFFICE | [ ] |
| [ ] | C5b. "Date" box: support letter date, the form date, or blank? N/A on the June 2025 form (no Date box). | | OFFICE | [ ] |
| [ ] | S4. Anything for "Further information" (map enclosed, quantities, parcels, RPA deadline)? Default: blank. | | OFFICE | [ ] |

## CLIENT (agent suggests from file; ask the client if nothing current)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C3. Total area farmed, as the client states it (ha, or ha and acres "or thereabouts"). On a repeat request, the earlier CSF form's wording unless the client gives a new figure. | | CLIENT | [ ] |
| [ ] | C4. Livestock head count today (not last year), and housing only if the client gives it. On a repeat request: reuse the earlier CSF form's farm description and count word for word, or new figures? N/A for a farm with no livestock. | | CLIENT | [ ] |
