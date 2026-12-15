# Terms of Business: DO and DON'T

Generic rules. Seeded 2026-12-14 from the master, the document inventory and the research notes; tags show the blind case that taught each rule (C1 to C6). Cleaned 2026-12-14 (round 1) and 2026-12-15 (round 2). Question ids refer to `questions.md`; failsafe numbers to `playbook.md`.

## The document
- DO copy the master verbatim (`Latest Templates/...STANDARD TERMS OF BUSINESS.docx`), including clause 10 (AI), the duplicated 4.2 and every typo. (seed; C1 to C6 Pass)
- DO read the text box from `w:txbxContent` when extracting the .docx; python-docx paragraphs miss it. (seed)
- DO, when the master's file date is after the cutoff, compare its text with the dated 2026 PDF snapshot; identical text means proceed. Failsafe 1 is about text, not dates. (C4)
- DO keep the Signed / Date line after the acceptance line. The GetSign copy carries it; a later master edit dropped it. If the master lacks it, keep it and flag the master. (C5, C6)
- DO fill only the `Client:` and `Client Ref:` box. Leave Signed and Date blank. (seed)
- DO, when S9 says blank, show the box **blank** in the body and put the expected values on the handover only, so admin does not pre-fill. (C2)
- DON'T put drafting notes inside the body (e.g. a bracketed note above the box). Notes go on the handover. (C4)
- DO issue the current master for every new job: to an existing client who signed an older version, and to a long-standing client with no terms on file. Say on the handover what was found. (C2, C3, C6)
- DON'T reuse a copy from a client folder: older versions have PI £1,000,000 and lack clauses 4.2 and 10. (seed, C2)
- DON'T correct typos or legal points in the fixed text. Flag them on the handover. (seed)
- DON'T add service, scope, address or fee to the terms. They go in the fee letter (clause 1.3). (seed)
- DON'T confuse these terms with the valuation Conditions of Engagement. (seed)

## The box values
- DO copy an answered Client or Client Ref value verbatim. Answers are fact: a kit format rule never overrides one. (C1)
- DO expect, on the e-signature route, a short name and the bare client number (no `C`, no job suffix). Give that as the expected value on the handover. (C1 to C6)
- DO expect a placeholder Client Ref (e.g. 0) when the client was never told his number. It is the client's typing: file as sent, not an error. (C5)
- DO take the name from the client's own correspondence, or Companies House for a company. Mark `[check]` where sources differ. (seed)
- DO, where the client has several companies at one address or with one director, list each from Companies House and ask C6. The email signature company is often not the landowner; never print it as fact. (C1)
- DO, where the inputs show both a person and a partnership or trading name, leave the box blank on the e-signature route and list both names on the handover. (C3)
- DO, where firm records (client folder, Monday) carry joint names but C2 answers one person, follow C2. One handover line at most; no Risks entry and no co-signing question once C2 is answered (failsafe 17). (C6)

## Sending
- DO find the route first (S6). Draft no message on the e-signature route or the surveyor's advice-email route. (C1, C2)
- DO, on the e-signature route, write one handover line: "send via GetSign from the Monday item, default request, to <recipient> only". GetSign sends its own fixed request in the surveyor's name. (C2 to C6)
- DON'T suggest wording for the GetSign request (e.g. "give the client his ref in the request"). Default request only. (C5)
- DON'T sign a message as admin when the send goes through the e-signature tool: it shows the surveyor as sender. (C2)
- DO, on the surveyor's route, write one handover line: "attach the template PDF and <companion documents> to your advice email; keep cc <names>". (C1)
- DON'T draft the surveyor's advice email or a stand-in for it. (C1)
- DON'T name the service, site or scope in any covering or e-signature message. (C2)
- DO name the attachment as the firm sends it: template file name when the box is blank; `<job ref> - TOB.pdf` only when filled. (C1)

## Handover: risks
- DO flag a private-individual client as a consumer: no cancellation information in the master. Possible fatal issue. (seed, C4, C5)
- DO raise the consumer flag even when the valuation Conditions of Engagement goes as a companion: that template has no cancellation information either. (C4)
- DO, for a consumer, add the express-request point when a visit or other work is planned inside 14 days, or already happened before the terms (site meeting, desk research). (C4, C5)
- DO flag a third-party fee payer (clause 3.1.4) only where a document shows one; keep a payer on a separate job apart. (seed, C1, C6)
- DO name any neighbouring owner on the same scheme in the conflict flag: the firm may be asked to act for them too. (C1)
- DO, where the client is not the owner (buyer, tenant, other interest), name the owner from the title or the inputs in the conflict flag. (C4)
- DON'T write speculative conflict lines when the inputs name no neighbour. Write "none named". (C5)
- DON'T add notes about other clients who share a surname or address unless the inputs link them. (C4)
- DO, when the work came through an introducer who takes a fee share (or the firm pays a referral fee), flag it once: clause 4.2.2 covers payments the firm receives, not ones it pays. Disclosure, if any, goes in the fee letter `[surveyor to decide]`. Never add text to the terms (failsafe 18). (C6)

## Handover: admin
- DON'T draft any fee figure unless a human-set value is on file; even then it belongs in the fee letter, not the terms. (programme rule)
- DON'T repeat fee figures on the handover, even human-set ones. Name the letter (date, author, work it prices) and say which work has no fee on file. (C6)
- DO take the filing place and name from S10. With no answer, give both conventions `[check]`. (C2, C3)
- DO, when one set of terms covers jobs opened together, file once, in the folder of the job named in the Monday item (or the client folder root if S10 says so). (C2, C6)
- DON'T let a playbook default (filing folder, ref format) override an answer. (C1, C3)
- DO keep account matters to one line: invoice, amount, date, status. An accounts-system address that differs from the correspondence email but receives every statement is the billing contact, not an error. (C3)
