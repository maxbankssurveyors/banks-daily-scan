# Class Q prior approval report: coverage (what the drafter may do)

Written 11 Dec 2026 by the kit finisher. Generic; no client data. Source: grade.md for C3, C4, C5 (case codes only).

## Evidence base
- **3 cases run and graded** (C3, C4, C5), all against served reports. Two earlier, ungraded tests fed the first rules only.
- Scores: C3 Pass 7.6% / with input 77.4% / Fail 15.0% (2 facts wrong). C4 Pass 0% / with input 100% / Fail 0% (0 wrong). C5 Pass 2.7% / with input 57.1% / Fail 40.2% (3 wrong).
- Fatal issues: found in every case (pipeline safety hazard area, 150 m² split, Q.1(a) use risk); **0 missed**. In C3 and C4 the draft beat the served report on law (safety hazard area, Q lettering, 1,000 m² cap).
- **Caveat:** the kit changed after every case. No case has run on the current (cleaned) kit. The three cases are "in a row" but each on a different kit version.
- No section scored a clean Pass (no input) in all three cases. Most scheme facts (dwelling count, GIA, curtilage, parking, structure) did not exist before any cutoff; they are surveyor input by nature.

## Decision rule used (PROGRAM.md Go-live standard, strict)
- **yes**: Pass with no input in C3, C4 and C5, and no wrong fact in the section. **None qualifies.**
- **with_input**: Pass or Pass with input in all three cases, no wrong fact in the section, and every gap covered by questions.md. Automatable only once the questionnaire is answered.
- **no**: a Fail or a wrong fact in any case, or the content is surveyor judgement. Stays with the surveyor.

## Sections

| Section | Automatable | C3 | C4 | C5 | Why |
|---|---|---|---|---|---|
| Cover | with_input | PwI | PwI | PwI | Needs dwelling count, Q(b) wording, issue date (S1, S4). |
| Contents | with_input | Pass | PwI | Pass | Appendix list depends on reports commissioned (S8). |
| 1.0 Introduction | no | Fail | PwI | Fail | Wrong applicant (C3); stale advice-letter area (C3); building count and "no Q(b)" preset (C5). Rules fixed; untested. |
| 2.0 Site and buildings | no | PwI | PwI | PwI* | *C5 stated the building count from survey labels in 2.3 (a fact counted wrong). C4 left an east/west conflict unreconciled. Designations and location are reliable; the section as a whole is not yet. |
| 3.0 Planning history | with_input | Pass | PwI | PwI | Register needs a browser for some councils (C5 not reached). Pre-app and refusal response need S11, S14. |
| 4.0 Agricultural use / EAU | with_input | PwI | PwI | PwI | Law right every time; evidence and the Q.1(a)/(b) limb need C3, C11, C14, C15, S16. |
| 5.0 Proposed development | no | PwI | PwI | Fail | Q(b) preset wrong in C5. Scheme is surveyor design. |
| 6.0 Q.1 limitations table | no | PwI | PwI | Fail | Q.1(i) row wrong in C5. Rows (c), (d), (h), (i), (o) depend on plans; (l)(ii) safety hazard can be fatal. |
| 7.0 Building operations / structure | with_input | PwI | PwI | PwI | Law text passes; structural finding is surveyor or engineer (S6). |
| 8.0 Q.2 matters (a) transport, (b) noise, (c) contamination, (e) location, (f) design, (g) light | with_input | PwI | PwI | PwI | Standard arguments and consultee reuse pass. Splays, parking, glazing, materials, desk study choice need S7-S10. |
| 8.0 Q.2(d) flooding | no | Fail | PwI | PwI | C3 missed the surface-water band. Rule now forces it; untested. |
| 9.0 Other considerations | with_input | PwI | PwI | PwI | No wrong fact; CIL and ecology need checks. |
| 10.0 Conclusion | no | PwI | PwI | Fail | C5 preset "no Q(b)" and cited unknowable structural findings. |
| Drafter flags (fatal checks, internal) | not scored | found | found | found | 0 fatal missed in 3 cases. Useful as a pre-check for the surveyor; not report text. |

PwI = Pass with input.

## Share of scored draft words (C3 + C4 + C5, about 12,230 words)
- **Automatable (yes): 0%.**
- **With questionnaire input: about 45%** (about 5,510 words: cover, contents, sections 3, 4, 7, 8 except flooding, 9).
- **Surveyor (no): about 55%** (sections 1, 2, 5, 6, 8(d), 10). The flooding sub-section share in C4 and C5 was estimated (about 230 words in all).

