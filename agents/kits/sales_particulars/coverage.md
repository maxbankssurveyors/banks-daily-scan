# Sales particulars: coverage (what the drafter may do)

Written 2026-12-11 by the kit finisher. Generic; no client data.

## Evidence base
- **3 cases run** (C1 long land format, C2 short photo brochure, C3 residential and development format, sub-agency). That is the minimum PROGRAM.md needs. But each case used a **different format**, so most format-specific sections were tested in only one case.
- All 3 ran on an earlier kit. The kit was rebuilt after each case. **No case has run on the current kit.**
- Wrong facts: C1 2 (lot narrowed; wrong post town), C2 0, C3 2 (PIP description and status; agency basis).
- Fatal issues missed: C1 1 (lot scope), C2 0, C3 3 (PIP granted, utility easement with covenants, sub-agency).
- Scores (share of words): C1 Pass 16.9 / input 14.5 / Fail 68.7. C2 Pass 32.6 / input 53.0 / Fail 14.3. C3 Pass 3.6 / input 33.4 / Fail 63.0.

## Decision rule (PROGRAM.md Go-live standard, strict)
- **yes**: Pass in all 3 cases, no wrong facts in the section.
- **with_input**: Pass or Pass with input in all 3 cases. The input is a listed questionnaire answer. Usable only with that answer filled in.
- **no**: any Fail in any case, applied in fewer than 3 cases, or surveyor judgement / measurement / opinion. Stays with the surveyor.

## Sections

| Section | Automatable | C1 | C2 | C3 | Why |
|---|---|---|---|---|---|
| Flooding (flood zone line) | no (dropped C5) | Pass | Pass | Pass | Right in C1-C3 from planning.data. **Failed C5** (2026-12-11): draft left `[check]` after a post-cutoff data revision conflicted; drops back to surveyor until 3 clean cases in a row (dos_donts 51). |
| Method of Sale | **with_input** | Pass | Pass w/ input | Pass w/ input | Private treaty default; surveyor confirms off-market (S13), closing date (S19). |
| Guide price | no (surveyor) | Blank, correct | Blank, correct | Blank, correct | Never drafted. Blank was right every time. |
| Headline / address block | no | Fail | Fail | Pass w/ input | Lot scope (C1), address line (C2). Rules 1-5 fixed; untested. |
| Opening paragraph / cover text | no | Fail | Pass | Pass w/ input | Lot scope error in C1. |
| Location / distances | no | Pass w/ input | Pass w/ input | Fail | Residential format needs road distances and landmarks (rule 33); untested. |
| Description / The Property | no | Fail | Pass w/ input | Pass w/ input | Lot scope (C1). Candidate for with_input after clean reruns. |
| Planning | no | Fail | Pass (correctly omitted) | Fail | Register retrieval failed (C3, fatal); style (C1). |
| Services | no | Fail | Pass w/ input | Pass w/ input | Unverified extras (C1). Candidate for with_input. |
| Local Authority / Authorities | no | Fail | Pass w/ input | Fail | Phone missing (C1); three-line format (C3). |
| Health and Safety / Viewing | no | Pass w/ input | Pass | Fail | Hazards not printed (C3). |
| Enquiries | no | Pass | Pass | Fail | Sub-agency missed (C3). With S15 answered it is house wording; needs reruns. |
| Public Rights of Way | no | Fail | Pass w/ input | Pass w/ input | Not checked in C1. |
| Title & Tenure | no | Fail | Pass w/ input | Pass w/ input | Owner named, titles missing (C1). |
| Access | no | Fail | Pass w/ input | Pass w/ input | C1 wrong basis (in Rights section). |
| Photographs, Plans & Measurements | no | Fail | Fail | n/a | Sale-plan wording used with no plan. |
| Boundaries | no | Fail | Fail | Fail | Missing or wrong plan wording. No-plan clause added; untested. |
| Wayleaves / Rights, Easements & Covenants | no | Fail | Pass | Fail | Consultation-response easement missed (C3, fatal). |
| Misrepresentation / Important Notice | no | Pass | not printed | Fail | House notice fine for long format; 11-paragraph notice untested. |
| EPC | no | Fail (should be omitted) | n/a | Pass | One applicable case only. |
| Council tax | no | Fail (should be omitted) | n/a | Pass w/ input | One applicable case only. |
| Key facts box | no | n/a | n/a | Fail | Residential format only; untested since fix. |
| Floor areas / Accommodation | no (surveyor) | Fail (proposed rooms) | n/a | Pass w/ input | Surveyor measurement. |
| Agency | no | n/a | n/a | Fail | One case. |
| Stock General Remarks (Fixtures, Environmental, VAT, Offers, AML, Legal costs, Info pack) | no | n/a | n/a | Fail | Kit gap in C3; now in playbook; untested. |
| Short-format page 2 paragraphs | no | n/a | Pass / Pass w/ input | n/a | One case. |
| Sale plan, photos, property reference | no (surveyor) | - | - | - | Made by the surveyor. |

