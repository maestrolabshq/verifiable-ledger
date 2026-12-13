#!/usr/bin/env python3
"""Seed the Fly Postgres from the local chain export (/v1/ledger.json shape),
then run all pending migrations.

Order matters: migrations bring the schema to v5; the seed writes the seven
real picks with their hashes byte-for-byte (hashes never change in transit).
"""
import asyncio
import json
import os
import sys

import asyncpg

SEED_FILE = "/app/seed.json"


async def dsn_kwargs():
    dsn = os.getenv("DATABASE_URL")
    kw = {} if "sslmode=" in dsn else {"ssl": "require"}
    return dsn, kw


async def apply_migrations(conn):
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS _migrations (name TEXT PRIMARY KEY, applied_at "
        "TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())")
    migdir = "/app/migrations"
    for name in sorted(os.listdir(migdir)):
        if not name.endswith(".sql"):
            continue
        done = await conn.fetchval("SELECT 1 FROM _migrations WHERE name = $1", name)
        if done:
            continue
        sql = open(os.path.join(migdir, name)).read()
        async with conn.transaction():
            await conn.execute(sql)
            await conn.execute(
                "INSERT INTO _migrations (name) VALUES ($1) ON CONFLICT (name) DO NOTHING",
                name)
        print(f"applied {name}", flush=True)


async def seed(conn):
    with open(SEED_FILE) as f:
        entries = json.load(f)
    n = 0
    for e in entries:
        pid = e["id"]
        exists = await conn.fetchval("SELECT 1 FROM picks WHERE id = $1", pid)
        if exists:
            continue
        # pick_public/ledger_public rows only carry committed hash data +, when
        # revealed, payload/salt. Reconstruct enough for a byte-identical chain:
        #   tipster: single-owner ledger -> one tipster row is created and reused
        #   fixture/market/selection: from the payload when revealed
        #   odds/stake: seeded as nulls in the payload; commit holds the hash
        payload = e.get("payload") or {}
        salt_hex = e.get("salt") or ""
        tipster_id = await conn.fetchval(
            "INSERT INTO tipsters (telegram_user_id, handle) VALUES ($1, $2) "
            "ON CONFLICT (telegram_user_id) DO UPDATE SET handle = EXCLUDED.handle "
            "RETURNING id", 0, "@seeded")
        await conn.execute(
            """
            INSERT INTO picks (id, tipster_id, fixture, market, selection, odds,
                               stake_units, kickoff_at, commit_salt, prev_hash,
                               commitment_hash, payload, status, committed_at,
                               revealed_at, channel_message_id, anchored_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,
                    COALESCE($8::timestamptz, now()),
                    $9,$10,$11,$12,$13,
                    COALESCE($14::timestamptz, clock_timestamp()),
                    $15, NULL, clock_timestamp())
            """,
            pid, tipster_id,
            payload.get("fixture", "seeded pick"), payload.get("market", "seeded"),
            payload.get("selection", "seeded"), None, None,
            payload.get("kickoff_utc"),
            bytes.fromhex(salt_hex) if salt_hex else bytes(16),
            e["prev_hash"], e["hash"], json.dumps(payload),
            "revealed" if e["status"] == "revealed" else "committed",
            None, None)
        n += 1
    print(f"seeded {n} picks", flush=True)


async def main():
    dsn, kw = await dsn_kwargs()
    conn = await asyncpg.connect(dsn=dsn, **kw)
    await apply_migrations(conn)
    if os.path.exists(SEED_FILE):
        await seed(conn)
    else:
        print("no seed.json; migrations only", flush=True)
    # sanity: chain head
    row = await conn.fetchrow(
        "SELECT id, commitment_hash FROM picks ORDER BY id DESC LIMIT 1")
    print(f"chain head: pick #{row['id']} {row['commitment_hash'][:16]}…", flush=True)
    await conn.close()

if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0)
