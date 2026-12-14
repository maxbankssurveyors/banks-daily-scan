# council_register: planning history from council registers

Answers "what has been applied for and decided on this site, and with what conditions?" from the council's own Idox Public Access register. Preston and Ribble Valley do not run Idox, so for those two the tool reads the council's published weekly lists instead (see "Weekly-list councils" below). It lists applications with reference, proposal, decision, decision date, and received and validated dates. It can filter them to before a cutoff date. It can also open the documents list, download the decision notice and pull out the numbered conditions or refusal reasons.

Why it exists: blind tests missed three things a surveyor checks first. They missed a permission in principle that was already granted. They missed conditions that block Class Q (agricultural-only use, and removal of permitted development rights). They missed the planning history of the holding.

## Usage

Run from the `emailsync` folder. Output is JSON on stdout. Add `--out FILE` to save it too. Put client material only under `output/blindtests/`, which git ignores.

```
python -m agents.facts.council_register councils [--probe]          # list councils; --probe tests each search form live
python -m agents.facts.council_register which "ZZ9 9ZZ"             # postcode -> council (postcodes.io)
python -m agents.facts.council_register search wyre "ZZ9 9ZZ" --cutoff 2025-01-06 --details 25 --conditions --save-dir output/blindtests/<case>/register
python -m agents.facts.council_register app west_lancashire --ref YYYY/NNNN/FUL [--cutoff ...] [--no-conditions]
python -m agents.facts.council_register app lancaster --keyval <Idox keyVal>
python -m agents.facts.council_register fallback --postcode "ZZ9 9ZZ" [--cutoff ...]   # planning.data.gov.uk
python -m agents.facts.council_register search ribble_valley "ZZ9 9ZZ" [--weeks 26] [--radius 150] [--en E N] [--cutoff ...]
python -m agents.facts.council_register search preston "Testfarm Nowhere Lane" [--cutoff ...]
python -m agents.facts.council_register app ribble_valley --ref 3/YYYY/NNNN
```

- `search` takes an address, postcode, keyword or reference. This is the Idox "simple search" box.
- `--details N` opens the first N results to get the decision, decision date and application type. The results list shows only the status. Use `0` for the list only.
- `--conditions` downloads the decision notice for each decided application, except withdrawn ones.
- `--save-dir` keeps the notice PDFs.
- `--max` limits how many results are listed (default 200).
- The exit code is 0 when the status is `ok` and 2 otherwise.

Council keys: `wyre`, `fylde`, `preston`, `ribble_valley`, `lancaster`, `chorley`, `south_ribble`, `west_lancashire`, `blackburn`, `blackpool`, `craven`. Aliases include `west lancs`, `north_yorkshire` and `Ribble Valley`.

From Python:

```python
from agents.facts import council_register as CR
res = CR.search("wyre", "ZZ9 9ZZ", cutoff="2025-01-06", details=25, conditions=True)
one = CR.application("lancaster", ref="YY/NNNNN/FUL")
# pure (no network): parse_search_results, parse_summary, parse_documents, pick_decision_notices,
#                    extract_conditions, flags, apply_cutoff, as_facts, merge_ocr_lines, parse_pdata_entities
```

## Output

Every value is `{"value", "source" (page or PDF URL), "retrieved" (UTC time)}`. A `search` returns:

- `status`: `ok`, `not_found` (with `reason`) or `unavailable` (with `reason`, `detail` and a `fallback` list). The tool never guesses.
- `table`: one compact row per application. It holds ref, received date, decision, decision date, type, proposal, flags, notice status, number of conditions and `pd_risk_conditions`.
- `applications`: the full records with sources. A record can include `decision_notice`, which holds the notice URL, the document date and type, `conditions` (`kind` is `conditions`, `refusal_reasons`, `notes` or `none`, plus `items[]` with number, text, reason and `pd_risk`), `ocr` and `saved_to`.
- Counts: `total_on_register`, `listed`, `opened_for_details` and `dropped_after_cutoff`. A warning appears when results or details were capped.

