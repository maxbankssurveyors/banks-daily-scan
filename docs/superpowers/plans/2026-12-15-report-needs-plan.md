# Report needs plan: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every report pack lists all the facts its kit needs, says honestly which the agent gets itself and which a person must answer, and only shows on the Reports page once that plan is worked out for the job.

**Architecture:** Pack templates gain `who`, `get` and `judgement` per question (Task 1 schema, Task 2 content for 17 kits). Research records what it tried; a new plan step sets each question's `status` and `tried` (Task 3). Publish holds unplanned packs under BoardDate `_planning` (Task 4). The board groups questions as Found / Office and surveyor / Client (Task 5). Triggers for the 4 missing kits (Task 6). A generated capability report (Task 7).

**Tech Stack:** Python 3 (register/, tests are plain scripts printing PASS/FAIL), Cloudflare Worker JS (desk/worker), vanilla JS page (desk/public).

**Spec:** `docs/superpowers/specs/2026-12-15-report-needs-plan-design.md`

## Global Constraints

- Nothing touches email, SharePoint files or Monday. Client questions stay "copy to clipboard".
- Fees, prices, values, rents, compensation and opinions are never Found: `judgement: true`, no `get`.
- A `get` source is allowed only if code reads it: master keys = `register/report_packs.py` `PREFILL` keys; public topics = `agents/facts/site_facts.py` `READERS` names plus `admin`; `evidence`; `documents`.
- Staff-written state (Notes JSON) is never written by the run.
- Old packs (questions with only `group`) must still render and work.
- No git commits unless Maxwell asks.
- Tests: `python tests/<file>.py` exits 0 and prints no `FAIL`; Worker: `node desk/worker/test.mjs`.

## Review Focus

- A job with no postcode: public sources give tried reason "no site postcode or address on the master", pack still plans and shows.
- Research cannot run (Claude Code missing, no evidence on this machine): packs with only master/judgement/person needs still show; others stay `_planning` and the run logs a count. Test in Task 4.
- A pack staff already started must never drop to `_planning` when its fingerprint changes. Test in Task 4.
- Old pack JSON without `status` renders by `group` as before. Test in Task 5 (DOM-free helper).
- A kit question mentioning fee/price/value/rent/compensation with a `get` fails validation. Test in Task 1.

---

### Task 1: Template schema and validator

**Files:**
- Create: `register/pack_needs.py`
- Test: `tests/test_pack_needs.py`

**Interfaces:**
- Produces:
  - `PUBLIC_TOPICS: set[str]` = `{"admin","flood","coal","prow","road_class","road_distance","mod","register","article4"}`
  - `WHO = ("office","surveyor","client")`
  - `validate(tpl: dict) -> list[str]` - problems in plain words, empty if fine
  - `start_status(q: dict) -> str` - `"judgement"` if `q.get("judgement")`, `"agent"` if `q.get("get")` (or legacy `prefill`), else `q["who"]` (legacy: `group`, with `agent` -> `office`)
  - `derived_group(q: dict) -> str` - `"agent"` if `start_status` is agent, `"office"` for office/surveyor/judgement, `"client"` for client

- [ ] **Step 1: Write failing tests** `test_validate_ok`, `test_unknown_master_key`, `test_unknown_public_topic`, `test_judgement_with_get`, `test_fee_words_with_get` (q "Fee for the work" with `get` -> problem containing "fee"), `test_missing_who`, `test_duplicate_id`, `test_start_status_legacy` (`{"group":"agent","prefill":"client.name"}` -> agent; `{"group":"office"}` -> office).
- [ ] **Step 2: Run** `python tests/test_pack_needs.py` - FAIL (module missing).
- [ ] **Step 3: Implement** `register/pack_needs.py`. Master keys come from `register.report_packs.PREFILL`. Fee words regex: `\b(fee|price|value|valuation figure|rent|compensation|opinion)\b`, case-insensitive, on `q`.
- [ ] **Step 4: Run** - all PASS.

### Task 2: All 17 templates from their kits

**Files:**
- Modify: `config/report_packs/*.json` (17 files; create none, the 17 exist)
- Test: `tests/test_pack_templates.py`

**Interfaces:**
- Consumes: `validate`, `start_status` from Task 1.
- Produces: every question has `id`, `q`, `who`, and `get` (list, may be empty) or `judgement: true`; optional `when`, `prefill` (kept for master prefill), `kit_ref` (facts.md row name or questions.md number, e.g. `"C3"`, `"S7"`, `"facts: Flood zone"`). `photos` unchanged.

