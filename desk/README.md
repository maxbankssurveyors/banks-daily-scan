# Job board (desk)

The page the team works from each day: one list, "My day", ranked, each task explained for someone new to the firm.
People claim work into their day, add notes and tasks, mark work done or put it off. Part of agent 1 (Data and Registrar).

## Run it now (demo data)

    python -m http.server 8097 --directory desk/public

Open http://localhost:8097. It reads `demo-board.json` (made-up clients) and keeps claims, notes and ticks
in that browser only. "You are" switches between the demo team.

## What is built, and what is not

Built: the page (`index.html`, `board.css`, `board.js`), brand logo, Carlito fonts (OFL, `fonts/OFL.txt`) and
icons copied from Phosphor Icons 2.1.1 (`icons.js`, MIT, `icons-LICENSE.txt`). Colours, font and spacing follow
the website's design system (`design-system/banks-chartered-surveyors/MASTER.md` in the website repo).

## What each task's brief holds

The brief is written for someone with no surveying background, so every step names the exact place to click.

| field | what it is |
|---|---|
| `why` | why it matters today, in money and time |
| `about_task` | one or two paragraphs: what this task is, what happens because of it |
| `you_need` | what to have open or ready before starting |
| `steps` | a list. Each step is plain text, or `{do, why, clicks, check}`: what to do, why, every click in order (program, folder, file, button, box and what to type), and how you know it worked |
| `done_looks_like` | the finished state |
| `words` | `{term, meaning}` for every term used. The page underlines each term in the brief, and tapping it shows the meaning |
| `client`, `job`, `links`, `email`, `ask` | context panels |

Anything the writer is unsure of is marked `[check]`, which the page shows as a highlighted "check".
The demo briefs show the depth wanted; folder names in them are examples.

Also built, not deployed: the desk Worker (`worker/`, below). Deploying it needs Maxwell's OK.

