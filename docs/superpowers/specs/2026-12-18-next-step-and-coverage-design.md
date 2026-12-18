# One next step per job, and fuller job research

Date: 18 Dec 2026. Approved by Maxwell the same day.

## Why
Staff should be able to work from the Job board without checking Outlook first.
Today they can't:
- the same job shows different next steps on the board, the Context File, the master and the brief;
- the research behind each card misses mail, files and updates that belong to the job.

## Goals
1. Every place that shows a job's next step shows the same one, on the same day.
2. A task ticked done or snoozed stays that way until the job really moves on.
3. No task anywhere points at a drafted email.
4. More of each job's mail, files and Monday updates reach the job and the AI.
5. What still goes unmatched is visible each day, so leaks can be fixed.

## Non-goals
- No new data sources that touch email, beyond reading what is read today. Calendar and Teams are later, and only with Maxwell's OK.
- No change to the priority formula or the board layout.
- No change to who may write to the master: the Registrar only.

## Anti-goals (a failure even if it works)
- Wrong-job links. More matches are no good if staff start seeing other clients' mail on a job.
- A next step the scan can't see done, or one that names a person (see the rules below).
- A slower or failing morning run. The board must never stop the scan.

## Rules every next step must keep
- Says a role (surveyor, admin), never a person.
- Has a proof the run can read itself: a sent email, a file in the job folder, a third-party email, Xero.
- Never "finish/check the draft". It reads "Send {who} an email about {what} because {why}".

## Approaches considered
1. **One resolver, written once (picked).** One function decides each job's next step. The run writes it to one master field. Every consumer reads that field. Fixes the cause; touches many readers once.
2. **Patch each consumer.** Copy the board's order and checks into the PDF, brief and desk. Quicker, but the copies drift again.
3. **Board as the only truth.** Others link to the board. Breaks the Context File, which must stand alone in the job folder.

## Design

### Part A: one next step

**A1. The resolver.** New `shared/next_step.py`, `resolve(job) -> {text, role, proof, source, kind}`. Order:
1. Staff override on the Job cards tab.
2. The AI card's step, if the card was written after the job's latest evidence (email, file, call, Monday update) and Confidence is not low. Replaces the 14-day rule.
3. The rules chain step (`chain_step`, with its setup and signed-terms skips).
4. Monday `jobcalc` text, last resort only.

Fallback cards (`to_register.fallback_cells`) are marked as fallback, so they never count as a fresh AI card.

**A2. Decided once.** The resolver is a pure function. The board, Context File PDF, brief and run report all call it with the same inputs; the PDF is rendered before the board run, so it can't read a stored field. The daily run writes the result to the grey Jobs columns "Next step" and "Next step source" for people and the desk. No consumer picks its own.

**A3. Checked once.** The resolver applies the draft-email check and the role check. `cards/validate.py` refuses a card whose step breaks them, so the AI rewrites it. The draft regex also catches "send the draft" and "check Drafts".

**A4. One rule chain.** `rules.py` stays the source. `job_rules.json` is generated from it. A test fails if they differ. The duplicate `next_action` in `daily_scan.py:911` goes. Staff edits on the Rules tab "Then next task" go through `rules.py` (the Registrar reads them back), so they reach every consumer, not only the board.

**A5. Stable task ids.** Task id = job + kind, not job + kind + source. Done and snooze carry over when the source changes. A done task comes back only once its proof is seen missing on a new step.

**A6. Test.** For a set of fixture jobs, the board title, PDF next step, master field and brief line match.

### Part B: fuller research

**B1. Record CC** in `messages_index`, and count CC addresses as parties in the digest.

**B2. Learn addresses.** Client emails come from the master Clients tab as well as `clients.csv`. An address that replies in a thread already linked high gets added as a job contact.

**B3. Refs before matching.** Look for job refs in forwarded text (before trimming), attachment names and, for unmatched mail with attachments, the attachment text. Maxwell agreed (18 Dec 2026): read only, unmatched mail from the last 90 days, skipping junk and auto-replies. Allow 3-digit job numbers in `JOBREF_RX`.

**B4. Quieter jobs.** Rules 3 to 5 may link to Dormant and older Complete jobs at low confidence. Only a ref (rules 1 and 2) can link one at high.

**B5. Stop the digest dropping matched mail.** Medium links from personal-address clients and unclassified third parties stay in. Only junk and auto-replies drop.

**B6. Feed the AI the contents.** The digest takes document text (`facts.csv`, `grant_docs.csv`, trimmed) and Monday updates matched by client where they have no job ref. Monday text is trimmed once, not three times.

**B7. Staff corrections stick.** The "Correct job ref" column on "Email links to check" is read back and overrides the link from then on.

**B8. Clear the card backlog.** Use the 100-a-run cap from settings (the log showed 40). Oldest-evidence jobs go first until the deferred queue is empty.

**B9. Daily "missed" list.** A grey master tab: top unmatched senders by count and role, files with a client ref but no job ref, Monday updates with no job. It also reports how much the digest trimmed per job.

**B10. Later, with Maxwell's OK.** Calendar (read only), then Teams.

## Order of work
Part A first: it fixes what staff see. Then B1, B5, B7 and B9 (cheap, low risk), then B2 to B4, B6, B8.

## Calls made after the builder check (Claude's calls; Maxwell to check)
- **Columns.** The AI's own step stays in Jobs "Next action (specific)" and the Job cards tab. The resolved step goes in a new grey column, "Next step", plus "Next step source". The resolver never reads its own output.
- **Who writes.** The morning Registrar run writes "Next step". The mid-day `board.yml` run re-resolves for the board only and writes nothing to the master. So a mid-day override shows on the board at once and everywhere else the next morning.
- **Task ids.** Id = job + kind + subject key (invoice number for invoices, the chased party for chases, the chain stage for chain steps). A done task comes back only when a different step is resolved for that job and kind.
- **Weak links.** Low-confidence links to Dormant or Complete jobs feed the digest and card only. They never change Job status, days since activity or task timing.
- **Chain input.** `merge_progress` stays the source of the master "Next action" column, built from `rules.py`. Only the copy in `daily_scan.py:911` goes.

## Left to the builder
- Exact column names and where the new grey columns sit.
- Trim limits for document text in the digest, kept inside the card's token budget.
- How the "missed" tab ranks senders.

## Constraints
- emailsync is a public repo: no client data, real names or numbers in code, tests or this doc. Tests use fictional data.
- Runs on GitHub Actions; state stays in SharePoint.
- Mail access stays read only.
