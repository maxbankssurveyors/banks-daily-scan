# One next step per job, and fuller job research: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every place that shows a job's next step shows the same one. More of each job's mail, files and Monday updates reach the job and the AI card.

**Architecture:** A pure resolver, `shared/next_step.py`, decides each job's step from the Jobs row, the Job cards row and the Rules chain. The board, the Context File PDF, the briefs and the run report all call it, so they cannot drift. The resolver is called in-process, not by reading a stored field, because the PDF is rendered before the board run. The board run also writes the result to two grey Jobs columns for people and the desk. Part B widens mail linking and the digest's filters, and adds a daily "Missed" tab.

**Tech Stack:** Python 3, openpyxl, pytest. Desk: JS (Cloudflare worker).

**Spec:** `docs/superpowers/specs/2026-12-18-next-step-and-coverage-design.md`

## Global Constraints
- Public repo. No client data, real names, real numbers or settings in code, tests or commits. Fixtures use fictional data (phones 07700 900xxx, refs like C900-1).
- Mail access stays read only. Unmatched-mail attachment text: last 90 days only, skipping junk and auto-replies.
- Next steps name a role (surveyor, admin), never a person. Each must be provable by the scan.
- No "finish/check the draft" step anywhere. Use "Send {who} an email about {what} because {why}".
- Only the Registrar run (`daily.yml`) writes the master. The mid-day `board.yml` run writes nothing to the master.
- Low-confidence links to Dormant or Complete jobs never change Job status, Days since activity or task timing.
- The board must never stop the scan. Every new step fails soft and is logged.
- Run tests with `python -m pytest tests -q`. All must pass before each commit.

## Review Focus
1. **A job with a card but no evidence date** ("Last evidence update" blank). Expect: the card counts as fresh only if Last deep check is set and Confidence is not low. Never crash. Test in Task 1.
2. **Board state saved under old ids** (`job|kind|source`) on the first run after deploy. Expect: done and snooze carry over to the new id. Nothing comes back. Test in Task 2.
3. **Draft wording with no "to/for {who}"** ("Send the draft", "Check Drafts folder"). Expect: never shown as is. The card is rejected, or the step falls back to the Rules chain. Test in Task 1 and Task 3.
4. **A ref that names a job not on the master** (typo C12-99, or a 3-digit job C5-123). Expect: no link, and it is listed on the Missed tab, not lost. Test in Task 8.
5. **A staff "Correct job ref" pointing at a ref that does not exist.** Expect: ignored, and flagged on the Missed tab. Test in Task 11.

---

## Part A: one next step

### Task 1: The resolver

**Files:**
- Create: `shared/next_step.py`
- Modify: `register/tasks.py`. Move `DUE_BY`, `date_words`, `card_action`, `DRAFT_TASK`, `no_draft`, `CARD_KINDS`, `card_kind`, `NEXT_KINDS`, `next_kind`, `SETUP_STEP`, `SIGNED_TERMS`, `rules_chain`, `reached` and `chain_step` into `shared/next_step.py`. Re-import them in `tasks.py` under the same names so existing callers and tests keep working.
- Test: `tests/test_next_step.py`

