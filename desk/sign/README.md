# E-signing (our DocuSign)

Staff send any agreement for signing from Banks-E-Sign, its own page in the Job board's menu, or from a job's page. Each signer gets a private link to
sign.banks-surveyors.co.uk, where they read the PDF, tick that they agree to sign electronically, type their
name and, if they like, draw a signature. Signers go in order. When the last one signs, the agreement is
complete and staff download the signed PDF from the job page and save it in the job folder.

This is a UK simple electronic signature with an audit trail: who signed, when, from which IP address and
browser, and the SHA-256 of the exact PDF they were shown. It is not for deeds that need a witness, or for
Land Registry forms.

Decided by Maxwell, 14 Dec 2026:
- The signing page is its own Worker on its own address, with no access to the board's sign-in or SharePoint.
- PDFs are kept in Cloudflare KV (free). Staff save the signed copy into the job folder by hand until the
  board is given a SharePoint write permission.
- The check on the signer is the private link. Staff send it themselves; nothing touches the mailbox.
- Several signers, in order (for example Landlord, then Tenant, then Banks countersigns).

Live since 14 Dec 2026: both Workers, D1 `banks-sign` and KV `banks-sign-files`, with `LINK_KEY` set in both.

Not built, needs Maxwell's OK: the Chaser chasing unsigned agreements (every 2 days,
Luke's ask), and saving signed PDFs straight into SharePoint.

## How the pieces fit

| piece | where | does |
|---|---|---|
| sign Worker | `desk/sign/` | the public signing page: `/s/{id}/{position}/{mac}` |
| desk Worker | `desk/worker/` | staff API under `/api/agreements`, behind the Microsoft sign-in |
| job page | `desk/public/agreements.js` | the Agreements section on each job's page; builds the signed PDF in the browser |
| storage | D1 `banks-sign` (`schema.sql`), KV `FILES` | both Workers bind the same two |

Both Workers bind D1 as `DB` and KV as `FILES`, and share the secret `LINK_KEY` (at least 32 characters).

### Links

A signer's link is `{SIGN_ORIGIN}/s/{envelope id}/{position}/{mac}`, where
`mac = base64url(HMAC-SHA256(LINK_KEY, "{envelope id}/{position}"))` cut to its first 32 characters.
Nothing about the link is stored; the desk Worker makes it again whenever staff want to copy it, and the
sign Worker checks it with a constant-time comparison. A wrong link gets the same plain "not found" as a
missing one. `SIGN_ORIGIN` is `https://sign.banks-surveyors.co.uk` (a var, overridden in tests).

### Rules both Workers keep

- A signer may sign only when the envelope is `out`, not past `expires_at`, their own status is `waiting`,
  and everyone before them has `signed`. The sign Worker enforces this in the UPDATE itself
  (`... WHERE status = 'waiting' AND NOT EXISTS (earlier signer not signed)`), so two clicks cannot both count.
