CREATE INDEX IF NOT EXISTS idx_picks_unanchored ON picks (id) WHERE channel_message_id IS NULL;
