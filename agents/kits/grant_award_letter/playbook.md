# Grant award letter: playbook

The letter that explains an RPA agreement offer to the client once it has arrived (payments, obligations, dates). Built from the firm templates (`Templates/SFI Award Letter Template.docx`, `Templates/Capital Grant Award letter 2026.docx`, `Templates/SFI Templates/SFI Award Template Email - 2026.docx`) and the document inventory. Blind tested on C1, C2, C3 (round 1, 2026-12-14) and R2-C4, R2-C5, R2-C6 (round 2, 2026-12-15), all SFI26 short form. Cleaned by the kit finisher 2026-12-14 and 2026-12-15. No client data.

Live modes per section: see `coverage.md`. Question IDs (A = agent, O = office, K = client): see `questions.md`.

## When it is written
- Trigger: the RPA agreement offer arrives (RPA email to the firm, or forwarded by the client) and the agreement document is downloaded.
- Usually written the same day the agreement document is saved to the job folder (C1, C2, R2-C4 to R2-C6). Sometimes weeks later (C3: about 2 months after acceptance).
- Sent by email by the office (admin) with the agreement document and the agreement map (plan), using the cover email below. Email only in all 6 cases; posting is the exception (O3).

## Which letter
| Offer | Shape | Status |
|---|---|---|
| SFI (SFI26 or later) | SFI award letter | Tested 6 times (C1 to C3, R2-C4 to R2-C6) |
| Capital Grants (CS capital) | Capital Grant award letter | Untested: every section SURVEYOR |
| CS Mid Tier / Higher Tier revenue | None in the kit. Use the SFI frame with CS facts, every rule `[check]`, flag in the handover | Untested: SURVEYOR |

File name pattern: `<job ref>- SFI Award letter updated <year>.docx/.pdf`; capital `<job ref> - Award Letter ....docx`.

## SFI award letter (firm template, Sep 2026)
Short: about 200 to 250 words, one page. Locked wording: copy it exactly, including its quirks ("actions aims", "this firms").

