# Banks agents

This repository is growing from the daily email scan into the runner for every Banks agent. The firm-wide plan is in the website repo, `docs/banks-agents-plan.md`.

## How the agents work together

- **Noticeboard (`shared/events.py`).** Agents never call each other. When an agent finishes something, it posts an event on the "Agent events" SharePoint list, for example `job.opened C16-4`, `pack.drafted C16-4` or `invoice.paid C16-4`. The agent that listens for that event (`config/agents.csv`) picks it up.
  - Claiming an event is safe even if two runs read it at the same moment: only one of them can claim it.
  - `work_on()` claims, runs and marks each event done or failed, with the reason.
- **One writer to the master (`shared/registrar.py`).** Agents never open the master spreadsheet. They post `master.change` events, and the Registrar applies them in the daily run, so there is still only one upload, with its version check.
  - An agent can only change a column that `config/protected_columns.csv` gives to it (owner `agent:<name>`).
  - Human columns and Claude columns are never touched.
  - If several changes are posted to the same cell, the newest permitted one wins.
- **Send modes (`shared/agents.py`).** Each agent climbs four steps: `off`, then `dry-run`, then `draft`, then `live`.
  - Set an agent's mode with `agent_<name>_mode` in settings.
  - A mistyped value counts as `off`.
  - The chaser keeps its own `auto_chase` setting.
- **Run log (`shared/runlog.py`).** Every run posts an `agent.run` event with what it did and how long it took. A failed run also alerts Teams, if `TEAMS_WEBHOOK_URL` is set.

## Agents

`config/agents.csv` lists all 11 agents. For each one it gives the character it plays in Banks HQ, its mode, its schedule, the events it listens for and the events it posts. Today only `data` (the register and job cards) runs live. The chaser runs in dry-run. The other agents are `off` until they are built.

## Still to do

1. Create the list: Maxwell runs `python setup/create_event_list.py` and adds `EVENTS_SITE_ID` and `EVENTS_LIST_ID` to the settings.
2. Wire the Registrar into `register/run_all.py`, after the register is finalised and before the upload, behind a setting that starts off.
3. Build the Switchboard (a Cloudflare Worker) and the Approval Desk.
4. Move each agent into `agents/<name>/`, starting with planning.

## Priority, tasks and fee placeholders (agent 1, Data and Registrar)

- `shared/priority.py`: priority = cost of delay (£ a day) ÷ effort (hours). Every task gets a Why line: one or two short plain-English sentences, the reason first, then the money ("No reply from them in 42 days (we chase after 14). £10,000 fee on this job."). No formula, "£/h" or "slack" in it: the working is in the All tasks tab's own Score and Cost of delay columns. An estimated fee always says "(estimate)".
- `register/fees.py`: a placeholder fee for every Active job with no typed fee, written to the grey "Fee estimate £" and "Fee basis" columns on Jobs. The table is `config/fee_placeholders.csv`. A placeholder is never invoiced: only "Fee / value £", typed by a person, can be.
- `register/tasks.py`: every open task on every Active job, written to the grey "All tasks" tab, and today's board.
  - Since 28 Dec 2026 (Luke) the order and who does what come from `shared/plan.py`, not from the score: 1 a fixed deadline (legal, council, appeal, grant) within 7 days, whatever the fee; 2 a date promised to a client; 3 replies owed, longest wait first; 4 fee value. Each person's day is filled by time, to 85%, with at most 3 jobs over 30 minutes. Surveying work goes to the job's owner, admin work to the admin staff first. The page does the same sums (`desk/public/day.js`); `tests/plan_cases.json` is run against both. The score still orders the All tasks tab.
  - The Deadline shown and used is the Deadline column, or the job card's key date when that is blank or is a sooner fixed date. A council's own target is shown but is never our deadline. A job in any status with a fixed deadline within 7 days gives tasks. Only the job's next step carries the date (never a bill, a reply or "set the service"); a fixed date just passed ranks after those still to come. Grant accept-by, claim and works-completion dates on the job card count as fixed; one the card says is already accepted is dropped.
  - One task per real action (`one_each`): two chases, or two replies, to the same party about the same thing become one; a task with a fixed deadline is never dropped. A job on hold gives no chase.
  - Suggested times are the median of what staff entered at Done, once a kind of task has 5 real times (`learned_effort`); until then the Rules tab's hours.
  - What staff change on the board (stage, deadline, owner, time, Completed) is in the List's "_state|<ref>" items. The morning run reads it (`job_states`) and it wins over the master, but it is not written to the master or monday.
  - The board fills to that weekday's team hours from `config/staff.csv` (names and hours only; no emails in git), with at most 40 cards. The hours are each person's hours for board work, not their hours in the office: Jessica and Josh 7.5 (Jessica 5.5 on Wednesdays), Luke 3 (he is often out at meetings), Maxwell 0 (no client-facing jobs). That makes 18 hours a day, 16 on Wednesdays (Maxwell, 7 Dec 2026).
  - A job's next step comes only from `shared/next_step.py` (`resolve(job, card, chain, today)`): the board task, the Context File, briefs, the run report and the desk all read it, so they always agree. First that has one: "Override: next action" (staff); the job card's "Next action (specific)", only when the card is fresh (its deep check is no older than "Last evidence update") and Confidence is not low or fallback; the Rules chain's "Next action". Chain steps a job already on the master has passed are skipped. A step that asks someone to finish or check a drafted email is refused, and so is one that names a member of staff. The task id is `job|kind|next-step`, so a reworded step keeps its tick; older ids move over once.
  - `job_rules.json` (the chain `daily_scan.py` reads) is generated by `tools/gen_job_rules.py` from `register/rules.py`, the one place the chains are kept; never edit it by hand. `tests/test_rules_sync.py` fails when the two differ.
  - Titles say who, in under about 70 characters, sentence case: "Reply to Jane Tucker at Ribble Valley Council", "Chase Ribble Valley Council: no reply in 42 days". The name comes from the Jobs columns "Ball in court (thread)", "Last inbound (date | from | role)" and the card's "Waiting on (who + why)", only when its role matches; else "the client" or "the other side". Our own staff, monday.com and email addresses are never used as names. A longer card line is cut, and kept whole in the task's `detail`.