Not built yet (each needs Maxwell's OK, see the plan):
- the SharePoint List "Job board" and the app registration (one List only, no mail permissions);
- `register/briefs.py`, which writes the click-by-click briefs. `shared/board_list.py` in emailsync writes the
  day's board each morning.

## The contract the Worker must keep

The page runs live when `<meta name="board-api" content="/api">` is set. In git the meta tag is empty, so a copy
opened on your own computer shows the demo. The Worker fills in `/api` when it serves the page. `?api=/api` also
runs it live, but only on localhost and only while the meta tag is empty (never on the live site).

`GET {api}/board` returns the shape of `demo-board.json`, without `"demo": true`, plus `"me"`: the signed-in
person's name from their Microsoft sign-in. Each task has a stable `id` (job ref | task kind | source), so claims,
notes, snoozes and pins carry over between mornings. The page polls every 30 seconds.

`POST {api}/tasks/{id}` with JSON `{"action": ..., "by": name, ...}`:

| action | extra fields | effect |
|---|---|---|
| claim / unclaim | `expect`: who the page last saw has it | sets or clears `claimed_by`; 409 if it is someone else now. Only for a card that is no job's next step: that is claimed on the job (`/api/jobs/{ref}/state`) |
| note | `text` | appends to `notes` |
| done | `what` | sets `done` {by, at, what}; the next run writes it to the Timeline |
| undone | | clears `done` |
| snooze | `until` (YYYY-MM-DD) | "Not today": hides the task, and the job step it stands for, until that date |
| pin / unpin | | lifts the task to the top of the morning list. No longer on the page |
| restore | the fields the last change touched, as they were; `expect`: those fields as they are now | undo of the last change |

The Worker must take `by` from the sign-in, not from the request body.

## The desk Worker (`worker/`)

One Cloudflare Worker serves the page and its API at https://board.banks-surveyors.co.uk.
It reads and writes the SharePoint List "Job board" through Microsoft Graph. It has no packages.

### Sign-in

People sign in with their Microsoft 365 account. The sign-in is built into the Worker, so there is no
Cloudflare Access (Access needs a payment card).

- Every address except the sign-in pages needs a sign-in. Without one, a page goes to Microsoft's sign-in
  and comes back. The API answers 401, and the page then goes to sign in by itself.
- `/auth/login` sends you to Microsoft (OpenID Connect, code flow with PKCE, our tenant only).
  `/auth/callback` checks Microsoft's answer: the signature, our app, our tenant, the one-time codes, the times.
- Your Microsoft sign-in name (UPN, the same as your email here) must be in the `STAFF` list. If not, you see "This board is for Banks staff only."
- A sign-in lasts 12 hours, in a signed cookie the browser cannot read from scripts.
  The Worker checks `STAFF` on every request, so taking someone off the list locks them out at once.
- `/auth/logout` signs you out and shows `/signed-out`, with a link to sign in again.
- Who did what (claims, notes, done) always comes from the sign-in, never from the page.

In Entra (App registrations, the app, Authentication), add this Web redirect URI:

    https://board.banks-surveyors.co.uk/auth/callback

The same app registration signs people in and reads the List. It holds `Lists.SelectedOperations.Selected` on
the one List only, and no mail permissions. So it cannot look the site up by its path: `SITE_ID` and `LIST_ID`
are plain settings.

### What it does

| request | what happens |
|---|---|
| `GET /api/board` | reads the `_board` header item for the day, then every task with that `BoardDate`, in `Rank` order. Before the first morning run it answers 503 "The board has not been built yet." |
| `GET /api/jobs` | every job's short row for "All jobs", from the `_jobs|n` items (BoardDate `_jobs`). 503 before the first morning run writes them |
| `GET /api/jobs/{ref}` | one job's card (what its "00 Job card" PDF shows), from the `_job|<ref>` item |
| `POST /api/jobs/{ref}/priority` | "make this job today's priority"; JSON `{}`, see below. The page no longer uses it: All jobs has Claim |
| `GET /api/speech`, `POST /api/speech` | the Speak button, see "Speak button" below |
| `POST /api/tasks/{id}` | the actions in the table above. It reads the task with its eTag and saves with `If-Match`. If someone else saved the task at the same moment, it reads again and retries, up to 3 times |
| anything else | the page's files from `public/`. `/` and `/index.html` are switched to live mode |

Checks on every change: JSON only (so another site cannot post a form), same-site only, at most 16 KB.
A note is up to 2,000 characters; "what happened" up to 500. A snooze date cannot be in the past.
Undo (`restore`) puts back only the fields it is sent (claim, pin, snooze, done), and is refused (409) if any field in
`expect` has changed since; it never rewrites the notes.
The Worker never writes the `Task` column; only the morning run does. The one exception is the staff-made
priority task below.

### Today's priority (`POST /api/jobs/{ref}/priority`)

Body `{}` (JSON). Staff only, same-site only, like every change; who asked comes from the sign-in.

- Unknown job (no `_job|<ref>` item): 404. Today's board not up (no `_board` item or no `BoardDate`): 409
  "Today's board is not up yet."
- If the job has tasks on today's board (`BoardDate` = the `_board` item's) that are not done and not snoozed
  past today, the one with the lowest `Rank` is pinned, with a note "Made today's priority from All jobs".
  Answer 200 `{task_id, created: false}`.
- Otherwise the Worker writes its own task: `TaskId` `<ref>|priority|staff`, `Title` "Today's priority: <Job in
  short>", `BoardDate` today's, `Rank` 0, pinned, claimed by the person who asked, `Done` and `SnoozedUntil`
  cleared, and `Task` in `page_task`'s shape with `kind` "priority", `title` "Work on <Job in short>",
  `why` "Made today's priority by <name>.", `effort_h` 1, `due` the job's Deadline, `on_board` true. If that
  item is already in the List (earlier today, or an old day), it is updated, never duplicated.
  Answer 201 `{task_id, created: true}`.

The morning run never computes a `|priority|staff` id, so next morning the item keeps yesterday's `BoardDate`
and leaves the board by itself: a priority lasts for the day. On the board it is a task like any other
(claim, note, done, snooze, pin and undo all work), and its done ticks and notes reach the Timeline as usual.
Errors reach the page as a plain sentence. What Microsoft said goes to the Worker's log, never to the page.

### Agreements (e-signing)

Staff send agreements for signing from a job's page. The Worker's side is the staff API under `/api/agreements`
(list, send, read one with its audit trail, the original PDF, withdraw, and noting that the signed PDF was saved),
behind the same sign-in; who did it comes from the sign-in. It stores agreements in the D1 database `banks-sign`
(binding `DB`) and the PDFs in KV (binding `FILES`), shared with the separate signing Worker, and makes each
signer's private link with the secret `LINK_KEY` (the same value in both Workers) and the var `SIGN_ORIGIN`.
Uploads are PDFs up to 10 MB, checked by their first bytes only: the Worker never reads inside a PDF.
Until `DB`, `FILES` and `LINK_KEY` are set, `/api/agreements` answers 503 "E-signing is not set up yet. Ask
Maxwell." and the rest of the board works as before. The whole contract, the rules and the limits are in
[`sign/README.md`](sign/README.md).

