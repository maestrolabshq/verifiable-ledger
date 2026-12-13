CREATE INDEX IF NOT EXISTS idx_picks_unanchored ON picks (id) WHERE channel_message_id IS NULL;

CREATE OR REPLACE VIEW ledger_public AS
SELECT p.id AS seq, p.commitment_hash AS hash, p.prev_hash,
       p.committed_at, p.anchored_at, p.kickoff_at, p.status,
       p.revealed_at, p.reveal_lag_seconds, p.channel_message_id,
       CASE WHEN p.status = 'revealed' THEN p.payload END AS payload,
       CASE WHEN p.status = 'revealed' THEN encode(p.commit_salt, 'hex') END AS salt,
       COALESCE(e.result, p.result) AS result,
       COALESCE(e.created_at, p.settled_at) AS settled_at
FROM picks p
LEFT JOIN LATERAL (
    SELECT CASE WHEN kind = 'voided' THEN 'void'
                ELSE COALESCE(correction->>'result', p.result) END AS result,
           created_at
      FROM pick_events pe
     WHERE pe.pick_id = p.id AND pe.kind IN ('graded','voided')
     ORDER BY pe.id DESC LIMIT 1
) e ON true;
