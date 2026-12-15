# DOS_DONTS_ALL — rules for every report type

Cross-report rules drawn from the per-type `dos_donts.md` files (Class Q, Part 6, planning statement, valuation/Red Book, expert witness, sales particulars, SFI/grant letters) after blind tests C1–C5, Dec 2026. A rule is here only if two or more report types learnt it, or it is a programme rule (PROGRAM.md). Type-specific rules stay in each kit. Generic only: no client data.

Second merge 2026-12-14: adds rules shared by the grant, claim, RPA, fee, terms and appointment kits (accountant's letter, CS advice, CS revenue letter, CSF request, fee proposal, FETF/capital claim pack, form of appointment, grant award letter, RLE1, terms of business) and the later planning, valuation, particulars and expert-witness cases. Kit names in brackets show where each new rule was learnt.

Third merge 2026-12-15: round 2 (new jobs, C4-C6) rules shared by two or more of the accountant's letter, CS advice, CS revenue, CSF request, fee proposal, claim pack, form of appointment, grant award, RLE1 and terms kits.

Read with `PROGRAM.md` and `SOURCES.md`. Where a kit's own `dos_donts.md` is stricter, the kit wins.

---

## 1. Before drafting

**DO**
1. Pick the variant / format first from the kit playbook (e.g. long or short form, frame, valuation variant, letter shape). A wrong variant failed most of a case. If unsure, ask the surveyor; else use the kit's default rule.
2. Read every input before any online source: instruction, advice or fee letter, terms, emails (newest first), title, drawings, photos, earlier firm reports. The advice letter holds the surveyor's intended scheme or lot: carry it in as the working assumption.
3. Search all the client's job folders (files index) for reports dated before the cutoff: pre-apps, environmental reviews, nutrient plans, SFI letters, valuations. They change what the draft may say.
4. Extract earlier reports from both the docx and the PDF (text boxes are lost by python-docx). Render image-only PDFs and drawings and read by eye.
5. Check the instruction against what arrived. List missing enclosures and ask for them first. Flag a DRAFT instruction or unsigned terms.
6. Locate the site from the property itself (title plan, drawings, surveyor's point) before any location fact. Never from a postcode centroid.
7. Put possible FATAL issues first, at the top of the draft / handover sheet, with evidence: enforcement, listed building, scheduled monument, SSSI/European site, Green Belt, flood zone 3, safety hazard area or pipeline easement, ineligible land or use, pre-emption/option, tenancy without consent, missing planning decision. A fatal flag stops merits drafting of that section.
8. Respect the cutoff for every source, including online pages, imagery and register entries.
9. Read the office and surveyor answers first. Firm-practice fields that varied between cases (claimant, heading, layout, sender, filing place, date box, salutation) take the answer. A default is only the agent's suggestion on the question sheet, never a drafted value. (form of appointment, CSF request, terms, claim pack, CS advice)
10. On a repeat job for the same client, start from the firm's last issued document of that type for wording, then re-source every year-specific figure, date, number and salutation. (CS revenue letter, CSF request, claim pack, grant award)
11. Check every pre-fill suggestion against its source before it stands. In round 2 the pre-filled job name, description, sender, job ref, rate and "no EXIF" were wrong while the drafter followed them. (form of appointment, claim pack, accountant's letter)
12. Take the job ref (folder code with its suffix) and the firm's job name from the job folder name, read as metadata from `output/files_index.csv`. Never a bare client number or a letter heading. (claim pack, form of appointment)

**DON'T**
1. Don't copy a past client report as the precedent. Start from the kit playbook skeleton.
2. Don't carry wording, figures, limits, phone numbers, rates or law forward from earlier firm reports. They hold legacy errors (old NPPF numbers, wrong policy codes, wrong caps, mistyped numbers, obsolete scheme text, another job's ref). Re-source every fact; correct silently and list the corrections in the internal appendix. Firm boilerplate, earlier form ticks and old agreement rates are not sources either. (round 2: CS advice, CSF request, CS revenue letter)
3. Don't rely on the mailbox for older jobs: it holds 2026 mail only.
4. Don't use the master spreadsheet or job card as a fact source. Hints only, for choosing questions.
5. Don't take names, addresses or figures from a firm template. Some are filled letters for another client or scans with an old firm address. Copy the fixed wording only, from the current master. (accountant's letter, grant award, terms)

---

## 2. Facts and sources

**DO**
1. Give every fact a source and read date. Missing = `____ [check — <what> — tried: <sources>]`.
2. Prefer the primary record: register entry, deed, decision notice, drawing, application form over letters, statements or "about N years".
3. Say who gave each statement (client, agent, relative): it is reported information.
4. Name the applicant / client exactly as the instruction or advice letter does. Other proprietors or contacts are a `[check]` question, never the applicant.
5. Search the council planning register (site, neighbours, same road, parish) and table the full history with refs, descriptions verbatim, decisions and dates; read decision notices, officer reports and consultee replies. Name the dated search in the draft.
6. Read flood risk properly: EA Flood Map for Planning zone **and** long-term surface water (plus rivers/sea, reservoirs, groundwater where shown), over the whole building, plot or route at map scale, with the read date. Measure zone edges near ditches.
7. Use the site name, spelling and address line that the council and the firm already use for the job.
8. Use the browser read-only when a script is blocked; then the fallbacks in SOURCES.md §2.2 and §10.
9. Treat answers as fact: fill every answered marker (`python -m agents.facts.answers_check draft.md answers.md`). An answer beats a kit default. Law, thresholds and planning refs in an answer are pointers: check them at source; on conflict the source wins and the conflict goes on the handover. (fee proposal, valuation, terms, expert witness)
10. On conflict between an official scheme document (RPA agreement) and an answer about a figure, follow the document. On conflict between documents on file and an office answer about firm practice or history, keep the office answer. Flag both. (claim pack, CSF request)
11. Take names and postal addresses from the client's own correspondence or official documents (RPA agreement, title, Companies House). Where several names appear (partners, group companies), list each with its document and ask. (CS revenue letter, terms, RLE1, form of appointment, grant award, CSF request)
12. Read the free statutory facts the firm prints (council tax, radon, MAGIC designations, rates) before drafting, or send the admin question first. A `[check]` in the body for a free fact is a fail. (expert witness, valuation)
13. Take sender, salutation and name form from the firm's own correspondence with the client: the same thread or job first, then the firm's latest letter to the client on any scheme. Use the client's signed name, not the mailbox account name. Give one default, not a list. (accountant's letter, fee proposal, grant award, CS revenue letter)
14. Treat an address on an official document as a lead when it may not be the postal address: an RPA agreement for a company holder (registered office), a title register property description (different road). The firm's correspondence address is the pre-fill; flag the conflict. (grant award, CSF request)