1. **Address block**, left, one line each (A1): client name as addressed (form as the firm's latest letter to the client: `Mr <Surname>`, `Mrs <Surname>` or first and last name), farm name, road, village, town, county, postcode.
   - Line pattern: copy the firm's latest letter to the client.
   - Address: the firm's correspondence address (latest firm letter, forms the firm filled in). Use the RPA agreement document address only to correct the same property (e.g. a wrong postcode, C1). Flag any conflict in the handover.
   - Company holder (Ltd, LLP, PLC): the RPA document address is often the registered office. If it is in another town or county from the firm's letters, do not use it (R2-C4). Name line: the person the firm writes to (director or main contact), not the company name, in the form the firm's latest letter used (R2-C4 `Mr <Surname>`; R2-C6 first and last name). Never assume a title or gender.
   - County line: no default (C3, R2-C4 included it; R2-C5 left it out, as the earlier firm letters did). Write it only as A1 answers; unanswered = `[check]`.
2. **Date**: `<d>th <Month> <yyyy>` (ordinal). No ref line.
   - Written before the agreement start date (A9): the agreement document "Date Generated" (C1, C2, R2-C4).
   - Never earlier than the offer email or Date Generated. A final or template with an earlier date is a stale date (R2-C4).
   - Written on or after the start date: surveyor's choice (C3 used the start date). Without O2: `[surveyor to decide: start date <dd Month yyyy> / Date Generated <...> / today]`.
3. **Salutation** (A2), no comma. Order: (a) the firm's earlier SFI letter to the client, if any (C3: formal even though a CS letter used the first name); (b) otherwise the firm's latest letter to the client on any scheme (R2-C6: `Dear <first name>`); (c) no firm letter: `Dear <Title> <Surname>` with the title from the client's own emails or forms, `[check]`.
4. **Heading** (bold caps): `SUSTAINABLE FARMING INCENTIVE`
5. **Opening**: "I am pleased to confirm that your Sustainable Farming Incentive agreement has been accepted by the Rural Payments Agency, I have taken the liberty of accepting this on your behalf."
   - Only if acceptance is proved (A5): agreement document status "Agreement live" plus the acceptance line in the declaration section, or an email confirming acceptance.
   - Written consent (O5) is not needed for the SFI opening: the wording tells the client after the event. R2-C4 and R2-C5 had no written consent on file and the final still used it. Missing consent goes in the handover only.
   - Not accepted yet: `[surveyor to decide: accepted on your behalf / please confirm you are happy for me to accept by <accept-by date>]`.
6. **Payment summary**: "In summary, the grant will pay you:" then three Word bullets ("List Paragraph"):
   - `£<quarterly> per quarter`
   - `£<annual> per annum`
   - `£<total> over the full 3 year agreement period.`
   - Format `£1,234.56`: thousands comma, two decimals. `£` space is style only (C1 removed it, C2 kept it); default no space.
   - Figures only from the agreement document payment schedule (A6). SFI26 documents give annual only: quarterly = annual / 4 rounded DOWN to the penny (truncate; 4 x quarter never exceeds annual; R2-C5); total = "Total Agreement Payment" (else annual x years, `[check]`). Show the working in the handover. Matched the final in C1, C2, C3.
7. **Evidence**: "The onus is on you to retain evidence in order to meet the actions aims, this is done through photographic evidence, invoices relating to works and forms and where relevant associated documents. If you require my assistance with any of this, please do let me know."
8. **Fee and declarations**: "As this draws the submission matter to a close, this firms fee account will follow for your kind attention in due course. I will submit the relevant annual declaration each year on your behalf once I have confirmed your compliance with the scheme. This will ensure that you receive your grant money and I will send out correspondence once complete for your records."
   - The declarations sentences need O4 (firm files the declarations). O4 was yes in all 6 cases, including first SFI agreements (R2-C4): suggest yes, staff confirm. No fee figure, ever.
9. **Close**: "If you have any queries then please do not hesitate to get in touch, I'd be happy to assist."
10. `Yours sincerely`, signatory (A4). Default Luke Banks BSc (Hons) MRICS FAAV, Chartered Surveyor.

**Short form is the default.** Optional block (agreement number, start and end dates, actions table with code, name, quantity, annual payment) only if O1 asks for it. Never written by the drafter: if O1 asks for it, put a SURVEYOR box with the figures from the agreement document.

## Capital Grant award letter (firm template, Dec 2026): untested, SURVEYOR
About 350 words. Shown so the drafter can gather facts for the SURVEYOR boxes.
1. Header table: address block left; right `Our ref: <job ref>` (A3), `Agreement number: <no>` (A8), `Date: <date>`, `[By Email Only / By Post]` (O3).
2. Heading (bold caps) `CAPITAL GRANT`, sub-heading `Agreement Accepted`.
3. `Dear <first name>,` (template uses the first name; A2).
4. "I am pleased to confirm that your Capital Grant agreement has been offered by the Rural Payments Agency and, as per your written consent, I have accepted this on your behalf. Your agreement start date is <start date>." Consent wording needs O5.
5. "In summary, the grant will pay you for the following capital items:" bullets `<code> - <description> - <quantity/units> - £ <amount>`, then `Total grant: £ <total>` (A7).
6. "No work may start, including buying materials, before the agreement start date, and all works must be completed and claimed for by <completion deadline> (3 years from the start date). The grant is paid in arrears, so the works must be paid for first and the Rural Payments Agency will reimburse the agreed amount once the claim is approved. The items must then be maintained for the durability period set out in your agreement." Check K1 (works started).
7. Evidence: dated before-and-after photos from the same position, invoices and proof of payment, consents.
8. "As this draws the application matter to a close, this firm's fee account will follow in due course. Once you let me know the works are complete, I will check your evidence and submit the payment claim on your behalf ..."
9. Close; signatory with the firm contact block (letterhead).

## Cover email (firm template, 2026): not drafted for sending
Subject: `<job ref> - SFI 2026 Agreement` (seen) or `<job ref> - Mr <Surname> - Sustainable Farming Incentive` (template).
Body: "Dear <name>, Please see find attached the SFI Agreement Document, Award letter and SFI Plan for your information and any further actions needed. Should you require any further information or assistance, please do not hesitate to contact us. Kind Regards <name>". The drafter never sends it, drafts it in Outlook or schedules it.

## Handover sheet (always; removed before issue)
1. Done for you: sections written, each with its source (agreement document page or section, offer email line).
2. For you to do: SURVEYOR boxes, unanswered questions, accept-by date if not accepted, first payment month, first annual declaration window, rotational declarations.
3. Risks found (A10): other live ELM agreements and the offer email's start-date rule, double-funding on the same parcels (including capital items such as hedges vs hedgerow actions), HEFER for historic-feature actions, address conflicts, fee basis (old or new) for the invoice.
None of this goes in the letter body.

## Failsafes
The drafter writes a SURVEYOR box (or `[surveyor to decide]`) in place of the section when any of these is true:
1. **No agreement document in the inputs.** No figure, date or status comes from an application summary, advice letter, earlier award letter or GOV.UK rate. The whole body is SURVEYOR; only address, salutation and close are written.
2. **Scheme is not SFI.** Capital Grants, CS revenue or anything else: every body section is SURVEYOR (untested shapes).
3. **Acceptance not proved.** Status not "Agreement live" and no acceptance line or email: the opening is `[surveyor to decide]` with the accept-by date.
4. **Payment schedule unreadable, or totals do not reconcile** (annual x years differs from "Total Agreement Payment" by more than 1p a year): payment summary is SURVEYOR with both figures shown.
5. **Agreement period is not 3 years**: the "over the full 3 year agreement period" line is SURVEYOR.
6. **Letter written on or after the start date and O2 unanswered**: date is `[surveyor to decide]`.
7. **Declarations sentences**: written only if O4 says the firm files the declarations. Otherwise SURVEYOR box for paragraph 8.
8. **Signatory is not Luke Banks** (A4): signature block `[check]`; never tested with another signatory.
9. **Fee figure**: never drafted. Only a human-set value on file may appear, and this letter takes none.
10. **Name, address or figure from a firm template or another client's letter**: never copied. Templates are filled letters for other clients.
11. **Answered question still marked** after `python -m agents.facts.answers_check draft.md answers.md`: fill it before finishing.
12. **Read-only.** Never send, draft in Outlook, move or edit email, calendar or SharePoint items.
13. **Date before the offer.** Any date earlier than the RPA offer email or the Date Generated (e.g. carried from a template or another letter) is never used. Use the date rule above; if in doubt, `[surveyor to decide]`. (R2-C4)
14. **Company holder, address in another town.** If the agreement holder is a company and the RPA document address differs in town or county from the firm's letters and forms, the address block uses the firm's correspondence address, `[check]` in A1 and the handover. Never pre-fill the RPA registered-office address as the suggestion. (R2-C4)
15. **Quarterly rounding.** Quarter = annual / 4 rounded DOWN to the penny; never rounded up or to nearest. Before finishing, check 4 x quarter <= annual and annual - 4 x quarter < 4p. If the drafter doubts the rounding, it still writes the rounded-down figure in the body and notes the working in the handover. (R2-C5)
16. **Name line, title, salutation from a default.** If no firm letter to the client is in the inputs and the client's title is not on file, the name line and salutation are `[check]` with options; never write `Mr` or `Mrs` by default. A company holder does not by itself mean a formal salutation. (R2-C6)
