ALTER TABLE picks ALTER COLUMN fixture TYPE VARCHAR(140);
ALTER TABLE picks ALTER COLUMN selection TYPE VARCHAR(80);

-- Rebuild ledger_public with event-aware result resolution (voided -> void).
-- Drop the old view first: it may exist in a v4 database that pre-dates 005.
DROP VIEW IF EXISTS ledger_public;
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
    SELECT CASE WHEN pe.kind = 'voided' THEN 'void'::varchar(10) ELSE pe.result END AS result,
           pe.created_at
      FROM pick_events pe
     WHERE pe.pick_id = p.id AND pe.kind IN ('graded','voided')
     ORDER BY pe.id DESC LIMIT 1
) e ON true;
