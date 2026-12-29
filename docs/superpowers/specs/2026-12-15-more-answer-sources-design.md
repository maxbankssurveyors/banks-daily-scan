# More answer sources for report packs

Maxwell, 15 Dec 2026: "add as many sources as you need, just get them questions answered reliably".

## Why

The 17 report packs have 544 questions. Before this change, the agent could reach about 174 of them from the master,
the job's emails and files, and the public records it already checks. The question-by-question sort, kept in the
session scratchpad as needs_*.json, found these extra sources:

| source | questions | how it reaches the pack |
|---|---|---|
| client form | 120 | private link on sign.banks-surveyors.co.uk; answers show at once as "From the client form", unticked |
| free public data | 66 | new public topics in agents/facts (site layers, GOV.UK scheme pages, Companies House, EPC) |
| firm standard answers | 40 | config/firm_answers.json, filled in as found with source "Firm standard" |
| surveyor's site visit notes | 27 | a notes box on the pack page (dictate with the phone keyboard), read by the next research |
| earlier jobs for the same client | 25 | the client's other jobs on the master, plus earlier packs' ticked answers, given to research |
| site photos | 10 | not in this change |

That leaves 82 questions that always need a person: 54 are fees, values or opinions, which are never drafted, and 28
are facts only staff know.

## Rules (unchanged)

- Every agent answer is a suggestion that staff tick. A [check] is added when the source is unsure.
- Fees, values and opinions are never filled in (judgement questions, and the NEVER regex).
- Nothing sends email. The client form link is copied to the clipboard, the same as Banks-E-Sign links.
- Paid sources are not used. EPC and Companies House need free keys (EPC_API_KEY, COMPANIES_HOUSE_KEY). Without a
  key, those topics fail with "no key set", and the question goes to a person.
- Public lookups have timeouts, cache their results and never block the run. A topic that fails goes in "tried".

## New get sources (register/pack_needs.py)

- `{"from": "public", "topic": T}` adds these topics: designations, land, surface_water, parcels, amenities, epc,
  schemes, companies.
- `{"from": "firm"}`: config/firm_answers.json holds the answer.
- `{"from": "past_jobs"}`: the client's earlier jobs and packs.
- `{"from": "visit_notes"}`: the surveyor's site visit notes on the pack.
- `{"from": "client_form"}`: the client form. Any who:client question without judgement is on the form, whether or
  not it lists this source.

## Pieces

1. Site layers (agents/facts/site_facts.py), with free endpoints, no key and cached results:
   - planning.data.gov.uk designations
   - Natural England land (ALC grade, NVZ, priority habitat, SSSI impact risk zones, ancient woodland)
   - EA surface water risk
   - RPA land parcels from the Defra Data Services Platform (best effort)
   - OSM Overpass amenities
   - EPC, which needs a key
2. GOV.UK scheme pages and Companies House (agents/facts/scheme_pages.py, config/scheme_pages.json).
3. Firm answers and past jobs (config/firm_answers.json, register/pack_sources.py).
4. Client form and visit notes:
   - desk/sign serves the public form.
   - The desk Worker makes the link and merges client answers into pack_state.
   - pack.js adds the copy-link button, the visit notes box and the "From the client form" tag.
5. Wiring:
   - pack_research uses 1 to 4.
   - pack_plan writes "tried" notes for the new sources.
   - The templates gain the new get entries.

## Results (15 Dec 2026)

- The agent now tries 449 of 544 questions, up from 386. 46 are person-only and 54 are judgement questions, which are never drafted.
- Measured on 8 real jobs, with Claude's replies stood in by agents (the CLI was not logged in locally): 123 of 255 non-judgement questions filled (48%): 53 found and 70 to check. The baseline was 30 (12%), from the master and firm answers only. The client form, visit notes and photos add more once staff use them.
- Public records are looked up at the site, not the client's home: the site postcode comes from the job's name, or from postcodes named as the site in its documents and emails. Letterhead, agency and RPA postcodes are ignored (config/not_site_postcodes.json). All 8 jobs pick the right site.
- A site-address answer taken from the client's address on the master is marked [check].
- Research notes go to staff only (q.note), never to the client form. The client form gets a starting answer only from the master, firm standard answers or an earlier client form.
- One bad pack no longer stops the night's research. A photo read that fails for the night is retried the next night; a permanent failure is not.
- The SSL fallback only trusts an intermediate certificate that is checked against a certifi root.
