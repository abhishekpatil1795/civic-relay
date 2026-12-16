ALTER TABLE cases ADD COLUMN IF NOT EXISTS tracking_id uuid NOT NULL DEFAULT gen_random_uuid();
CREATE UNIQUE INDEX IF NOT EXISTS cases_tracking ON cases(tracking_id);
CREATE TABLE IF NOT EXISTS case_photos (
  case_id bigint PRIMARY KEY REFERENCES cases(id),
  content bytea NOT NULL CHECK(octet_length(content) BETWEEN 1 AND 5242880)
);
