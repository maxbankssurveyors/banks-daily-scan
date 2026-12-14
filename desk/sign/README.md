# E-signing (our DocuSign)

Staff send any agreement for signing from BanksSign, its own page in the Job board's menu, or from a job's page. Each signer gets a private link to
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
| `GET /api/agreements?status=all` | | every agreement, newest first, at most 200 (the BanksSign page) |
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

BanksSign emails each signer when it is their turn, from the Outlook of the staff member who sent the agreement,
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