Signers are emailed when it is their turn (form field `notify`, `email` by default), from the Outlook of the
person who sent the agreement, with their own delegated `Mail.Send`: they connect once through
`/auth/login?mail=1` (`GET /api/mail` says whether they have), and the Worker keeps their refresh token in D1
`mail_tokens`, encrypted with `MAIL_KEY`. Signer 1 is emailed when the agreement is sent; each next signer when
the sign Worker calls `POST /internal/next-signer` (service binding, `X-Internal-Key` = `LINK_KEY`, no session;
anything else under `/internal` but the photo address below is 404). `POST /api/agreements/{id}/email/{n}` sends again. PDFs up to 2 MB go
attached, bigger ones by link only. A failed email never stops an agreement: the signer's `email_error` says why
(`connect` when the sender must connect Outlook first), and "Copy link" still works.

When everyone has signed, the page builds the signed PDF and sends it to `POST /api/agreements/{id}/save`
(`application/pdf`, up to 12 MB). The Worker saves it into the job's SharePoint folder (the child of the job card's
client `folder` named after the job ref) as `{date} {title} - signed.pdf`, with the delegated
`Files.ReadWrite.All` token of the person whose browser sent it, or else the sender's, so it only reaches folders
they can open. Connect Outlook (`?mail=1`) asks for that permission too; each later refresh asks for `Mail.Send` or
`Files.ReadWrite.All` alone, so a missing files consent never breaks emails. The agreement's `saved_at`,
`saved_url`, `save_error` (`connect`, or a plain reason) and `save_tried_at` say how it went.

### Settings

In `worker/wrangler.toml` (not secret): `SITE_ID`, `LIST_ID`, `SIGN_ORIGIN`, and the `DB` and `FILES` bindings (their ids
are placeholders until Maxwell OKs creating them). `workers_dev = false` and `preview_urls = false`,
so the custom domain is the only way in.

Secrets, set with `wrangler secret put <NAME>` from `desk/worker` (never in git):

| secret | what it is |
|---|---|
| `TENANT_ID` | the Microsoft 365 tenant id (the GUID) |
| `CLIENT_ID` | the app registration's id |
| `CLIENT_SECRET` | the app registration's secret |
| `STAFF` | JSON `{"sign-in name": "Name"}` (the UPN, the same as the email here) for everyone who may use the board. Names match the morning run's team |
| `SESSION_KEY` | at least 32 random characters, to sign the sign-in cookies. Changing it signs everyone out |
| `LINK_KEY` | e-signing: at least 32 random characters, the key for signers' links; the same value as the sign Worker's. Changing it breaks every link already sent |
| `MAIL_KEY` | e-signing emails: at least 32 random characters, desk Worker only, encrypts the stored Outlook refresh tokens. Changing it means everyone connects Outlook again; without it signers are not emailed |
| `PHOTO_KEY` | report-pack photos: at least 32 random characters; the overnight research sends it to read the photos (`GET /internal/photos/...`). The same value is the GitHub repo secret `PHOTO_KEY`. Without it that address is 404 and research reads only job-folder photos |

To make a `SESSION_KEY`: `openssl rand -base64 32`, or in PowerShell
`[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))`.

### Test it

    node desk/worker/test.mjs

No network and no packages: it fakes Microsoft's sign-in, the SharePoint List and the page's files.
It prints PASS or FAIL for each check and ends with ALL PASS.

## Speak button

Staff can press Speak by a typed box on a report pack, talk, and press Stop: the words are added to the box to check
and save as usual. It is optional. The Worker sends each clip to Cloudflare's own speech service
(Workers AI, Whisper large v3 turbo) with a short hint of rural surveying words and place names
(`worker/src/speech.js`; no people or clients) and hands back the text.

| request | what happens |
|---|---|
| `GET /api/speech` | `{"on": true}` when the `AI` binding is there, else `{"on": false}` and the page shows no Speak button |
| `POST /api/speech` | staff session, same site, body `audio/wav` (16 kHz, mono, 16-bit, 55 seconds at most) -> `{"text": "..."}`, `""` when nothing was heard. The service is given 25 seconds. Errors are a plain sentence |

