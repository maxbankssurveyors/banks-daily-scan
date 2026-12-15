# Expert witness report: coverage (what the drafter may do)

Written 2026-12-11 by the kit finisher. Generic; no client data.

## Evidence base: below the go-live bar
- **Only 2 cases run** (C1, C2). PROGRAM.md's go-live standard needs Pass in each of the last 3 cases in a row with no wrong facts. **No section can meet it yet.**
- C1 is **provisional**: graded against an unserved working version, not a served report.
- C1 and C2 are different variants (A: CPR 35 loss report; B: Red Book matrimonial valuation). Many sections were tested once only.
- Both cases had wrong facts (C1: 2; C2: 7). Both missed 2 fatal issues.
- Scores: C1 Pass 8.5% / with input 39.8% / Fail 51.7%. C2 Pass 3.7% / with input 61.8% / Fail 34.5%.
- The kit was rewritten after each case. **No case has yet been run on the current kit.**

## Decision rule used
- **yes**: Pass (no input) in every case run, no wrong facts. None qualifies: no section passed unedited in both cases.
- **with_input**: Pass or Pass with input in every case where the section was run, and the input is a listed questionnaire answer. Still needs 3 clean cases before go-live.
- **no**: any Fail, or the content is opinion / inspection. Stays with the surveyor.

## Sections

| Section | Variant | Automatable | Case results | Why |
|---|---|---|---|---|
| Statement of truth (PD35 3.3 / PD25B 9.1(j) verbatim) | Both | with_input | C1 Pass; C2 Pass with input | Fixed text. Surveyor confirms regime (CPR or FPR) and includes it in Variant B. |
| Duty to the Court paragraph | A | with_input | C1 Pass (only case) | Fixed text, but RICS edition depends on report date (surveyor). One case only. |
| Disclosure of interest | Both | with_input | C1, C2 Pass with input | Fixed text; surveyor confirms conflict and prior involvement wording. |
| Expert's qualifications / who did the work | Both | with_input | C1 Pass with input | Needs CV and name block from surveyor. |
| The parties | Both | with_input | C2 Pass with input; C1 facts right | From official copies; proprietor mismatch flagged, not resolved. |
| Location / situation | Both | with_input | C1, C2 Pass with input | Needs NGR or distances; site facts only with a source. |
| Basis of value and general assumptions | B | with_input | C2 Pass (only case) | Firm standard text; surveyor confirms basis. One case only. |
| Appendices list | Both | with_input | C1, C2 Pass with input | Order fixed; contents depend on documents received. |
| Cover / court heading | Both | no | C1 Pass with input; C2 Fail | Wrong variant in C2. Variant step added; untested. |
| Formal details / synopsis of instructions | Both | no | C1 Pass with input; C2 Fail | C2 wrong client and signing date. Untested since fix. |
| Executive summary | B | no | C2 Fail (missing) | Template added after C2; untested. Value is surveyor-only. |
| Documents provided and reviewed | Both | no | C1 Fail; C2 Pass with input | C1 relied on wrong documents. Relevance is a surveyor call. |
| Title history / report on title | Both | no | C1 Fail; C2 Pass with input | C1 relied on another expert's report. |
| Background / the dispute | A | no | C1 Fail | Wrong date from secondary source; key facts in a missing report. |
| Issues and exclusions | A | no | C1 issues Fail, exclusions Pass | Loss-period issue missed; template added, untested. |
| Planning history / planning risk | Both | no | C1 Fail; C2 Fail (fatal missed) | Register needs a browser; unconsented features are fatal. |
| Statutory data (MAGIC, flood, radon, EPC, VOA) / scheme payments | Both | no | C1 Fail; C2 Fail | Free sources, rule now clear per variant; untested. |
| Buildings and land (areas, as built) | B | no | C2 Fail | Wrong area and buildings from planning papers. |
| Dwelling | B | no | C2 Pass with input (only case) | Depends on access and inspection; surveyor. |
| Site inspection and findings | Both | no | C1 Pass with input; C2 Fail | Inspection facts are surveyor-only; never from photos. |
| Red Book compliance items (PII, sources, verification, measurements, marketability, uncertainty, fees) | B | no | C2 Fail (missing) | Template added after C2; untested. |
| Limitations, caveats, verification | Both | no | C1 Fail; C2 Pass with input | Standard list added after C1; untested. |
| Expert's declaration list | Both | no | C1 Fail (short, wrong RICS edition); C2 Pass with input | Full fixed list now in playbook; untested. |
| Basis and approach, assessment / valuation, range, summary of conclusions | Both | no | Blanks right in both | Opinion. Never drafted (PROGRAM rule). |

## Share
- Automatable (yes): **0%**.
- With questionnaire input (still pre go-live): about **16%** of scored draft words across C1 and C2 (about 1,150 of 7,350).
- Surveyor: about 84%.

