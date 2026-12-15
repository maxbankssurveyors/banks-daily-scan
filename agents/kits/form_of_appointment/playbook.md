# Form of Appointment (CPO / statutory compensation): playbook

Cleaned 2026-12-14 after C1 to C3; tidied 2026-12-15 by the kit finisher after round 2 (C4 to C6). Generic; no client data. Question IDs (A, O, K) refer to `questions.md`. Live modes per section are in `coverage.md`.

## Rule zero
- Start from the firm master: `Templates/Form of Appointment - Compulsory Purchase and Compensation.pdf` (Procedures Manual, Revision 1, 04/01/2023).
- **Never change, reword, reflow or retype the fixed text** (header, clauses 1-2, confirmation line, signature labels). Fill only the job fields.
- Output: the field values (draft table with a source for each) plus, where tooling allows, the master PDF with the values overlaid in the field spaces. Never a retyped copy of the form.
- One form per claimant set. On a scheme where the firm acts for several landowners, one form per client; scheme, code, description and basis wording is the same across the batch.

## Fields (order on the page)
| # | Field | What goes in | Answers |
|---|---|---|---|
| 1 | Claimant(s) | Legal name(s) of the person(s) or company entitled to compensation: owner and/or occupier of the affected interest. Never a representative who only writes for the owner. Address only if O2 says so: `<Name> - <full postal address>`. | O1, O2 (A1, A2 pre-filled) |
| 2 | Acquiring Authority | The body exercising the power or promoting the scheme (utility, council, DCO promoter/applicant). Never the promoter's land agent. Short name as the firm would say it (joint promoters: the shared project short name); the full company name from the notice is also signable. Staff tick A4(a) before it is drafted. | A4 |
| 3 | Scheme | Per O3: the firm's job/folder name for the project, or the promoter's full name. Seen both. | O3 (A5 pre-filled) |
| 4 | Compulsory Purchase Code | Per O4: the power or consent route in short form, or blank. | O4 (A6 pre-filled) |
| 5 | Brief description of the Instruction | Per O7: one short line from the notice's own description of the works, in a tested pattern (below), or left off. | O7 (A7 pre-filled) |
| 6 | Basis of Compensation | Per O5: `Statutory heads of claim` or a short list of heads. | O5 |
| 7 | Signed by the Client / Dated | Blank. | - |
| 8 | Signed on behalf of the Surveyor / Dated | Blank. | - |
| 9 | Client (footer) | Per O6: blank, or the client name as the firm files it (may use initials, so may differ from field 1). | O6, A8 |
| 10 | Client Ref (footer) | Per O6: blank, or the firm job ref `C<n>-<m>` from the master spreadsheet. Never guess a ref. | O6, A8 |

## Tested patterns (each signed in a blind or rerun case)
- Claimant: `<Name>` (C2, C3, C4, C5) or `<Name> - <postal address>` (C1, C6). With no notice, the firm has named the client contact who is the beneficial owner (SIPP member) and director of the occupier while a trustee company holds the title (C1, C6): O1 decides; trustee consent (K3) goes in the handover. Two ownership sets on one job: two forms, one per set, all other fields and footer identical (C5).
- Acquiring Authority: short trading name of the utility (C1, C2, C6); promoter's short name on a DCO (C3, C5); on a joint-promoter DCO the shared project short name, not both company names (C4).
- Scheme: promoter's notice heading in title case, with location (C2); firm's job name, shorter than the promoter's (C3, C4, C5); surveyor-given name with location, `<scheme name>, <town>` (C1, C6).
- Compulsory Purchase Code: `S<n> <Act short name>` when a notice served on the client cites it (C2); blank when no notice is served on a utility scheme (C1, C6); on a DCO/NSIP before any notice, `Development consent order for NSIP` (C3, C5) or left off (C4): practice varies, O4 decides.
- Brief description (only when O7 says fill): `<Authority> proposal for <asset type>` (utility scheme, no notice yet; asset type = plain term from the scheme name or programme, abbreviation spelled out, not the parts to be built) (C1, C6); `Replace/Renew existing <apparatus>` (notice served for existing apparatus) (C2); `Potential acquisition of land to facilitate <project type>` (DCO pre-application; `<project type>` = plain public name of the end project, e.g. `offshore wind farm`, even when the DCO is for its transmission cables) (C3, C5); left off (C4).
- Basis of Compensation: `Statutory heads of claim` (early stage, heads not known) (C1, C6); `Disturbance, fees & costs` (utility works on existing apparatus) (C2); `Disturbance, crop loss, reinstatement, time & inconvenience` (cable or pipeline route over farmland, survey/licence stage) (C3, C5); left off (C4).
- Footer: blank (C1, C4, C6); filled (C2, C3, C5). Name = client file name with trading suffix dropped and initials as the office writes them (C3, C5).
- Unused rows: left as blank labels (C1-C3, C5, C6), or hidden on the issued PDF with a white box over the labels (C4, which also hid the internal "Procedures Manual" line). O8 decides. Hiding is presentation only; the master wording is never changed.

