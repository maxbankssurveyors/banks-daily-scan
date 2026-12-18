# Automatic chasing

Every working day the daily run chases third parties who have not answered us. It covers councils, the RPA/RPW, solicitors, agents and surveyors, utilities, and every other third party (the `default` row on Chase cadence). Clients are never chased by it: when we need something from a client, the Job board gives a person a "Call and email" task, with the client's phone number and the how-to `config/howto/chase-client.md` (Maxwell, 14 Dec 2026: clients are phoned and emailed personally). The one exception is unsigned terms of business on BanksSign (Maxwell, 18 Dec 2026): see "Unsigned terms of business" below. It is off until `chase_terms` is `on`.

No double chasing: once `auto_chase` is `on`, a third-party chase the Chaser is sending comes off the Job board (`register/tasks.py`). In dry-run it stays on the board, because nothing is sent. When all its chases go unanswered, the board gets a "Phone ..." task.

Each chase is a reply in the same email thread. It is held in the Outbox until 09:00 GMT and sits in Sent Items like any other email.

Unpaid invoices are not chased here. Xero's own invoice reminders do that (see the end of this file). Invoice emails are skipped.

## Where the data comes from: the master spreadsheet only

Every decision comes from the live master spreadsheet: which jobs, when, who to, and how many chases have gone (Maxwell, 3 Dec 2026). The scan's local files are not used.

