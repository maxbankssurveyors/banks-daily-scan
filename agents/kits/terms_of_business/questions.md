# Terms of Business: question sheet

Template. One sheet per send, filled before drafting. Ids (C = client, S = surveyor/admin) are used in facts.md, dos_donts.md, playbook.md and coverage.md. Generic; no client data.

How to use:
- **AGENT** rows: the agent pre-fills the answer from the inputs and names the file or email it used. Staff confirm by ticking, or correct it.
- **OFFICE** rows: staff answer. The agent may suggest a value, but the row is not done until staff tick it.
- **CLIENT** rows: asked only when the row applies. Otherwise tick N/A.
- No draft until every row is ticked or marked N/A (question sheet gate).
- The terms carry no fee. No row asks for one, and no fee figure is ever drafted.
- When filed as `answers.md`, keep the id at the start of each question cell, and write each answer as a line `- <id>: <answer>` under the table so `python -m agents.facts.answers_check` can read it.
- Source tags come from the answer sheets of C1 to C6. In round 2 (C4 to C6) every AGENT pre-fill was right (20 rows; 9 with `[check]`), so the AGENT tags stand. A row tagged differently between cases takes the stricter tag (OFFICE over AGENT).

## AGENT (pre-filled, staff confirm)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C1. Client name as it should appear in the Client box, and the email the terms go to. Give every name the inputs use (personal, partnership or trading, company) with its source. | | AGENT | [ ] |
| [ ] | C3. Who signs for the client (name, role), and is that the same person as the contact? | | AGENT | [ ] |
| [ ] | S1. Job the terms cover (job ref from the Monday item; all jobs if several opened together) and the expected Client Ref (bare client number, as clients type it). Has the client been told his number? | | AGENT | [ ] |
| [ ] | S4. Is the client a consumer (private individual, not for a business)? Agreed off premises or at a distance? Is a site visit or other work planned within 14 days of the terms going out, or already done before them (site meeting, research files)? (Drives the cancellation-notice and express-request flags.) | | AGENT | [ ] |
| [ ] | S14. Does the client own the property, or is he buying it or holding another interest? If not the owner, who is (from the title or inputs)? (Conflict check, clause 2.2.) | | AGENT | [ ] |
| [ ] | S7. Is a third party (acquiring authority, utility) expected to pay our fees? Quote the document that says so. (Clause 3.1.4 flag.) | | AGENT | [ ] |
| [ ] | S12. Earlier signed terms for this client on file? Version and date. (Current master is issued anyway.) | | AGENT | [ ] |
| [ ] | S15. Did the work come through an introducer, and does the firm pay or receive a fee share or referral fee? Quote the source. (Clause 4.2.2 covers receipts only; handover flag.) | | AGENT | [ ] |

## OFFICE (staff answer)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | S6. Route: (a) GetSign from the Monday item, default request; (b) attached to the surveyor's own advice email; or (c) admin email with PDF? Who sends, to whom, who is copied? | | OFFICE | [ ] |
| [ ] | S9. Client / Client Ref box: sent blank for the client to complete, or pre-filled by us? If pre-filled, the exact values. | | OFFICE | [ ] |
| [ ] | S5. Companion documents to send with it: conflict of interest letter, Form of Appointment, Conditions of Engagement, or none? | | OFFICE | [ ] |
| [ ] | S10. Where is the signed copy filed and under what name: job folder `<job ref>- Signed TOB.pdf`, or client folder root `C<nnn>- TOB Signed.pdf`? If several jobs, which folder? | | OFFICE | [ ] |

## CLIENT (only where the row applies)

| Done | Question | Answer | Source | N/A |
|---|---|---|---|---|
| [ ] | C2. Do you instruct us in your own name, jointly, as a partnership, or as a company or trust? If a company, its registered name. (N/A if S9 = blank and C1 shows one name only. Applies when the firm's records carry joint names: is the other person also a client and signer?) | | CLIENT | [ ] |
| [ ] | C6. You have more than one company: which owns the land or holds the interest affected, and so is our client? (N/A if one entity.) | | CLIENT | [ ] |
| [ ] | C5. Who else should we copy in on the terms? (N/A on the GetSign route: it goes to the signer only.) | | CLIENT | [ ] |

## Retired ids (do not reuse)
C4 (AI opt-out: the client opts out under clause 10.4 by reply; nothing in the document changes). S2 (merged into C3). S3 (fee: not in the terms; the agent reports on the handover whether a fee email exists). S8, S11 (merged into S6). S13 (merged into S10).