## Next to reach go-live
1. Run C3, C4, C5 on the current kit, strict cutoff; at least one served Variant A report (C1 is unserved).
2. Re-grade C1 once the report is served.
3. Fix the planning-register browser route (fatal in both cases).
4. Firm to decide: PD25B declaration in matrimonial Red Book reports; expert name block; Red Book edition in Appendix 2.

## Answers-in (round 2)

Added 2026-12-11. Generic; no client data. Question numbers are from `questions.md` (Sol = section 1 instructing solicitor, Cli = section 2 client, Sur = section 3 surveyor).

### Evidence base
- **One answers-in case only: C4** (rerun of C1, Variant A loss report, questionnaire answers in). No Variant B answers-in case has run.
- C4 is **not blind** (the kit already learnt from C1) and **provisional** (report not served; graded against working versions). It does not count toward go-live.
- C4 scored: Pass 81.6% / Pass with input 1.4% / Fail 17.1% of 5,393 scored words. Fatal issues 4 found / 1 missed. Facts wrong: 1.
- **Answers-in unedited share: 81.6%** (word-weighted over round 2 cases; C4 is the only one). Strict blind share is still 0% (above).

### Strict modes kept
The modes in the Sections table above stand. Nothing moves to WRITE or WRITE AFTER ANSWERS on C4 alone: PROGRAM.md needs 3 clean blind cases in a row. "Candidate" below means: passed unedited in every answers-in case (C4) with the listed answers on file, so it is the first to test in C5 onward for **WRITE AFTER ANSWERS**. Live mode stays SURVEYOR until then.

### Per section (Variant A)

| Section | Words | Unedited in every answers-in case? | Answers that unlock it | Tools it depends on | Candidate for WRITE AFTER ANSWERS |
|---|---|---|---|---|---|
| Cover / name block | 185 | No (Fail: name block taken from email signature, not Sur 1 answer; inline [check] notes) | Sol 1, 2; Sur 1, 4 | none | No. Fix: use Sur 1 answer verbatim (dos_donts 26-27) |
| 1.1 Formal details | 263 | Yes | Sol 1, 4; Sur 4 | none | **Yes** |
| 1.2 Synopsis of instructions | 448 | Yes | Sol 8, 9, 10; Sur 9, 10 | none | **Yes** |
| 1.3 Disclosure of interest | 79 | Yes | Sur 3 | none | **Yes** |
| 1.4 Documents provided and reviewed | 455 | No (Fail: answered items left blank; client photos listed as relied on) | Sol 3, 9, 10; Cli 8; Sur 6, 10 | none | No. Fix: fill answered items (dos_donts 26, 29) |
| 2.1 The parties | 112 | Yes | Sol 2, 6; Cli 4 | `title_reader`; Companies House (free) | **Yes** |
| 2.2 Title history | 611 | Yes (style: unregistered strip and INSPIRE text belong in handover) | Sol 5, 6; Cli 9 | `title_reader`; `locate_site` (INSPIRE polygon) | **Yes** |
| 3.0 Background / the dispute | 253 | Yes | Sol 6; Cli 5 | none | **Yes** |
| 4.0 Issues and exclusions | 136 | Yes | Sur 11 | none | **Yes** |
| 5.0 Investigation | 120 | Yes | Sur 5; Cli 8 | none | **Yes** |
| 6.1 Location | 109 | Yes | Cli 2; Sur 8 | `locate_site` (NGR, areas) | **Yes** |
| 6.2 Farming system | 105 | Yes | Cli 4 | none | **Yes** |
| 6.3 History and effect | 351 | Yes (planning ref from answers only) | Cli 1, 3, 5, 9; Sol 10 | `council_register` (failed: council not on Idox); planning.data fallback empty | **Yes, only if** the planning ref is answered or the register is searched by hand |
| 6.4-6.6 Inspection, schemes, further info | 136 | Yes | Cli 3, 4, 5, 6, 7; Sur 5 | none | **Yes** (inspection facts from Sur 5 only, never photos) |
| 7.1 Scope of assessment | 48 | Yes | Sur 10; Cli 6 | none | **Yes** |
| 7.2 Loss period | 138 | Yes | Sol 8; Sur 9 | none | **Yes** |
| 7.3 Approach and data | 222 | No (Fail: fresh v preserved unit mismatch; no yield cross-check; editions blank) | Sur 6, 10, **11a (new)**; Cli 4 | none (published data editions from Sur 10) | No. Retest with Sur 11a and dos_donts 23-24 |
| 7.4 Range of opinion | 71 | Yes | Sur 7 | none | **Yes** (structure only; opinion stays surveyor) |
| 8.1 First cut | 58 | No (Fail: wrong quantity basis) | Cli 4; Sur 7, 9, 10, 11a | none | No |
| 8.2 Second cut | 74 | No (Pass with input: reduced-yield year ambiguous) | Cli **10 (new)**; Sur 10 | none | No. Retest with Cli 10 and dos_donts 25 |
| 8.3-8.14 Other heads and summary table | 373 | Yes (minor: no "fertiliser not additive" line) | Sur 10; Cli 5, 6, 7 | none | **Yes** (heads and structure; figures blank) |
| 9.0 Summary of conclusions | 115 | Yes (figures blank by rule) | Sur 4 | none | **Yes** (facts only; figures stay surveyor) |
| 10.0 Limitations, caveats | 262 | Yes | Sur 4, 8, 11; Cli 2, 4, 6 | none | **Yes** |
| 11.0 Declaration + statement of truth | 546 | Yes | Sur 1, 4 (RICS PS edition by report date) | none | **Yes** |
| Appendices list | 123 | Yes | Sur 2, 5, 6, 10 | none | **Yes** |

