CREATE TABLE IF NOT EXISTS staff_sessions(
  digest text PRIMARY KEY, username text NOT NULL, fingerprint text NOT NULL,
  expires timestamptz NOT NULL DEFAULT (now()+interval '8 hours')
);
CREATE INDEX IF NOT EXISTS staff_expiry ON staff_sessions(expires);
CREATE OR REPLACE FUNCTION prevent_event_edits() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit events are append-only';
END $$;
DROP TRIGGER IF EXISTS immutable_events ON events;
CREATE TRIGGER immutable_events BEFORE UPDATE OR DELETE ON events
FOR EACH ROW EXECUTE FUNCTION prevent_event_edits();