**What is stored: nothing.** No audio or words go to KV, D1, SharePoint or the logs (only an error's name and number
are logged). Cloudflare says it keeps neither once it has answered, and does not train on them. It does not say which
country they are processed in.

**Cost:** 10,000 neurons a day are free, about 214 minutes of sound (46.63 a minute, Dec 2026), shared with anything
else on the account that uses Workers AI. On the Workers Free plan, Speak then stops until midnight UTC and says so. On
Workers Paid, more is charged at about $0.0005 a minute. The page stops a recording after 10 minutes.

Set-up: none beyond the `[ai]` binding in `worker/wrangler.toml`. Deploy the desk Worker after Maxwell's OK.

Test: `node desk/worker/test.mjs` (a pretend speech service; nothing is sent anywhere).

## My day, tasks, Completed and the Archive (28 Dec 2026)

The page is one list, "My day" ("Today's board" was folded into it on 29 Dec; old `#today` links open it):

Nobody is ever given work automatically (Maxwell, 29 Dec 2026). People claim what they want to do that day,
one task at a time, never the whole job (30 Dec 2026).

- **Today**: the tasks the person claimed, and tasks someone gave them with Add
  task, in priority order (`public/day.js`).
- **To claim**: all the other work needing us, fixed deadlines first. Claim puts it in your day, with Undo. The job's
  owner is shown, but only as a label: changing it moves the job onto nobody's list.
- Then the lanes Waiting (what the person ticked off, until its date), To invoice / unpaid and Ready to close (their own and any nobody has claimed), and **Done today**. "Not today" on a task hides it
  until a date; a link at the bottom shows what is hidden.

"Everyone" shows each person's day; taking work from someone asks first. Nothing is shown twice in one view. "Add task" is
at the top: for one person, or for everyone, when each gets their own copy to tick off. An unpaid invoice is a small marker,
never a job's main colour.

A claim on a job's next task is kept in the job's state as `claim {name, task, step, by, at}` and counts for that task only.
Done ends it: the job goes to Waiting, and on its date, or when the morning run finds the next task, it is back in To claim.
One let go is kept with no name, so it beats an older claim on the step's card. A claim on a card that is no job's next step lasts until that card is done. In My day the page reads the claims again
every 30 seconds.

| request | what happens |
|---|---|
| `POST /api/jobs/{ref}/state` | `{action, ...}`: stage, confirm_stage, confirm_undo, deadline, owner, hours, claim, unclaim, today, not_today, step_done, step_undo, help, help_done, complete, reopen, director. Rules in `public/job-state.js`, shared with the demo. Kept in the "_state|<ref>" List item (Notes), with who and when |
| `GET /api/jobs` | also returns `states`, laid over the morning's rows by the page |
| `GET /api/todos`, `POST /api/todos`, `POST /api/todos/{id}` | tasks people add: done, undone, due, pass. In "_todo|<id>" items. `who: "Everyone"` makes a copy each, sharing a `group`, and answers `{todos}` |

A completed job is on the Debtors list until Xero shows it paid, then in the Archive. Xero wins over the person's answer.
The Archive also lists jobs the morning run found finished that nobody has pressed Completed on (`inArchive` in `day.js`):
"Complete", and "Payment not confirmed" (work done, billed before Xero). The second kind is labelled, and stays on the
Debtors list until someone presses Completed and says it was paid.
Private tasks are in D1 (`private_tasks`), not the List, because staff can open the List. Every query is limited to the
signed-in email. Whoever manages the Cloudflare account could still read them in the database.

To deploy, from `desk/sign`: `npx wrangler d1 execute banks-sign --remote --file migrations/0005_private_tasks.sql`,
then from `desk/worker`: `npx wrangler deploy`. Without the first step everything but the Private tick works.
Tests: `node desk/test_day.mjs`, `node desk/worker/test.mjs`, `python tests/test_plan.py`.

## Stage last confirmed (1 Jan 2027)

