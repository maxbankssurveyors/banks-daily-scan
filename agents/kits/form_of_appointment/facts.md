# Form of Appointment: facts the form needs

Cleaned 2026-12-14; tidied 2026-12-15 by the kit finisher after round 2 (C4 to C6). Generic; no client data. IDs refer to `questions.md`.

| Fact | Source (in order) | Fallback | Question |
|---|---|---|---|
| Notice addressees, owner and occupier, trust/SIPP/company ownership, postal address | Notice served on the client; title register in the inputs; client emails; earlier Banks letters | Ask the client (K1, K2) | A1 |
| Client contact's role (owner, occupier, representative) and authority | Client emails; job context notes; notice addressees compared with the sender | Flag in handover | A2 |
| Claimant(s) on the form | O1 | SURVEYOR box (failsafe 2) | O1 |
| Address on the claimant line or not | O2 | SURVEYOR box; no default | O2 |
| Notice served on this client: section(s), date, plans; anything signed with the promoter | Notice and covering letter in the inputs; client/agent emails | Assume no notice; flag missing attachments | A3 |
| Acquiring authority / promoter (not its land agent); short name and full name(s) | Notice letter; scheme letters; agent's "on behalf of" line; PINS register applicant. Joint promoters: the shared project short name | `[check]` (failsafe 4); staff tick A4(a) | A4 |
| Scheme names: promoter's and firm's job name | Notice heading; drawing titles; promoter website (as at the cutoff); master spreadsheet / job folder. Email subjects and minutes may give a short form only (failsafe 19) | Both on the sheet, plus `<name>, <town>`; O3 picks | A5, O3 |
| Power or consent route | Section cited in a notice served on the client; PINS register (NSIP status at the cutoff) | Candidate power in the handover only | A6, O4 |
| Works description | Notice; promoter letters; meeting minutes; surveyor emails. Use the plain asset / end-project name, not the parts to be built (failsafe 18) | SURVEYOR box if no tested pattern fits (failsafe 5) | A7 |
| Brief description on the form or left off | O7 | SURVEYOR box with the A7 line as suggestion (failsafe 13) | O7 |
| Unused rows shown blank or hidden | O8 | Keep labels, leave blank (failsafe 14) | O8 |
| Firm's job name | Job folder name after the `C<n>-<m> - ` prefix (folder names via `output/files_index.csv`, dated before cutoff); master spreadsheet / board job title | Both names on the sheet; O3 picks | A5 |
| Basis of compensation | O5 | SURVEYOR box | O5 |
| Footer client name and job ref | Client folder name (after `C<n> - `, trading suffix dropped); job ref from job folder prefix or master spreadsheet; folder names via `output/files_index.csv` (dated before cutoff) | Blank, note in handover (failsafe 7) | A8, O6 |
| Other clients on the same scheme | Emails; master spreadsheet | Flag in handover | A9 |
| Consent needed before appointment (trustee, SIPP provider, co-owner, lender) | Client emails | Ask | K3 |
| Fee basis | Never on the form (ToB 3.1.2 / authority scale) | - | - |