## What the drafter may do now
- Nothing goes out unedited. Report as done: none.
- Useful today as a **surveyor aid**: the drafter flags (fatal and scheme-determining checks, 0 missed in 3 cases), the law in sections 4, 6 and 7, the planning history table, and the Q.2 standard arguments. Each still needs the surveyor's read.

## Next to reach go-live
1. Run 3 new cases on the cleaned kit, strict cutoff, before changing it again.
2. Watch the sections that failed on wrong facts: introduction (applicant, count, Q(b)), Q.1 table, conclusion, flooding.
3. Fix the browser route to council registers that block scripts (list in SOURCES.md §2.2).
4. Test the MOD safeguarding map and the National Gas route data as free safety-area signals.
5. Get questionnaire answers back before drafting; "with input" sections then become candidates for go-live.

## Answers-in (round 2)

Added 11 Dec 2026. Source: grade_r2.md for C6 and C7 (case codes only). Each draft had the questionnaire answers on file (answers taken from the job's own documents and the served report). R2 grading rule: **Pass** = right facts and law, any remaining tag deletable (the surveyor would sign it unedited); **Pass with input** = a needed fact had no question in questions.md; **Fail** = wrong fact, invented content, or left open something the answers settled.

**The strict modes in the Sections table above are unchanged.** Two answers-in cases are not three in a row, and the kit changed after C6. Sections marked *candidate* below need one more clean answers-in case (C8) to move to WRITE AFTER ANSWERS.

### Scores
- C6 (letter form, post-May-2024 law, 2,767 words): Pass 39.5% / with input 33.6% / Fail 26.9%. Facts wrong 2. Fatal 3 found / 0 missed.
- C7 (letter form, pre-May-2024 law, 2,979 words): Pass 73.2% / with input 13.0% / Fail 13.9%. Facts wrong 0. Fatal 0 in final / 0 missed.
- **Answers-in unedited share (word-weighted, C6 + C7): 57.0%** (3,273 of 5,746 words). With input 22.7%. Fail 20.1%.
- Compared with round 1 (no answers): unedited went from about 3% to 57%. Most of the gain is in sections 1, 7, 8 and 9.

### Per section (did it pass unedited in every answers-in case?)

| Section | C6 | C7 | Unedited in every R2 case? | Strict mode (kept) | R2 mark | Why |
|---|---|---|---|---|---|---|
| Heading / cover | Fail | Pass | no | with_input | - | C6 postcode from register belonged to a neighbouring point. Client 16 and a postcodes.io reverse lookup now cover it. |
| Contents | n/a | n/a | not tested | with_input | - | Both R2 cases were letter form (no contents page). |
| 1.0 Introduction | Pass | Pass | **yes** | no | **candidate WRITE AFTER ANSWERS** | Applicant, building count, scope, W(2) statement right in both once C1, S1, S11 answered. |
| 2.0 Site and buildings | Fail | Pass | no | no | - | C6: photo condition line with no photos (rule now: only with dated photos, S12). Designations and flood zone right in both. |
| 3.0 Planning history | PwI | Pass | no | with_input | - | C6 needed surveyor 21 (conditions on the barn's own permission), now added. C7 register not reachable; blank table was deletable. |
| 4.0 Agricultural use / EAU | n/a (in Q.1(a) row) | Fail | no | with_input | - | C7 left the limb "[surveyor to decide]" although C3/S16 settled it. Rule now: write the settled answer, doubts go to flags. C6 needed client 17 (EAU start). |
| 5.0 Proposed development | n/a (in 1.0, 8.0) | Pass | yes (one case as a section) | no | candidate, weak | Only C7 had it as a section. Needs S1-S4, S13, S18, S22. Run once more as its own section. |
| 6.0 Q.1 table | PwI | Fail (row a) / PwI | no | no | - | Row (a) as 4.0. Missing questions now added: S19 (explosives area), S20 (existing upper floor), S22 (existing GIA per building). |
| 7.0 Building operations / structure | Pass | Pass | **yes** | with_input | **candidate WRITE AFTER ANSWERS** | Law text right both times; structural line left blank, final relied on no structural evidence. Needs S6 if an inspection exists. |
| 8.0 Q.2 (a) transport, (b) noise, (c) contamination, (e) location | Pass | Pass | **yes** | with_input | **candidate WRITE AFTER ANSWERS** | Needs S7, S8, S9, C9. Contamination per C9 is safer than the finals' "no risks". |
| 8.0 Q.2(d) flooding | Pass | Pass | **yes** | no | **candidate WRITE AFTER ANSWERS** | Flood zone and surface-water band right in both (failed in R1 C3 before the rule). Needs EA maps read at the cutoff date and C7. |
| 8.0 Q.2 (f) design, (g) natural light | Fail | Pass | no | with_input | - | C6 left blanks instead of cross-referring to the proposed elevations. Rule now: cross-refer drawings, no blank tables. |
| 9.0 Other considerations | Pass | Pass | **yes** | with_input | **candidate WRITE AFTER ANSWERS** | BNG basis, CIL, habitats and LLFA points right; no wrong fact in either case. |
| 10.0 Conclusion | PwI | Fail | no | no | - | C6 needed client 17 (EAU). C7 left Q.1(a) open against settled answers. |
| Appendices (photos, letters) | Pass | PwI | no | not scored before | - | C7 needed surveyor 23 (which photos show the scheme buildings), now added. |
| Drafter flags (internal) | 3 found | 0 missed | - | not scored | - | 0 fatal missed in 5 graded cases. |

Candidate share of R2 words: about 37% (sections 1, 7, 8(a)-(e), 9; C7's 8.0 split between (a)-(e) and (f)-(g) estimated). About 43% with 5.0.

### Which questions unlock which sections
- **Heading / cover:** client 1, 16; surveyor 1, 17.
- **1.0 Introduction:** client 1; surveyor 1, 11, 17.
- **2.0 Site and buildings:** client 5, 7, 16; surveyor 12, 15 (condition line only with dated photos).
- **3.0 Planning history:** client 5, 10; surveyor 11, 14, 21.
- **4.0 Agricultural use / EAU and Q.1(a)-(b):** client 2, 3, 11, 12, 14, 15, 17; surveyor 16.
- **5.0 Proposed development:** surveyor 1, 2, 3, 4, 13, 18, 22.
- **6.0 Q.1 table:** client 4, 5, 8, 13, 17; surveyor 1-5, 13, 16, 18, 19, 20, 22.
- **7.0 Building operations:** surveyor 6, 20.
- **8.0 Q.2:** (a) surveyor 7; (b) client 6, surveyor 9; (c) client 9, surveyor 8; (d) client 7; (e) client 6, surveyor 9; (f)-(g) surveyor 2, 10, 15 (or cross-refer to proposed elevations).
- **9.0 Other considerations:** client 8; surveyor 8.
- **10.0 Conclusion:** everything that feeds 4.0, 5.0 and 6.0 (client 17, surveyor 16, 18, 22).
- **Appendices:** surveyor 12, 23.

### Tool dependencies
| Tool / source | Sections | R2 result |
|---|---|---|
| legislation.gov.uk point-in-time text | 1.0, 4.0, 6.0, 7.0, 8.0 | Worked; law right in both, incl. pre-May-2024 lettering in C7. |
| Council planning register (Idox scrape) | 3.0, 6.0 row (g) | Worked for C6; not reachable for C7 (non-Idox council). Needs a browser route. |
| postcodes.io reverse lookup at the building point | Heading, 2.0 | Not run in C6 (postcode wrong). Now required. |
| EA flood map and surface-water map (at cutoff) | 2.0, 8.0(d) | Worked in both. |
| MOD safeguarding map | 6.0 row (l)(iii) | Not read in C6 or C7 (third miss). Surveyor 19 is the fallback. |
| Overpass (OpenStreetMap) | 2.0, 8.0(a) | Failed in C6. |
| HSE / pipeline signals | 6.0 row (l)(ii) | Answer came from S5; tool not tested. |
| Photo EXIF dates | 2.0, appendix | Worked in C7; no photos in C6. |
| Historic England list, ALC, MAGIC | 2.0, 9.0 | Worked (listed buildings opposite found in C7). |

### Next
1. Run C8 answers-in on the current kit, no kit change between C8 and its grade. If 1.0, 7.0, 8.0 (a)-(e), 8.0(d) and 9.0 pass unedited again, move them to WRITE AFTER ANSWERS.
2. Fix the browser route to non-Idox registers and the MOD safeguarding map read.
3. Run 5.0 as its own section in C8.

## Round 3 (answers-in)

Added 11 Dec 2026. Source: grade_r3.md for C8 and C9 (case codes only). Both blind, never-seen jobs, drafted with the questionnaire answers on file. Same grading rule as R2. C8 is a full report form (post-May-2024 law, Flood Zone 3); C9 is a short letter form (pre-May-2024 law). R3 picked cases to retest the sections with the lowest R1/R2 scores (heading, 1.0, 2.0, 4.0, 6.0, 8.0(f)-(g), 10.0).

### Scores
- C8 (report form, 6,303 words): Pass 84.6% / with input 3.8% / Fail 11.7%. Facts wrong 0. Fatal 0 in final / 0 missed.
- C9 (letter form, 3,741 words): Pass 93.2% / with input 0.0% / Fail 6.8%. Facts wrong 1 (foul drainage "could connect" written as "is to connect", in 9.0). Fatal 0 in final / 0 missed.
- **R3 answers-in unedited share (word-weighted, C8 + C9): 87.8%** (8,818 of 10,044 words). With input 2.4% (237). Fail 9.8% (989).
- Trend (unedited): R1 about 3%, R2 57.0%, R3 87.8%.
- Retest targets: 1.0, 2.0, 4.0 (C9), 6.0, 8.0(f)-(g) and 10.0 all passed in R3. 4.0 failed in C8 on law. New fails: invented works list (C9 5.5, 7.2, 8.4), designated sites and CIL (C8 9.2, 9.8), drainage (C9 9.5), photo appendix not written (C8).

### Promotion rule applied
A section moves to **WRITE AFTER ANSWERS** when it passed unedited (Pass, not Pass with input) in **3 answers-in cases in a row** (here C7, C8, C9; C6 also counted where it passed) with **no wrong fact** in the section. At least one of the 3 is a never-seen blind job (C8 and C9 both are). Anything else stays **SURVEYOR**. A promoted section drops back to SURVEYOR the first time it fails a later case.

Caveat: the kit changed after every case (C7, C8, C9), so the 3 passes are not all on one kit version.

### Per section (answers-in cases)

| Section | C6 (R2) | C7 (R2) | C8 (R3) | C9 (R3) | 3 in a row unedited, no wrong fact? | Live mode from R3 | Reason / questions needed |
|---|---|---|---|---|---|---|---|
| Heading / cover / title block | Fail | Pass | Pass | Pass | **yes** (C7-C9) | **WRITE AFTER ANSWERS** | Client 1, 16; surveyor 1, 17. Postcode by reverse lookup at the building point (C6 fail fixed). |
| Contents and appendix list | n/a | n/a | Pass | n/a | no (1 case) | SURVEYOR | Only C8 was report form. Needs 2 more report-form cases. |
| 1.0 Introduction | Pass | Pass | Pass | Pass | **yes** (4 in a row) | **WRITE AFTER ANSWERS** | Client 1; surveyor 1, 11, 17. Fee left to the application form. |
| 2.0 Site and buildings | Fail | Pass | Pass | Pass | **yes** (C7-C9) | **WRITE AFTER ANSWERS** | Client 5, 7, 16; surveyor 6, 12, 15. Condition line only with dated photos. ALC from the provisional dataset, sourced. |
| 3.0 Planning history | PwI | Pass | Pass | Pass | **yes** (C7-C9) | **WRITE AFTER ANSWERS** | Client 5, 10; surveyor 11, 14, 21. Weak spot: non-Idox registers need a browser (C7 table was blank but deletable). Search under neighbouring addresses too (Part 6, Q.1(g)). |
| 4.0 Agricultural use / EAU | n/a | Fail | Fail | Pass | no | SURVEYOR | C8 failed on law: applied the "agricultural building" definition to post-2024 Q(a)(i) and put the client's adverse statement in the body with no legal answer. Rule fixed in law.md and dos_donts after C8; 1 pass since. |
| 5.0 Proposed development | n/a | Pass | Pass | Fail (5.5) | no | SURVEYOR | C9 invented a works list (roof replaced, new openings). Surveyor 25 (works per building) added after C9. 5.1-5.4 and parking passed in all three; the works list did not. |
| 6.0 Q.1 limitations table | PwI | Fail | Pass | Pass | no (2 in a row) | SURVEYOR | C7 row (a) left open. Passed C8 and C9; one more clean case needed. Row (d) floor-space reasoning thin in C9 (surveyor 26 added). |
| 7.0 Building operations / structure | Pass | Pass | Pass | Fail (7.2) | no | SURVEYOR (drops back from R2 candidate) | C9 repeated the invented roof and openings works. 7.1 law text and 7.3 structure line passed in all four cases. Needs surveyor 6, 20, 25. |
| 8.0 Q.2(a) transport | Pass | Pass | Pass | Pass | **yes** (4 in a row) | **WRITE AFTER ANSWERS** | Surveyor 7. |
| 8.0 Q.2(b) noise | Pass | Pass | Pass | Pass | **yes** (4 in a row) | **WRITE AFTER ANSWERS** | Client 6; surveyor 9. |
| 8.0 Q.2(c) contamination | Pass | Pass | Pass | Fail (8.4) | no | SURVEYOR (drops back from R2 candidate) | C9 built on the invented roof replacement and said "licensed contractor" for asbestos cement (usually non-licensed under CAR 2012). Needs client 9, surveyor 8, 25. |
| 8.0 Q.2(d) flooding | Pass | Pass | PwI | Pass | no | SURVEYOR (drops back from R2 candidate) | C8 (Flood Zone 3) missed the FRA mitigation and FFL/resilience condition offer: no question asked for it. Surveyor 24 added after C8; needs a clean FZ2/3 case. |
| 8.0 Q.2(e) location / siting | Pass | Pass | Pass | Pass | **yes** (4 in a row) | **WRITE AFTER ANSWERS** | Client 6; surveyor 9. PPG 13-108/13-109 references. |
| 8.0 Q.2(f) design, (g) natural light | Fail | Pass | Pass | Pass | **yes** (C7-C9) | **WRITE AFTER ANSWERS** | Surveyor 2, 10, 15; cross-refer the proposed elevations, never blank tables. Pre-2024 cases: W(2A) natural light. |
| 9.0 Other considerations | Pass | Pass | Fail (9.2, 9.8) | Fail (9.5, 1 fact wrong) | no | SURVEYOR (drops back from R2 candidate) | C8 missed the SSSI Impact Risk Zone and recreational-disturbance policy, and the CIL page was not reached. C9 wrote "could connect" drainage as decided. Needs client 8, surveyor 8; IRZ read and CIL-by-council route (sources_notes). |
| 10.0 Conclusion | PwI | Fail | Pass | Pass | no (2 in a row) | SURVEYOR | Passed C8 and C9 after the "write settled answers as fact" rule; one more clean case needed. Depends on 4.0, 5.0, 6.0. |
| Appendices (photos, drawings) | Pass | PwI | Fail (photo appendix missing) | Pass | no | SURVEYOR | C8 had the S23 captions but wrote no appendix page. Surveyor 12, 23. |
| Drafter flags (internal) | 3 found | 0 missed | 0 missed | 0 missed | - | not scored | 0 fatal missed in 7 graded cases. Flags caught Q.1(g) Part 6 risks under neighbouring addresses (C9) and a "new" barn (C8). |

PwI = Pass with input (a needed answer had no question).

### Live drafting modes after R3
- **WRITE AFTER ANSWERS (written only when the listed answers are on file):** Heading / cover; 1.0 Introduction; 2.0 Site and buildings; 3.0 Planning history; 8.0 Q.2(a) transport; 8.0 Q.2(b) noise; 8.0 Q.2(e) location; 8.0 Q.2(f) design and (g) natural light.
- **WRITE (no answers needed):** none.
- **SURVEYOR:** Contents; 4.0; 5.0; 6.0; 7.0; 8.0 Q.2(c) contamination; 8.0 Q.2(d) flooding; 9.0; 10.0; Appendices. The drafter puts a "SURVEYOR TO WRITE" box with its gathered facts and sources in each.
- R3 words in the promoted sections: about 48% (about 4,800 of 10,044; Q.2 sub-matter split estimated where C8 and C9 grouped them).

### Next (round 4, focus on the lowest scorers)
1. Run C10 answers-in, report form, Flood Zone 2/3, with asbestos or roof works, on the current kit, no kit change between draft and grade. Targets: 6.0 and 10.0 (one clean pass promotes them), 4.0, 5.0 works list, 7.0, 8.0(c), 8.0(d), 9.0, appendices, contents.
2. Before C10: check the drafter writes the works only from surveyor 25 and the FRA lines only from surveyor 24.
3. Fix the routes that failed: council CIL page, NE Impact Risk Zone read, non-Idox register via browser, MOD safeguarding map (fourth miss).