Flags are derived from the reference suffix, the proposal, the application type and the decision:

- `permission_in_principle`
- `technical_details_consent`
- `certificate_of_lawfulness`
- `prior_approval`
- `class_q`
- `refused`
- `withdrawn`
- `approved`
- `appeal`

A TDC that says "further to permission in principle" is not flagged as a PIP.

`pd_risk` marks conditions that can block permitted development (Class Q, Part 6). It covers these:

- GPDO or "notwithstanding" wording
- agricultural use only
- removal when no longer needed
- occupancy, holiday or personal ties
- "no further extensions/buildings shall be erected"

It is a pointer only. The surveyor reads the condition.

Cutoff (blind tests): applications received on or after the cutoff are dropped. Decisions dated on or after the cutoff are hidden, and the status shows "undecided at cutoff". Documents dated on or after the cutoff are ignored. Applications with no received date carry a `cutoff_note`.

## Sources

- Council Idox Public Access registers. These are public, read-only and free. The tool fetches the simple search form, keeps the session cookie (JSESSIONID) and reposts the form's hidden fields (including the CSRF token). It then reads the summary, details and documents tabs.
- Decision notice PDFs are read with PyMuPDF. Scanned notices with no text layer are read by the Windows built-in OCR engine (`Windows.Media.Ocr`, free and local), and the output then carries an `ocr` note. Check OCR wording and numbers against the PDF.
- postcodes.io (free) maps a postcode to a council.
- planning.data.gov.uk (free, OGL) is the `fallback`. The `planning-application` dataset held **0 records nationally** when checked on 11 Dec 2026. The `article-4-direction-area` dataset is queried at the point, because an Article 4 direction removes PD rights. Coverage is partial, so `not_found` is not proof that no direction exists.

## Council status (live, 11 Dec 2026)

| Council | System | State | Notes |
|---|---|---|---|
| Wyre | Idox | **works** | Search, details, documents, notices and conditions all work. Tested on two real blind-test sites (postcode search with cutoff, and by reference). A 1988 scanned notice was read by OCR (8 conditions). |
| West Lancashire | Idox | **works** | A postcode search with cutoff gave 21 applications, all opened. It found a PIP granted with its notes, a TDC with 10 conditions, refusals with reasons, prior notifications, an LDC and NMAs. Most NMA notices have no numbered list, so they return `not_found`. |
| Lancaster | Idox | **works, rate-limited** | Returns HTTP 429 after a burst. The tool backs off and slows down, but keep `--details` at 10 or less. Tested on a public building: conditions were extracted from 3 notices. |
| Craven (North Yorkshire) | Idox | **partial** | Search and the first ~4 detail and notice fetches work. After that it rate-limits hard (429), and later rows show status only with a `detail_error`. Run again later, or use `app --ref` for the ones that matter. Refs start `CRA`. |
| Chorley / South Ribble | Idox (shared) | **works** | Back up on 11 Dec 2026 (it was 503 earlier). A public-address search with `--details 2 --conditions` returned decisions and conditions. The register is shared: `chorley` and `south_ribble` give the same results, covering both councils. Refs starting 07/ are South Ribble. |
| Blackpool | Idox | **works** (new) | idoxpa.blackpool.gov.uk. A public-address search returned 30 results, with details and notices opened. Refs look like `YY/NNNN`. |
| Ribble Valley | own portal + weekly PDF lists | **partial** (new) | The portal (webportal.ribblevalley.gov.uk) times out on connect. The tool reads the weekly **registered** and **decided** PDF lists instead, published from 5 July 2024 (about 124 of each). It gets ref, proposal, type, parish, address, officer, valid date, decision, decision date and grid reference. Sites are matched by text and by **distance** from the postcode or `--en` (grid references in the lists). All 95 lists read so far parsed with 0 errors (1,734 records). 7 grid references were malformed in the source, so they are left out with a `grid_note`. Conditions are **unavailable** because the notices are only on the portal. History before July 2024 is not covered. |
| Preston | own ASP.NET system | **partial** (new) | Search and every application page sit behind an image CAPTCHA, and the tool never bypasses it. Even links published on the weekly lists redirect to it. The tool reads the published HTML weekly lists: the last ~12 weeks (Sep to Dec 2026 when tested), received applications only. It gets ref, ward, address, proposal, officer and valid date. It does not get decisions or conditions. Tested live: an address search found 4 matches. For anything older, a person must search by hand. |
| Fylde | Idox | **unavailable** | pa.fylde.gov.uk resets the connection (re-checked 11 Dec 2026). Fallback: new.fylde.gov.uk planning pages, then ask the council. |
| Blackburn with Darwen | Idox | **unavailable** | Shows a maintenance page (re-checked 11 Dec 2026). Fallback: online.blackburn.gov.uk planning search. |

