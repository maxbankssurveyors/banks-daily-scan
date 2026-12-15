-- 15 Dec 2026: client forms for report packs (desk/sign/README.md "Client forms"). schema.sql already holds this
-- for new databases and the tests. Run once: npx wrangler d1 execute banks-sign --remote --file migrations/0004_forms.sql
CREATE TABLE IF NOT EXISTS forms (
  id           TEXT PRIMARY KEY,
  pack_id      TEXT NOT NULL,
  job_ref      TEXT NOT NULL,
  report       TEXT NOT NULL,
  client_name  TEXT,
  questions    TEXT NOT NULL,
  answers      TEXT,
  status       TEXT NOT NULL DEFAULT 'open',
  created_by   TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  submitted_at TEXT,
  ip           TEXT,
  user_agent   TEXT,
  country      TEXT,
  closed_by    TEXT,
  closed_at    TEXT
);
CREATE INDEX IF NOT EXISTS forms_pack ON forms (pack_id);
