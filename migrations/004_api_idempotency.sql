CREATE TABLE IF NOT EXISTS api_idempotency (
    key VARCHAR(128) PRIMARY KEY,
    request_hash CHAR(64) NOT NULL,
    pick_id INT NOT NULL REFERENCES picks(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);