**DON'T**
1. Don't write "no planning history", "no constraints" or "none" from an empty or unreachable source. Write "No entry found on <source> on <date>".
2. Don't state the provisional planning.data ALC grade as the grade, or build an argument on it. It disagreed with firm documents in several cases. "Provisional Grade N [check]" at most.
3. Don't infer a designation (Green Belt, flood zone, hazard zone) from one point test. Intersect the site polygon; prefer the register wording.
4. Don't use OSM road tags as the legal road class, or OSM aerodromes, paths or pipelines as fact.
5. Don't infer from photos: construction type, cladding, materials, structural adequacy, boundaries, weather, ground condition, or who farms the land. Photos show what exists and present use only.
6. Don't take a holding area or farming description from applicants' planning statements (they include rented land), fee quotes or old adviser letters. Areas come from title plans, the sale plan or the surveyor's measurement.
7. Don't list a consented building as built: permission is not construction.
8. Don't print one reading of an unclear figure, handwritten date or name. `[check: a or b]`.
9. Don't put a ref seen only on an aggregator or press snippet in the body without confirming it on the council site.
10. Don't read a GOV.UK change-note timestamp as a scheme window or law date.
11. Don't build a postal address from a farm name, land location or postcode, or take it from a third party's signature. (CS revenue letter, CS advice, fee proposal)
12. Don't fill an answer marked "unknown", "probably" or "not in the extract" by inference. The body stays silent; the gap goes on the handover. (planning statement, fee proposal, valuation)
13. Don't add descriptive words without a source (level, spacious, detached, good condition, in good heart). One invented word failed a whole section. (particulars, valuation, expert witness)
14. Don't say a source was consulted unless it was read. (valuation, planning statement)
15. In a blind test, don't let data revised after the cutoff (EA flood layers revised Oct–Nov 2026, current EPCs, current item pages) replace a pre-cutoff source. Current data goes in the notes with its release date. (particulars, planning statement, Part 6, valuation)
16. Don't assume a title (Mr), gender or formal salutation, even for a company holder. Title only from the client's own emails, letters or forms, written in title case (Mr, Mrs, Ms, Dr), not in capitals. (grant award, CS revenue letter, CSF request)