## Share (words, C1+C2 draft words and C3 final words: 4,821)
- Automatable (yes): **0%** after C5 (Flooding dropped back; was 54 words, about 1.1%).
- With questionnaire input: **about 1.9%** (Method of Sale: 91 words).
- Surveyor: about 97%.

## What this means
Only the flood zone line is done to the go-live standard. Method of Sale is done once the surveyor answers S1, S13 and S19. Everything else stays with the surveyor. The drafter still saves time as a first draft with `[check]` marks, fatal-issue notes and questionnaires, but that does not count as automated.

## Next to reach go-live
1. Run C4, C5 and C6 on the current kit, one per format, ideally two of the commonest (long land).
2. Enquiries, Description, Services, PROW, Title & Tenure and Access are the nearest candidates for with_input: they need 3 clean cases in a row.
3. Fix the planning-register route (browser, read only) before any case with a consent: it caused the C3 fatal miss.
4. Firm to decide: notice for the short format (S20); update the house notice's 2008 regulations citation (law.md).

## Answers-in (round 2)

Added 2026-12-11. Generic; no client data. Source: grade_r2 for C4 (residential and development format, 2,638 scored words) and C5 (short 3-page land format with sale plan, 798 scored words). Both drafted with the client and surveyor questionnaires answered. Sale plans and guide prices are not scored.

**The strict modes above do not change.** Two answers-in cases do not make 3 clean cases in a row, and both ran before the C4/C5 kit fixes. This section marks **candidates** only.

### Scores (answers in)
| | C4 | C5 | Word-weighted (3,436 words) |
|---|---|---|---|
| Pass (unedited) | 73.1% | 46.9% | **67.0%** (2,302 words) |
| Pass with input | 17.7% | 23.3% | 19.0% (653) |
| Fail | 9.2% | 29.8% | 14.0% (481) |

- Simple mean of the two Pass shares: 60.0%.
- Words in sections that passed unedited in **every** answers-in case where they applied: 1,626 (47.3%). In sections present in both cases and Pass in both: 1,053 (30.6%).
- Facts wrong: C4 1 (tool distances printed over answer S8), C5 0. Law: C4 1 (PiP duration), C5 0. Fatal issues missed: 0 in both.

### Per section
"Both" = Pass unedited in C4 and C5. "One case" = the section appears in only one format, so it has a single answers-in result.