A job's page shows "Stage last confirmed 12 Dec 2026": the latest of the morning run's `Stage checked` date on the job
(may be absent), a staff change of stage, and the Still right button (`confirm_stage`, kept as `stage_ok {by, at}`; the
toast's Undo sends `confirm_undo`). On a live job (Job status Active, not completed) that is over 14 days old, or never
confirmed, it is a warning ("Not confirmed for 23 days" / "Not confirmed yet") with Still right. List rows carry no
warning.

## Director only (1 Jan 2027)

A director can press "Director only" on a job's page, and "Show to everyone" to reverse it (`{action: "director",
on}`; anyone else gets 403). Who is a director: `DIRECTORS` in `worker/wrangler.toml`, names as in `STAFF`. Unset:
nobody is, the button is not offered, and jobs already marked stay hidden.

For everyone else the Worker leaves the job out of the board's cards (and other cards' "other jobs"), the jobs list and
states, report packs and their count, and agreement lists; its page, and every address that takes its ref, a card, a
pack, a photo or an agreement of it, answers 404 as for one that does not exist. A new agreement for it is refused.
A task someone added for it is seen only by the person it is for and the person who added it. Search, debtors and
counts are built by the page from what is sent, so they follow. If the states cannot be read, nothing is sent; a state
that cannot be understood counts as hidden. The overnight research, the sign Worker and clients' signing links are
unaffected.

It hides the job **on the board only**. The master, the SharePoint folders and job card, the "Job board" List and the
morning run's files still show it to whoever can open them, and free text on another job may still name it.

`GET /api/board` returns `director` (is the signed-in person one). The demo has `directors` and one hidden job
(C288-3) in `demo-board.json`: switch "You are" to Sam to see it go.

## Leads found by the morning run

The morning scan reads the mail and calls it already holds for new enquiries (`register/enquiries.py`; Claude sorts
them, with the prompt in `config/enquiry_prompt.md`). The board step then puts them on the Leads page and moves those
we have answered to Replied.

It is **live** from the 31 Dec 2026 morning run (`config/agents.csv`). A row `agent_enquiries_mode` on the master's yellow Settings tab overrides that:

| value | what happens |
|---|---|
| `off` | nothing: no Claude call, leads are not read or written |
| `dry-run` | leads are written, tagged Dry run, and only the checker sees them. It starts with the last 30 days |
| `live` | leads everyone sees; the dry-run ones become real ones |

Set it back to `off` to stop. So that it never holds up the morning run, the step is limited: 6 minutes in all
(`ENQUIRIES_MINUTES`; under 2 means no calls), 120 seconds a call, 60 calls, and 200 messages (`ENQUIRIES_PER_RUN`).
Both settings go in `settings.env`. It stops early if Claude cannot be reached twice running.

**The first days.** With more than 200 messages in the last 30 days, or if the time runs out, the rest wait for
later mornings. Those 20 or more days old are read first, then the newest. Check the dry run against Teams only once
the log shows `0 waiting`. A message that has failed goes to the back of the queue and is then asked on its own (16
such calls a run); if it is still not judged at 25 days old it becomes a lead marked to check, so a person decides.
One never tried becomes a check lead only on its last day of the 30.

Each message is read once (`output/enquiry_ai.json`); `output/enquiries.json` holds the leads and when we last wrote
to or rang people. Both travel in the run's saved state, never in git. The logs hold counts only:
`enquiries: 12 read, 3 leads, 1 to check, 0 waiting, 0 tried 3 times or more` and `Leads: 3 new, 1 merged, 2 replied`.

## All jobs and Reports

"All jobs" is a searchable table of every job on the master, with a colour for where each is up to (red urgent:
deadline within 7 days or passed; orange in progress; gold waiting on invoice; green done; grey quiet or on hold).
Opening a job shows its job card in the same sections as its "00 Job card" PDF. Each morning
`register/tasks.py --publish` writes the cards into the List (`shared/board_list.publish_jobs`, only changed ones);
`--publish --jobs-only` writes just those, without the board or Xero.

Each job's latest update comes from the master's Timeline tab (`register/tasks.updates_by_job`): the newest
email, file, photos, invoice or unsent draft, with its date. The table's "Latest update" column shows it (or the
last activity date for a job with no Timeline rows), the Sort picker has "Recently updated", and a job's page lists
its five latest updates.

"Reports": each morning `register/report_packs.py` finds every Active job whose stage means a report or letter will
be drafted (`config/report_triggers.csv`) and which has no such report in its files or sent emails yet, and writes a
pack: the questions and photos from `config/report_packs/<type>.json` (made from each kit), with what the master
already holds filled in. The Worker serves them at `GET /api/reports` and saves what staff fill in (answers, ticks,
photos marked in, the Draft report request, "not needed") with `POST /api/reports/{id}` into the item's Notes column;
the run never writes Notes. Photos are saved on the board itself (see "Report-pack photos" below); Notes keeps only
each photo's name, date, checks and `ref`. The drafter that acts on Draft report is not built yet.
A planned pack's questions carry `status` (found / check / ask), `who` (office / surveyor / client), `judgement` and,
on asks, `tried` (why each source gave nothing); the pack carries `plan` with the counts. The Questions tab shows them
in three blocks (found by the agent; for the office and surveyor, with what the agent tried; for the client) under a
line such as "The agent found 18 of 30. 7 for the office or surveyor, 5 for the client." Old packs with only `group`
show as before. `GET /api/reports` also returns `planning`, the packs still being prepared, shown under the list as
"N more reports being prepared". Test: `node desk/test_pack_groups.mjs`.

Client form and site visit notes (15 Dec 2026). The client block has "Copy client form link": `POST
/api/reports/{id}/form` makes (or reuses) a form in D1 `banks-sign` with every `who: client` question that has no
judgement and is not ticked, each with its current answer to start from, and copies a private link to
`sign.banks-surveyors.co.uk/f/{id}/{mac}` (desk/sign/README.md "Client forms"). Staff send it themselves; nothing is
emailed. `GET /api/reports` merges the client's answers into `pack_state.answers` as `{answer, ticked: false, from:
"client form", at}`, never over a staff tick or an answer staff changed after the form went out, and adds
`client_form` (who sent it, when, when answered); the page tags those answers "From the client form" and offers "Close
the form" (`{action: "close"}`). "Site visit notes" near the top of the pack is a box the surveyor types or dictates
into, saved as `pack_state.visit_notes` (up to 20,000 characters) for the overnight research.

### Report-pack photos (15 Dec 2026)

When a photo is added to a pack (tray or slot), the page makes a reading copy (longest side 2000 px, JPEG 0.82, under
about 1.45 MB, smaller if needed) and a 200 px preview (JPEG 0.7), and saves both on the board, in the `FILES` KV that
e-signing already uses. `pack_state.photos[slot]` then keeps only `{key, name, ref, taken, lat, lng, dir, warn}`
(30 photos are about 9,000 characters, well inside the 60,000 limit). Old packs with a `thumb` and no `ref` keep
working. The demo keeps the 200 px preview in the browser and saves nothing.

| request | what happens |
|---|---|
| `POST /api/reports/{id}/photos` | staff session, same site, body `image/jpeg`, up to 2 MB, the pack must exist. Kept as `photo:{pack id}:{ref}` with metadata `{name, by, at}` (name from the `X-File-Name` header; who and when from the sign-in and clock) -> `{ref}` |
| `POST /api/reports/{id}/photos/{ref}/thumb` | its preview, `image/jpeg` up to 64 KB, kept as `photo:{pack id}:{ref}:thumb` |
| `GET /api/reports/{id}/photos/{ref}` | staff session: the reading copy ("Open full size" on a slot). `.../thumb` the preview, shown in the slot |
| `GET /internal/photos/{id}/{ref}` | no session, `X-Internal-Key` = `PHOTO_KEY` (compared in constant time): the reading copy, for `register/pack_research.py`. No `PHOTO_KEY` set, a wrong key or anything odd: the same plain 404 |

`register/pack_research.py` reads each slotted photo's reading copy from `BOARD_ORIGIN` (settings; default
`https://board.banks-surveyors.co.uk`) when the photo has a `ref` and settings have `PHOTO_KEY` (GET only, 20 second
timeout, the key never logged); otherwise the job folder's copy of the same name, then an old photo's thumb.
`.github/workflows/daily.yml` and `board.yml` add `PHOTO_KEY` to `settings.env` from the repo secret of that name.

Nothing deletes a saved photo: taking one out of a slot leaves its copy in KV, so a file staff still use is never
lost. KV on the free plan holds 1 GB (about 1,500 to 2,500 reading copies) and 1,000 writes a day (each photo is
two writes); clear old packs' photos by hand if it ever fills.

One-time steps for Maxwell (not done yet):

1. Make a random key, in PowerShell:
   `[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))`
2. From `desk/worker`: `npx wrangler secret put PHOTO_KEY` and paste it.
3. GitHub: the repo's Settings > Secrets and variables > Actions > New repository secret, name `PHOTO_KEY`, the same
   value.
4. Deploy the desk Worker as usual (`npx wrangler deploy` from `desk/worker`). Until steps 2 and 3, photos still
   save and show on the board; research reads only job-folder photos.

Test: `node desk/worker/test.mjs` and `python tests/test_pack_photos.py`.
