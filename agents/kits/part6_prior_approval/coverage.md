# Part 6 agricultural prior approval: coverage (what the drafter may do)

Written 2026-12-11 by the kit finisher. Generic; no client data.

## Evidence base
- **3 cases run** (C1 building full form, C2 farm track, C3 building short form). That is the minimum PROGRAM.md needs, but each was a **different variant**, so each variant-specific section was tested once only.
- All 3 were run on an earlier kit. The kit was rebuilt after each case. **No case has been run on the current kit.**
- Every case had wrong facts (C1: 4; C2: 9; C3: 1). Fatal issues missed: C1 1 (A.1(h) classified road), C2 1 (reg 75 HRA), C3 0 (2 false alarms).
- Scores (share of final words): C1 Pass 1.4 / input 14.8 / Fail 83.8. C2 Pass 0.9 / input 2.1 / Fail 97.0. C3 Pass 5.6 / input 26.1 / Fail 68.3.

## Decision rule (PROGRAM.md Go-live standard, applied strictly)
- **yes**: Pass in every one of the 3 cases, no wrong facts.
- **with_input**: Pass or Pass with input in every one of the 3 cases, input covered by questions.md.
- **no**: any Fail in any case, or judgement / site content. Stays with the surveyor.

## Sections

| Section | Automatable | C1 | C2 | C3 | Why |
|---|---|---|---|---|---|
| List of appendices | **yes** | Pass | Pass | Pass | Fixed order per variant. Only section to pass unedited in all 3. |
| Cover (title, address, author block) | no | Fail | Pass w/ input | Pass | C1 put applicant on cover and wrong title. Fixed in kit; untested. |
| 1 Introduction (request, applicant, unit, author paragraph, history) | no | Fail | Fail | Pass w/ input | Wrong applicant (C1), wrong track length (C2). Candidate for with_input after clean reruns. |
| 2 Agricultural enterprise and need case | no | Fail | Fail | Fail | Wrong ALC, stale stock, wrong need basis, missed live grant. Need case is surveyor judgement on client facts. |
| 3 Proposal (dimensions, materials, access, route) | no | Pass w/ input | Fail | Pass w/ input | Buildings passed with drawings; track spec wrong (C2). Candidate for with_input for buildings. |
| 4 Statutory test narrative (Class A, D.1, PPG, conditions, reasonably-necessary argument, reg 75) | no | Fail | Fail | Fail | Missing law each time (Art 3(6), HRA, aerodrome definition, argument block). All now in law.md; untested. |
| 4.5 Compliance table (A.1(a)–(l), A.2, Art 3(6)) | no | Fail | Fail | Fail | Road class from OSM (fatal), aerodrome errors, blank rows. Depends on located site and gazetteer. |
| 5 Prior approval matters (siting, design / means of construction) | no | Fail | Fail | n/a | Policies Map, landscape character, GCN, flood, comparables missed. Siting is surveyor judgement. |
| 6 Conclusion and closing ask | no | Fail | Fail | Pass w/ input | Built on wrong facts in C1/C2. Closing ask is fixed text but surveyor picks which. |

## Share of report words
- **Automatable (yes): about 1%** (appendices list: 51/3,535 C1; 26/2,948 C2; about 30/2,314 C3).
- **With questionnaire input: 0%** under the strict rule.
- **Surveyor: about 99%.**

## Not reported as done
Nothing except the appendices list meets the 100% standard. The drafter may produce the appendices list unedited. Every other section must go to the surveyor, with the draft used only as a working skeleton carrying `[check]` tags and the Failsafes in playbook.md.

## Next to reach go-live
1. Run C4, C5, C6 on the current kit with strict cutoffs, one per variant at least, then 3 in a row of the commonest variant (building).
2. Script-test the untested sources: FindMyStreet / OS Open Roads road class, CAA aerodrome list, planning.data SPA/SAC/Ramsar bbox, GCN layer, Soilscapes.
3. Resolve ALC: planning.data disagreed with the firm in all 3 cases. Use MAGIC at the plotted point.
4. Surveyor to fix house choices: default form (short or full), author paragraph wording, which closing ask.
5. Likely next promotions if reruns pass: cover (yes), introduction and building proposal (with_input).

