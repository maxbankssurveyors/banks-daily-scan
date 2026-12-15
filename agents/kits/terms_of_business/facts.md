# Terms of Business: facts the draft needs

One row per fact. Source first, then fallback, then the question id in `questions.md` (AGENT / OFFICE / CLIENT). Cleaned 2026-12-14; rows added after C4 to C6 and tidied 2026-12-15. Generic; no client data.

## Facts that fill the document
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Fixed text | Master template (playbook.md); dated snapshot when the master is modified after the cutoff | Failsafe 1: stop on clause change; signature-block-only change: in-force version + flag (C5) | - |
| Signed / Date line | Fixed text (snapshot / GetSign copy) | Keep it even if the master lacks it; flag (C5) | - |
| Box blank or pre-filled | Office choice per send | Treat as blank (failsafe 3) | S9 OFFICE |
| Client (box value) | Client's emails (signature, name used); earlier firm letters; Companies House free search for a company | Box blank; candidates on the handover (failsafe 5) | C1 AGENT, C2 / C6 CLIENT |
| Client Ref (box value) | Answer on file, verbatim. If the Monday task says "client ref not yet allocated", the client may type a placeholder (failsafe 15). Else client folder `C<nnn> - <name>` (bare number) and Monday item `[C<nnn>-<n>]` (job ref) | Box blank; both offered on the handover (failsafe 4) | S1 AGENT |

## Facts for the handover sheet only
| Fact | Source | Fallback | Question |
|---|---|---|---|
| Who signs, and the email the terms go to | Contact who instructed (director, partner, executor); Monday item update | `[check]` | C3 AGENT |
| Entity: individual, joint, partnership, company, trust, estate | Client emails; RPA business name; earlier "on behalf of" documents; Companies House | List all candidates | C2 CLIENT |
| Group companies and which owns the land | Companies House (list at one address / director); client's own statement | List all; ask | C6 CLIENT |
| Consumer? (private individual not acting for a business) | Entity type; email context | Private homeowner = consumer `[check]`; farmer or trader = business (failsafe 7) | S4 AGENT |
| Client's interest in the property and the named owner (conflict check) | Title note or register in the inputs; Monday item; enquiry note | "Owner not named" `[surveyor to decide]` | S14 AGENT |
| First visit or work date (consumer: inside 14 days?) | Monday task text ("inspection visit next week", "start Mon <date>"); calendar entries before the cutoff; work files already made for the job (dated before the terms) (C5) | Flag express request `[check]` (failsafe 13) | S4 AGENT |
| Third party paying fees (acquiring authority, utility) | Meeting notes, emails | Flag clause 3.1.4 `[check]` (failsafe 8) | S7 AGENT |
| Earlier signed terms to this client | `output/files_index.csv`: grep the client folder for `TOB`, `Terms of Business`, `Signed` | "None found" | S12 AGENT |
| Issue route, sender, recipient, cc | Monday item ("send terms of business ... via monday" = GetSign); surveyor's email saying who sends | No message drafted (failsafe 6) | S6 OFFICE |
| Companion documents | Nature of work (CPO / utility compensation; valuation; neighbours on one scheme) | Candidates listed `[surveyor to decide]` | S5 OFFICE |
| Filing place and name; which job if several opened together | Answer; Monday item naming the send; earlier signed terms in files index | Both conventions `[check]` (failsafe 10) | S10 OFFICE |
| Who else is copied (email route only) | cc list on the client's own emails | Thread cc kept; ask | C5 CLIENT |
| Fee email or letter exists | Surveyor's emails; Monday item | "None found; fee letter needed". Never a figure (failsafe 9) | - (agent reports) |
| Unpaid invoices / billing contact | Accounts-system statements and reminders in Drafts / Sent Items | One line; not needed for the terms | - (agent reports) |
| Joint names in firm records vs the instructing person | Client folder name; Monday Clients item name text; C2 answer | Follow C2; if unanswered, list both and ask (failsafe 17) | C2 CLIENT |
| Introducer / fee share | Work-schedule or referral emails ("<initials> to take n%"), joint-working notes | One handover line `[surveyor to decide]` (failsafe 18) | S15 AGENT |
| AI opt-out (clause 10.4) | Client's reply after receiving the terms | None: no question; consent is the default on signature | - |
