# CSF support request: coverage (what the live drafter may do)

Re-set 2026-12-15 by the kit finisher after round 2 (blind cases C1 to C6, read in order). Generic; no client data.

## Rule used (PROGRAM.md, applied strictly over C1 to C6 in order)
- **WRITE**: Pass unedited in each of the last 3 cases in a row, no facts wrong, at least one a never-seen job. Pass means the drafter got it from the inputs and kit alone.
- **WRITE AFTER ANSWERS**: Pass or Pass with input in every case. Written only when the listed question sheet rows are answered; otherwise SURVEYOR.
- **SURVEYOR**: anything else. A later Fail drops a field to SURVEYOR until it earns 3 clean cases in a row again.
- All 6 cases are blind, never-seen jobs (none re-runs). 0 facts wrong, 0 fatal issues missed, 0 Fail in any field.

## Fields (live modes)

P = Pass, PI = Pass with input, F = Fail.

| Field | Mode | C1 | C2 | C3 | C4 | C5 | C6 | Rows needed (questions.md) |
|---|---|---|---|---|---|---|---|---|
| Applicant details: contact name, address, phone, email, business name, SBI | WRITE AFTER ANSWERS (was WRITE) | P | P | P | PI* | PI* | P | C1, C2 ticked or corrected by staff |
| Form date | WRITE AFTER ANSWERS | PI | PI | PI | PI | PI | PI | S1 |
| Tell us about your farm | WRITE AFTER ANSWERS | PI | PI | PI | PI | PI | PI | C3, C4a, C4 |
| Why are you asking for advice | WRITE AFTER ANSWERS | PI | PI | PI | PI | PI | PI | S2, S2a, S2b, S3 |
| CSF history, EA question and Date box | WRITE AFTER ANSWERS | PI | PI | PI | PI | PI | PI | C5, C5a, C5b (A1 as evidence) |
| Advice tick boxes | WRITE (was WRITE AFTER ANSWERS) | PI | P | P | P | P | P | none; S5 shown to staff as a check |
| Agent details | WRITE | P | P | P | P | P | P | - (fixed) |
| Further information | WRITE AFTER ANSWERS | P | PI | PI | PI | PI | PI | S4 |

\* Graded Pass in C4 and C5, read strictly as Pass with input: the right values came only from staff answers to C1 (name, phone, email absent from the inputs; the pre-fill address was wrong). The last 3 cases are PI, PI, P, so the field is not WRITE.

C1's form date was graded "Pass (set from answer)"; read strictly as PI. No change to its mode.

No field is SURVEYOR. With the question sheet complete, the drafter fills the whole form. Without it, every WRITE AFTER ANSWERS field becomes a "SURVEYOR TO WRITE" box with the facts found; only agent details and tick boxes are written.

## Round 1 (C1 to C3, 2026-12-14)
- Scores: C1 Pass 24% / with input 76%; C2 44% / 56%; C3 35% / 65%. 368 words pooled. Fail 0, facts wrong 0.
- The kit was changed after each case (scores.md).

## Round 2 (C4 to C6, 2026-12-15): finished kit on new jobs

### Cases
- C4: new client, June 2025 3-page form, yard item, thin inputs (2 plans, no emails).
- C5: existing client, first CSF request, June 2025 form, yard item, mixed farm.
- C6: repeat request (third year), March 2026 form, yard item, office CSF history against the file.
All three never-seen, blind. Form edition chosen right in all three (C4 had to rebuild the June 2025 layout; now in the kit).

### Per-section results

| Field | C4 | C5 | C6 | Notes |
|---|---|---|---|---|
| Applicant details | Pass (strict PI) | Pass (strict PI) | Pass | Right only after staff fixed C1 in C4 and C5 |
| Form date | PI | PI | PI | S1 |
| Tell us about your farm | PI | PI | PI | Facts right; C4 used RPA initials, not "Mr <Surname>" (style, now a rule) |
| Why are you asking for advice | PI | PI | PI | Style gaps each case: extra site-visit sentence and bare abbreviations (C4), bare NVZ/GAEC (C5), lead-in and split on a finished line (C6). Each now a rule. No wrong fact. |
| CSF history / EA / Date box | PI | PI | PI | Office answer beat the file again in C6 |
| Advice tick boxes | Pass | Pass | Pass | Item-type rule right every time, incl. a repeat request whose earlier form ticked one box |
| Agent details | Pass | Pass | Pass | Phone spacing either way |
| Further information | PI | PI | PI | Blank every case |

Scores as graded: C4 Pass 21% / PI 79%; C5 29% / 71%; C6 35% / 65%. Pooled 751 words: Pass 219 (29%), PI 532 (71%), Fail 0. Strict (applicant details in C4, C5 as PI): Pass 163 (22%), PI 588 (78%).
Fatal issues found 0, missed 0. Facts wrong 0.

### Pre-fill accuracy (AGENT rows C1, C2, C4a, A1, S2b, S2a, S5; 21 rows)

| Case | Right | Wrong | [check] but right | Blank |
|---|---|---|---|---|
| C4 | 3 | 1 (C1 locality from map/OSM names) | 1 (S5) | 2 (C2, C4a: no source) |
| C5 | 3 | 1 (C1 road from title register, flagged) | 1 (C4a missed arable) | 2 (C2, S5) |
| C6 | 6 | 0 | 1 (S5) | 0 |
| Total | 12 (57%) | 2 (10%) | 3 (14%) | 4 (19%) |

C1 (applicant) is the weak row: wrong in 2 of 3. A1, S2b and S2a were right in all 3. S5 never wrong.

### Word shares by live mode (round 2 drafts, 751 words)

| Mode | Fields | Words | Share |
|---|---|---|---|
| WRITE | Tick boxes 95, agent details 32 | 127 | 17% |
| WRITE AFTER ANSWERS | Applicant 92, form date 16, farm 95, why 312, CSF history 83, further information 26 | 624 | 83% |
| SURVEYOR | - | 0 | 0% |

By field: why asking 42%, farm 13%, tick boxes 13%, applicant 12%, CSF history 11%, agent 4%, further information 3%, form date 2%.

### What changed since round 1
- Modes: tick boxes up to WRITE (P in C2 to C6; last 3 are never-seen). Applicant details down to WRITE AFTER ANSWERS (C1, C2): round 1 found them in the inputs, round 2 did not. No field fell to SURVEYOR.
- Kit: June 2025 form layout, field names and tick label added (law.md had it wrong). Postal address never from map/OSM names or a title register; farm name + postcode only without a record. "Mr/Mrs <Surname>" in prose boxes; no RPA initials. Abbreviations always spelt out. A finished S3 line goes on as one block. No site-visit sentence when an item code is given. Ticks from the item-type rule, never an earlier form. Enterprise from photos is `[check]`, ask "mixed?".
- Tidy (this pass): applicant details tied to staff-ticked C1/C2 in playbook, dos_donts, facts and questions; case reference in law.md made a case code.

### What keeps fields at WRITE AFTER ANSWERS
- Applicant details: new clients often have no RPA record on file; the pre-fill address was wrong twice.
- Farm: area and head count are client facts; enterprise from photos missed arable.
- Why asking: items and words are the surveyor's; style rules were tightened in every case, so 3 clean unedited runs are not yet proven.
- CSF history: the office answer beat the file in 4 of 6 cases.
- Form date, further information: set by staff on the day.