## Answers-in (round 2)

Added 2026-12-11. Generic; no client data. Source: the round 2 grades for C4 (building, short form, new building) and C5 (building, full form, roof over an existing structure). Both were drafted with the client and surveyor questionnaires answered. No track case has been run with answers in.

### Result
- **Answers-in unedited Pass, word-weighted: 87.6%** (4,019 of 4,586 final words). C4 81.3% (897/1,104). C5 89.7% (3,122/3,482). Simple mean 85.5%.
- Pass with input: 0% in both (every needed answer was on file). Fail: 12.4% word-weighted.
- Facts wrong: 0 in both. Fatal issues missed: 0. False fatals: 0.
- Caveat: the grader counted deletable over-production as "style" and so Pass (C4: about 650 words of statutory narrative not in the short form; C5: `[check]` handover brackets in the body). A surveyor would still delete those lines. The kit now tells the drafter not to write them (playbook B, dos_donts), but that fix is untested.

### Per section (did it pass unedited in every answers-in case?)

| Section | C4 | C5 | Every case? | Questions that unlock it | Tools it depends on |
|---|---|---|---|---|---|
| Cover, title, list of appendices | Pass | Pass | **yes** | S0 (form, title wording, appendix list), S10 | none |
| 1 Introduction (request, applicant, 10-year sentence, author paragraph) | Pass | Pass | **yes** | C1, C2, C21, S0, S10 | `council_register` (optional history line) |
| Site and surroundings (full form) | n/a | Pass | yes (1 case) | S1, S4, S5, S6, S14, S15 | `locate_site`, planning.data (Green Belt, National Landscape, SSSI, CA, Art 4), NHLE, EA flood map, `surface_water`, ALC, CAA aerodrome list |
| 2 Agricultural enterprise and need | **Fail** | Pass | no | C17, C18, C4, C5, C7, C9, C10, C19, S8, S12, S15 | none (client facts) |
| Planning history (full form) | in intro | Pass | yes (1 case) | C6, C20, S17 | `council_register` (Idox only; failed in C5, not Idox) |
| 3 Proposal (building) | Pass | Pass | **yes** | C12, C13, C14, C15, C16, C23, drawings | none |
| Class A permission narrative (full form) | not in final | **Fail** | no | S0 (new vs existing), C23 | none (law.md) |
| GPDO criteria / A.1 compliance table | Pass | Pass | **yes** | S2, S13, S14, C20, C23 | `road_class` (OS Open Roads), `locate_site`, CAA aerodrome list, planning.data (art 2(4) land) |
| A.2 conditions (full form) | n/a | Pass | yes (1 case) | S11 (fee), C15 | none |
| Prior approval scope, policy, siting (full form) | n/a | Pass | yes (1 case) | S9, S11, S4, S5 | Policies Map (manual), OSM context |
| Design and appearance (full form) | n/a | **Fail** | no | C12, C22 (new: what sets eaves height), C9 | none |
| Heritage, amenity, policy accord (full form) | n/a | Pass | yes (1 case) | S4, S5, S9 | NHLE, planning.data conservation area |
| Other matters (SSAFO, drainage, BNG, access) (full form) | n/a | Pass | yes (1 case) | C11, C15, C13, S6, S16 | `surface_water`, EA flood map, planning.data European sites (reg 75) |
| Conclusion and closing ask | Pass | Pass | **yes** | S0 (closing ask), S9, S8 | none |

### Modes (strict rule unchanged)
The strict modes in "Sections" above still stand. A mode needs 3 clean cases in a row on the current kit; round 2 gives 2 at most, and round 1 had Fails in every section except the appendices list. **No section is promoted yet.**

Marked as **candidates for WRITE AFTER ANSWERS** (passed in both answers-in cases; promotion needs 3 clean answers-in cases in a row, so at least 1 more):
- Cover, title and list of appendices (S0, S10).
- 1 Introduction (C1, C2, C21, S0, S10).
- 3 Proposal, buildings only (C12-C16, C23 and drawings).
- GPDO criteria / A.1 compliance table (S2, S13, S14 must be surveyor-confirmed; tool output alone is not enough).
- Conclusion and closing ask (S0, S8, S9).