## Style
- Short phrases, no full stops. Capitalise scheme names as the promoter does.
- No fee figure and no compensation figure anywhere on the form.

## Handover sheet (every draft; removed before issue)
1. **Done for you**: each field written, with its source.
2. **For you to do**: signatures and dates; any field left as a SURVEYOR box; who signs (owner vs occupier); conflict-of-interest letter if the firm acts for another party on the same scheme (A9); consents needed before appointment (K3).
3. **Risks found**: claimant without standing (trust, SIPP or company owns); notice addressees not all on the form; contact is a representative, not the owner; client already signed something with the promoter (A3); wrong or missing power; notice period running (from law.md, not memory).
4. **Always flag**: the master cites the RICS standard 1st edition (April 2017); the 2nd edition is in force from 23 Dec 2024. Do not edit the form.

## Failsafes
These override every mode in `coverage.md`. When one applies, the field is a SURVEYOR box (`SURVEYOR TO WRITE: <field>`, the facts found with sources, and what is needed) or `[check]`.
1. **Question sheet not complete.** No draft until every row of `questions.md` is ticked or N/A (question sheet gate). A WRITE AFTER ANSWERS field whose answer is missing is a SURVEYOR box.
2. **Claimant not settled.** O1 unanswered, or the only name found is a representative, or the owner is a trust, SIPP or company and O1 does not say which party: claimant is a SURVEYOR box listing every notice addressee, the owner and the occupier.
3. **Notice addressees not all on the form.** If O1 leaves any addressee off, record the reason from O1 in the handover; if no reason, flag it as a standing risk.
4. **Authority unclear.** Promoter and land agent cannot be told apart, two bodies claim the power, or staff have not ticked A4(a): field 2 is `[check]` with the names found.
5. **Scheme type outside the tested patterns** (CPO by a council or highways body, electricity, gas, telecoms, or anything not in the pattern list): fields 4, 5 and 6 are SURVEYOR boxes. Candidate power from law.md goes in the handover only.
6. **Power cited without a source.** Never cite a section unless a notice served on this client cites it, or O4 names it. Never cite a Planning Act 2008 section number on the form.
7. **Footer ref.** Write the job ref only if O6 says fill and the ref is on the master spreadsheet (A8). Otherwise blank, with a note in the handover.
8. **Fee or compensation figure.** Never drafted. A fee figure appears only from a human-set value on file, and this form takes none (fee basis is in the ToB cross-referred by clause 2).
9. **Fixed text.** Never edited, even to update the RICS edition. Flag only.
10. **Other clients' forms or templates.** Never copy a name, address or ref from another client's form. Scheme wording may be matched across a batch only when A9 shows the firm already issued forms on the same scheme and the surveyor confirms in O3.
11. **Answered question still marked** after `python -m agents.facts.answers_check draft.md answers.md`: fill it before finishing.
12. **Read-only.** Never send, draft in Outlook, move or edit email, calendar or SharePoint items. Never submit the form for e-signature.
13. **Brief description without O7.** Never fill field 5 from A7 alone, even in a tested pattern. If O7 is missing, field 5 is a SURVEYOR box with the A7 line as a suggestion (C4: a correct pattern line was left off by the surveyor).
14. **Unused rows.** When O4, O5 or O7 leave a field empty, follow O8 (blank label or hidden). If O8 is missing, keep the labels and leave blank; never delete or retype master text to hide a row - hiding is a white overlay on the issued PDF only.
15. **Suggestions are not answers.** An O-row suggestion written by the pre-filler (e.g. O4 `Development consent order for NSIP`) is never a drafted value. Draft only what the OFFICE answer says.
16. **More than one ownership set.** One form per set listed in O1/K1, never one form naming everyone unless O1 says so. If an occupier (farming partnership, tenant) is not in a set, flag it; never add it as claimant without O1.
17. **Firm's names not found.** If A5 or A8 cannot find the job/client folder name in the inputs, `files_index.csv` or the master spreadsheet, leave them `[check]` with no default; never offer the promoter's name or a farm-business form name as the firm's name.
18. **A7 components.** If the A7 line names parts to be built (tank, tunnel, shaft, chamber, cable, compound), rewrite it as the plain asset or end-project name before offering it (C4, C5, C6).
19. **Scheme name may be partial.** If the promoter's scheme name comes only from an email subject, attachment name or minutes, mark A5 [check] and list the missing drawing/notice heading; never fill field 3 without O3 (C6).
20. **No overlay, no proof.** If no overlay PDF was produced and text-checked against the master, say so in the handover; never claim the fixed text is unchanged from a markdown copy alone (C6).
