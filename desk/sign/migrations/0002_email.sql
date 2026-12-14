-- For the live D1 (created 14 Dec 2026 from the first schema.sql). schema.sql already holds these for new
-- databases and the tests. Run once: npx wrangler d1 execute banks-sign --remote --file migrations/0002_email.sql
ALTER TABLE envelopes ADD COLUMN notify TEXT NOT NULL DEFAULT 'none';
ALTER TABLE envelopes ADD COLUMN sender_email TEXT;
ALTER TABLE signers ADD COLUMN emailed_at TEXT;
ALTER TABLE signers ADD COLUMN email_error TEXT;
CREATE TABLE IF NOT EXISTS mail_tokens (
  email         TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  refresh_token TEXT NOT NULL,
  updated_at    TEXT NOT NULL
);
