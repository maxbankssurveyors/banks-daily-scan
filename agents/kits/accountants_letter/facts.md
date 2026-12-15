# Accountant's letter (grant funds letter): facts needed

One row per fact: source, fallback, question sheet row (questions.md). Tested over round 1 (C1 to C3) and round 2 (C4 to C6); tidied by the kit finisher 2026-12-15. Generic; no client data.

## Email (what goes to the client)
| Fact | Source | Fallback | Sheet row |
|---|---|---|---|
| Recipient | Forms 1-3: To line of the most recent firm email to the client. Form 4: every client contact on earlier firm forwards of RPA requests for the job, latest address each (also client emails asking for both to be copied) | Main client address; others in the handover | A8 |
| Salutation | The sender's own greeting in earlier firm emails to the client on the job (one default); form 4: all recipients by first name as earlier forwards | "Dear Mr <Surname>" | C1 |
| Subject | Forms 1-3: "<job ref> - Capital Grant <year>". Form 4: "FW: <RPA subject>". Form 5: the job's existing subject for that application | "Accountants Letter" forms | A6, A7 |
| Scheme, round, year | Application summary; RPA/RPW emails. The application submitted most recently before the request (latest firm emails), not the first in the inputs | Job folder name | A2 |
| Country / agency | RPA (England) or RPW (Wales): agency in the emails; gov.uk or gov.wales scheme | Ask | A2 |
| Hours reference period (Wales) | Scheme rules booklet L11: previous calendar year, with dates | law.md Wales | S4 |
| Form of request | S4 (forms 1-5, playbook). Default form 2: one sample sentence | Form 3 when the client has given a letter before; form 4 when RPA has emailed a request; form 5 for a Welsh hours letter | S4 |
| Business name | Application summary "Applicant" | Earlier firm letters, RLE1 form | C1 |
| Full postal address with postcode | Earlier firm letters or appraisals in the inputs; client's email signature. The summary often gives the postcode only | None: leave the address to staff | C1 |
| Firm addressee block | Firm default: Luke Banks, Banks Chartered Surveyors, Bamford's Farm, Grange Lane, Hutton, Preston, PR4 5JE | None. The template scan and earlier returned letters carry an old address: never use them | A1 |
| Sender and sign-off | From line of the firm's earlier emails to the client on the job (the surveyor if all are from the surveyor). Otherwise forms 1-3: admin assistant, Jessica Boulton, Administration Assistant. Form 4: sender of the earlier RPA-request forwards on the job (From line), sign-off as theirs | Staff to name | A1 |
| Sum ("in excess of £...") | S2 only (human-set) | None. No figure; the surveyor writes it | S2 |
| Extra wording (RPA 4 points) | S3 | None in the body | S3, C3, C4 |
| Form 4 note points and RPA's own date | A5 (staff pick from the usual points in the playbook) | None: no note beyond the forward ask | A5 |

## Handover (checks, not sent)
| Fact | Source | Fallback | Sheet row |
|---|---|---|---|
| Submitted, and date | Application summary "Date:", status Submitted | RPA acknowledgement emails | A2 |
| Application number, SBI | Application summary | RPA emails | A2 |
| Items and quantities applied for | Application summary (parcel and agreement tables; render the page if the agreement-level table extracts empty). Early prints ("Application Created") may miss items added before submission: add items the firm's emails say were included (e.g. educational visits) | Firm capital grant table; RPA's own figure ("over £50,000") is a floor | S1 |
| Item rates | GOV.UK item page in force at the application date; applicant's guide | Firm capital grant table rate column, marked as such | S1 |
| Total and over £50,000? | Quantities x rates | Firm table total, with the reason for any gap ("Common line" runs with no value, mapped areas). RPA holds the summary | S1 |
| Quantities changed since submission? | Plan files revised after the summary date; RPA evidence emails after submission | Ask | S5 |
| RPA asked for a funds letter (total £50,000 or under) | RPA emails in the inputs | Ask | A3 |
| Earlier accountant's letter, accountant and body | Earlier "Accountants Letter" files in the client folder (often image-only: render and read) | Ask the client | A4, C4 |
| Deadline date and passed? | Submission date + 10 working days (no weekends or bank holidays) vs request date | - | A5 |
| RPA told the letter will follow? | Staff | - | A5 |
| Chase date | Request date + about 10 working days. If RPA has set its own date: about half way to it | - | none (agent computes) |
| Example letter (form 4 attachment) | Generic wording in playbook, filled from C1 and A2 | None. Never another client's letter or the template scan | S6 |
| Eligible area registered with RPW (Wales) | RPW account emails; firm emails saying land was added; SAF summary | Ask the surveyor | A3 |
| Wales evidence deadline and late window | Scheme rules booklet and addendum (law.md Wales) | - | A5 |
