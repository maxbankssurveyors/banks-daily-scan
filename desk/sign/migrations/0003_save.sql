-- 15 Dec 2026: signed PDFs saved to the job folder in SharePoint
ALTER TABLE envelopes ADD COLUMN saved_at TEXT;
ALTER TABLE envelopes ADD COLUMN saved_url TEXT;
ALTER TABLE envelopes ADD COLUMN save_error TEXT;
ALTER TABLE envelopes ADD COLUMN save_tried_at TEXT;