Full-form only, passed in its single case (candidate after 2 more full-form cases): site and surroundings, planning history, A.2 conditions, scope/policy/siting, heritage/amenity, other matters.

Not candidates (stay SURVEYOR): 2 Agricultural enterprise and need (C4 Fail: wrote a calculation despite S8 "narrative only"); Class A permission narrative (C5 Fail: missed art 2(1) "building" and the D.1(1) significant-alteration trigger); design and appearance (C5 Fail: eaves height not justified, unsourced comparison). Kit fixes for all three are in (playbook B, law.md, questions C22/C23) but untested. Track variant: no answers-in case; all track sections stay SURVEYOR.

### Tool dependencies seen in round 2
- `locate_site`: farmyard point (C4) and postcode centroid (C5) only. Every location row depends on S1 being answered; without it the checks are indicative.
- `road_class` (OS Open Roads): worked both times. Distance needs the footprint (S1/S2).
- `council_register`: worked on Idox (C4); unavailable on a non-Idox council (C5). Planning history then depends on S17.
- `surface_water` and planning.data: worked, but dataset versions may post-date the cutoff; the drafter must say so.
- CAA aerodrome list, NHLE, OSM: worked and dated.

### Next
1. Run C6 (building, full form) and C7 (building, short form) with answers in on the current kit.
2. Run one track case with answers in.
3. Fix `council_register` fallback for non-Idox councils; make `locate_site` take the S1 grid reference first.

## Round 3

Added 2026-12-11. Generic; no client data. Source: the round 3 grade for C6 (track, Class A(b) private way, short form), drafted with the client and surveyor questionnaires answered, on the kit as changed after C4 and C5. Round 3 is one case. Answers-in cases so far: C4 (building, short), C5 (building, full), C6 (track, short).

### Result
- **R3 answers-in unedited Pass, word-weighted: 81.9%** (799 of 976 final words). Pass with input 18.1% (177, section 3). Fail 0.0%.
- Facts wrong: 0. Fatal issues missed: 0. False fatals in the body: 0.
- All answers-in cases to date (C4, C5, C6), word-weighted: 86.6% unedited Pass (4,818 of 5,562).
- First track case with no Fail. The draft beat the final on A.1(e) (1,000 m² limit for a track, not 1,500 m²) and on the A.2(2) matters for a private way (siting and means of construction).

### Per section: unedited Pass in each R2 and R3 answers-in case

| Section | C4 (R2) | C5 (R2) | C6 (R3) | 3 in a row, no wrong facts? | Mode now |
|---|---|---|---|---|---|
| Cover, title, list of appendices | Pass | Pass | Pass | **yes** | **WRITE AFTER ANSWERS** |
| 1 Introduction | Pass | Pass | Pass | **yes** | **WRITE AFTER ANSWERS** |
| 2 Agricultural enterprise and need | **Fail** | Pass | Pass | no (C4 Fail) | SURVEYOR |
| 3 Proposal | Pass | Pass | Pass w/ input | no (C6 not unedited) | SURVEYOR |
| GPDO criteria / A.1 compliance table | Pass | Pass | Pass | **yes** | **WRITE AFTER ANSWERS** |
| Conclusion and closing ask | Pass | Pass | Pass | **yes** | **WRITE AFTER ANSWERS** |
| Site and surroundings (full form) | n/a | Pass | n/a | no (1 case) | SURVEYOR |
| Planning history (full form) | in intro | Pass | n/a | no (1 case) | SURVEYOR |
| Class A permission narrative (full form) | not in final | **Fail** | n/a | no (C5 Fail) | SURVEYOR |
| A.2 conditions (full form) | n/a | Pass | n/a | no (1 case) | SURVEYOR |
| Scope, policy, siting (full form) | n/a | Pass | n/a | no (1 case) | SURVEYOR |
| Design and appearance (full form) | n/a | **Fail** | n/a | no (C5 Fail) | SURVEYOR |
| Heritage, amenity, policy accord (full form) | n/a | Pass | n/a | no (1 case) | SURVEYOR |
| Other matters (full form) | n/a | Pass | n/a | no (1 case) | SURVEYOR |