Source per kit: `agents/kits/<type>/facts.md` (one need per fact row; "Who answers" column -> `who`; Drafter -> agent `get`), `questions.md` (client and surveyor questions not already covered by a fact row), `coverage.md` (sections marked surveyor judgement -> `judgement`). `get` uses only allowed sources; a fact whose only source is unreachable (EPC register, HMLR, MAGIC, NHLE, etc.) gets `get: []` and `who` from the kit, and its `q` ends with nothing extra. Keep existing question ids where the meaning is the same, so staff answers on live packs survive.

- [ ] **Step 1: Write failing test** `tests/test_pack_templates.py`: for each `agents/kits/*` except `_policy`, a template exists with that `type`; `validate` returns `[]`; at least one question per `who` value the kit's facts.md "Who answers" column uses; question count >= number of facts.md table rows minus rows whose "Who answers" is "Drafter" and that have no source the code reaches (allow these to be merged); every old question id from git HEAD's template is still present or listed in a `retired` array in the template.
- [ ] **Step 2: Run** - FAIL.
- [ ] **Step 3: Rewrite the 17 templates** (parallel: 4 workers, about 4 kits each, each worker owns only its files).
- [ ] **Step 4: Run** `python tests/test_pack_templates.py` and `python tests/test_report_packs.py` - all PASS.

### Task 3: Research records what it tried; plan step sets status

**Files:**
- Modify: `register/pack_research.py` (record tries), `register/report_packs.py` (`build_pack` carries `who`, `get`, `judgement`, derived `group`)
- Create: `register/pack_plan.py`
- Test: `tests/test_pack_plan.py`, update `tests/test_pack_research.py`

**Interfaces:**
- Consumes: `start_status`, `derived_group` (Task 1).
- Produces:
  - research dict gains `tried = {"evidence": bool, "documents": [names read], "public": {"located": bool, "failed": {topic_name: reason}}}` where topic_name is a `PUBLIC_TOPICS` name (map site_facts failed `topic` titles to reader names via `READERS`).
  - `plan(pack: dict, researched: bool) -> dict` in `register/pack_plan.py`: sets each question's `status` (`found`/`check`/`ask`) and, for `ask`, `tried: list[str]`; sets `pack["plan"] = {"at", "found", "check", "ask": {"office","surveyor","client"}, "done"}`. `done` = `researched` or no question has a `get` source other than `master`. Returns the pack.
  - Tried reasons (exact copy): master -> "not on the master spreadsheet"; evidence -> "not in the job's emails, files or notes"; documents -> "not in the documents read: <names>" or "no matching documents in the job folder"; public -> "<reason from public records>" or "no site postcode or address on the master"; empty `get` -> "only a person can answer this"; judgement -> "for the surveyor to decide".
  - Status: answer without "[check]" -> found; answer starting "[check]" -> check; no answer -> ask. Judgement questions are always ask (who surveyor).

- [ ] **Step 1: Write failing tests** `test_found_from_master`, `test_check_from_unsure_research`, `test_ask_lists_tried_sources` (get evidence + public flood, research tried with flood failed "service down" -> tried contains "not in the job's emails, files or notes" and "service down"), `test_no_postcode_reason`, `test_judgement_always_ask`, `test_plan_counts`, `test_done_without_research_when_only_master`, `test_build_pack_carries_who_get`.
- [ ] **Step 2: Run** `python tests/test_pack_plan.py` - FAIL.
- [ ] **Step 3: Implement** research tries (in `one()` record evidence present, docs read names, site located/failed) and `pack_plan.plan`. Research skips questions with empty `get` (send only questions with a non-master `get`, plus legacy `group == "agent"`).
- [ ] **Step 4: Run** `python tests/test_pack_plan.py`, `python tests/test_pack_research.py`, `python tests/test_report_packs.py` - PASS.

### Task 4: Publish gate and Worker count

**Files:**
- Modify: `register/report_packs.py` (`publish`), `register/tasks.py` (call `pack_plan.plan` between research and publish), `desk/worker/src/index.js` (`readReports` returns `planning: <count>`)
- Test: `tests/test_report_packs.py`, `desk/worker/test.mjs`

**Interfaces:**
- Consumes: `plan()` (Task 3); research returns ids it researched or reused this run: change `research(...)` to return `set[str]` of pack ids whose research is current (was `int`); `tasks.py` logs `len()`.
- Produces: `PLANNING = "_planning"`; `publish` writes `_reports` when `p["plan"]["done"]` or the item was started (Notes), else `_planning`. `GET /api/reports` -> `{reports: [...], planning: N}`.