Run `councils --probe` to re-check. It does one simple search per council.

## Weekly-list councils (Preston, Ribble Valley)

- `search` reads the newest `--weeks` lists (default 26; `0` means all). Ribble Valley has a registered list and a decided list for each week. The PDFs are cached under `output/cache/council_lists/`.
- Matching: a postcode or reference matches the text, and every word of an address query must appear in the address or proposal. For Ribble Valley, a postcode query or `--en` also matches any application whose list grid reference is within `--radius` metres (default 150). `distance_m` is shown.
- A registered row and a decided row for the same ref are merged. `status` is `decided`, or `registered (no decision in the lists read)`.
- Cutoff: lists that wholly postdate the cutoff are skipped, and the normal cutoff rules apply (valid date standing in for received date).
- `app --ref` reads every list from the ref's year onwards.
- The output carries `coverage`, which gives the lists read and the earliest and latest list dates, plus a note that history before the earliest list is not covered. `not_found` is not proof that there is no history.
- `--conditions` adds `decision_notice: unavailable / notice_not_reachable` with the reason. The tool never guesses conditions.

## Limits

- The simple search matches the register's own address text. A farm may be listed under a different name, a neighbour's address or a field description. Search by postcode first, then by farm name and road, and by any reference found in the documents. A `not_found` result means "not found by this query", not "no history".
- "Too many results" returns `unavailable` / `too_many_results`. Narrow the query.
- Only numbered items that run 1, 2, 3 inside a conditions, refusal or notes section are returned. Nothing is paraphrased or guessed. Unnumbered notices return `not_found` / `no_numbered_conditions`, and someone must read the PDF.
- A PIP grant carries "notes", not conditions. Its conditions come with the technical details consent.
- Old applications (before about 2000) often have no documents online. Where documents exist they may be scanned, which means OCR, so check them.
- The tool never bypasses a CAPTCHA or bot check. These return `unavailable` / `bot_check` or `captcha`.
- Appeals are only flagged from the Idox appeal fields. Check the Planning Inspectorate's appeals casework portal by hand.

## Fallback order when a register fails

1. Run again later. 429 and 503 errors are often short-lived. For key applications, use `app --ref`.
2. Use the Idox weekly or monthly lists on the same portal (`search.do?action=weeklyList`) or the council's published weekly lists.
3. Run `fallback --postcode` to check planning.data.gov.uk for Article 4 directions and any application points.
4. Ask the client for decision notices they hold, or ask the council for a planning history search. Mark the facts `[check]` until then.

## Tests

- Unit tests: `python tests/test_facts_council_register.py` (Idox) and `python tests/test_facts_council_lists.py` (weekly lists). These use invented data and a faked HTTP session.
- Live outputs from blind-test sites are only in `output/blindtests/_facts/council_register/`, which is git-ignored.