---

## 3. Law, rules, fees

**DO**
1. Read law, guidance, fees and scheme rules from source every time, in the version in force at the relevant date (application, letter or report date; web archive for older versions). Record URL, version and read date in law.md.
2. Quote statutory tests and fixed declarations verbatim.
3. Use the NPPF edition in force at the cutoff (Dec 2024 paragraph numbers; Aug 2026 policy codes).
4. Cite RICS standards by title and edition only; wording `[surveyor to confirm]`.
5. Date each GOV.UK rule or rate from its change history: text-only edits since the cutoff keep the live rate; otherwise use the web archive; conditions that cannot be read at the cutoff get `[check: text at cutoff not read]`. (CS advice, claim pack, accountant's letter, fee proposal)
6. For an announced rule change, check legislation.gov.uk for a made SI and its in-force date. Hedge advice that rests on a change not yet in force. (fee proposal, Part 6)

**DON'T**
1. Don't cite NPPF paragraphs, policy codes, PPG IDs, GPDO limits or scheme rates from memory or from an earlier report.
2. Don't carry a fee table or grant rate across a change date or round.
3. Don't quote a grant cap (area or value) in a planning document.

---

## 4. Judgement, values and scheme facts

**DO**
1. Leave value figures, compensation, loss figures, guide prices, opinions, method choices and MVU/marketability conclusions blank for the surveyor. Draft the heading and skeleton sentences only.
2. Leave scheme numbers that need the surveyor's survey or plans blank (dwelling count, GIA, curtilage, lot acreage when title doubts are open).
3. Where a choice is open, offer the options as `[surveyor to decide]`, or (reports only) put an optional block under `[surveyor: keep or delete]`. In emails and short letters a guessed paragraph goes on the handover only (§5 DON'T 7).
4. Offer conditions, management plans and agreements; never commit the client.
5. Draft a fee only from a human-set value for this job on file: a staff email to this client on this matter, or the basis the firm set for the date (grants ex VAT £350 + 2% of award until mid-Nov 2026, £400 + 2.5% after; claims £150 capital, £50 revenue). Quote it word for word and cite sender and date on the handover. Otherwise `£[surveyor to set]`. Flag which fee basis applies when the job spans the change. (all letter, claim and terms kits)
6. Treat your own arithmetic (rate x quantity, totals, quarterly splits, remaining quantities) as a handover check, unless the playbook allows a stated derivation. Sums for RPA or the client come from the scheme document, the RPS figure or the surveyor. (accountant's letter, CS revenue letter, grant award, claim pack)
7. Compute every count, sum or rounding you state with a tool (`python -c ...`) and show the working; never by eye. A wrong count is a wrong fact. Write example sums in full ("<y>% of £<base>: £<z>"). (RLE1, CS advice, accountant's letter, grant award)

**DON'T**
1. Never draft a value, price, loss, compensation figure or expert opinion. Ever.
2. Don't preset a scheme choice (e.g. "no extension", "no gates", chosen grant options) even with a tag. A tagged default that contradicts the inputs is a wrong fact.
3. Don't pre-write invented details (materials, works lists, options) as fact. Tagging invented content is still invented content.
4. Don't build a need case, use or enterprise the client has not stated.
5. Never compute, estimate, round, index, uplift or copy a fee from another client, job, template table or year. Not even "in the region of". (fee proposal, accountant's letter, every letter kit)

---

## 5. Layout and wording

**DO**
1. Follow the kit playbook layout and the firm's fixed house wording verbatim, quirks and typos included. Flag errors in fixed text on the handover; never fix them. (grant award, terms, form of appointment)
2. Keep only sections the firm prints for that variant; optional ones go in a `[surveyor: keep or delete]` block.
3. End with an internal appendix / notes block (removed before issue): surveyor decisions, client questions, corrections made to earlier reports, source failures, drafter measurements, kit flags.
4. Live drafts start with the handover sheet (PROGRAM.md): done for you, for you to do, risks found.
5. Put deadlines (accept-by, claim-by, late-reduction bands, return-by dates), a suggested chase date, conflicts between sources, working sums and judgement calls on the handover sheet, never in the client body. (accountant's letter, grant award, claim pack, CS revenue letter)

**DON'T**
1. Don't add sections the firm does not use for the type (e.g. holding description in an SFI letter, D&A in a retrospective statement, EPC in a land brochure, siting section in a short form).
2. Don't put source problems, drafting keys, `[check]` reasons, mapped areas or legal/title problems in the client-facing body. Internal appendix / notes only.
3. Don't volunteer adverse facts or consultee criticisms; state the conclusion and flag the risk internally.
4. Don't put fees, invoice figures, SBI/CPH numbers, owner names, deed dates or condition lists where the firm does not print them.
5. Don't leave placeholders such as "[insert]" or "[Firm's paragraphs]".
6. Don't misstate a specialist report; quote its favourable lines exactly.
7. Don't put any marker (`[check]`, `[ ]`, `___`, `[surveyor: keep or delete]`) in an email or text that goes straight to the client or RPA, including the To line. `answers_check` does not catch `[surveyor: keep or delete]`. (accountant's letter, claim pack, fee proposal)
8. Don't leave a body `[check]` for a fact the document does not need. Write the plain sentence; the gap goes on the handover. (valuation, expert witness)
9. Don't type a signature block after the email sign-off: the mailbox adds it. (fee proposal, accountant's letter)
10. Don't add sections, scheme news or advice the house letter does not carry (holding description, option descriptions, next round, terms paragraph). Short letters stay short. (CS advice, CS revenue letter, grant award)

---

## 6. Safety rules (programme)

- Free sources only. No sign-ups, logins, paid searches, HMLR £7 titles or paid address reports.
- Never submit a form, bypass a CAPTCHA or scrape portals. Browser use is read-only lookup.
- Email, calendar and SharePoint are read-only: never send, draft, move, label or edit.
- In blind tests the drafter sees only `inputs/`, the kit, SOURCES.md and public sources dated before the cutoff. Never open `answer.txt`, the job folder or post-cutoff material.
- No client data in `agents/kits/`. Client material lives only in `output/blindtests/`.
- Never record, copy or repeat a client's login, password or CRN. Never sign in to Rural Payments, RPS or Land App. (CS advice, RLE1)
- Never sign, send, submit, upload, schedule or save to the mailbox. Every output is a draft for the surveyor or office. (CSF request, claim pack, grant award, RLE1, fee proposal)
- Mailbox items dated after the cutoff are for grading only, never drafter input.

---

## 7. Failsafes and fallbacks

1. **Never invent.** Missing fact = `[check]` + the SOURCES.md fallback + a client or surveyor question.
2. **Fallback order:** inputs > official register (A) > second official source (B) > indicative (C, labelled). Never present C as fact.
3. **Site not located:** mark every location fact `[check — site not located]`, raise no fatal issue from it, ask for a grid ref or marked plan.
4. **Register unreachable:** retry, browser, weekly lists, web search, planning.data, appeals portal, aggregator for the ref only, then client/surveyor question. Record the failure internally; treat the section as fatal-blocking where the decision is the main fact.
5. **Conflict:** state both, use the primary, flag `[check — other source says X]`. Never pick silently.
6. **Law or fee version unreadable:** stop the section and hand it to the surveyor.
7. **Over a third of a section's facts `[check]`, or main fact only C-grade:** hand the section to the surveyor (SURVEYOR box with facts gathered and what is needed).
8. **Page edited after cutoff:** web archive snapshot before the cutoff; if none, `[check — version at <date> not found]`.
9. **Log every failed source** and its fallback in the case `grade.md`, so the Learner updates `sources_notes.md` and SOURCES.md.
