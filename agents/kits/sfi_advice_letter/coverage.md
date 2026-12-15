# SFI / Countryside Stewardship advice letter: coverage (what the drafter may do)

Written 2026-12-11 by the kit finisher. Generic; no client data.

## Evidence base: below the go-live bar
- **3 cases run** (C1, C2, C3), but they are **3 different letter shapes**: C1 SFI long form (scheme closed), C2 Capital Grants letter, C3 SFI short form (earlier letter reused, window open). No shape has been tested more than once. Body sections specific to one shape were tested in 1 case only.
- PROGRAM.md go-live: Pass in each of the last 3 cases in a row, no facts wrong. **No section passed unedited in all 3 cases.** C1 also had 2 wrong facts (address taken from a planning site description; Capital Grants closure date read from a change-note timestamp).
- Scores: C1 Pass 6% / with input 10% / Fail 84%. C2 Pass 0% / with input 85% / Fail 15% (1 fatal missed: timing / CSF). C3 Pass 11.9% / with input 36.7% / Fail 51.4%.
- The kit was rewritten after each case. **No case has yet been run on the current kit.**

## Decision rule used
- **yes**: Pass with no input in all 3 cases, no wrong facts. None qualifies.
- **with_input**: Pass or Pass with input in all 3 cases, and the input is a listed questionnaire answer (questions.md). Automatable only once that answer is in.
- **no**: any Fail, a section tested in fewer than 3 cases, or surveyor judgement (options chosen, timing, scheme choice). Stays with the surveyor.

## Sections

| Section | Shape | Automatable | Case results | Why / input needed |
|---|---|---|---|---|
| Address block, date, ref, salutation | All | with_input | C1 PwI (address wrong, flagged); C2 PwI; C3 PwI | Needs C1 (address, salutation) and S3 (ref, date). Address only from the client answer or client's own correspondence; never inferred. |
| Heading | All | with_input | C1 PwI; C2 PwI; C3 Pass | Fixed per shape; needs S11 (shape). |
| Intro paragraph | All | with_input | C1 PwI; C2 PwI; C3 PwI | Fixed wording per shape; needs S6 (area) for long form. C2 intro carries timing: that part is "no" (below). |
| Our fees | All | with_input | C1 PwI; C2 PwI; C3 Pass | Basis from law.md; needs S5 (basis current) and S9 (example base, Capital Grants). |
| Close and signature | All | with_input | C1 PwI; C2 PwI; C3 Pass | Fixed per shape; needs S4 (signatory). |
| Options / items table in body (code, title, GOV.UK rate) | Long form, CG | no | C1 PwI; C2 PwI; not in C3 shape | Only 2 cases. Rates were right both times once S1 answered. One more clean case would move it to with_input. |
| Requirements annex (GOV.UK "What to do" + "Evidence to keep" verbatim) | All (optional in CG) | no | C1 Fail (not drafted); C2 PwI; C3 PwI for confirmed rows, Fail for 3 missed actions | Largest part of an SFI letter (65-77% of words). Verbatim text was correct in C2 and C3. Fails came from the kit gap (C1) and unknown options (C3). With S1 answered it is mechanical; needs one clean run on the current kit. |
| Scheme status / timing | All | no | C1 Pass; C2 Fail (fatal missed); C3 Fail (deleted) | Whether and when to apply is surveyor judgement; CSF capacity is not online. |
| How SFI works / scheme paragraph | SFI | no | C1 Fail; C3 Pass | 2 cases, one Fail. Bullet list fixed after C1; untested. |
| Agreement Offer bullets | CG | no | C2 Fail | 1 case. Bullet list added after C2; untested. |
| Funding groups table | CG | no | C2 Fail (missing) | 1 case. Firm boilerplate differs from the guide; `[surveyor to confirm groups]`. |
| Enclosure line (full action list attached) | SFI | no | C3 Fail | Added after C3; untested. |
| Points to note | Long form (optional elsewhere) | no | C1 Fail; C2 PwI (not in final); C3 deleted | Built from action pages; rule added after C1; untested in a final that uses it. |
| Next steps / closing action paragraph | All | no | C1 Fail; C2 PwI; C3 Fail | Depends on the meeting outcome (S10). Two endings now drafted; untested. |
| Options chosen, timing advice, other schemes | All | no | Unknowable in every case | Surveyor decides (S1, S7, S10, S2). Never drafted as settled. |

