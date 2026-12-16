ALTER TABLE cases ADD COLUMN IF NOT EXISTS idempotency_key text;
CREATE UNIQUE INDEX IF NOT EXISTS cases_idempotency_key ON cases(idempotency_key);
