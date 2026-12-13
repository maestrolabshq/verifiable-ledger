ALTER TABLE picks ADD COLUMN IF NOT EXISTS anchored_at TIMESTAMPTZ;

UPDATE picks SET anchored_at = committed_at
 WHERE channel_message_id IS NOT NULL AND anchored_at IS NULL;

-- ledger_public (from an earlier hand-applied v5 on some databases) depends
-- on the old reveal_lag_seconds column; drop it first. 005 recreates the view.
DROP VIEW IF EXISTS ledger_public;
ALTER TABLE picks DROP COLUMN IF EXISTS reveal_lag_seconds;
ALTER TABLE picks ADD COLUMN reveal_lag_seconds INTEGER GENERATED ALWAYS AS (
    CASE WHEN revealed_at IS NOT NULL
         THEN GREATEST(0, EXTRACT(EPOCH FROM (revealed_at - kickoff_at)))::INTEGER END
) STORED;

CREATE OR REPLACE FUNCTION picks_guard_anchor() RETURNS trigger AS $$
BEGIN
    IF NEW.anchored_at IS DISTINCT FROM OLD.anchored_at AND OLD.anchored_at IS NOT NULL THEN
        RAISE EXCEPTION 'anchored_at is write-once';
    END IF;
    IF OLD.status = 'committed' AND NEW.status = 'revealed'
       AND NEW.channel_message_id IS NULL THEN
        RAISE EXCEPTION 'cannot reveal a pick that was never anchored';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS picks_guard_anchor_row ON picks;
CREATE TRIGGER picks_guard_anchor_row BEFORE UPDATE ON picks
    FOR EACH ROW EXECUTE FUNCTION picks_guard_anchor();
