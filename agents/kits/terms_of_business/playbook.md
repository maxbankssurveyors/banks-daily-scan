# Terms of Business: playbook

What the document is, how it goes out, and what the drafter may change. Generic; no client data. Cleaned 2026-12-14 after C1 to C3; updated after C4 to C6 (round 2) and tidied 2026-12-15. Live modes per section: `coverage.md`. Question ids (C1, S6...) are rows in `questions.md`.

## What it is
- The firm's **Standard Terms of Business**: one fixed document sent to every client at the start of a job (or a new relationship), signed and returned.
- Master: `Templates/Latest Templates/BANKS CHARTERED SURVEYORS - STANDARD TERMS OF BUSINESS.docx` (matching `.pdf` beside it; same text in `Templates/BCS - STANDARD TERMS OF BUSINESS 2026.pdf`). Version in force from 16 Sep 2026. The `Latest Templates` files were re-saved 14 Dec 2026 without the Signed / Date line; clause text unchanged (failsafe 1).
- **Fixed text is locked.** Copy it verbatim, typos and numbering quirks included. Never reword, renumber, correct or add a clause. Defects go on the handover sheet.
- It is **not** the valuation Conditions of Engagement (separate template with property, purpose, basis of value and fee). A valuation job usually gets both.
- It carries **no fee, service, scope or address**. Those go in a separate fee email or letter (clauses 1.3, 3.1.2).

## Job fields (the only things that vary)
| Field | Where | Rule |
|---|---|---|
| Client | Text box `Client:` beside clause 3.1.2 | S9 = blank: box blank in the body; expected value on the handover only. S9 = pre-filled: the C1 answer verbatim (entity per C2/C6). |
| Client Ref | Same box, `Client Ref:` | S9 = blank: box blank; expected value on the handover only. S9 = pre-filled: the S1 answer verbatim. Never apply a format rule over an answer. |
| Signed / Date | Last line | Always blank. The client completes it. |

In the output the box is the real text box with its two labels and nothing else. No drafting note ("[text box ...]") in the body: such notes go on the handover (C4).

In all six tested cases (C1 to C6) the firm sent the box blank and the client typed it at e-signature: a short name (personal or trading name, not the registered company) and the **bare client number** (no `C`, no job suffix).

## Clause order (master, 16 Sep 2026; Signed / Date line is part of the fixed text even if a later master drops it, C5)
1 General (1.1 to 1.6) / 2 Instructions (2.1 to 2.4) / 3 Charges (3.1 Fees, 3.2 Expenses, 3.3 Disbursements, 3.4 VAT) / 4 Payment provisions (4.1 Frequency of billing; 4.2 Third-party recommendations and introductions; 4.2 Payment period [numbering duplicated in master]; 4.3 Late payment; 4.4 Debt recovery) / 5 Client files / 6 Client comments and complaints / 7 Indemnity and insurance / 8 Health and safety / 9 Criminal Finances Act 2017, MLR 2017, Bribery Act 2010 / 10 Artificial intelligence and use of client information (10.1 to 10.5 plus closing line) / 11 GDPR / acceptance line "I / We accept Banks Chartered Surveyors Standard Terms of Business" / Signed ... Date ...

## Version check
Older copies in client folders differ: no clause 4.2 (third-party recommendations), no clause 10 (AI), GDPR numbered 10, PI £1,000,000. Never reuse a copy from a client folder, even one sent to the same client. Always start from the master. A new job for an existing client, or a long-standing client with no signed terms on file, gets the current master.

## Issue routes (S6 decides)
| Route | What happens | What the drafter writes |
|---|---|---|
| **E-signature** (usual in 2026) | Admin sends from the Monday item through **GetSign** (staff may write "docusign"). The tool holds its own copy (`2026 TOB.pdf`), sends to the client only, shows the **surveyor** as sender ("Signature requested by <Surveyor>") with a fixed one-line request. The signed PDF returns with an audit-trail page. | No message. One handover line: "send via GetSign from the Monday item, default request, to <recipient> only". WRITE in coverage.md (route line only). |
| **Surveyor's advice email** | Surveyor attaches the unfilled template PDF (template file name) and any companion document to his own advice email, replying in the client's thread and keeping its cc list. | No email. Handover line: "attach <template PDF> and <companion documents> to your advice email; keep cc <names>". SURVEYOR in coverage.md. |
| **Admin email** (issue or re-issue) | Jessica sends the PDF, often with a companion document. | SURVEYOR in coverage.md (never tested): no email drafted; a "SURVEYOR TO WRITE" box with the house pattern below as a guide. |

Admin email house pattern (from one re-issue seen in C1; unproven): subject `<job ref> - <documents> for Signature`; "Dear Mr/Mrs <Surname>"; "Please find attached <n> documents for you to read, sign, and return to us."; "Kind Regards", sender name and role, firm signature block. No fee, scope, site or legal comment.

Attachment name: the template file name when the box is blank; `<job ref> - TOB.pdf` only when the firm has filled it.

## Companion documents (S5)
Conflict of interest / informed consent letter (clause 2.2; acting for neighbours on the same scheme); Form of Appointment (compulsory purchase and statutory compensation work where the acquiring body pays fees); Conditions of Engagement (valuations). The surveyor decides. The drafter lists candidates only.

