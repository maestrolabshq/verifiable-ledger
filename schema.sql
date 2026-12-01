-- Append-only ledger schema. Applied automatically by docker-compose on first start.

CREATE TABLE tipsters (
    id SERIAL PRIMARY KEY,
    telegram_user_id BIGINT UNIQUE NOT NULL,
    handle VARCHAR(64) NOT NULL
);

CREATE TABLE picks (
    id SERIAL PRIMARY KEY,
    tipster_id INT NOT NULL REFERENCES tipsters(id),
    fixture VARCHAR(50) NOT NULL,
    market VARCHAR(50) NOT NULL,
    selection VARCHAR(50) NOT NULL,
    odds NUMERIC(7,2) NOT NULL CHECK (odds > 1),
    stake_units NUMERIC(6,2) NOT NULL CHECK (stake_units > 0),
    kickoff_at TIMESTAMPTZ NOT NULL,
    commit_salt BYTEA NOT NULL,
    prev_hash CHAR(64) NOT NULL,
    commitment_hash CHAR(64) NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'committed' CHECK (status IN ('committed', 'revealed')),
    committed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    revealed_at TIMESTAMPTZ,
    channel_message_id BIGINT,
    result VARCHAR(10) CHECK (result IN ('win', 'loss', 'void', 'push')),
    settled_at TIMESTAMPTZ
);

-- Only the hash chain data and kickoff are public before reveal.
-- Payload, salt and pick details stay NULL until status = 'revealed'.
CREATE VIEW pick_public AS
SELECT
    id,
    commitment_hash,
    prev_hash,
    committed_at,
    kickoff_at,
    status,
    revealed_at,
    channel_message_id,
    result,
    settled_at,
    CASE WHEN status = 'revealed' THEN payload END AS payload,
    CASE WHEN status = 'revealed' THEN encode(commit_salt, 'hex') END AS salt_hex
FROM picks;

CREATE FUNCTION picks_guard() RETURNS trigger AS $$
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
       OR NEW.commitment_hash IS DISTINCT FROM OLD.commitment_hash
       OR NEW.payload IS DISTINCT FROM OLD.payload
       OR NEW.committed_at IS DISTINCT FROM OLD.committed_at THEN
        RAISE EXCEPTION 'picks is append-only: committed fields cannot be modified';
    END IF;

    IF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NOT (OLD.status = 'committed' AND NEW.status = 'revealed') THEN
            RAISE EXCEPTION 'invalid status transition % -> %', OLD.status, NEW.status;
        END IF;
        IF NEW.kickoff_at > clock_timestamp() THEN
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

CREATE TRIGGER picks_guard_row BEFORE UPDATE OR DELETE ON picks
    FOR EACH ROW EXECUTE FUNCTION picks_guard();

CREATE FUNCTION picks_no_truncate() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'picks is append-only: TRUNCATE is not allowed';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER picks_no_truncate BEFORE TRUNCATE ON picks
    FOR EACH STATEMENT EXECUTE FUNCTION picks_no_truncate();
