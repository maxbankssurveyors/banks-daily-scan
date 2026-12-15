# Job board (desk)

The page the team works from each day: today's top tasks, ranked, each explained for someone new to the firm.
People claim tasks, add notes, mark them done, snooze or pin them. Part of agent 1 (Data and Registrar).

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
| claim / unclaim | | sets or clears `claimed_by` |
| note | `text` | appends to `notes` |
| done | `what` | sets `done` {by, at, what}; the next run writes it to the Timeline |
| undone | | clears `done` |
| snooze | `until` (YYYY-MM-DD) | hides the task until that date |
| pin / unpin | | lifts the task to the top |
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
| `POST /api/jobs/{ref}/priority` | "make this job today's priority", from All jobs; JSON `{}`, see below |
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
anything else under `/internal` is 404). `POST /api/agreements/{id}/email/{n}` sends again. PDFs up to 2 MB go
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

To make a `SESSION_KEY`: `openssl rand -base64 32`, or in PowerShell
`[Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))`.

### Test it

    node desk/worker/test.mjs

No network and no packages: it fakes Microsoft's sign-in, the SharePoint List and the page's files.
It prints PASS or FAIL for each check and ends with ALL PASS.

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
the run never writes Notes. Photos keep their name, date and checks only: saving the pictures into the job folder
needs a SharePoint permission not yet given. The drafter that acts on Draft report is not built yet.
A planned pack's questions carry `status` (found / check / ask), `who` (office / surveyor / client), `judgement` and,
on asks, `tried` (why each source gave nothing); the pack carries `plan` with the counts. The Questions tab shows them
in three blocks (found by the agent; for the office and surveyor, with what the agent tried; for the client) under a
line such as "The agent found 18 of 30. 7 for the office or surveyor, 5 for the client." Old packs with only `group`
show as before. `GET /api/reports` also returns `planning`, the packs still being prepared, shown under the list as
"N more reports being prepared". Test: `node desk/test_pack_groups.mjs`.