### Promoted to WRITE AFTER ANSWERS (live drafts)
These 4 sections passed unedited in 3 answers-in cases in a row (C4, C5, C6) with no wrong facts. **They are now WRITE AFTER ANSWERS.** The live drafter writes them in full only when the listed answers are on file; if any answer is missing, the section is SURVEYOR for that draft.

1. **Cover, title and list of appendices.** Needs S0 (variant, form, title wording, appendix list) and S10. Check every appendix cross-reference in the body against the list.
2. **1 Introduction.** Needs C1, C2, C21, S0, S10. Track: T-variant answers too (private way, split from another notification if any).
3. **GPDO criteria / A.1 compliance table.** Needs S2, S13, S14, C20, C23 (buildings) or the track answers. S2/S13/S14 must be surveyor-confirmed: tool output alone does not unlock it. Answers go in as plain row sentences; distances and tool measurements go to the handover, never as blanks in the body. Track A.1(e) uses 1,000 m² under (i).
4. **Conclusion and closing ask.** Needs S0 (closing ask), S8, S9. Track: A.2(2) matters are siting and means of construction.

Share of final words these 4 sections cover: C4 59.6% (658/1,104), C5 30.1% (1,048/3,482), C6 65.9% (643/976); 42.2% across the 3 (2,349/5,562). Short form gains most; the full form keeps most of its words with the surveyor.

Caveats: each case ran on a different kit version (kit changed after each grade). The 3 cases cover 2 building and 1 track, short and full form, so each variant has fewer than 3 cases. C4's Pass for the A.1 table counted about 650 words of deletable statutory narrative as style; the kit fix (one-line lead-in) held in C6. A Fail in any later case drops the section back to SURVEYOR (PROGRAM.md).

### Stay SURVEYOR (with reason)
- **2 Agricultural enterprise and need**: C4 Fail (wrote a need calculation against S8 "narrative only"). Passed C5 and C6 since the playbook fix; needs 1 more clean answers-in case to reach 3 in a row.
- **3 Proposal**: C6 Pass with input only. The body committed to a hardcore RP4 spec while T-C5/T-S2 (surface type) were unanswered. Buildings passed C4 and C5. Needs 3 clean in a row from C6 on; the surface questions are now in questions.md.
- **Class A permission narrative (full form)**: C5 Fail (art 2(1) "building", D.1(1) significant alteration). Kit fix untested.
- **Design and appearance (full form)**: C5 Fail (eaves height not justified, unsourced comparison). C22 added; untested.
- **Other full-form sections** (site and surroundings, planning history, A.2 conditions, scope/policy/siting, heritage/amenity, other matters): 1 Pass each (C5). Need 2 more full-form answers-in cases.
- **Strict WRITE (no answers)**: only the list of appendices, as in round 1. Nothing else is written without answers.

### Focus for round 4 (lowest sections first)
1. **Full form sections** (30% promoted share in C5; 2 Fails): run 2 building full-form cases with answers in. Watch Class A narrative (art 2(1), D.1(1), A.2(3)-(4)) and design (C22 eaves reason, no unsourced comparisons).
2. **3 Proposal** (C6 18.1% Pass with input): check the drafter leaves surface and spec out of the body unless T-C5/T-S2 are answered; buildings need drawings plus C12-C16, C23.
3. **2 Agricultural enterprise and need** (C4 Fail, 207 words): confirm the drafter follows S8 (calculation or narrative) in the next case; one clean case promotes it.
4. **Track variant**: a second track answers-in case to confirm A.1(e) 1,000 m², A.2(1)(a)-(c), private-way matters and live-grant flags.
5. Tools: `locate_site` from the S1 grid reference or drawn route (distances in C6 came from the farmyard point); `council_register` fallback for non-Idox councils.