| Section | C4 | C5 | Unedited every case? | Mode now (strict) | Candidate | Unlocked by | Tool dependency |
|---|---|---|---|---|---|---|---|
| Cover / opening paragraph | Pass | Pass | **yes (both)** | no | WRITE after 1 more clean case (also failed C1) | Q1, S2 (lot scope); consent area on cover (dos_donts) | - |
| Headline / address, sale type | Pass | Pass | **yes (both)** | no | WRITE after 1 more clean case | Q9, S10, S13 | - |
| Method of Sale | Pass | Pass | **yes (both)** | with_input | stays WRITE AFTER ANSWERS; WRITE after 1 more Pass | S1, S13, S19 | - |
| Title & Tenure | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS (C2-C5 clean) | Q2, Q3, Q4, S6 | `title_reader` (needs official copies; else MapSearch by eye) |
| Rights, Easements / Wayleaves | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS after 1 more clean case (failed C3) | Q2, S14 (consultation responses) | `council_register` for consultation responses |
| Services (remarks) | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS (C2-C5 clean) | Q5 | - |
| Local Authority | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS after 1 more clean case (failed C3) | Q11 (parish) | council website (address, phone) |
| Boundaries | Pass | Pass | **yes (both)** | no | WRITE after 1 more clean case (failed C1-C3) | S7, S10 (plan or no plan) | - |
| Health and Safety / Viewing | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS after 1 more clean case (failed C3) | Q10, S18, S15 | - |
| Enquiries | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS after 1 more clean case (failed C3) | S15 | - |
| Photographs, Plans & Measurements | Pass | Pass | **yes (both)** | no | WRITE after 1 more clean case (failed C1, C2) | S7, S10 | - |
| Planning (consent, verbatim, standard PiP paragraph) | Pass | Pass | **yes (both)** | no | WRITE AFTER ANSWERS after 1 more clean case (failed C1, C3) | S14, Q7 | `council_register` (Idox only; else decision notice in inputs, planning.data) |
| Planning: PiP duration | Fail | Pass | no | no | WRITE AFTER ANSWERS after 2 more clean cases (law fixed after C4) | S14 | PPG 58-013 (gov.uk) |
| Description / The Property | Pass | Pass w/ input | no | no | **WRITE AFTER ANSWERS** candidate (C2-C5 no Fail) | Q14 (selling points), S4, Q1 | - |
| Location / distances | Fail | Pass w/ input | no | no | WRITE AFTER ANSWERS after 2 more clean cases | S8 (distances win over tools), Q14 | OSRM, Overpass (notes only, cross-check) |
| Access | n/a (in Rights) | Fail | no | no | WRITE AFTER ANSWERS after 3 clean cases | S23, Q3 | `road_class` (notes only) |
| Flooding | omitted in final | Fail | no | no (dropped C5) | WRITE after 3 clean cases | none | planning.data `flood-risk-zone` at the centre (`locate_site` for the point); `surface_water` notes only (post-cutoff data, no `as_of`) |
| Misrepresentation / Important Notice | Pass (11-point) | Fail (2-regulation, text not in kit) | no | no | WRITE after 3 clean cases (house text now held) | S20 (short format) | - |
| Public Rights of Way | n/a | Pass | one case | no | WRITE AFTER ANSWERS candidate (C2-C5 no Fail) | Q8, S9 | council definitive map / OS base |
| General (short format) | n/a | Pass | one case | no | needs 2 more | Q1, S23 | - |
| Key facts box | Pass w/ input | n/a | one case | no | WRITE AFTER ANSWERS candidate | S21 (EPC), S2, Q11 | EPC register (lodgement date), council tax schedule PDF |
| House description | Pass w/ input | n/a | one case | no | WRITE AFTER ANSWERS candidate | Q12, Q13 | - |
| Outside / curtilage | Fail | n/a | one case | no | needs 3 clean cases | Q13 (added after C4) | - |
| Heating & services (house) | Pass | n/a | one case | no | needs 2 more | Q5, Q12 | EPC register (floor area) |
| Energy performance / EPC | Pass w/ input | n/a | one case | no | WRITE AFTER ANSWERS candidate | S21 | EPC register (lodgement date before cutoff) |
| Council tax | Pass w/ input | n/a | one case | no | WRITE AFTER ANSWERS candidate | Q11, S21 | council tax schedule PDF |
| Accommodation / floor areas | Pass w/ input | n/a | one case | no (surveyor measurement) | stays SURVEYOR unless S16/S22 give figures | S16, S22 | - |
| Two-stage consent box | Pass | n/a | one case | no | needs 2 more | S14 | - |
| Land & buildings | Pass | n/a | one case | no | needs 2 more | S4, S22 | - |
| CIL, obligations & BNG | Pass | n/a | one case | no | needs 2 more | S14 | `council_register` (CIL informative) |
| Environmental & ground conditions | Fail (stock text gap) | n/a | one case | no | needs 3 clean cases (text fixed) | none | - |
| Fixtures, VAT, Offers, AML, Legal costs, Info pack | Pass | n/a | one case | no | needs 2 more (stock wording) | S15, S19 | - |
| Guide price | blank, correct | blank, correct | n/a | no (surveyor) | never drafted | S1 | - |
| Sale plan, photos | not scored | not scored | n/a | no (surveyor) | brief only | S2, S7 | `locate_site`, INSPIRE polygon |

### Which questions unlock which sections
- **S1, S13, S19**: Method of Sale, Offers.
- **Q1, S2**: cover, headline, Description, sale-plan brief (lot scope; the commonest fatal miss).
- **Q2, Q3, Q4, S6**: Title & Tenure, Rights and Easements.
- **Q5, Q12**: Services, Heating and services.
- **Q8, S9**: Public Rights of Way.
- **Q9, S10, S13**: address line, format, sale type.
- **Q10, S18**: Health and Safety, Viewing.
- **Q11**: Council tax, Local Authority (parish), Key facts.
- **Q13**: House outside space, Outside / curtilage (added after C4).
- **Q14**: Location landmarks, Description bullets (added after C5; C5 Location and Description were Pass with input for want of it).
- **S7, S10**: Photographs, Plans & Measurements; Boundaries (plan or no-plan clause).
- **S8**: Location distances and junction. The answer beats OSRM (C4 fact wrong).
- **S14**: Planning, two-stage box, PiP duration, CIL, Rights (consultation responses).
- **S15**: Enquiries, Viewing, Offers, AML (sub-agency).
- **S16, S22**: Accommodation, Land and buildings (figures, not lists).
- **S20**: Misrepresentation notice (short format).
- **S21**: EPC, Key facts EPC row, Council tax and EPC (blocking for a dwelling).
- **S23**: Access (added after C5; C5 Access failed on the missing set-back / forward-gear detail).