## Share (words of the final letters)
- Automatable (yes): **0%**.
- With questionnaire input: about **11%** (C1 130 of 2,048 words; C3 110 of 1,091; C2 about 150 of about 520, estimated). That is the letter frame: address, heading, intro, fees, close.
- Surveyor: about 89%. Most of it is the options table and requirements annex, which are blocked only by the option choice (S1) and the low case count, not by source gaps.

## What the drafter may do now
- Produce the letter frame (address, heading, intro, fees, close) for the right shape, once C1, S3, S4, S5, S6, S11 are answered.
- Prepare everything else as a draft for the surveyor, tagged, per playbook.md and its Failsafes. Do not report it as done.

## Next to reach go-live
1. Run C4, C5, C6 on the current kit with strict cutoffs: at least 2 SFI long or short form letters and 1 Capital Grants letter.
2. Run each with S1 (options chosen) answered by the surveyor's note, to test the table and annex as "with input". The annex is the biggest gain (two thirds of the letter).
3. Re-read law.md before each run: SFI 2027 rates and windows are not yet published, and the firm fee changed mid-Nov 2026.

## Answers-in (round 2)

Added 2026-12-11. Generic; no client data. Round 2 (R2) = blind drafts run on the current kit **with the questionnaire answered** (client and surveyor answers on file before drafting). Graded strictly per PROGRAM.md.

### Cases
- **C4**: Capital Grants letter, one main item, round closed, prepare for next round. 1,801 letter words. Pass 100%, Fail 0%, facts wrong 0, fatal 1 found / 0 missed.
- **C5**: SFI short form, new client, window open. 1,746 final words. Pass 100%, Fail 0%, facts wrong 0, fatal 1 found / 0 missed.
- **Answers-in unedited pass: 100%** (word-weighted: 3,547 of 3,547 words over C4 and C5). Pass with input 0%: every answer the finals relied on was in questions.md.
- Caveat: "unedited" means no fact, law or conclusion change. Both drafts carried style differences the grader did not fail: C4 was about 2.4 times the final's length (1,800 vs about 750 words), generic heading, requirements only in an optional block; C5 added "+ VAT" to the fee lines and a fuller annex than the firm's abridged text. Kit fixed after each (playbook, dos_donts). Only 2 R2 cases, 2 different shapes: no section has 3 answers-in cases yet.

### Per section

"Every R2 case" = passed unedited in each R2 case where the section appears. Modes stay as the strict table above until a section has 3 clean cases in a row. **Candidate** = meets or nearly meets WRITE AFTER ANSWERS; promote only when the stated condition holds.

