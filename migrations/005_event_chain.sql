-- 005: pick_events becomes the public, unsalted, immediately-anchored event chain.
-- Preserve pre-cutover events in an archive; their old hash format cannot be
-- represented as entries in the new event chain.
DROP TRIGGER IF EXISTS pick_events_guard_row ON pick_events;
DROP TRIGGER IF EXISTS pick_events_no_truncate ON pick_events;
DROP FUNCTION IF EXISTS pick_events_guard();
DROP FUNCTION IF EXISTS pick_events_no_truncate();
DROP VIEW IF EXISTS ledger_public;
ALTER TABLE IF EXISTS pick_events RENAME TO pick_events_legacy;
ALTER SEQUENCE IF EXISTS pick_events_id_seq RENAME TO pick_events_legacy_id_seq;
ALTER INDEX IF EXISTS pick_events_pkey RENAME TO pick_events_legacy_pkey;
ALTER INDEX IF EXISTS pick_events_event_hash_key RENAME TO pick_events_legacy_event_hash_key;
ALTER INDEX IF EXISTS idx_pick_events_pick RENAME TO idx_pick_events_legacy_pick;

CREATE OR REPLACE FUNCTION pick_events_legacy_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'pick_events_legacy is a read-only archive';
END;
$$ LANGUAGE plpgsql;

DO $$
BEGIN
    IF to_regclass('pick_events_legacy') IS NOT NULL THEN
        CREATE TRIGGER pick_events_legacy_guard_row
            BEFORE INSERT OR UPDATE OR DELETE ON pick_events_legacy
            FOR EACH ROW EXECUTE FUNCTION pick_events_legacy_guard();
        CREATE TRIGGER pick_events_legacy_no_truncate
            BEFORE TRUNCATE ON pick_events_legacy
            FOR EACH STATEMENT EXECUTE FUNCTION pick_events_legacy_guard();
    END IF;
END;
$$;

CREATE TABLE pick_events (
    id SERIAL PRIMARY KEY,
    pick_id INT NOT NULL REFERENCES picks(id),
    kind VARCHAR(10) NOT NULL CHECK (kind IN ('graded','voided','corrected','note')),
    result VARCHAR(10) CHECK (result IN ('win','loss','void','push')),
    note VARCHAR(280),
    actor VARCHAR(64) NOT NULL,
    payload JSONB NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    event_hash CHAR(64) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    channel_message_id BIGINT,
    anchored_at TIMESTAMPTZ,
    CHECK ((kind = 'graded') = (result IS NOT NULL)),
    CHECK (kind = 'graded' OR note IS NOT NULL)
);
CREATE INDEX idx_pick_events_pick ON pick_events (pick_id, id DESC);

CREATE FUNCTION pick_events_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'pick_events is append-only: DELETE is not allowed';
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.kind = 'graded' AND NOT EXISTS
           (SELECT 1 FROM picks WHERE id = NEW.pick_id AND status = 'revealed') THEN
            RAISE EXCEPTION 'only revealed picks can be graded';
        END IF;
        RETURN NEW;
    END IF;
    IF (to_jsonb(NEW) - 'channel_message_id' - 'anchored_at')
       IS DISTINCT FROM (to_jsonb(OLD) - 'channel_message_id' - 'anchored_at') THEN
        RAISE EXCEPTION 'pick_events is append-only: fields cannot be modified';
    END IF;
    IF OLD.channel_message_id IS NOT NULL THEN
        RAISE EXCEPTION 'event anchor is write-once';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER pick_events_guard_row BEFORE INSERT OR UPDATE OR DELETE ON pick_events
    FOR EACH ROW EXECUTE FUNCTION pick_events_guard();

CREATE FUNCTION pick_events_no_truncate() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'pick_events is append-only: TRUNCATE is not allowed';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER pick_events_no_truncate BEFORE TRUNCATE ON pick_events
    FOR EACH STATEMENT EXECUTE FUNCTION pick_events_no_truncate();

CREATE VIEW ledger_public AS
SELECT p.id AS seq, p.commitment_hash AS hash, p.prev_hash,
       p.committed_at, p.anchored_at, p.kickoff_at, p.status,
       p.revealed_at, p.reveal_lag_seconds, p.channel_message_id,
       CASE WHEN p.status = 'revealed' THEN p.payload END AS payload,
       CASE WHEN p.status = 'revealed' THEN encode(p.commit_salt, 'hex') END AS salt,
       COALESCE(e.result, p.result) AS result,
       COALESCE(e.created_at, p.settled_at) AS settled_at
FROM picks p
LEFT JOIN LATERAL (
    SELECT result, created_at FROM pick_events pe
     WHERE pe.pick_id = p.id AND pe.kind IN ('graded','voided')
     ORDER BY pe.id DESC LIMIT 1
) e ON true;