**Interfaces:**
- Produces: `resolve(job: dict, card: dict | None, chain: dict, today: date) -> dict` with keys `text` (str, already passed through `no_draft`, never a person's name), `kind` (str | None), `source` (`"staff" | "card" | "next" | "monday"`), `person` (str, suggested role or ""), `due` (date | None), `detail` (str, full text when over 72 characters).
- Produces: `card_fresh(job: dict, card: dict | None) -> bool`
- Produces: `is_draft_task(text: str) -> bool`
- Produces: `step_key(job_ref: str, kind: str, subject: str) -> str`, which returns `f"{job_ref}|{kind}|{subject_slug}"`.

Order inside `resolve`:
1. `card["Override: next action"]`
2. Jobs "Next action (specific)" if `card_fresh`
3. `chain_step(job["Next action"], ...)`
4. Jobs "Next action" as it is (Monday `jobcalc` text)

Empty at a level falls through. Text where `is_draft_task` is true after `no_draft` also falls through.

`card_fresh` is true when all of these hold:
- "Last deep check" is set;
- "Last deep check" is on or after Jobs "Last evidence update" (blank counts as old);
- card Confidence is not "low" and not "fallback".

It replaces the 14-day rule.

- [ ] **Step 1: Write failing tests** in `tests/test_next_step.py`:
  - `test_override_wins`: override "Phone the client about access" → `source == "staff"`.
  - `test_card_fresh_when_newer_than_evidence`: deep check 2026-12-10, evidence 2026-12-09 → `source == "card"`.
  - `test_card_stale_when_evidence_newer`: deep check 2026-12-01, evidence 2026-12-15 → `source == "next"`.
  - `test_card_blank_evidence_date`: evidence blank, deep check set, Confidence "high" → `source == "card"`.
  - `test_fallback_card_not_fresh`: Confidence "fallback" → `source == "next"`.
  - `test_low_confidence_not_fresh`.
  - `test_draft_wording_widened`: `is_draft_task` is true for "Send the draft", "Check the draft in Drafts", "Finish the drafted reply" and "Review draft email".
  - `test_draft_step_falls_through`: card step "Check the draft in Drafts" → `source == "next"`.
  - `test_no_person_name_in_text`: card step "1. Luke: Open the file (by 8 Dec 2026)" → `text == "Open the file"`, `due == date(2026, 12, 8)`.
- [ ] **Step 2:** Run `python -m pytest tests/test_next_step.py -q`. Expected: fail on import.
- [ ] **Step 3:** Implement as above. Widen draft detection with a second pattern, `\bdrafts?\b.*\b(email|reply|message|folder)\b|^(send|check|review|finish)\s+(the\s+)?draft\b`, used only by `is_draft_task`. `no_draft` keeps its rewrite.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: all pass, including `test_priority.py`. Update the `card_fresh` cases in `test_priority.py:213-219` to the evidence-date rule.
- [ ] **Step 5:** Commit: "Next step: one resolver for every consumer".

### Task 2: Board uses the resolver; stable task ids

**Files:**
- Modify: `register/tasks.py` (the `for j in jobs` loop near :458, and `add()` near :477)
- Modify: `shared/board_list.py` (`carry_over`, near :200)
- Test: `tests/test_priority.py`, `tests/test_board_list.py`

**Interfaces:**
- Consumes: `resolve`, `step_key` from Task 1.
- Produces: task `id` = `step_key(jr, kind, subject)`. Subject is:
  - the invoice number for bill tasks;
  - the party for court and chase tasks;
  - the chain stage text for `source == "next"`;
  - the slugged first 40 characters of the text for staff and card tasks.

  `t["source"]` stays as a field. It is no longer part of the id.
- Produces: `board_list.legacy_id(task_id: str) -> str | None`, mapping an old `job|kind|source` id to its `job|kind` prefix.

- [ ] **Step 1: Write failing tests:**
  - `test_id_stable_when_source_changes`: the same job resolved via card, then via next, with the same chain stage → same id.
  - `test_two_bills_two_ids`: two invoices on one job → two ids.
  - `test_carry_over_legacy_done`: an existing board row with id `C900-1|chase|card` marked done today, and today's task `C900-1|chase|the-council` → the task is skipped (stays done).
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Replace the override/card/next block with `r = resolve(j, cards.get(jr), chain, today)`. In `carry_over`, when `existing` has no row for `t["id"]`, look for a row whose id starts with `f"{job}|{kind}|"` and use its state once.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Board: tasks keep their id when the source changes".

### Task 3: Context File and Job cards use the resolver

**Files:**
- Modify: `cards/render.py` (`_next_step`, near :188; overview table near :486)
- Modify: `cards/to_register.py` (`fallback_cells`, near :113: set `"Confidence": "fallback"`)
- Modify: `cards/validate.py` (`check`: add a problem when `is_draft_task(step.action)` is true, or the action starts with a staff name from `config/staff.csv`)
- Modify: `cards/run_cards.py`: pass the Jobs row and the Rules chain to render.
- Test: `tests/test_cards.py`

**Interfaces:**
- Consumes: `resolve`, `is_draft_task`.
- `_next_step(row, job, chain, today) -> tuple | None`. When `resolve(...)["source"] == "card"`, keep the rich "Next steps (Context File)" parts (context, how, done when). Otherwise return `(r["text"], <source note>, "", [], "")`. The source note is "Set by staff on the master spreadsheet." for staff, and "From the job's standard steps." for next.

- [ ] **Step 1: Write failing tests:**
  - `test_pdf_step_matches_board_when_card_stale`: card older than the evidence → the PDF action equals `resolve(...)["text"]`, the chain step.
  - `test_validate_rejects_draft_step`.
  - `test_validate_rejects_named_person` (fictional staff file with "Alex").
  - `test_fallback_cells_confidence`: `fallback_cells(...)["Confidence"] == "fallback"`.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement. A rejected card goes through the existing retry/fallback path in `run_cards`.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Context File: same next step as the board".

### Task 4: Briefs, run report, master columns and desk

**Files:**
- Modify: `register/briefs.py` (:505-513): replace "Next step on the master" with the task's own `t["detail"] or t["task"]`. Leave the line out when it equals the title.
- Modify: `register/run_report.py` (:25, :152): use `resolve`.
- Modify: `register/tasks.py`: on the daily run only (`--write-master`, set in `daily.yml`, never in `board.yml`), write Jobs "Next step" and "Next step source". Add both to the grey script columns in `register/finalise_register.py` `SCRIPT_COLS`, so they are protected from staff edits and kept from run to run.
- Modify: `desk/public/board.js:82`, `desk/worker/src/index.js:980` and `desk/public/jobs.js:366`: read "Next step" instead of the card's raw "Next action".
- Test: `tests/test_briefs.py`, `tests/test_run_report.py`

- [ ] **Step 1: Write failing tests:**
  - `test_brief_step_matches_task`: a task whose source is next, with a card step that differs → the brief text does not contain the card step.
  - `test_run_report_uses_resolver`.
  - `test_board_run_does_not_write_master`: `tasks.main(["--publish"])` with a fake workbook leaves Jobs unchanged; with `--write-master` it sets "Next step".
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement. For the desk, check by hand with the desk's local dev script (see `desk/README` if present) that a job card shows "Next step".
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Briefs, run report and desk show the resolved next step".

### Task 5: One rule chain, and an end-to-end consistency test

**Files:**
- Create: `tools/gen_job_rules.py`. It writes `job_rules.json` from `register/rules.py`.
- Modify: `daily_scan.py` near :911. Drop the `next_action=` computation; keep `pay_action` only. `merge_progress` sets the rest, as it already overwrites it.
- Modify: `register/merge_progress.py`. When the master Rules tab has a staff edit in "Then next task", use it over `rules.py` for that step, so a staff edit reaches every consumer.
- Test: `tests/test_rules_sync.py`, `tests/test_next_step_consistency.py`

- [ ] **Step 1: Write failing tests:**
  - `test_job_rules_json_matches_rules_py`: the generated JSON equals the committed `job_rules.json`.
  - `test_rules_tab_edit_reaches_merge_progress`.
  - `test_same_step_everywhere`. For three fictional jobs (fresh card, stale card, override), these all agree:
    - the board task title (`tasks` output);
    - the PDF `_next_step()[0]`;
    - the brief line;
    - the run report step.
- [ ] **Step 2:** Run them. Expected: the rules tab test and the consistency test fail.
- [ ] **Step 3:** Implement. Run `python tools/gen_job_rules.py` and commit the regenerated JSON if it differs.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Rules: one chain; test that every screen shows the same step".

---

## Part B: fuller research

### Task 6: Record CC; the digest keeps matched mail

**Files:**
- Modify: `mail_layer.py` (`msg_rows` near :378): add `cc=";".join(m.get("cc") or [])`. Add the `cc` column wherever `messages_index` columns are listed.
- Modify: `cards/digest.py` `job_emails` (:178-189):
  - add CC to `addrs`;
  - keep a medium link even when no party address is on it, unless `NOISE` matches the sender;
  - remove the `("other", "client?")` exclusion from `party_emails` at :285.
- Modify: `daily_scan.py`. Older index files lack `cc`: treat it as blank.
- Test: `tests/test_cards.py`, `tests/test_scan_incremental.py`

- [ ] **Step 1: Write failing tests:**
  - `test_cc_written`;
  - `test_digest_keeps_medium_freemail_client` (sender `someone@example.com`, link medium by rule 3);
  - `test_digest_keeps_client_on_cc`;
  - `test_digest_drops_noise` (sender `noreply@...`).
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Mail: keep CC; card sees every matched email".

### Task 7: Learn client and contact addresses

**Files:**
- Modify: `daily_scan.py` (:379-386, :551-555)
- Test: `tests/test_scan_incremental.py`

**Interfaces:**
- Produces: `learned_contacts(msg_rows: list[dict]) -> dict[str, set[str]]`, mapping address to job refs. It covers external addresses that send in a conversation where another message is linked high to exactly one job.

- [ ] **Step 1: Write failing tests:**
  - `test_client_emails_from_master_clients_tab`: an address in the Clients tab "Email" column links by rule 3.
  - `test_learned_contact_from_high_thread`.
  - `test_learned_contact_ignores_own_domain`.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement. Merge into `client_emails` and `contact_job` before linking.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Mail: learn client and contact addresses".

### Task 8: Find refs before matching

**Files:**
- Modify: `mail_layer.py`:
  - `JOBREF_RX` (:139): job part `\d{1,3}`;
  - rule 1 (near :209): search the subject, the untrimmed body (before `trim_body`) and the attachment names;
  - keep `trim_body` for storage only.
- Modify: `daily_scan.py` (attachments near :696-788). For messages still unmatched, received in the last 90 days, not junk and not auto-reply, with attachments: read the attachment text (same file types and 15 MB cap) and look for job refs. A ref found on the master links at medium with rule `"1a attachment ref"`.
- Test: `tests/test_scan_incremental.py`, `tests/test_fixes.py`

- [ ] **Step 1: Write failing tests:**
  - `test_ref_in_forwarded_text`: the ref is only below a "From: … Sent:" block;
  - `test_ref_in_attachment_name`;
  - `test_three_digit_job_ref` (C900-123);
  - `test_unmatched_attachment_ref_links_medium`;
  - `test_attachment_older_than_90_days_not_read`;
  - `test_unknown_ref_not_linked` (Review Focus 4: it goes to the Missed rows in Task 13).
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Mail: find job refs in forwards and attachments".

### Task 9: Quieter jobs take mail at low confidence

**Files:**
- Modify: `mail_layer.py`. Rules 3 to 5 (near :153, :279) consider every job. A match to a job where `live()` is false is low confidence.
- Modify: `daily_scan.py` (near :900). When working out `last`, `days` and `status`, ignore low links to non-live jobs.
- Test: `tests/test_job_status.py`

- [ ] **Step 1: Write failing tests:**
  - `test_dormant_job_gets_low_link`;
  - `test_low_link_does_not_reopen_complete_job`: status stays Complete and days are unchanged.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Mail: quiet jobs get weak links without reopening".

### Task 10: The card sees document text and client-level Monday updates

**Files:**
- Modify: `cards/digest.py`:
  - load `facts.csv` and `grant_docs.csv` per job; add up to 5 "DOC" events of 800 characters each, newest first;
  - Monday updates with no job ref are added to every Active job of that client, marked "client-level", up to 6;
  - clip Monday text once, at 1,500 characters, and remove the 500-character clip at :353.
- Modify: `daily_scan.py:597`. Remove the second Monday clip; keep the 4,000-character fetch cap.
- Modify: `cards/prompt.md`. One line explaining DOC events and client-level updates.
- Test: `tests/test_cards.py`

- [ ] **Step 1: Write failing tests:**
  - `test_digest_includes_doc_text`;
  - `test_client_level_monday_update_on_active_job`;
  - `test_monday_clip_once`.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement. Keep the digest under the existing token budget: the 45-event cap stays and counts DOC events.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Cards: read document text and client-level Monday updates".

### Task 11: Staff email-link corrections stick

**Files:**
- Modify: `register/finalise_register.py`. At :232 the "Correct job ref" column is blanked on every rebuild. Read the live tab's answers first, the same way the calls answers are read at :331-358. Write them to `config/link_overrides.csv`, which stays in the SharePoint state (`message_id,job_ref,set_on`). Keep the answer in the tab.
- Modify: `mail_layer.py` `link_all`. An override sets the link at high, rule `"0 staff correction"`.
- Test: `tests/test_call_answers.py` (pattern), new `tests/test_link_overrides.py`

- [ ] **Step 1: Write failing tests:**
  - `test_correction_survives_rebuild`;
  - `test_correction_sets_link`;
  - `test_correction_to_unknown_ref_ignored_and_flagged` (Review Focus 5).
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement. `link_overrides.csv` must go through `state_sync.py`, never into git: add it to `.gitignore` and to the state file list.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Email links: staff corrections are kept".

### Task 12: Clear the card backlog

**Files:**
- Modify: `cards/run_cards.py` (:110, ordering near :133-159). Use `cards_ai_per_run` from settings (100). Order candidates by the oldest "Card updated" first, then by priority.
- Test: `tests/test_cards_incremental.py`

- [ ] **Step 1: Write failing test:** `test_deferred_oldest_first`. With 3 changed jobs and a cap of 2, the two with the oldest cards are done.
- [ ] **Step 2:** Run it. Expected: fail.
- [ ] **Step 3:** Implement. Also find why the last local log showed 40, not the setting. Fix it if a code default overrides the setting; if not, note the cause in the commit message.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Cards: oldest first, use the per-run setting".

### Task 13: Daily "Missed" tab

**Files:**
- Create: `register/missed.py`
- Modify: `register/finalise_register.py`: write a grey "Missed" tab, with key "Kind" + "Item".
- Modify: `cards/digest.py`: return `trimmed` counts per job (events dropped by the cap, emails cut).
- Test: `tests/test_missed.py`

**Interfaces:**
- Produces: `missed_rows(msg_rows, files, monday_updates, digests, unknown_refs) -> list[dict]` with keys `Kind`, `Item`, `Count`, `Role`, `Example date`. Kinds:
  - "Sender with no job" (top 50 by count, junk excluded);
  - "File with client ref, no job ref" (grouped by client folder);
  - "Monday update with no job" (grouped by board);
  - "Ref not on master";
  - "Staff correction not applied";
  - "Card trimmed".

- [ ] **Step 1: Write failing tests:** one per kind, using fictional rows.
- [ ] **Step 2:** Run them. Expected: fail.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `python -m pytest tests -q`. Expected: pass.
- [ ] **Step 5:** Commit: "Master: a daily Missed tab".

### Task 14: Docs and check run

**Files:**
- Modify: `AGENTS.md`. Add: the next step comes from `shared/next_step.py` only; `job_rules.json` is generated.
- Modify (website repo): `docs/agents/01-data-registrar.md` "Still to do": link this plan.

- [ ] **Step 1:** Run `python -m pytest tests -q`. Expected: all pass.
- [ ] **Step 2:** Do a dry run with `WRITE_TO_SHAREPOINT=no`, the same way `run_daily.bat` runs it. Then check:
  - the Missed tab is filled;
  - "Next step" on five jobs matches the board and the PDFs.
- [ ] **Step 3:** Commit: "Docs: next step and coverage".