| Section | Shape | R2 results | Passed unedited in every R2 case? | Unlocked by | Strict mode now | Candidate |
|---|---|---|---|---|---|---|
| Address block, date, ref, salutation | All | C4 Pass; C5 Pass | Yes (2/2) | C1, S3, S11 | WRITE AFTER ANSWERS (unchanged; was with_input) | **Confirmed candidate.** Last 3 in a row clean with answers: C3 PwI, C4, C5. Address only from C1 or client's own letters. |
| Heading | All | C4 Pass (generic, final named the item); C5 Pass | Yes (2/2) | S11; S1 (Capital Grants: item name and code) | WRITE AFTER ANSWERS (unchanged) | **Confirmed candidate.** Item-name heading rule added after C4; untested. |
| Intro paragraph | All | C4 Pass; C5 Pass | Yes (2/2) | S11, S10; S1 (CG "recommend" intro); S6 (long form area) | WRITE AFTER ANSWERS (unchanged), timing part excluded | **Confirmed candidate.** Long form intro untested in R2. |
| Our fees | All | C4 Pass (law.md fee row wrong for that date; drafter flagged, final used earlier basis); C5 Pass ("+ VAT" style) | Yes (2/2) | S5 (basis for this client), S9 (CG example base) | WRITE AFTER ANSWERS (unchanged) | **Candidate, only with S5 answered.** Never fill the basis from law.md alone: the firm keeps some clients on the earlier basis. |
| Close and signature | All | C4 Pass (extra signature lines, style); C5 Pass | Yes (2/2) | S4 | WRITE AFTER ANSWERS (unchanged) | **Confirmed candidate.** |
| Scheme status / timing paragraph | All (CG mainly) | C4 Pass (window, closure, next round, CSF before window) | Yes (1/1; not in C5 final) | S7, S12, S13; online: applicant's guide, Defra blog | SURVEYOR | No. C2 Fail and C3 Fail on the current history; 1 clean R2 case. Needs 2 more clean answers-in cases. |
| SFI scheme paragraph (3 years, quarterly, flexibility, CG on same land) | SFI | C5 Pass (added correct points) | Yes (1/1) | S11; online: SFI26 rules | SURVEYOR | **Candidate after 1 more** clean SFI case (C3 Pass, C5 Pass; C1 Fail before). |
| Full action list attached + evidence duty / enclosure line | SFI short form | C5 Pass | Yes (1/1) | S11, S1 | SURVEYOR | No. C3 Fail; 1 clean case. |
| Proceed / next steps ending | All | C5 Pass ("proceed with the application"); C4 scored with close, Pass | Yes (2/2) | S10 (apply now or still deciding), S7 (CG timing) | SURVEYOR | **Candidate after 1 more.** C1 and C3 Fail came from the meeting outcome being unknown; with S10 in, 2 clean. Text is chosen, not judged: the surveyor's S10 answer decides. |
| Funding groups | CG | C4 Pass (table vs final's bullets: style) | Yes (1/1) | S8, S11; online: applicant's guide funding-limit table | SURVEYOR | No. C2 Fail; 1 clean. Bulleted groups form added after C4. |
| Agreement Offer bullets | CG | C4 Pass | Yes (1/1) | S8; online: applicant's guide, agreement holder's guide | SURVEYOR | No. C2 Fail; 1 clean. |
| Options / items table (code, title, GOV.UK rate) | Long form, CG, short form annex | C4 Pass (items, rates); C5 Pass (7 actions, same order, rates) | Yes (2/2) | S1 (actions or items chosen, main item), C4/C5 quantities kept out of body | SURVEYOR | **Confirmed candidate.** C2 PwI, C4 Pass, C5 Pass: 3 in a row, all with S1. Rates from GOV.UK pages in force at the cutoff. |
| "Why we recommend" paragraph | CG single item | C4 Pass | Yes (1/1) | S1 (why it suits the farm) | SURVEYOR | No. 1 case. Reasoning came from S1 plus earlier firm advice in inputs. |
| Requirements (verbatim "What to do" / "Evidence to keep", or core bullets) | All | C4 Pass (only in optional block; kit now puts core bullets in body); C5 Pass (full verbatim superset of firm's abridged text) | Yes (2/2) | S1, S8 (CG: annex wanted) | SURVEYOR | **Candidate after 1 more.** C3 failed 3 rows (options unknown without S1). With S1: C4, C5 clean. Largest word share (about 85% of C5). |
| Points to note | Long form, CG (optional elsewhere) | C4 Pass (fuller s2.4.1 rule, correct); C5 not scored (optional, final had none; all bullets correct) | Yes (1/1 scored) | C6, C10, C11, S8 | SURVEYOR | No. C1 Fail; 1 scored case. Keep as `[surveyor: keep or delete]`. |
| Options chosen, timing advice, other schemes, eligibility | All | Supplied by answers in both cases, not drafted | n/a | S1, S7, S10, S2, S13 | SURVEYOR | Never. Judgement; the drafter only transcribes the answer. |
| Land-rule checks (SDA, moorland line, lowland-only base actions, window eligibility) | SFI | C5: flagged in handover (fatal found) | n/a (handover, not letter text) | C11, C12, S13 | Handover sheet only | Keep in "Risks found". Cannot pass unaided until the SDA tool gap closes. |

### Share by mode (R2 words)
- Confirmed candidates (frame + options table): C4 279 of 1,801 words (15%: frame 193 + table 86); C5 1,603 of 1,746 (92%: frame 114 + table 1,489, the verbatim annex sits in the table). Shape decides the share: the short form is mostly table.
- If requirements text and the ending also clear one more case: C4 815 of 1,801 (45%, adding the 536-word requirements); C5 1,621 of 1,746 (93%). The rest of a CG letter (status, groups, offer, why, points to note) needs 2 more clean CG cases.

### Tool dependencies (answers-in)
- **GOV.UK content API** (`/api/content/find-funding-for-land-or-farms/<slug>`, `/api/content/countryside-stewardship-grants/<slug>`): action and item rates, "What to do", "Evidence to keep". Use `public_updated_at` to confirm the page was in force at the date. Required for table and requirements.
- **GOV.UK search API**: action / item slugs from the code. Required for table.
- **Web archive** (applicant's guide, SFI26 rules at a date): CG groups, caps, s2.4.1, s4.2 CSF, offer terms; SFI rules (instalments, 7-year records). Unescape JSON-escaped snapshots before stripping tags. Required for status, groups, offer, points to note.
- **SFI26 publication `change_history`** and **Defra Farming blog day archive**: window open/close, budget allocated. Required for status paragraph only.
- **RPA organisation content API**: helpline number (points to note, next steps).
- **law.md fee rows**: basis by date, but **S5 overrides** (C4 fee conflict).
- **Gaps**: no free SDA / moorland-line lookup (ask C11; flag `[check]`); CSF capacity not online (ask S7); locate_site gives a postcode centroid only.

### Next
- Run C6 (SFI long form) and C7 (Capital Grants) answers-in on the current kit. If frame, table, requirements and ending pass both, promote them to WRITE AFTER ANSWERS (3 clean in a row).
- Check C4's style fixes (item heading, core requirements bullets, ~750 words, no quantity placeholders) and C5's (no "+ VAT" on short-form fee lines) in those runs.

## Round 3

Added 2026-12-11. Generic; no client data. Round 3 (R3) = answers-in blind draft on the kit as updated after R2. Graded strictly per PROGRAM.md.

### Case
- **C6**: Capital Grants letter, C2 shape retest (short letter: timing, funding groups, Agreement Offer, items table, fees, close; no requirements, points to note or next-steps block). 540 final words. Pass 100%, Pass with input 0%, Fail 0%, facts wrong 0, fatal 1 found / 0 missed. The C2 miss (timing / CSF) is now handled.
- **R3 word-weighted unedited pass: 100%** (540 of 540 words). Only 1 R3 case.
- Answers-in run so far: C4 (R2, CG single item), C5 (R2, SFI short form), C6 (R3, CG short letter). All three: 100% Pass, 0 facts wrong.
- Style differences not failed in C6: farm name added to intro; group caps added and different example items; "split into three main categories" lead line dropped; "Capital Grant" for "Countryside Stewardship" in fees; "just an example" sentence omitted. Agreement Offer: draft replaced the firm's "competitive internal scoring" with the guide's rule (source over answer, flagged in handover): correct.

### Per section (answers-in cases C4, C5, C6)

Rule: promoted to **WRITE AFTER ANSWERS** only if the section passed unedited in 3 answers-in cases in a row with no wrong facts. A case where the section is not in the final does not count.

| Section | C4 (R2) | C5 (R2) | C6 (R3) | Clean in a row | Mode now | Reason / answers needed |
|---|---|---|---|---|---|---|
| Address block, date, salutation | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | C1, S3, S11. Address only from C1 or the client's own letters. |
| Heading | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | S11; S1 for a single-item CG heading. |
| Intro paragraph (timing part excluded) | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | S11, S10; S1 for CG "recommend" intro. Long form intro (S6) still untested answers-in: treat as SURVEYOR for long form. |
| Our fees | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | S5 and S9 must be answered. Never fill the basis from law.md alone. |
| Close and signature | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | S4. |
| Options / items table (code, title, GOV.UK rate) | Pass | Pass | Pass | 3 | **WRITE AFTER ANSWERS (promoted)** | S1 (items or actions chosen). Rates from GOV.UK pages in force at the date (`public_updated_at`). |
| Scheme status / timing / CSF paragraph | Pass | not in final | Pass | 2 | SURVEYOR | 2 clean answers-in cases; needs 1 more. Timing is the surveyor's call (S7, S10, S12); drafter transcribes. |
| Funding groups | Pass | n/a (SFI) | Pass | 2 | SURVEYOR | CG only; needs 1 more clean CG case. S8, S11. |
| Agreement Offer bullets | Pass | n/a (SFI) | Pass | 2 | SURVEYOR | CG only; needs 1 more. Firm answers that repeat "competitive scoring" must be overridden by the guide and flagged. |
| Requirements (core bullets or verbatim annex) | Pass | Pass | not in final | 2 | SURVEYOR | Needs 1 more case that uses it (largest share of SFI letters). S1, S8. |
| Proceed / next-steps ending | Pass (in close) | Pass | not in final | 2 | SURVEYOR | Needs 1 more. S10 decides the ending. |
| SFI scheme paragraph | n/a | Pass | n/a | 1 | SURVEYOR | Needs 2 more SFI cases. |
| Full action list attached / enclosure line | n/a | Pass | n/a | 1 | SURVEYOR | Needs 2 more SFI short-form cases. |
| "Why we recommend" | Pass | n/a | not in final | 1 | SURVEYOR | CG single item only; needs 2 more. |
| Points to note | Pass | not scored | not in final | 1 | SURVEYOR | Keep as `[surveyor: keep or delete]`. |
| Options chosen, timing advice, other schemes, eligibility | answers | answers | answers | n/a | SURVEYOR (never) | Judgement; drafter only transcribes S1, S2, S7, S10, S13. |
| Land-rule and agreement checks (SDA, moorland, same item same area, s2.4.2, tenancy) | handover | handover | handover | n/a | Handover sheet only | Fatal found in all 3; not letter text. |

### WRITE AFTER ANSWERS (live drafts, from now)
Address block, date and salutation; heading; intro (not long form); our fees; close and signature; options / items table. Written in full only when their answers are on file (C1, S1, S3, S4, S5, S9, S10, S11). Anything missing: that section reverts to SURVEYOR. A later Fail drops it back to SURVEYOR.

### Share (R3, C6 words)
- WRITE AFTER ANSWERS sections: 250 of 540 words (46%): frame 191 + items table 59. In C5 (short form) the same sections were 92% (table carries the annex); in C4, 15%.
- SURVEYOR: 290 of 540 (54%): timing 79, funding groups 77, Agreement Offer 134. All three are 1 clean CG case from promotion.

### Next (focus on the lowest shares)
1. Run C7 answers-in as a **Capital Grants single-item letter** (C4 shape, lowest share at 15%): tests timing, funding groups, Agreement Offer, requirements bullets, "why we recommend" and the ending. A clean run promotes timing, groups, Agreement Offer and requirements (3 in a row).
2. Run C8 as an **SFI long form** (untested answers-in): long-form intro (S6), SFI scheme paragraph, requirements annex, points to note.
3. Run C9 as an **SFI short form** to promote the SFI scheme paragraph and enclosure line.
