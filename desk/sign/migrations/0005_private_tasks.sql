-- 28 Dec 2026: private tasks on the Job board. They are kept here, not in the SharePoint List, because staff can open
-- that List themselves. The desk Worker only ever reads a person's own rows. schema.sql already holds this for new
-- databases and the tests. Run once: npx wrangler d1 execute banks-sign --remote --file migrations/0005_private_tasks.sql
CREATE TABLE IF NOT EXISTS private_tasks (
  id    TEXT PRIMARY KEY,
  owner TEXT NOT NULL,          -- the sign-in email, from the session
  open  INTEGER NOT NULL DEFAULT 1,
  data  TEXT NOT NULL           -- JSON, desk/public/job-state.js newTodo
);
CREATE INDEX IF NOT EXISTS private_tasks_owner ON private_tasks (owner, open);
