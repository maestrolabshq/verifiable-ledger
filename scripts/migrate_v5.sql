-- migrate_v5.sql — upgrade an existing v4 ledger database to v5.
-- Idempotent-ish: run once against the live DB. New installs get all of this
-- from schema.sql automatically (docker-entrypoint-initdb.d, fresh volume only).

-- Wider text limits (was 50/50/50)
ALTER TABLE picks ALTER COLUMN fixture TYPE VARCHAR(140);
ALTER TABLE picks ALTER COLUMN selection TYPE VARCHAR(80);

-- 'pending' status for two-phase commits
ALTER TABLE picks DROP CONSTRAINT IF EXISTS picks_status_check;
ALTER TABLE picks ADD CONSTRAINT picks_status_check
    CHECK (status IN ('pending', 'committed', 'revealed'));

-- Corrected guard: pending -> committed allowed; commitment_hash stampable while pending
CREATE OR REPLACE FUNCTION picks_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'picks is append-only: DELETE is not allowed';
    END IF;

    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.tipster_id IS DISTINCT FROM OLD.tipster_id
       OR NEW.fixture IS DISTINCT FROM OLD.fixture
       OR NEW.market IS DISTINCT FROM OLD.market
       OR NEW.selection IS DISTINCT FROM OLD.selection
       OR NEW.odds IS DISTINCT FROM OLD.odds
       OR NEW.stake_units IS DISTINCT FROM OLD.stake_units
       OR NEW.kickoff_at IS DISTINCT FROM OLD.kickoff_at
       OR NEW.commit_salt IS DISTINCT FROM OLD.commit_salt
       OR NEW.prev_hash IS DISTINCT FROM OLD.prev_hash
       OR (OLD.status <> 'pending' AND NEW.commitment_hash IS DISTINCT FROM OLD.commitment_hash)
       OR NEW.payload IS DISTINCT FROM OLD.payload
       OR NEW.committed_at IS DISTINCT FROM OLD.committed_at THEN
        RAISE EXCEPTION 'picks is append-only: committed fields cannot be modified';
    END IF;

    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (OLD.status = 'committed' AND NEW.status = 'revealed')
           AND NOT (OLD.status = 'pending' AND NEW.status = 'committed') THEN
            RAISE EXCEPTION 'invalid status transition % -> %', OLD.status, NEW.status;
        END IF;
        IF OLD.status = 'committed' AND NEW.status = 'revealed' AND NEW.kickoff_at > clock_timestamp() THEN
            RAISE EXCEPTION 'cannot reveal before kickoff';
        END IF;
    END IF;
    IF NEW.revealed_at IS DISTINCT FROM OLD.revealed_at AND OLD.revealed_at IS NOT NULL THEN
        RAISE EXCEPTION 'revealed_at is write-once';
    END IF;
    IF NEW.channel_message_id IS DISTINCT FROM OLD.channel_message_id AND OLD.channel_message_id IS NOT NULL THEN
        RAISE EXCEPTION 'channel_message_id is write-once';
    END IF;
    IF NEW.result IS DISTINCT FROM OLD.result THEN
        IF OLD.result IS NOT NULL THEN
            RAISE EXCEPTION 'result is write-once';
        END IF;
        IF NEW.status <> 'revealed' THEN
            RAISE EXCEPTION 'only revealed picks can be settled';
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Append-only correction events, chained onto the same global chain
CREATE TABLE IF NOT EXISTS pick_events (
    id SERIAL PRIMARY KEY,
    pick_id INT NOT NULL REFERENCES picks(id),
    kind VARCHAR(20) NOT NULL CHECK (kind IN ('voided', 'corrected', 'graded')),
    reason TEXT NOT NULL,
    correction JSONB,
    event_salt BYTEA NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    event_hash CHAR(64) NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    created_by BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

DROP TRIGGER IF EXISTS pick_events_guard_row ON pick_events;
CREATE TRIGGER pick_events_guard_row BEFORE UPDATE OR DELETE ON pick_events
    FOR EACH ROW EXECUTE FUNCTION pick_events_guard();

CREATE OR REPLACE FUNCTION pick_events_guard() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'pick_events is append-only';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION pick_events_guard() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' OR TG_OP = 'UPDATE' THEN
        RAISE EXCEPTION 'pick_events is append-only';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS pick_events_no_truncate ON pick_events;
CREATE TRIGGER pick_events_no_truncate BEFORE TRUNCATE ON pick_events
    FOR EACH STATEMENT EXECUTE FUNCTION pick_events_no_truncate();

CREATE OR REPLACE FUNCTION pick_events_no_truncate() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'pick_events is append-only: TRUNCATE is not allowed';
END;
$$ LANGUAGE plpgsql;

-- Per-tipster API keys (hashed)
CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    tipster_id INT NOT NULL UNIQUE REFERENCES tipsters(id),
    key_hash CHAR(64) NOT NULL UNIQUE,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- Hot-path indexes
CREATE INDEX IF NOT EXISTS idx_picks_status_kickoff ON picks (status, kickoff_at);
CREATE INDEX IF NOT EXISTS idx_picks_tipster ON picks (tipster_id);
CREATE INDEX IF NOT EXISTS idx_pick_events_pick ON pick_events (pick_id);
