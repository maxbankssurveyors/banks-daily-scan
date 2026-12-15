# CS / Mid Tier annual revenue claim letter: dos and don'ts

Generic rules learnt from blind cases C1 to C6 (round 1 C1 to C3, 2026-12-14; round 2 C4 to C6, 2026-12-15). Question ids (A, O, C) are in questions.md.

## Source and route
- Do start a repeat client's letter from last year's revenue letter. Change only year, submission date and figure unless the facts changed. In C1 that matched the final word for word.
- Don't use an admin fee covering letter as the model for heading, salutation or body. (C2)
- Do, on a first claim, build from the template and playbook in the house form. In C3 that matched the final word for word.
- Do count the claim summaries on file: one per agreement. Each agreement needs its own submission date and figure. Follow last year's practice (separate or combined letters); combined only if no earlier letters. Confirm O3. (C4)
- Do match each claim summary and past letter to its agreement by agreement number on page 1 (or last year's figure). Folder and file prefixes can point to the wrong agreement. (C4)

## Address, salutation, heading
- Do write titles in title case (Mr, Mrs, Ms, Dr), even if last year's letter or the RPA record has them in capitals. (C5)
- Don't build a street, village or town from a farm name or postcode. Ask C1. (C3)
- Don't copy the salutation from last year when the client is a partnership or several names appear: it changed in C2. List every partner name found, with its document, for O2.
- Do take the heading form from the agreement type on the agreement or application summary. Use the plain heading for a multi-agreement letter. (C2, C3)

## Submission date
- Do take it from a dated source: confirmation PDF, RPA acknowledgement, else claim summary "Date Printed" marked `[check]` (unless it equals the deadline date: next rule).
- Don't use the deadline date as the submission date.
- Don't decide alone when the claim summary "Date Printed" equals the deadline date. It may or may not be the submission day: C5 final said "prior to the deadline", C6 final gave the deadline-day date. Follow last year's form and ask the office (A2 re-tagged OFFICE). (C5, C6)
- Do keep "prior to the deadline" when last year's letters used it and no dated confirmation is on file for this year. (C5)
- Do, when last year's letter gave a dated submission and the summary was printed on deadline day, propose that date `[check]` with the PDF creation date and time as support. (C6)
- Do flag on the handover any email showing the office lacked RPA permission to submit for the client, unless a later email shows it was granted. The letter still says the claim was submitted only once staff confirm. (C5)

## Payment
- Don't put your own rate x quantity sum in the letter. The penny figure is the Rural Payments service figure (O4). The sum was £1 out in C1, a few pence out in C2, exact in C3: it is a check only.
- Do show the check sum and any gap on the handover sheet. Never carry last year's figure: rates and parcels change.
- Do read the claim summary comments section. If it says an option's work is not being done this year (e.g. rotational maize not grown, land all in grass), give a second check sum with that option removed in full at the current rate. In C6 the RPS figure equalled last year's less that option to the penny. (C6)
- Don't rely on the rates in an old agreement or application summary for the check sum: CS rates were uplifted from 2024. Derive a current rate from last year's RPS figure where you can, and mark it `[check]`. (C6)
- Do compare this year's claim summary option sections with last year's, parcel by parcel. Put land that left or joined on the handover.
- Don't add a reduction sentence just because the figure fell. If land left the claim, the house letter states only the new figure (C1). Ask O5.
- Do add a reduction sentence only for an RPA deduction or penalty the office wants stated (O5). Write it word for word. If its option code is not on this agreement's claim summary, flag that on the handover; do not change it. (C4)
- Do, when one letter covers several agreements, tie each figure to its option codes with titles in brackets and "of your agreement (reference <agreement no.>)". Don't label figures by holding or farm name: that failed C2.
- Don't avoid a figure just because it equals last year's. With no parcel or rate change it can stay the same for years. It still comes from O4, never copied from last year. (C5)
- Do use the plural in a multi-agreement letter: "both your revenue claims were submitted", "These payments are separate to your Basic Payment Scheme". (C2)
- Do keep "This payment is separate to your Basic Payment Scheme" word for word unless O6 removes it. It is house wording in every 2026 letter.

## Fee
- Don't state a fee figure or VAT. The letter only says the fee account is enclosed or will follow (O7). The invoice is raised from a human-set value only.
- Do add the overdue-debt paragraph (playbook 7a) when O8 says so, with the O8 amount. Unpaid fee accounts are not "handover only": the office may want them in the letter. (C4)
- Don't take the debt amount from chase emails or statements before the cutoff; it changed before issue in C4. List them for O8.

## Handover only, never in the letter
- Open RPA queries, claim checks or payment queries dated before the cutoff. (C1, C2)
- Option or agreement ending in the claim year: next year may have no claim. (C3)
- Parcel changes and the size of any payment fall. (C1)

## General
- Don't add paragraphs the house letter does not have: no scheme news, option descriptions, end dates.
- Don't invent a payment date beyond the house sentence "in December <year>".
- Don't use capital claim, SFI or other jobs' figures; the letter covers CS revenue only.
- Don't treat forwarded RPA "make a claim" notices, Farming Rules for Water cards, SSAFO guides or capital grant support letters as claim facts. (C3)
- Do write "firm's" with the apostrophe even where the template omits it.
- Do, on a repeat client, keep last year's wording for each fixed sentence (e.g. "an annual payment" vs the template's "your annual payment"). Template wording is for a first claim only. (C5)
- Do run `python -m agents.facts.answers_check draft.md answers.md` before finishing; answered questions carry no `[check]`.