- Invoices come from the master's Invoices tab, plus a Xero sales invoice export when one is given (`--xero`). The master's tab stops in May 2026, when the firm moved to Xero.
- Dry-run on a copy: `python -m register.tasks --master output/register/live.xlsx --out <copy.xlsx> --xero <invoices.csv>`. It refuses to write over the master.

### Xero (read only, free)

`shared/xero.py` reads the sales invoices from Xero.
- It can only request a sign-in token and send GET requests to api.xero.com. A guard in the code refuses anything else.
- It asks for two scopes: `accounting.invoices.read`, and `offline_access` so the run stays signed in.
- What it read is kept in `output/xero_invoices.csv`, and its sign-in token in `output/xero_token.json`. Both travel in the SharePoint state, never in git.
- If Xero cannot be read, the board uses the last copy and says how old it is. The time each copy was read is kept beside it in `output/xero_fetched.txt` (the state's unzip re-dates every file, so the file date can't be trusted). With no Xero settings, the board is built from the master alone.

It uses Xero's free plan, which allows only the "Web + PKCE" sign-in. Client credentials need a paid plan, and Maxwell chose free (7 Dec 2026).

**Set-up** (Maxwell, once, as the owner of the Xero organisation):
1. Sign in at developer.xero.com, open My Apps and create a new app. Choose "Just my organisation" and the free plan. If asked for the app type, choose the one using PKCE (a desktop or mobile app with no secret) `[check]` the exact wording.
2. Set the redirect URI to `http://localhost:8765/callback`. Copy the client ID. There is no secret.
3. On this PC, in the emailsync folder, run `python -m shared.xero signin <client id>`. Xero opens in the browser: sign in, choose Banks Surveyors Limited, and approve read-only access to invoices.
4. The terminal prints three lines: `XERO_CLIENT_ID`, `XERO_TENANT_ID` and `XERO_REFRESH_TOKEN`. Put all three in a new secret named `XERO_ENV` in GitHub (Daily-Data-Scan, then Settings, then Secrets and variables, then Actions). The daily run adds them to `settings.env`, and its "Read Xero invoices" step runs after the scan and before the state is saved, with `continue-on-error`. Don't run `fetch` on a PC with those lines afterwards: Xero swaps the token on every use, so the first use must be GitHub's. The token lapses after 60 days unused, so the branch with this step must be live within 60 days of signing in, or sign in again.

**In the daily workflow:** `python -m shared.xero fetch` runs as its own step, with `continue-on-error`, **before** `state_sync.py push`. Each run swaps the token for a new one, and the state must save it.

**If it stops working:** a refresh token lapses after 60 days without a run, or when the state is not saved after a run. When that happens, the board says so and uses the last invoices it read. Maxwell repeats steps 3 and 4.

### The Job board List (SharePoint)
`shared/board_list.py` writes today's board to the SharePoint List "Job board" each morning, and reads back what the team did on the page the day before. One item per task id, kept from day to day, so claims, notes, pins and snoozes carry over. The desk Worker (`desk/` on the `job-board` branch) is the page's only way in.