- When the last signer signs, the envelope becomes `completed` (event `completed`).
- A decline sets the signer to `declined` and the envelope to `declined`; staff then void it and send again.
- Staff can void an `out` or `declined` envelope; links then show "This agreement was withdrawn".
- Every view (first only, sent by the page's script so email link checkers do not count), signature, decline, void and staff download adds a row to `events`.
- The original PDF in KV is never changed. Its SHA-256 is on the certificate.

### Staff API (desk Worker, signed-in staff only)

Who did it always comes from the sign-in. JSON errors are `{error}` like the rest of the board API.

| call | body | answer |
|---|---|---|
| `GET /api/agreements?job={ref}` | | `{agreements: [Envelope]}` for that job, newest first |
| `GET /api/agreements` | | `{agreements: [Envelope]}` that are `out` or `declined`, newest first, at most 200 |
| `GET /api/agreements?status=all` | | every agreement, newest first, at most 200 (the Banks-E-Sign page) |
| `POST /api/agreements` | multipart form: `job`, `title`, `file` (the PDF), `signers` (JSON `[{name, email?, role?}]`) | `{agreement: Envelope}`, status 201 |
| `GET /api/agreements/{id}` | | `{agreement: Envelope, events: [{at, who, what, ip}]}`; signers here include `signature` |
| `GET /api/agreements/{id}/document.pdf` | | the original PDF (`application/pdf`) |
| `POST /api/agreements/{id}/void` | JSON `{reason}` (required, up to 500) | `{agreement: Envelope}` |
| `POST /api/agreements/{id}/downloaded` | JSON `{}` | `{ok: true}`; adds a `downloaded` event when staff save the signed PDF |

`Envelope` is the `envelopes` row (all columns) plus `signers`: the `signers` rows in position order, without
`signature` except on `GET /api/agreements/{id}`, each with `link` (the signer's link, only while they are
`waiting` and the envelope is `out`) and `turn` (true for the one signer whose turn it is).

### The signed PDF

Made in the staff member's browser on the job page (pdf-lib 1.17.1, vendored in `public/vendor/`, MIT), from
the original PDF and `GET /api/agreements/{id}`: every original page gets a small footer ("Signed
electronically. Agreement {first 8 of id}. Page n of N."), then a Signatures page (each signer's role, name,
drawn signature or typed name, date and time), then a Signing certificate page (the audit trail, and the
original PDF's SHA-256). The record that counts is the database and the original PDF; the signed PDF shows it.

## Limits

- PDF up to 10 MB, `%PDF-` at the start. 1 to 10 signers. Title up to 150 characters, names up to 120.
- Drawn signature: a PNG data URL up to 200 KB.
- Links last 30 days.

## Emailing signers (decided by Maxwell, 14 Dec 2026)

Banks-E-Sign emails each signer when it is their turn, from the Outlook of the staff member who sent the agreement,
using that person's own Microsoft sign-in (delegated `Mail.Send`; never an application permission, never any
other mailbox). It shows in their Sent items, and replies come back to them.

### Connecting Outlook (once per person)

- `GET /auth/login?mail=1&next=...` asks Microsoft for `openid profile email offline_access
  https://graph.microsoft.com/Mail.Send`. Ordinary sign-ins keep asking for `openid profile email` only.
- On the callback, when the token answer has a `refresh_token` and its `scope` includes `Mail.Send`, the desk Worker
  stores it in D1 `mail_tokens` for the signed-in email (lowercase), encrypted with AES-GCM under the secret
  `MAIL_KEY` (32+ characters, desk Worker only): `"{base64url iv}.{base64url ciphertext}"`. The sign-in still
  needs the person on `STAFF`, as now.
- To send, the Worker swaps the refresh token for an access token (`grant_type=refresh_token`, same scopes) and
  stores the new refresh token Microsoft returns. If that fails with `invalid_grant`, the row is deleted and the
  person must connect again.
- Entra (Maxwell): the app registration needs the delegated Microsoft Graph permissions `Mail.Send` and
  `offline_access`, consented for the organisation.

### Staff API additions

| call | body | answer |
|---|---|---|
| `GET /api/mail` | | `{connected: boolean, connect_url: "/auth/login?mail=1&next=..."}` for the signed-in person |
| `POST /api/agreements` | new form field `notify`: `email` (default) or `none` | as before; with `email` every signer needs an email, else 400. Signer 1 is emailed straight away. The answer's signer rows carry `emailed_at` / `email_error` |
| `POST /api/agreements/{id}/email/{position}` | JSON `{}` | (re)send that signer's email: only when it is their turn (`turn` true). `{agreement}` |

When the sender has not connected Outlook (or the token was refused), the agreement is still created; the signer's
`email_error` is `"connect"` and the page offers "Connect your Outlook", then "Email {name} now".
Other failures put a short plain reason in `email_error` (event `email_failed`); success sets `emailed_at`,
clears `email_error` (event `emailed`). The page always keeps "Copy link" as the fallback.

### The next signer

When a signer signs and someone is still waiting, the sign Worker calls the desk Worker through a Cloudflare
service binding `BOARD` (service `banks-job-board`): `POST https://board.internal/internal/next-signer` with JSON
`{id}` and header `X-Internal-Key: {LINK_KEY}` (constant-time check). The desk Worker emails whoever's turn it now
is, if `notify = 'email'`, from `sender_email`'s Outlook. It answers `{ok}`; the sign Worker never waits on it for
the signer's own answer (`ctx.waitUntil`) and a failure never undoes a signature. `/internal/*` is refused (404)
without the right key and never needs a staff session.

### The email

From: the sender's own mailbox. Subject: `Please sign: {title}`. HTML and plain text, same words:

    Hi {first name},

    Please find attached {title} from Banks Chartered Surveyors for your signature.

    You can read and sign it online here: {link}

    It only takes a couple of minutes: read the document, tick to confirm, type your name and, if you like,
    draw your signature. The link is personal to you, so please do not forward it. It works until {date}.

    If anything needs changing, or you have any questions, just reply to this email.

    Kind regards,

    {sender name}
    Banks Chartered Surveyors

The PDF is attached when it is 2 MB or less (bigger ones: the line says "attached" becomes "ready for your
signature" and the link is the only way in), to stay inside Graph's 4 MB message limit and the free plan's CPU.
For signer 2 onwards the first line adds who has already signed: "{name} has signed; it is now your turn." (two or more: "A and B have signed; ...")
Every value put into the HTML is escaped.

## Saving the signed PDF to the job folder (decided by Maxwell, 15 Dec 2026)

When everyone has signed, the signed PDF is saved into the job's folder in SharePoint by itself.

- The PDF is still built in a staff browser (the free plan's 10 ms CPU cannot build it in a Worker). Whenever the board
  loads, the page looks for agreements that are `completed`, have a job ref, no `saved_at`, and either no
  `save_tried_at` or one more than 6 hours ago. For each (one at a time, at most 3 per load) it builds the PDF with
  `buildSignedPdf` exactly as the download does and sends it to `POST /api/agreements/{id}/save` as
  `application/pdf` (cap 12 MB). It never asks the person anything; failures only show on the agreement.
- The desk Worker saves it with a Microsoft token of the signed-in person, or else the sender's (`sender_email`),
  from `mail_tokens`, asking for scope `offline_access https://graph.microsoft.com/Files.ReadWrite.All` only (mail
  keeps asking for Mail.Send only, so one never breaks the other). Delegated: it reaches only folders that person
  can open. `GET /auth/login?mail=1` now asks for `openid profile email offline_access Mail.Send Files.ReadWrite.All`.
  No usable token: `save_error` "connect".
- The folder: the job card's `folder` (the client's SharePoint folder URL, from the master's Clients tab) is resolved
  with `GET /shares/u!{base64url(url)}/driveItem`; the job folder is the child folder whose name is the job ref or
  starts with it followed by a non-digit ("C612-1 Grazing licence", never "C612-10 ..."). No client folder or no job
  folder: `save_error` "No job folder for C612-1 was found." (never saved anywhere else).
- File name: `{completed date YYYY-MM-DD} {title} - signed.pdf`, characters `"*:<>?/\|#%` and control characters
  removed, at most 150 characters; `@microsoft.graph.conflictBehavior=rename`. Up to 4 MB: one `PUT
  .../items/{folder id}:/{name}:/content`; bigger: an upload session, one PUT.
- Success: `saved_at`, `saved_url` (the file's webUrl), `save_error` null, event `saved` (who = the person whose
  browser built it). Failure: `save_error` short plain reason, `save_tried_at` now, event `save_failed`.
  Answer `{agreement}` either way (200), 409 if not completed, 404 unknown, 400 no job ref.
- Agreement rows carry `saved_at`, `saved_url`, `save_error`. The page shows "Saved to the job folder" (link) or
  "Not saved to the job folder: {reason}" with "Save now" (retries at once) and, for "connect", Connect Outlook.
- Entra (Maxwell): add the delegated Microsoft Graph permission `Files.ReadWrite.All` and grant consent. Each
  person presses Connect Outlook once more so their connection includes it.

## Filling in the client (15 Dec 2026)

On the send form, typing or picking a job ref (`C612-1`), or a client ref (`C612`) that has exactly one job, fills
signer 1 with the job card's `Client` and `client_contact.Email` (GET `/api/jobs/{ref}`), unless someone already
typed in signer 1. A client ref with several jobs lists them to pick from. The job page's own form starts with its
client filled in the same way. The person can change or remove it before sending.

## Client-level agreements (15 Dec 2026)

Terms of business belong to the client, not to one job (Maxwell). The job box takes a client ref (`C379`) as well as a
job ref. A client-level agreement fills signer 1 from any of that client's job cards, and its signed PDF is saved in
the client's own folder (`Clients/C379 - ...`, found by ref among Clients' folders), never in a job folder. With
several jobs the form keeps the client ref and offers the jobs only as a choice.

## What needs signing (15 Dec 2026)

The send form asks "What needs signing?" from a dropdown, not a free title (Maxwell). The list (`SIGN_KINDS` in
public/agreements.js) comes from what staff sent by DocuSign and noted on monday: terms of business and forms of
appointment most, then tenancies, licences, undertakings, wayleaves and easements, agency agreements, inventories,
conflict letters and heads of terms. "Something else" opens a box to type it. An optional "Which property, field or
deal?" is added after a dash, so signers see e.g. "Farm business tenancy - Glebe Farm". A client ref starts on terms
of business.

## Templates (15 Dec 2026)

Every choice in "What needs signing?" can come with a Banks template (Maxwell: the most recent template, or failing
that the most recent one used with a client, made universal, every word of content kept, in the job board's design).
- **Where they live:** the wording is the firm's own and licensed model agreements (CAAV), so it is NOT in this
  public repo. The JSON templates are in Maxwell's private `BanksSign templates/` folder (with `SPEC.md`, the format,
  and `staff.json`, staff full names and qualifications for pre-filling), and in KV (`FILES`) under `tpl:index` and
  `tpl:{id}`. Upload after any change, from desk/worker: `node ../sign/upload-templates.mjs "<BanksSign templates folder>"`.
- **Worker:** `GET /api/templates` (the list, with each template's fields and signing parties) and
  `GET /api/templates/{id}`, staff only.
- **Send form:** choosing a type with a template offers "Use our template, filled in for you" (the default) or "Upload
  my own PDF". Fields are pre-filled from the job card (`from`: client.name, client.address, client.email,
  client.phone, client.ref, job.ref, job.title, job.service, job.fee, surveyor.name/quals from staff.json, today,
  refs.sbi from the card's reference numbers), marked "from the job card", and can be changed. Everything else is
  typed. Required fields must be filled before sending. "Preview the PDF" shows it first. Signer rows follow the
  template's parties (signer 1 the client's party, a row per other party).
- **PDF (public/template-pdf.js):** A4, the board's navy letterhead band and tan rule, numbered clauses with hanging
  numbers, tables, ruled blanks, signature boxes. Where each box landed is written into the PDF's info dict
  (`BanksSignBoxes`); the signed copy (signed-pdf.js) puts each signer's signature, name and date in their party's
  boxes (matched by role, else in order), and its Signatures and certificate pages carry the same band.
- Templates marked `new` were written fresh (no source existed): the form says Luke checks the wording before first use.

## Client forms (15 Dec 2026)

The same Worker serves a plain form where a client answers a report pack's questions themselves (no PDF, no signing).
- Staff press "Copy client form link" on the pack page. The desk Worker (`POST /api/reports/{id}/form`, staff only)
  makes a row in `forms`, or reuses the pack's open one, and answers its link:
  `{SIGN_ORIGIN}/f/{form id}/{mac}`, `mac = base64url(HMAC-SHA256(LINK_KEY, "form/{form id}"))` cut to 32 characters.
  Staff send it themselves; nothing is emailed.
- The form holds a snapshot of every `who: client` question with no judgement that was not ticked or not applicable,
  each with the pack's answer at that moment as its starting value (`[check]` taken off).
- `GET /f/{id}/{mac}` shows the firm, the report, "Please answer what you can. Leave anything you are not sure of
  blank.", a box per question and Save. `POST /f/{id}/{mac}/save` with JSON `{answers: {question id: text}}` stores
  them (each up to 2,000 characters, body up to 64 KB, questions not on the form ignored) with `submitted_at`, IP,
  browser and country. The client can save again until staff press "Close the form" (`{action: "close"}`); then a
  save is refused (409) and the page says the form is closed. A wrong link is the same 404 as signing's.
- The desk Worker's `GET /api/reports` merges the answers into the pack, unticked, as "From the client form".
- Live D1 needs the table once, from desk/sign: `npx wrangler d1 execute banks-sign --remote --file migrations/0004_forms.sql`.