| Master tab / column | Used for |
|---|---|
| Timeline (the job's email rows) | **Who we are waiting on.** For each party (Who / party), take our latest "email out" to them. If there is no "email in" from them on or after that day, we are waiting on them. Only dates are shown, so an email from them on the same day counts as an answer. That email-out row also gives the email to reply to (Message id), the mailbox to send from (Mailbox) and the subject (Detail); the Sent Items copy is used first. A "draft" on the job since our email means someone is writing, so no chase is sent. |
| Jobs: Job status | Only **Active** jobs are chased. |
| Jobs: Last outbound (date \| to \| role) | The address, when it is that same email. There is no Cc. |
| Job contacts | Otherwise, the address of that party on the job (the latest seen). Also gives the name in "Dear Sam,". |
| Jobs: Pause chasing | Anything typed here stops chasing for the job. |
| Jobs: Priority score | Sets the order when the daily limit is reached. |
| Chase cadence | Which parties are chased, the days between chases, and the maximum number of chases. |
| Chase log | The chase number and the spacing between chases. Chases sent before their last reply are not counted. |
| Do not chase | Addresses, `@domains` or job refs never to chase. |

The mailbox is used only to send. Just before sending, Graph opens the Timeline email. If someone has replied since, or a newer email or a draft is in the thread, the chase is not sent. If the email was moved or deleted, it is not sent either, and the Chase log reads "not sent". That check can only stop a chase.

After 3 chases with no reply (`max_chases` on the Chase cadence tab), no more emails go. The job's **Internal deadline** then reads "URGENT: phone …" in red.

Limits: for the first 10 working days from the start date, at most `chase_daily_cap` (5) chases are sent a run; after that `chase_daily_cap_after` (0 = no limit). A dry run is never held by the launch cap. Also 3 a day to the same address, and one chase per job and party a day. Anything over the limit waits for the next run. Nothing is sent at weekends or on England and Wales bank holidays.

## Where to see and change it (master register)

| Tab / column | What it is |
|---|---|
| Settings: `auto_chase` | `off` (nothing sent), `dry-run` (lists what would be sent), or `on` (sends). Starts as `dry-run`. Set it to `off` to stop everything from the next run. |
| Chase log | Every chase sent, with its text, plus today's "would send" rows when in dry-run. |
| Jobs: Auto chasing | What is due, held or sent for the job, or URGENT phone. |
| Jobs: Pause chasing | Yellow. Type anything (e.g. "client asked us to wait") to stop chasing for that job. |
| Chase cadence | Days and `auto_chase` yes/no per role, and `max_chases`. This is the one cadence table: the priority score uses it too. |
| Chase wording | The text, per sender (mailbox), role and chase number (1, 2, 3), in each person's own voice. A blank mailbox is for any sender. Fields: `{greeting}` `{first_name}` `{date_sent}` (18th November) `{subject}` `{job_ref}` `{phone_by}` (Monday 21st December). Use `\n` for a new line. No sign-off: it comes from Chase senders. |
| Chase senders | Each person's greeting (with and without a name), font and size, sign-off, line above the name, and signature lines, copied from their own sent emails. Graph does not add Outlook signatures, so the signature, website link and logo (`chasing/banks-logo.png`) come from here. |
| Do not chase | Addresses, `@domains` or job refs never to chase. |

## One-off setup (Maxwell)

### 1. Let the app send from the four chasing mailboxes only

The app already reads mail. To send, it needs permission to send and to write drafts. That permission is given in Exchange Online and scoped to luke@, jessica@, josh@ and maxwell@ only. Do **not** add Mail.Send in Entra ID: an Entra grant would cover every mailbox in the firm.

This does not change DNS, MX, SPF, DKIM, mail flow or any mailbox setting. It only lets the app send as those four people.

1. In Entra admin centre, go to **Enterprise applications**. Open the emailsync app and copy its **Application ID** (this is `CLIENT_ID` in settings) and its **Object ID**.
2. In PowerShell, as a Global or Exchange admin, run:

```powershell
Install-Module ExchangeOnlineManagement -Scope CurrentUser
Connect-ExchangeOnline
$app = "<Application ID>"; $obj = "<Object ID>"
New-ServicePrincipal -AppId $app -ObjectId $obj -DisplayName "emailsync chasing"
New-ManagementScope -Name "Banks chasing mailboxes" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'luke@banks-surveyors.co.uk' -or PrimarySmtpAddress -eq 'jessica@banks-surveyors.co.uk' -or PrimarySmtpAddress -eq 'josh@banks-surveyors.co.uk' -or PrimarySmtpAddress -eq 'maxwell@banks-surveyors.co.uk'"
New-ManagementRoleAssignment -App $app -Role "Application Mail.Send" -CustomResourceScope "Banks chasing mailboxes"
New-ManagementRoleAssignment -App $app -Role "Application Mail.ReadWrite" -CustomResourceScope "Banks chasing mailboxes"
```

3. Check it. Wait up to an hour for it to take effect:

```powershell
Test-ServicePrincipalAuthorization -Identity $app -Resource luke@banks-surveyors.co.uk
Test-ServicePrincipalAuthorization -Identity $app -Resource someone.else@banks-surveyors.co.uk
```

The first should list Mail.Send and Mail.ReadWrite as in scope. The second should not.

To undo it, run `Remove-ManagementRoleAssignment` for the two assignments.

### 2. Dry-run, check once, switch on

1. Let one daily run happen with `auto_chase` = `dry-run`. Open the **Chase log** tab: each "would send" row shows the thread, who it goes to, and the exact text.
2. Put anything that should not be chased on **Do not chase**. Example: Local Plan representations, where no individual reply is expected.
3. Check the **Chase senders** signatures and the **Chase wording**.
4. Optional first live test: on Do not chase, list everything except one of your own threads, and set `auto_chase` = `on`. Next morning, check in Outlook that the chase threads correctly and arrives at 09:00 from the right mailbox. Then clear the test entries.
5. Set `auto_chase` = `on`. From then on it runs by itself.

Sending only happens from the GitHub run, so a PC run cannot send a second copy. To allow sending from a PC, set `CHASE_SEND_FROM_THIS_MACHINE=yes` in that machine's settings.env.

### 3. Unpaid invoices: Xero invoice reminders

1. First check: are invoices raised in Xero, with each client's email on the contact? Reminders only work on invoices that are in Xero.
2. In Xero, go to **Settings > Invoice settings > Default settings** and set the due date to **14 days after the invoice date**.
3. Go to **Settings > Invoice reminders** and turn reminders on. Set three reminders, at **1, 14 and 28 days overdue**, and edit the wording.
4. Xero sends nothing after the third reminder. The **Aged Receivables** report is then the "phone them" list.

## Code

- `config.py`: defaults, and `ensure_config()`. The config folder is replaced every run by the saved state and the register's tabs, so this function adds any missing tab, column, row or setting without changing values already set.
- `candidates.py`: who we are waiting on, from the job Timelines on the master; which chases are due. Pure logic, no network.
- `wording.py`: the email text from the Chase wording and Chase senders tabs. Fixed wording only: no AI text goes to third parties.
- `send.py`: Graph steps: open the Timeline email and re-check its thread, `createReply`, To = the master address with no Cc, deferred send, send. A draft left by a failure is deleted.
- `run_chase.py`: `read_master()` reads the live master's tabs. `chase_step()` is called by `register/run_all.py` after the scan and before the build. Run by hand with `python chasing/run_chase.py`; that never sends.
- Tests: `python tests/test_chasing.py`. The workflow's self-test step runs them too.

## Dry run is read only

Until the start date nothing is sent: `CHASE_START` (2027-01-01) in `config.py`, which the Settings tab's `chase_start_date` can move. `config.start_date()` is the only place it is read. Until then nothing is sent, whatever `auto_chase` says. In a dry run the Graph client is
read only: any call but a GET is refused before it reaches Microsoft, so no draft is created, no message changed and
nothing sent in anyone's mailbox. It only reads the chased email and its thread, so the Chase log shows the real text.


## Unsigned terms of business (decided by Maxwell, 18 Dec 2026)

The one client chase. Settings `chase_terms` (`off` by default) turns it on; `chase_terms_days` (2) is the working days between chases.

- Only agreements whose title starts "Terms of business", with envelope status `out`. Signed (`completed`), declined or withdrawn (`voided`) terms are never chased, nor a signer who has signed or declined, nor an expired link.
- To the signer whose turn it is only, at the address on the envelope. No other client address is used. A Banks countersigner is never chased.
- The job (or, for a client ref like `C379`, one of the client's jobs) must be Active on the master, not paused, and not on Do not chase.
- It is a reply in the BanksSign "Please sign: {title}" thread in the sender's Sent Items, so only envelopes BanksSign emailed (`notify` = email) from a chasing mailbox. A reply from the signer in that thread stops it.
- Fixed wording: `TERMS_WORDING` in `config.py`, or a Chase wording row with role `terms`. It carries the signer's own link.
- First chase 2 working days after the signing email, then every 2 working days, with no maximum until the link expires (30 days).

### The feed it needs (not built yet)

The daily run cannot read BanksSign: its D1 database is only reachable through the desk Worker's staff API, which needs a Microsoft sign-in. The chaser reads `output/banksign_agreements.json`, the same JSON as `GET /api/agreements?status=all` (`{agreements: [Envelope]}` with each signer's `email`, `status`, `emailed_at`, `turn` and `link`). Missing: a desk Worker endpoint the daily run can call with a key (like `/internal/next-signer`), and a step in the daily run that saves its answer to that file before `chase_step()`. Without the file, `chase_terms` on only logs that no feed was found.