## After sending
- Chase after about a week; chasing can run several weeks.
- File the signed copy per S10. Both conventions are in use: job folder `<job ref>- Signed TOB.pdf`, or client folder root `C<nnn>- TOB Signed.pdf` (a client's first terms covering their work generally). One set of terms for jobs opened together is filed once, in the folder of the job named in the Monday item.

## Handover sheet (always written)
One line each, only where it applies:
1. Route and recipient (S6), cc list, who presses send.
2. Box blank or filled (S9); expected Client and Client Ref values.
3. Entity: person vs partnership or trading name; group companies with Companies House list and which owns the land (C2, C6).
4. Consumer cancellation notice missing from the master and from the valuation Conditions of Engagement (S4 = consumer, signed off premises or at a distance). Possible fatal issue. Add the express-request point if the first visit or work date (S4) falls inside 14 days (failsafe 13).
5. Conflict: any neighbouring owner on the same scheme, by name (S5); where the client is not the owner (buyer, tenant, other interest), the named owner (S14).
6. Third-party fee payer and clause 3.1.4 (S7).
7. Companion documents (S5).
8. Fee email or letter found or not: name it by date, author and the work it prices; say which work has no fee on file. The terms carry no fee; no figure is drafted or repeated, even from a human-set letter (C6).
9. Earlier terms on file (S12): version, date. Current master issued regardless.
10. Filing place and name (S10).
11. Unpaid invoices: one line (invoice, amount, date, status). Not a bar to sending.
12. Defects in the fixed text, for the surveyor to fix in the master, not in this copy.
13. Introducer or fee-share arrangement (S15), one line, `[surveyor to decide]` (failsafe 18).

## Failsafes: what to do when a fact is missing
Never invent. Each gap gets the failsafe below, a tag, and its question id on the handover sheet. Failsafes override every mode in coverage.md.

| # | Missing or unclear | Failsafe |
|---|---|---|
| 1 | Master template unreadable, or its **text** changed since 16 Sep 2026 | Stop. Do not rebuild the text from an older copy or from memory. Handover: "master changed / unreadable: surveyor to confirm the version". A newer file date alone is not a change: if the master's modified date is after the cutoff, compare it word for word with the dated snapshot `Templates/BCS - STANDARD TERMS OF BUSINESS 2026.pdf`; identical text = proceed and note it on the handover `[check]` (C4). If the only difference is the signature block (e.g. the Signed / Date line dropped), use the version in force at the cutoff, keep the Signed / Date line and flag the master `[check]` (C5). Any change to clause text = stop. |
| 2 | Text box not found when reading the .docx | Read `w:txbxContent` in the body XML (python-docx paragraphs miss it; the box appears twice). If still missing, leave both fields blank and flag. |
| 3 | S9 (blank or filled) not answered | Treat as blank: box blank in the body, expected values on the handover `[check]`. Never pre-fill on a guess. |
| 4 | S1 (ref) not answered and S9 = filled | Leave Client Ref blank `[check]`. Offer on the handover the bare client number and the job ref `C<nnn>-<n>`; if several jobs are open, name the job in the Monday item `[check]`. |
| 5 | Client name or entity unclear (person vs partnership; several group companies; signature company differs from the landowner) | Box blank. List every candidate name with its source (and Companies House numbers for companies) on the handover. Ask C2/C6. Never print the email signature company as fact. |
| 6 | S6 (route) not answered | Draft no message. Handover: "route not confirmed (S6): e-signature from the Monday item is the usual 2026 route". |
| 7 | Consumer status unclear (S4) | Treat a private individual as a consumer `[check]` and raise the cancellation-notice flag. Farming or trading clients are businesses. |
| 8 | Third-party payer unclear (S7) | Flag clause 3.1.4 `[check]`. Never state a fee undertaking exists unless a document shows it. |
| 9 | Fee or scope not on file | Nothing goes in the terms anyway. Handover: "no fee email found; fee letter needed (clause 1.3)". Never draft a figure. |
| 10 | Filing place not answered (S10) | Give both conventions `[check]`. |
| 11 | Older signed terms found | Use for name style only. Issue the current master. |
| 12 | Fixed-text defect noticed | Copy as is. Flag on the handover. |
| 13 | Consumer (S4) and a site visit or other work planned inside 14 days of the terms going out | Handover: express request needed before work starts in the cancellation period (reg 36(1)); on a durable medium if off premises. Without the cancellation information the client may owe nothing for that work. `[surveyor to decide]` the date. Never add text to the terms (C4). |
| 14 | Another client in the firm's records shares a surname or address | No handover note unless the inputs link them. Never merge records on a name match (C4). |
| 15 | Monday task says the client ref is not yet allocated, or the client was never told his number | Box stays blank (S9). Handover: expected value the bare client number, and "client may type a placeholder (e.g. 0); file as sent". No custom GetSign message to supply it (C5). |
| 16 | No neighbouring owner named in the inputs | Conflict flag: "none named". No speculative "if a neighbour approaches" lines (C5). |
| 17 | Firm records (client folder name, Monday items) carry joint names, but C2 answers one person | Follow C2: expected Client value is that person. One handover line noting the records. No co-signer question, no Risks entry. If C2 is unanswered, list both names and ask C2 (C6). |
| 18 | Work came via an introducer with a fee share, or the firm pays a referral fee (S15) | One handover line: arrangement and source; clause 4.2.2 covers fees the firm receives, not pays; disclosure in the fee letter `[surveyor to decide]`. Never add text to the terms (C6). |
