-- E-signing (our DocuSign): one D1 database, "banks-sign", bound as DB in both the sign Worker
-- (desk/sign) and the desk Worker (desk/worker). The PDFs themselves are in KV (binding FILES),
-- key "pdf:{envelope id}". Times are ISO 8601 UTC strings.

-- One agreement sent for signing.
CREATE TABLE IF NOT EXISTS envelopes (
  id           TEXT PRIMARY KEY,     -- crypto.randomUUID()
  job_ref      TEXT NOT NULL,        -- the master's job ref, e.g. C12-3
  title        TEXT NOT NULL,        -- what the signer sees, e.g. "Farm business tenancy, Glebe Farm"
  file_name    TEXT NOT NULL,        -- the uploaded file's name, e.g. "FBT Glebe Farm.pdf"
  file_sha256  TEXT NOT NULL,        -- lowercase hex SHA-256 of the original PDF, as uploaded
  file_size    INTEGER NOT NULL,     -- bytes
  status       TEXT NOT NULL,        -- out | completed | declined | voided
  created_by   TEXT NOT NULL,        -- staff name, from the sign-in
  created_at   TEXT NOT NULL,
  expires_at   TEXT NOT NULL,        -- created_at + 30 days: links stop working after this
  completed_at TEXT,
  voided_by    TEXT,
  voided_at    TEXT,
  void_reason  TEXT,
  notify       TEXT NOT NULL DEFAULT 'none', -- email: each signer is emailed in turn; none: staff send links
  sender_email TEXT,                        -- whose Outlook sends the emails: the staff sign-in of created_by
  -- the signed PDF in the job folder (15 Dec 2026): when and where it was saved, or why it could not be
  saved_at TEXT,
  saved_url TEXT,
  save_error TEXT,
  save_tried_at TEXT
);
CREATE INDEX IF NOT EXISTS envelopes_job ON envelopes (job_ref);
CREATE INDEX IF NOT EXISTS envelopes_status ON envelopes (status);

-- The people who sign it, in order: position 1 signs first.
CREATE TABLE IF NOT EXISTS signers (
  envelope_id    TEXT NOT NULL REFERENCES envelopes (id),
  position       INTEGER NOT NULL,   -- 1..10, the signing order
  name           TEXT NOT NULL,      -- as staff typed it
  email          TEXT,               -- optional, for staff only; nothing is emailed
  role           TEXT,               -- optional, e.g. Landlord, Tenant, For Banks
  status         TEXT NOT NULL,      -- waiting | signed | declined
  viewed_at      TEXT,               -- first time the link was opened
  signed_at      TEXT,
  typed_name     TEXT,               -- the name the signer typed when signing
  signature      TEXT,               -- data:image/png;base64,... of the drawn signature; NULL when typed only
  ip             TEXT,               -- CF-Connecting-IP when they signed or declined
  user_agent     TEXT,
  country        TEXT,               -- request.cf.country
  decline_reason TEXT,
  emailed_at     TEXT,               -- last time the signing email went to them
  email_error    TEXT,               -- why the last try failed, in plain words; NULL once sent
  PRIMARY KEY (envelope_id, position)
);

-- The audit trail, shown on the signing certificate.
CREATE TABLE IF NOT EXISTS events (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  envelope_id TEXT NOT NULL,
  at          TEXT NOT NULL,
  who         TEXT NOT NULL,         -- staff name or signer name
  what        TEXT NOT NULL,         -- created | viewed | signed | declined | completed | voided | downloaded
                                     -- | emailed | email_failed (who = the signer it was for)
  ip          TEXT
);
CREATE INDEX IF NOT EXISTS events_envelope ON events (envelope_id);

-- Staff who connected their Outlook so Banks-E-Sign can email from their own mailbox (delegated Mail.Send).
CREATE TABLE IF NOT EXISTS mail_tokens (
  email         TEXT PRIMARY KEY,    -- staff sign-in (UPN), lowercase
  name          TEXT NOT NULL,       -- as on the STAFF list
  refresh_token TEXT NOT NULL,       -- AES-GCM with MAIL_KEY: "{base64url iv}.{base64url ciphertext}"
  updated_at    TEXT NOT NULL
);

-- Client forms for report packs (15 Dec 2026): the desk Worker makes one (POST /api/reports/{id}/form) and copies its
-- private link, {SIGN_ORIGIN}/f/{id}/{mac} with mac = base64url(HMAC-SHA256(LINK_KEY, "form/{id}")) cut to 32
-- characters. The client answers on the sign Worker; the desk Worker merges the answers into the pack, unticked.
CREATE TABLE IF NOT EXISTS forms (
  id           TEXT PRIMARY KEY,     -- crypto.randomUUID()
  pack_id      TEXT NOT NULL,        -- the report pack, e.g. "C150-4|planning_statement"
  job_ref      TEXT NOT NULL,
  report       TEXT NOT NULL,        -- what the client sees, e.g. "Planning Statement"
  client_name  TEXT,
  questions    TEXT NOT NULL,        -- JSON [{id, q, hint, start}]: start is the answer the pack had when the form was made
  answers      TEXT,                 -- JSON {question id: text}, the client's last save
  status       TEXT NOT NULL DEFAULT 'open', -- open | closed (staff closed it; the client can no longer save)
  created_by   TEXT NOT NULL,        -- staff name, from the sign-in
  created_at   TEXT NOT NULL,
  submitted_at TEXT,                 -- the client's last save
  ip           TEXT,                 -- CF-Connecting-IP of the last save
  user_agent   TEXT,
  country      TEXT,
  closed_by    TEXT,
  closed_at    TEXT
);
CREATE INDEX IF NOT EXISTS forms_pack ON forms (pack_id);

-- the Job board's private tasks (migrations/0005_private_tasks.sql)
CREATE TABLE IF NOT EXISTS private_tasks (
  id    TEXT PRIMARY KEY,
  owner TEXT NOT NULL,          -- the sign-in email, from the session
  open  INTEGER NOT NULL DEFAULT 1,
  data  TEXT NOT NULL           -- JSON, desk/public/job-state.js newTodo
);
CREATE INDEX IF NOT EXISTS private_tasks_owner ON private_tasks (owner, open);