Not tested with answers in: all Variant B sections (basis of value, buildings and land, dwelling, Red Book compliance items, executive summary, statutory data block). They keep their strict mode and are not candidates.

### Share
- Candidate words (passed unedited in C4): 4,399 of 5,393 = **81.6%**.
- Not candidate: 994 words (cover, documents, 7.3, 8.1, 8.2).
- Biggest unlocks: Sur 1 and Sur 4 (cover, formal details, declaration: about 1,000 words); Sur 10 and Sur 11a (whole loss method, sections 7-8); Cli 4 and Cli 10 (yields, the one fact wrong).

### Tool dependencies
- `title_reader`: parties and title history. Worked.
- `locate_site`: NGR, area, INSPIRE polygon. Worked. INSPIRE is not proof of title; keep in handover.
- `council_register`: planning history. **Failed** for a non-Idox council (`unavailable (not_idox)`); planning.data.gov.uk `planning-application` holds 0 records. Manual search, or the planning ref from Cli 1/Sol 10, is required. This is the main tool blocker for 6.3.
- `surface_water`: ran, but the EA dataset is current, not cutoff-dated. Context only; kept out of the body correctly.
- Not needed: `road_class`.

### Next for answers-in
1. Run C5 onward as **blind** answers-in cases, at least one Variant B.
2. Retest cover, 1.4, 7.3, 8.1, 8.2 with the new questions (Cli 10, Sur 11a) and dos_donts 23-29.
3. Add a council-register route for non-Idox councils before 6.3 can leave "only if answered".

## Round 3

Added 2026-12-11. Generic; no client data.

### Evidence base
- Answers-in cases so far: **C4** (round 2, Variant A loss report) and **C5** (round 3, Variant B matrimonial Red Book, rerun of C2, served report).
- Both are **not blind** (each reruns a case the kit learnt from). C4 is also provisional (not served).
- Each case had 1 wrong fact (C4: yields; C5: dwelling called detached).
- **No section has 3 answers-in cases.** The most any section has is 2 (C4 and C5), and only where both variants share it. So the 3-in-a-row rule cannot be met yet.

### Promoted to WRITE AFTER ANSWERS
**None.** No section has passed unedited in 3 answers-in cases in a row. Every section stays **SURVEYOR** in live drafts.

### R3 score (C5)
- **R3 word-weighted unedited (Pass): 82.7%** (3,239 of 3,916 scored words). Pass with input 8.5%; Fail 8.8%.
- Fatal found / missed: 4 / 0. Facts wrong: 1.
- R2 + R3 combined unedited: 7,638 of 9,309 words = 82.1%.

### Per section

R2 = C4 (Variant A). R3 = C5 (Variant B). "n/a" = section not in that variant.