- [ ] **Step 1: Write failing tests** in `tests/test_report_packs.py`: `planned pack goes to _reports`, `unplanned pack goes to _planning`, `started pack stays on _reports when unplanned`, `log counts planning`. In `desk/worker/test.mjs`: `/api/reports counts packs being planned` (one `_planning` item -> `planning === 1`, not in `reports`).
- [ ] **Step 2: Run** both - FAIL.
- [ ] **Step 3: Implement.** Removal loop also treats `_planning` items not wanted as gone (BoardDate "").
- [ ] **Step 4: Run** `python tests/test_report_packs.py`, `node desk/worker/test.mjs` - PASS.

### Task 5: Pack page in three blocks

**Files:**
- Modify: `desk/public/pack.js`, `desk/public/board.js` (Reports list shows "N more reports being prepared" from `planning`), `desk/public/board.css` (tried line style), `desk/public/demo-board.json` (one demo pack with statuses and tried lines)
- Test: `desk/test_pack_groups.mjs` (new, node, imports a pure helper)

**Interfaces:**
- Produces: `export function blockOf(q)` in `pack.js` -> `"found"` | `"people"` | `"client"`: `status` found/check -> found; status ask -> client if `who === "client"` else people; no `status` -> legacy `group` (`agent` -> found, `office` -> people, `client` -> client). `export function planSummary(t)` -> `"The agent found X of N. Y for the office or surveyor, Z for the client."`

Block titles (exact copy): "Found by the agent: check and tick"; "For the office and surveyor: fill in what you know"; "For the client: ask them". Ask rows show `Tried: <tried joined with "; ">` under the source line. Surveyor rows show "Surveyor" tag; judgement rows show "Surveyor to decide".

- [ ] **Step 1: Write failing test** `desk/test_pack_groups.mjs`: `blockOf` for the 6 cases above; `planSummary` on a pack with 3 found, 1 check, 2 people, 1 client -> "The agent found 4 of 7. 2 for the office or surveyor, 1 for the client."
- [ ] **Step 2: Run** `node desk/test_pack_groups.mjs` - FAIL.
- [ ] **Step 3: Implement** (helpers must not touch `document` at import time).
- [ ] **Step 4: Run** test - PASS. Open the demo board in the browser preview; check the demo pack shows three blocks, the summary line and tried lines.

### Task 6: Triggers for the 4 missing kits

**Files:**
- Modify: `config/report_triggers.csv`
- Test: `tests/test_report_packs.py`

Rows for `accountants_letter`, `form_of_appointment`, `terms_of_business`, `rle1_answers`. Service and stage regexes from the master's real values: read `config/` stage lists and kit `playbook.md` "When it drafts" for each.

- [ ] **Step 1: Write failing test** `every kit has a trigger`: each `agents/kits/*` (not `_policy`) type appears in `load_triggers()`.
- [ ] **Step 2: Run** - FAIL.
- [ ] **Step 3: Add the 4 rows** with `done_files` patterns.
- [ ] **Step 4: Run** - PASS.

### Task 7: Capability report

**Files:**
- Create: `tools/report_needs_report.py`, `docs/report-needs.md` (generated)
- Test: `tests/test_report_needs_report.py`

**Interfaces:**
- Consumes: templates, `start_status` (Task 1).
- Produces: `render(templates: dict, kits_dir: Path) -> str` markdown. Per kit: total needs; counts agent / office / surveyor / client / judgement; sources named in the kit's facts.md "Source" column that match no allowed source (list of distinct names, from a fixed regex list: EPC, HMLR/Land Registry, MAGIC, NHLE/Historic England, Rightmove, VOA, OS MasterMap, Companies House, RPA Land Viewer). Top table: kit, agent %, asks.

- [ ] **Step 1: Write failing test**: render on a 2-question fake template gives a row "| demo | 2 | 1 | 1 | 0 | 0 | 0 |" and lists "EPC register" for a fake facts.md naming it.
- [ ] **Step 2: Run** - FAIL.
- [ ] **Step 3: Implement**; run `python tools/report_needs_report.py` to write `docs/report-needs.md`.
- [ ] **Step 4: Run** test - PASS.

### Final check

- [ ] Run every touched test: `python tests/test_pack_needs.py`, `tests/test_pack_templates.py`, `tests/test_pack_plan.py`, `tests/test_pack_research.py`, `tests/test_report_packs.py`, `tests/test_report_needs_report.py`, `node desk/worker/test.mjs`, `node desk/test_pack_groups.mjs`.
- [ ] Whole-change review by a fresh reviewer.
