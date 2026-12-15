# Report needs plan: design

15 December 2026. Approved by Maxwell in conversation the same day.

## Intent

Before a report pack appears on the Job board's Reports page, the system works out, for that job, every fact the
drafter needs and splits it into:

- **Found**: the agent got it itself, with the source (or found it but is unsure: "check").
- **Ask**: a person must supply it, and who: office, surveyor or client. Each Ask says what the agent tried and why
  that did not answer it.

Only then does the pack show, with the client questions ready to ask. Maxwell wants staff to see exactly what is
missing and to trust that the agent has already done everything it can.

## Goals

- All 17 kits (`agents/kits/*`, not `_policy`) have a pack template and a stage trigger, so each can reach the page.
- Each template lists every need from its kit (`facts.md` + `questions.md`), not a hand-picked 30.
- Each need says honestly whether the agent can get it, and from which source the code actually reads.
- A per-job plan runs before the pack is shown; packs still being planned stay off the page.
- The pack page groups needs as Found / Office and surveyor / Client, with "tried" notes on every Ask.
- A plain capability report (`docs/report-needs.md`): per kit, how many needs the agent gets itself, how many it
  asks, and the sources the kits name that no code reaches yet.

## Non-goals

- No sending of questions to clients. The client block stays "copy the questions" (never-affect-email rule).
- No new public-data readers. Sources the code cannot reach are listed as gaps, not built.
- No change to the Draft report button rule, the drafter itself, or the pack storage format staff write (Notes JSON).

## Anti-goals

- Claiming the agent can get a fact from a source no code reads. That would make Found look complete when it is not.
- Hiding packs for good because planning broke. A pack whose planning fails stays visible as "being planned" in a
  count, and the run log says why.
- Fees, values, rents, compensation or opinions ever marked Found.

## Approaches considered

1. **Extend the existing pack templates and research step (picked).** Each template question gains `get` (the sources
   the agent tries) and `who` (who answers if those fail). The existing research step fills answers; a new plan step
   sets each question's status and tried notes; publish holds back unplanned packs. Reuses the board, the List
   storage, research and tests. Smallest change.
2. A separate needs file per kit plus a separate planner service. Cleaner split but duplicates question ids and
   storage between two files, and the board would read two shapes.
3. Let Claude decide per job what it can get. Flexible but not honest by construction: it would claim sources it
   cannot reach, and the plan would change run to run.

## Design

### Template (config/report_packs/<type>.json)

Each question keeps `id`, `q`, `when`, `prefill`, and gains:

- `who`: `office` | `surveyor` | `client` - who answers when the agent cannot.
- `get`: list of sources the agent tries, each one of:
  - `{"from": "master", "key": "<PREFILL key>"}`
  - `{"from": "evidence"}` - the job digest: emails, files, attachments, Monday notes, calls
  - `{"from": "documents", "words": "<file name words>"}` - key documents read by research
  - `{"from": "public", "topic": "<site_facts reader topic>"}` - only topics `agents/facts/site_facts.py` runs
- `judgement: true` for surveyor-only facts (fees, values, opinions, structural calls). These never get `get`.
- `group` stays for old packs; new packs derive it (`agent` if `get` is not empty, else `who`).

`get` empty means Ask from the start. No cap on the number of questions; photos unchanged.

### Plan step (register/pack_plan.py)

Runs after prefill and research, before publish. For each question:

- `status = "found"`: answer from master or a sure research answer.
- `status = "check"`: research answer marked not sure.
- `status = "ask"`: no answer. `tried` lists each `get` source with the reason it gave nothing (no postcode, no
  documents on file, public record failed, evidence did not say). Empty `get` -> tried says "only a person can
  answer this".

Pack gets `plan = {at, fp, found, check, ask: {office, surveyor, client}, done: true}`. `done` is true once research
has run on the pack's current fingerprint, or the pack has no `evidence`/`documents`/`public` sources to try.

### Publish gate

`publish` writes planned packs with BoardDate `_reports` (on the page). Unplanned packs get BoardDate `_planning`
(off the page; the Worker counts them so the page says "N more reports being prepared"). A pack staff have started
never moves back to `_planning`.

### Board pack page (desk/public/pack.js)

Questions tab shows three blocks, using `status`/`who` when present and falling back to `group` for old packs:

1. "Found by the agent: check and tick" - found and check, each with its source.
2. "For the office and surveyor" - ask with who office or surveyor; shows the tried line.
3. "For the client: ask them" - ask with who client; keeps "Copy the questions to ask".

A summary line above: "The agent found 18 of 30. 7 for the office or surveyor, 5 for the client."

### Triggers (config/report_triggers.csv)

Add rows for accountants_letter, form_of_appointment, terms_of_business, rle1_answers from the master's real
service and stage names.

### Capability report (docs/report-needs.md)

Generated by a script from the templates: per kit, counts by status-at-start (agent can try / ask office / surveyor /
client / judgement) and the list of sources the kits' facts.md name that no reader covers.

## Left to the builder

- Exact mapping of each facts.md row to `get` sources and `who`.
- Exact `tried` reason wording.
- Worker change for the `_planning` count.
