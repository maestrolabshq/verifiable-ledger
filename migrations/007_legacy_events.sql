-- A genuine v4 database may not have had an event table at all.
CREATE TABLE IF NOT EXISTS pick_events_legacy (
    id SERIAL PRIMARY KEY,
    pick_id INT NOT NULL REFERENCES picks(id),
    kind VARCHAR(20) NOT NULL,
    reason TEXT NOT NULL,
    correction JSONB,
    event_salt BYTEA NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    event_hash CHAR(64) NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- A legacy grade without a corresponding pick result cannot be reconstructed
-- safely from the old event format.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pick_events_legacy e JOIN picks p ON p.id = e.pick_id
        WHERE e.kind = 'graded' AND p.result IS NULL
    ) THEN
        RAISE EXCEPTION 'legacy grade without a pick result: reconcile from a backup before migrating';
    END IF;
    IF EXISTS (
        SELECT 1 FROM pick_events_legacy
        WHERE kind = 'corrected' AND correction IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'legacy selection correction needs manual reconciliation before migrating';
    END IF;
END;
$$;

CREATE OR REPLACE FUNCTION pick_events_legacy_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'pick_events_legacy is a read-only archive';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS pick_events_legacy_guard_row ON pick_events_legacy;
CREATE TRIGGER pick_events_legacy_guard_row BEFORE INSERT OR UPDATE OR DELETE ON pick_events_legacy
    FOR EACH ROW EXECUTE FUNCTION pick_events_legacy_guard();
DROP TRIGGER IF EXISTS pick_events_legacy_no_truncate ON pick_events_legacy;
CREATE TRIGGER pick_events_legacy_no_truncate BEFORE TRUNCATE ON pick_events_legacy
    FOR EACH STATEMENT EXECUTE FUNCTION pick_events_legacy_guard();

CREATE OR REPLACE VIEW ledger_public AS
SELECT p.id AS seq, p.commitment_hash AS hash, p.prev_hash,
       p.committed_at, p.anchored_at, p.kickoff_at, p.status,
       p.revealed_at, p.reveal_lag_seconds, p.channel_message_id,
       CASE WHEN p.status = 'revealed' THEN p.payload END AS payload,
       CASE WHEN p.status = 'revealed' THEN encode(p.commit_salt, 'hex') END AS salt,
       COALESCE(e.result, CASE WHEN l.created_at IS NOT NULL THEN 'void'::varchar(10) END, p.result)::varchar(10) AS result,
       COALESCE(e.created_at, l.created_at, p.settled_at) AS settled_at
FROM picks p
LEFT JOIN LATERAL (
    SELECT CASE WHEN pe.kind = 'voided' THEN 'void'::varchar(10) ELSE pe.result END AS result,
           pe.created_at
      FROM pick_events pe
     WHERE pe.pick_id = p.id AND pe.kind IN ('graded','voided')
     ORDER BY pe.id DESC LIMIT 1
) e ON true
LEFT JOIN LATERAL (
    SELECT created_at FROM pick_events_legacy pe
     WHERE pe.pick_id = p.id AND pe.kind = 'voided'
     ORDER BY pe.id DESC LIMIT 1
) l ON true;
