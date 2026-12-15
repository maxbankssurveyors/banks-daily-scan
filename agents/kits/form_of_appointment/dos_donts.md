# Form of Appointment: DO and DON'T

Cleaned 2026-12-14 after C1 to C3; tidied 2026-12-15 by the kit finisher after round 2 (C4 to C6). Generic; no client data. Question IDs refer to `questions.md`.

Main lesson from C1 to C3: claimant, address, scheme name, code, basis and footer follow firm practice that varied between cases. No default gave the right answer in all three. These fields need the OFFICE answers (O1 to O6). Defaults below are only the agent's suggestion on the question sheet, never a drafted value.

Round 2 lesson (C4 to C6): the drafter followed the answers every time; the pre-fill was the weak point. The firm's job name (A5) and the description line (A7) were wrong in all three cases, and a correct-pattern description was written where the surveyor left the row off (C4). Pre-fill suggestions help staff answer; they never fill a field.

## DO
- DO fill only the job fields on the firm master. Keep all fixed text exactly; overlay the fields on the master so punctuation stays exact.
- DO pre-fill the AGENT rows of the question sheet with sources before drafting.
- DO take the claimant from O1. Suggest from the notice addressees (A1); with no notice, the client contact only if that person owns or occupies the land.
- DO check owner vs occupier. The claimant must hold the interest being compensated. Flag trust, pension (SIPP/SSAS) or company ownership in the handover.
- DO list every notice addressee in the handover. A notice under a utility power goes to owner and occupier, so each addressee may be a claimant.
- DO add the postal address to the claimant only if O2 says so.
- DO name the promoter/applicant as Acquiring Authority on a DCO, never its land agent (the agent writes "on behalf of" the promoter).
- DO use the scheme name O3 picks. Put both names (promoter's and firm's job name) on the question sheet when they differ.
- DO list in the handover any promoter drawings or licence packs mentioned in emails but missing from the inputs.
- DO write the brief description only when O7 says fill, in a few plain words from the notice, in a tested pattern (playbook). A tested pattern alone is not enough (C4: right line, surveyor left the row off).
- DO cite a power only when a notice served on this client cites it or O4 names it. Suggestion for O4: notice served = `S<n> <Act>`; utility scheme with no notice = blank; DCO/NSIP before any notice = offer both `Development consent order for NSIP` and blank (C3 cited, C4 left off).
- DO follow O8 for unused rows (blank label or hidden on the issued PDF). Hide only with a white overlay; never alter the master.
- DO pre-fill A4 with a short name AND the full company names as two separate answers. For joint promoters the firm uses the shared project name.
- DO take the firm's job name (A5) from the job folder name after the `C<n>-<m> - ` prefix; a Banks letter heading is not the job name. If the folder is not in the inputs, read folder names (metadata only) from `output/files_index.csv` for folders dated before the cutoff, or the master spreadsheet / board job title. Never offer the promoter's name or an email subject as the firm's job name (C4, C5: the job name dropped words from the promoter's name).
- DO write A7 with the plain public name of the end project (`offshore wind farm`, `solar farm`, `reservoir`), not the technical works (`onshore export cables for a transmission project`) (C4, C5). Utility schemes too: `<Authority> proposal for <asset type>`, the asset type being the plain term in the promoter's scheme name or programme (abbreviation spelled out, e.g. `water main`, `sewer`, `storm overflow`), never the parts to be built (tank, tunnel, shaft, chamber, compound) (C6).
- DO offer A5 for a utility scheme as `<promoter scheme name>, <town>` as well as the bare name, and mark [check] that the full name may only be on a drawing title or notice heading missing from the inputs; O3 confirms the exact wording (C1, C2, C6: location appended; one word of the name was in no input).
- DO describe a contact who is the beneficial owner (SIPP/SSAS member, settlor) or a director of the occupying company as that, not as a "representative" (A2). The firm has named such a contact as claimant (C1, C6). Offer both that person and the legal owner on the sheet; O1 decides.
- DO make the overlay PDF on the master (PyMuPDF FreeText) when tooling allows, and check its page text equals the master's plus the field values. A markdown quote of the fixed text is not proof the master is untouched (C6).
- DO make one form per ownership set when O1/K1 give more than one; job fields and footer the same on each, only Claimant(s) differs (C5). Flag in the handover if the occupier (e.g. the farming partnership) differs from an ownership set, for the surveyor to decide on a separate form.
- DO take the basis from O5. Suggestion for O5: utility works on existing apparatus = `Disturbance, fees & costs`; cable/pipeline route over farmland at survey stage = `Disturbance, crop loss, reinstatement, time & inconvenience`; otherwise `Statutory heads of claim`.
- DO fill or blank the footer per O6. The footer name follows the firm's client-file name, which may use initials. For A8 suggest the client folder name after `C<n> - `, without trading suffixes (`and Sons`, `Partnership`, `Farms`) that the folder does not carry; never the name on an RPA/grant form. Spacing of initials varies: O6 decides (C5).
- DO flag anything the client already signed with the promoter (survey licence, option, heads of terms) and ask for a copy.
- DO state any notice period in the handover from law.md, not memory.
- DO flag if the firm acts for another party on the same scheme (conflict letter).
- DO flag the RICS 2nd edition (in force 23 Dec 2024) on every draft until the master is updated.
- DO leave signatures and dates blank.

## DON'T
- DON'T put any fee or compensation figure on the form.
- DON'T name a representative (relative, agent, adviser) as claimant unless O1 says so (a beneficial owner or occupier's director is not a mere representative). Flag their authority (A2) and that the owner signs.
- DON'T switch the claimant to the legal owner (trustee, company) on your own. Flag it.
- DON'T cite a Planning Act 2008 section number on the form.
- DON'T use a default for claimant, scheme, code, basis or footer as a drafted value. It is a suggestion on the question sheet only.
- DON'T edit the RICS reference or any fixed text.
- DON'T copy a name, address or ref from another client's form or a template.
- DON'T invent a scheme name, power, claimant or job ref; use `[check]`.
- DON'T treat a pre-filler's suggestion on an O-row as the answer. Draft only from the answer itself.
- DON'T assume an empty field on a final means "left blank": check the PDF render for white boxes over labels before grading or copying practice.