### Tool dependencies (answers-in)
- **No tool needed** (house wording plus answers): Method of Sale, Services, Boundaries, Health and Safety, Enquiries, Photographs, Fixtures, VAT, Offers, AML, Legal costs, Info pack, Environmental. These are the safest route to WRITE.
- **Tool feeds the printed line**: Planning and CIL (`council_register`; works on Idox only, otherwise the decision notice from S14), Title & Tenure (`title_reader`; needs official copies), Flooding (planning.data at the centre via `locate_site`), EPC (register, by lodgement date), Council tax (council schedule PDF), Local Authority (council website).
- **Tool to notes only, answer prints**: distances and junctions (OSRM, Overpass; S8 wins), surface water and post-cutoff flood revisions (`surface_water`), road class (`road_class`; Access from S23).
- **Fix wanted before Flooding can climb**: `surface_water` needs an `as_of` option or a warning when its data revision is after the cutoff.

### Candidates for WRITE AFTER ANSWERS (need a clean C6, and C7 where marked)
- No Fail in C2-C5 (the last 3 cases meet the with_input rule): **Title & Tenure, Services, Description / The Property, Public Rights of Way**. Held as candidates, not promoted: the strict modes above stand until a clean C6 on the current kit confirms them.
- Clean C4-C5 (need C6 to reach 3 after the C3 fail): **Rights / Wayleaves, Local Authority, Health and Safety / Viewing, Enquiries, Planning (consent paragraph)**.
- Residential format, one clean answers-in case: **Key facts, House, EPC, Council tax**.
- Method of Sale stays WRITE AFTER ANSWERS; one more unedited Pass moves it to WRITE.

## Round 3 (answers in): modes now

Added 2026-12-11. Generic; no client data. Source: grade_r3 for C6 (short 2-page residential, 532 scored words), C7 (short 2-page bare land, 625) and C8 (short 2-page land, consented lots, 640). All drafted with the questionnaires answered, on the kit as fixed after C4 and C5. Guide prices, sale plans and footers are not scored.

**This section replaces the strict modes above for live drafts.** Answers-in cases now run five in a row (C4-C8). A section moves to WRITE AFTER ANSWERS when it passed unedited in 3 answers-in cases in a row where it applied, with no wrong facts. A section not printed in a final is "n/a" for that case: it neither adds to nor breaks the run.

### Scores (answers in)
| | C6 | C7 | C8 | R3 word-weighted (1,797 words) |
|---|---|---|---|---|
| Pass (unedited) | 100.0% | 100.0% | 96.4% | **98.7%** (1,774 words) |
| Pass with input | 0 | 0 | 0 | 0 |
| Fail | 0 | 0 | 3.6% | 1.3% (23 words) |

- R2 word-weighted unedited was 67.0% (C4, C5). R3 is 98.7%.
- Facts wrong: 0 in all three. Law issues: 0. Fatal issues found 7, missed 0. False alarms 0.
- The one Fail: Description opening in C8, an invented descriptor ("level") with no source.
- Share of R3 scored words in sections now WRITE AFTER ANSWERS: 1,355 of 1,797 (**75.4%**).