- **Daily run:** the step "Job board" (`id: board`) runs `python -m register.tasks --master output/register/board_master.xlsx --out output/register/board_copy.xlsx --top 0 --publish` after the scan and the Xero read, before the state is saved, with `continue-on-error`. `board_master.xlsx` is a copy of the master the run just built, made by `run_all.py` because it deletes `new.xlsx` after a good upload; the step deletes both files after, and `output/register/` is never saved in the state. It builds one board a day: the 07:30 run leaves a board that is already up. If the board step fails, today is not marked done (`RUN_OK`), so the 07:30 run tries again (the whole run; the state is saved either way). Microsoft Graph is asked again up to 5 times on 429, 502, 503 or 504, waiting as its Retry-After says.
- **Rules:** a task marked done stays off the board for 7 days, then comes back with a "check" note if the master still shows it open (a done mark that can't be read is cleared the same way). A snoozed task stays off until its date. Pinned tasks go on first; a claimed task uses its claimer's time; the rest follow the priority order above. With no one in (weekends), nothing is written, so Friday's board stays up. The "On today's board" column of All tasks then follows the board the List shows.
- **Set-up, once:** the List is created by `python setup/create_board_list.py`, which prints `BOARD_SITE_ID` and `BOARD_LIST_ID`. They go in `config/board_list.env` (not secret). The daily run's own sign-in can write items but cannot create a List (403, 7 Dec 2026), so an admin creates it the first time.
- **Timeline:** the board step saves each new done tick and note (not the board's own notes) to `output/board_events.csv` through `register/board_timeline.py`, once each, and the next morning's master build adds every row of that file to the Timeline tab as event "board", so a tick later cleared stays as history (test: `python tests/test_board_timeline.py`).
- **Briefs:** `register/briefs.py` writes the click-by-click brief behind each card, for a new hire with no surveying background. For each task on the day's board, `gather` collects the facts from the master: the Clients and Jobs rows, the job's Job card text (with staff overrides and notes), the last Timeline events and file names, the latest email in, glossary terms, and the job folder link. A fact that is missing stays missing. The how-to for the task's kind (`config/howto/<kind>.md`: reply, chase, bill, check, review, draft, admin, service) gives the firm's folders and buttons. Those are first drafts by Claude (7 Dec 2026): Maxwell or Luke corrects them once, and the live copy is to move to SharePoint `Templates/Claude House Style/How-to/`. Claude, called headless exactly like the Job cards (no tools, no MCP servers, no settings, no session saved), fills the how-to with the job's facts and replies in JSON. The reply is checked and trimmed to fit the List. Any amount, job ref or date in it that is not in the facts gets `[check]`. The client, job, links, email and "ask" panels come from the master and the Job card, never from Claude, and the "why" line stays the one `register/tasks.py` wrote. The first 40 tasks go to Claude, 6 at a time. If Claude fails, replies with junk, or a task is past the cap, its brief is built from the facts and the general how-to and says so. The run log counts prompt and reply characters and tokens. Test: `python tests/test_briefs.py`.
- **Briefs:** once the board is picked (never on a run that writes nothing), `register/briefs.write_briefs` writes the brief behind each card (at most 40 by Claude, 6 at a time). If it fails, the board goes up without briefs.

### Policy values, and where each comes from (worked out 7 Dec 2026 from the 30 Nov master)

| Value | Set to | Basis |
|---|---|---|
| Grace days before a reply owed starts to cost | 2 | Measured. Of 951 client emails with a reply, the median reply came the same day, 2 in 3 within a day, and 3 in 4 within 4 days |
| Cap on days waited | 30 | Measured. 9 in 10 replies go within 26 days. On Active jobs, half of "reply owed" items are older than 17 days and a quarter older than 58, so older items are probably handled by phone or out of date. Past the cap, a reply owed becomes "Check: is this still owed?" |
| Client patience | 0.5% of value a day | Starting value. Not measurable yet: whether a job was invoiced later did not fall as our reply gap grew (14.6% at 0 to 1 days, 23% at over 30), because the mail history only goes back to 2024. To be measured from quote outcomes once they are recorded |
| Billing | 0.2% of the unbilled fee a day, plus a month-end clock (30% of the fee spread over the working days left in the month) | Starting values from the plan. They reproduce the plan's worked example (£298/h) |
| Chase | 0.2% of the unbilled fee for each day past the chase cadence (`config/chase_cadence.csv`), capped at 30 days waited | Same rate as billing, because a stalled job delays the bill |
| Loss if late | statutory or appeal 1.0; grant submission 1.0; Deadline column (agreed with the client) 0.3; internal target 0.1; the job card's "(by ...)" date 0.1 (`loss card target`) | Policy. A deadline passed more than 14 days ago becomes "Confirm or update the deadline" |
| Effort (hours) | reply 0.25, chase 0.1, fee account 0.25, check 0.1, review 0.5, admin 0.25, build 4 | Starting values. To be measured from the Timeline |
| Client value | the client's billing (ex VAT) in the last 3 years | Added once per client, to that client's highest-ranked reply |

Any value can be overridden by a "Policy" and "Value" table on the Rules tab (`policy_from_rules`). A row that is blank or misspelt is ignored, so it can never break the run.

Tests: `python tests/test_agents_foundation.py`, `python tests/test_priority.py`, `python tests/test_fees.py` and `python tests/test_xero.py` (no network, no data). They run in `check.yml`, not in the daily scan's gate.