| Section | R2 (C4) | R3 (C5) | Answers-in cases passed unedited | Mode | Reason |
|---|---|---|---|---|---|
| Cover / name block | Fail | Pass | 1 | SURVEYOR | C4 fail (name block); 1 clean case |
| Formal details / instructions (A 1.1-1.2; B 1.1-1.4) | Pass | Pass | 2 | SURVEYOR | 2 of 3 clean cases; not blind |
| Disclosure, independence, previous involvement (A 1.3; B 1.6-1.11) | Pass | Pass | 2 | SURVEYOR | 2 of 3; not blind |
| Documents / sources and investigations (A 1.4; B 1.13-1.14) | Fail | Pass | 1 | SURVEYOR | C4 fail (answered items blank) |
| The parties (A 2.1) / property and titles (B 1.5) | Pass | Pass with input | 1 | SURVEYOR | C5 missed dwelling type and land area (no question) |
| Title history / report on title (A 2.2; B 3.1-3.3) | Pass | Pass | 2 | SURVEYOR | 2 of 3; not blind |
| Background / the dispute (A 3.0) | Pass | n/a | 1 | SURVEYOR | Variant A only; 1 case |
| Issues and exclusions (A 4.0) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Investigation (A 5.0) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Location / situation (A 6.1; B 2.1) | Pass | Pass | 2 | SURVEYOR | 2 of 3; not blind |
| Farming system (A 6.2) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Planning history and risk (A 6.3; B 3.11-3.12) | Pass | Pass | 2 | SURVEYOR | 2 of 3; both relied on the planning ref from answers (council register tool failed both times) |
| Inspection, schemes, further info (A 6.4-6.6) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Executive summary (B I.I-I.IX, I.XI-I.XII) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Summary description / general description (B I.X, 2.2) | n/a | Fail | 0 | SURVEYOR | Wrong fact: detached v semi-detached; no land area |
| PII (B 1.12) | n/a | Pass with input | 0 | SURVEYOR | No fixed text then; added after C5 (DO 33), untested |
| Required verification (B 1.15) | n/a | Fail | 0 | SURVEYOR | Listed items; final "None". Default added (DO 32), untested |
| Assumptions, special assumptions, measurements (B 1.16-1.19) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Dwelling (B 2.3) | n/a | Pass with input | 0 | SURVEYOR | Construction, origin, garage, curtilage not asked; questions added, untested |
| Buildings (B 2.4) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Land (B 2.5) | n/a | Pass with input | 0 | SURVEYOR | Parcel areas and condition not asked; Surveyor 18-20 added, untested |
| Repair, services (B 2.6-2.7) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Statutory block: MAGIC designations (B 3.4) | n/a | Fail | 0 | SURVEYOR | No MAGIC tool; two designations missed |
| Flooding (B 3.5) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Radon (B 3.6) | n/a | Fail | 0 | SURVEYOR | No UKradon tool; left `[check]` |
| Grants / schemes (B 3.7) | n/a | Fail | 0 | SURVEYOR | No MAGIC tool; left `[check]` |
| Asbestos, hazardous, EPC (B 3.8-3.10) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Council tax (B 3.13) | n/a | Fail | 0 | SURVEYOR | No VOA tool; left `[check]` |
| Environmental, access, unregistered land (B 3.14-3.16) | n/a | Pass | 1 | SURVEYOR | 1 case |
| Scope, loss period (A 7.1-7.2) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Approach and data (A 7.3) | Fail | n/a | 0 | SURVEYOR | Unit mismatch, no yield cross-check |
| Approach (B 4) / range of opinion (A 7.4) | Pass | Pass | 2 | SURVEYOR | Structure only; opinion is never drafted |
| Heads of loss (A 8.1-8.2) | Fail / Pass with input | n/a | 0 | SURVEYOR | Wrong quantity basis; reduced-yield year |
| Other heads and summary table (A 8.3-8.14) | Pass | n/a | 1 | SURVEYOR | Figures blank by rule |
| Valuation (B 5) / summary of conclusions (A 9.0) | Pass | Pass | 2 | SURVEYOR | Figures and opinion are surveyor-only by rule |
| Commentary: lotting, marketability, MVU (B 6) | n/a | Pass | 1 | SURVEYOR | MVU fixed text added (DO 36), untested |
| Limitations, caveats (A 10.0) | Pass | n/a | 1 | SURVEYOR | 1 case |
| Declaration + statement of truth (A 11.0) | Pass | n/a (omitted by answer, raised in handover) | 1 | SURVEYOR | Not scored in C5 |
| Signature | n/a | Pass | 1 | SURVEYOR | 1 case |
| Appendices list | Pass | Pass | 2 | SURVEYOR | 2 of 3; not blind |

### Closest to WRITE AFTER ANSWERS
Passed unedited in both answers-in cases (2 of 3): formal details / instructions, disclosure, title, location, planning history (only with the ref answered), approach structure, valuation / conclusions structure, appendices list. One more clean answers-in case on the current kit, with no wrong facts, promotes them. A blind case is still needed for the strict go-live table above.

### Focus for round 4 (lowest scores first)
1. **Statutory block, Variant B** (MAGIC designations, radon, schemes, council tax): 0 passes, all "source missing". Read MAGIC, UKradon and VOA before drafting (DO 34) or ask Admin 1-4.
2. **Dwelling type and summary description**: the one wrong fact in R3. Type only from a source (EPC built form, DON'T 16) or Client 9b.
3. **Land and dwelling detail** (B 2.3, 2.5, 1.5): parcel areas, condition, construction, curtilage from Surveyor 18-20.
4. **Required verification and PII**: default "None" and fixed PII line (DO 32-33).
5. **Variant A loss method** (7.3, 8.1, 8.2): retest with Surveyor 11a, Client 10 and DO 23-25.
6. **Cover and documents (A)**: name block from Surveyor 1 verbatim; fill answered items (DO 26-27, 29).