### Per section ("P" = Pass unedited; "-" = not printed in the final, not scored)
| Section | C4 | C5 | C6 | C7 | C8 | Run (answers in) | Mode now | Reason / unlocked by |
|---|---|---|---|---|---|---|---|---|
| Cover / opening paragraph | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | Q1, S2 (lot scope), S4 |
| Headline / address, sale type | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | Q9, S10, S13. Heading is the answered address (C9); flag any conflict with the cover |
| Method of Sale | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | S1, S13, S19. Not WRITE: C2, C3 needed answers |
| Title & Tenure | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | Q2, Q3, Q4, S6. Covenant/reserved-rights line may sit here (short land layout) |
| Services | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | Q5 |
| Health and Safety / Viewing | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | Q10, S15, S18 |
| Enquiries | P | P | P | P | P | 5 | **WRITE AFTER ANSWERS** | S15 (sub-agency) |
| Misrepresentation / Important Notice | P | Fail | P | P | P | 3 (C6-C8) | **WRITE AFTER ANSWERS** | S20, S10 (which notice for the format); house text held in playbook 5 |
| Location / distances | Fail | P w/ input | P | P | P | 3 (C6-C8) | **WRITE AFTER ANSWERS** | Q14, S8 (answer beats OSRM), S3 (what3words) |
| Rights, Easements / Wayleaves | P | P | - | P | P | 4 | **WRITE AFTER ANSWERS** | Q2, S14. Short land layouts combine with Rights of Way, or move the covenant line to Tenure |
| Local Authority | P | P | - | P | P | 4 | **WRITE AFTER ANSWERS** | Q11. Phone stays `[check]` unless from the council site |
| Planning (consent paragraph) | P | P | - | P | P | 4 | **WRITE AFTER ANSWERS** | S14, Q7; decision notice in inputs or `council_register`. Time limits to notes only |
| Description / The Property | P | P w/ input | P | P | **Fail** | 0 (reset C8) | SURVEYOR | Invented descriptor in C8 (no topography or condition words without a source, dos_donts 67). Needs C9-C11 clean |
| Flooding | - | Fail | - | - | - | 0 | SURVEYOR | Failed C5; not printed in any R3 final, so no run. Short layouts: print only on `[surveyor to decide - print?]` |
| Access | - | Fail | - | - | - | 0 | SURVEYOR | Failed C5; not printed C6-C8 (folded into Description in C8). Needs S23 and 3 printed cases |
| Planning: PiP duration | Fail | P | - | - | - | 1 | SURVEYOR | Only one Pass since the law fix. PPG 58-013 |
| Boundaries | P | P | - | - | - | 2 | SURVEYOR | Only 2 cases; short layouts do not print it (draft extra in C6-C8) |
| Photographs, Plans & Measurements | P | P | - | - | - | 2 | SURVEYOR | As Boundaries. Plan label brief passed C6-C8 |
| Public Rights of Way | - | P | - | P | - | 2 | SURVEYOR | Only 2 cases (C7 combined with Rights). Q8, S9 |
| Energy performance / EPC | P w/ input | - | P | - | - | 1 unedited | SURVEYOR | Residential only; 1 unedited case. S21 |
| Council tax | P w/ input | - | P | - | - | 1 unedited | SURVEYOR | Residential only. Q11, S21 |
| Land Grade | - | - | - | P | P | 2 | SURVEYOR | Land only; 2 cases. One more clean case promotes it |
| Grants & Subsidies / BPS | - | - | - | P | P | 2 | SURVEYOR | Land only; 2 cases. Heading follows the firm's layout (3c) |
| Soil Type | - | - | - | P | - | 1 | SURVEYOR | One case |
| Lot list (consented lots) | - | - | - | - | P | 1 | SURVEYOR | One case; per-lot guide blank by rule |
| Key facts box, House description, Heating, Outside, Land & buildings, CIL, Two-stage box, Environmental, Fixtures/VAT/Offers/AML/Legal costs/Info pack, General (short) | one case each (C4 or C5) | | - | - | - | 0-1 | SURVEYOR | Not in any R3 final. Environmental and Outside failed C4 |
| Accommodation / floor areas | P w/ input | - | - | - | - | - | SURVEYOR | Surveyor measurement |
| Guide price, sale plan, photos | blank / brief | | | | | - | SURVEYOR | Never drafted |

### WRITE AFTER ANSWERS (live drafter writes these only with the listed answers on file)
Cover / opening paragraph; Headline / address and sale type; Method of Sale; Title & Tenure; Services; Health and Safety / Viewing; Enquiries; Misrepresentation / Important Notice; Location / distances; Rights, Easements / Wayleaves; Local Authority; Planning (consent paragraph).

No section reaches WRITE (unedited in every blind case, answers or not): C1-C3 failed or needed input on each.

### Focus for round 4: the low scorers
These sections hold back the rest. Pick cases where the final prints them.
1. **Description / The Property** (reset by C8). Nearest to promotion: 4 of 5 answers-in clean. Rule: only sourced descriptors; no "level", "well drained", "good condition" unless an input or answer says so. Needs 3 clean cases.
2. **Flooding** and **Access** (0 printed cases since C5). Choose long-format or 3-page land cases where the final prints them. Short layouts drop both, so they give no evidence.
3. **Boundaries, Photographs, PROW** (2 each). One more long or 3-page case where the final prints them promotes them.
4. **Land Grade, Grants & Subsidies** (2 each). One more bare-land case promotes them.
5. **EPC, Council tax, residential sections** (1 unedited each). Need 2 more residential cases, ideally the long residential format (C4 type).
6. **Layout fit**: in C6-C8 the drafter added sections the short layouts do not print (Flooding, Boundaries, Photographs, Soil Type). Not scored, but the surveyor deletes them. Pick the section set from S10 and playbook 3c.
