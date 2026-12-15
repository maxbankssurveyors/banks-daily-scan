# Accountant's letter (grant funds letter): question sheet

Template. One sheet per request, filled before drafting. Question numbers (C = client, A = admin, S = surveyor) are the ids used in facts.md, dos_donts.md and coverage.md. Generic; no client data. Tidied by the kit finisher 2026-12-15 after round 2 (C4 to C6).

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs and names the file or email it used. Staff confirm by ticking the box, or correct the answer.
- **OFFICE** rows: staff answer. The agent may suggest a value, but the sheet is not complete until staff tick it.
- **CLIENT** rows: asked only when the row applies. Otherwise tick N/A.
- No draft until every row is ticked or marked N/A (question sheet gate).
- The grant sum (S2) is a human-set value. The agent never fills S2 from its own sums. Blank S2 means no figure in the draft.
- When the sheet is filed as `answers.md`, keep the id at the start of each question cell, and also write each answer as a line `- <id>: <answer>` under the table so `python -m agents.facts.answers_check` can read it.

## AGENT (pre-filled, staff confirm)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C1. Business name as on the application summary (RPA), full postal address with postcode, salutation (the sender's own greeting on the job, one default) and email for the client. Form 5: no postal address needed. | | AGENT | [ ] |
| [ ] | A1. Sender: From line of the firm's earlier emails to the client on the job (the surveyor if all are from the surveyor; admin assistant only if admin has handled the client's grant emails). Forms 1-3: letter on the accountant's headed paper, addressed to the firm block in facts.md? Form 4 (RPA request forward): sender = From line of earlier RPA-request forwards on the job; no addressee block. Form 5: no addressee block. | | AGENT | [ ] |
| [ ] | A2. Scheme and round, country (RPA England / RPW Wales), application number, SBI or CRN, and date submitted. Which application is this request for? Default: the one submitted most recently before the request (latest firm emails). | | AGENT | [ ] |
| [ ] | A3. Only if the total is £50,000 or under: has RPA asked for a funds letter? (If not, no letter is needed: stop.) Wales: eligible area registered with RPW at submission: under 3 ha (hours letter needed) or 3 ha or more (not needed)? | | AGENT | [ ] |
| [ ] | A4. Has this client given an accountant's letter before? Date, accountant, and the body named on it. | | AGENT | [ ] |
| [ ] | A6. Job ref for the subject line. | | AGENT | [ ] |
| [ ] | A8. Who receives the request: the To line of the most recent firm email to the client. Form 4: every client contact on earlier firm forwards of RPA requests for the job (latest address each). Others copied on earlier emails? | | AGENT | [ ] |
| [ ] | S1. Application total (summary quantities x rates at the application date), with the working, including agreement-level and no-works items and items the firm's emails say were added before submission. Over £50,000? Firm table total, if different, and why. If RPA says over £50,000 and this total is under, name the missing item. | | AGENT | [ ] |
| [ ] | S3. Extra wording for RPA's 4 points (professional body, source of funds, total value) in the body? Default: none, handover only. | | AGENT | [ ] |
| [ ] | S4. Form: one sample sentence in the email (default), requirements listed with no sample and no figure (usual when A4 shows an earlier letter), or form 4 (forward RPA's own request, accounts query or Capital Grants missing-information email, with a short note), or form 5 (Wales 550 standard labour hours, requirements listed)? | | AGENT | [ ] |

## OFFICE (staff answer)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S2. Sum to quote: "in excess of £___", or no figure ("in excess of the grant amount applied for")? Human-set only. | | OFFICE | [ ] |
| [ ] | S5. Have the quantities changed since the application summary (revised plans, evidence sent to RPA)? If so, the current total. | | OFFICE | [ ] |
| [ ] | A7. Subject form: "<job ref> - Capital Grant <year>", "<job ref>- Accountants Letter For Capital Grant", or "Accountants Letter"? Form 4: "FW: <RPA subject>". Form 5: the job's existing subject for that application. | | OFFICE | [ ] |
| [ ] | A5. The 10 working day evidence deadline has passed (agent gives the date): has RPA been told the letter will follow? Handover only. Form 4: RPA's own date (stale?), mention it in the note, and the one main point to stress (funds-letter variant: forward to accountant, example attached, queries to sender, routine check over £50,000, claim in stages: which apply?). Ask RPA for more time now? | | OFFICE | [ ] |
| [ ] | S6. Form 4: attach the kit's generic example letter (filled with business name, address, SBI, application number)? Never another client's letter. | | OFFICE | [ ] |

## CLIENT (only if S3 asks for RPA's full 4 points)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C3. How will the works be paid for: savings, trading income, overdraft or loan? | | CLIENT | [ ] |
| [ ] | C4. Is your accountant chartered or certified, or a member of ACCA, ICAEW, CIPFA or CIMA? | | CLIENT | [ ] |
