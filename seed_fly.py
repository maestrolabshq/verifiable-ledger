#!/usr/bin/env python3
"""Import complete pick records into an empty Fly database.

Public exports omit private and operational data and cannot be used here.
This imports picks only, not event history; use a PostgreSQL backup to migrate
an existing ledger.
"""
import asyncio
import json
import os
import sys
from datetime import datetime
from decimal import Decimal

import asyncpg

import migrate
from verify import check_chain

SEED_FILE = "/app/seed.json"


async def dsn_kwargs():
    dsn = os.getenv("DATABASE_URL")
    kw = {} if "sslmode=" in dsn else {"ssl": "require"}
    return dsn, kw


def validate_seed_entries(entries):
    problems = check_chain(entries)
    if problems:
        raise ValueError("refusing to seed an invalid pick chain: " + "; ".join(problems))

    required = ("tipster_telegram_user_id", "tipster_handle", "committed_at",
                "revealed_at", "channel_message_id", "anchored_at", "result", "settled_at")
    for entry in entries:
        if (entry.get("status") not in ("committed", "revealed")
                or not entry.get("payload") or not entry.get("salt")):
            raise ValueError(
                f"pick #{entry.get('id', '?')} lacks payload or salt; "
                "public exports cannot safely seed sealed picks")
        missing = [field for field in required if field not in entry]
        if missing:
            raise ValueError(f"pick #{entry['id']} missing operational metadata: {', '.join(missing)}")
        payload = entry["payload"]
        if any(not payload.get(key) for key in
               ("fixture", "market", "selection", "odds", "stake_units", "kickoff_utc")):
            raise ValueError(
                f"pick #{entry['id']} is missing required payload fields")
        if (not isinstance(entry["tipster_telegram_user_id"], int)
                or not entry["tipster_handle"] or not entry["committed_at"]):
            raise ValueError(f"pick #{entry['id']} is missing its original tipster")
        if entry["channel_message_id"] is not None and (
                not isinstance(entry["channel_message_id"], int) or entry["channel_message_id"] <= 0):
            raise ValueError(f"pick #{entry['id']} has an invalid channel message id")
        if (entry["channel_message_id"] is None) != (entry["anchored_at"] is None):
            raise ValueError(f"pick #{entry['id']} has incomplete anchor metadata")
        if entry["status"] == "revealed" and (
                entry["revealed_at"] is None or entry["channel_message_id"] is None):
            raise ValueError(f"pick #{entry['id']} has incomplete reveal or anchor metadata")
        if entry["status"] == "committed" and entry["revealed_at"] is not None:
            raise ValueError(f"pick #{entry['id']} is committed but has a reveal timestamp")
        if entry["result"] not in (None, "win", "loss", "void", "push"):
            raise ValueError(f"pick #{entry['id']} has an invalid result")
        if (entry["result"] is None) != (entry["settled_at"] is None):
            raise ValueError(f"pick #{entry['id']} has incomplete settlement metadata")
        if entry["result"] is not None and entry["status"] != "revealed":
            raise ValueError(f"pick #{entry['id']} is settled but not revealed")
        for field in ("committed_at", "revealed_at", "anchored_at", "settled_at"):
            if entry[field] is not None:
                _timestamp(entry[field])
        _timestamp(payload["kickoff_utc"])


def _timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("timestamps must include a timezone")
    return dt


async def seed(conn):
    with open(SEED_FILE) as f:
        entries = json.load(f)
    validate_seed_entries(entries)
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(727001)")
        if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM picks)"):
            raise ValueError("seed target must not contain picks")
        for e in entries:
            payload = e["payload"]
            tipster_id = await conn.fetchval(
                "INSERT INTO tipsters (telegram_user_id, handle) VALUES ($1, $2) "
                "ON CONFLICT (telegram_user_id) DO UPDATE SET handle = EXCLUDED.handle "
                "RETURNING id", e["tipster_telegram_user_id"], e["tipster_handle"])
            await conn.execute(
                """
                INSERT INTO picks (id, tipster_id, fixture, market, selection, odds,
                                   stake_units, kickoff_at, commit_salt, prev_hash,
                                   commitment_hash, payload, status, committed_at,
                                   revealed_at, channel_message_id, anchored_at, result, settled_at)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19)
                """,
                e["id"], tipster_id, payload["fixture"], payload["market"], payload["selection"],
                Decimal(payload["odds"]), Decimal(payload["stake_units"]), _timestamp(payload["kickoff_utc"]),
                bytes.fromhex(e["salt"]), e["prev_hash"], e["hash"], json.dumps(payload),
                e["status"], _timestamp(e["committed_at"]),
                _timestamp(e["revealed_at"]) if e["revealed_at"] else None,
                e["channel_message_id"], _timestamp(e["anchored_at"]) if e["anchored_at"] else None,
                e["result"], _timestamp(e["settled_at"]) if e["settled_at"] else None)
        if entries:
            await conn.execute(
                "SELECT setval(pg_get_serial_sequence('picks','id'), "
                "GREATEST((SELECT MAX(id) FROM picks), "
                "nextval(pg_get_serial_sequence('picks','id'))), true)")
    print(f"seeded {len(entries)} picks", flush=True)


async def main():
    await migrate.bootstrap()
    await migrate.main()
    dsn, kw = await dsn_kwargs()
    conn = await asyncpg.connect(dsn=dsn, **kw)
    if os.path.exists(SEED_FILE):
        await seed(conn)
    else:
        print("no seed.json; migrations only", flush=True)
    # sanity: chain head
    row = await conn.fetchrow(
        "SELECT id, commitment_hash FROM picks ORDER BY id DESC LIMIT 1")
    if row:
        print(f"chain head: pick #{row['id']} {row['commitment_hash'][:16]}…", flush=True)
    else:
        print("chain is empty", flush=True)
    await conn.close()

if __name__ == "__main__":
    asyncio.run(main())
    sys.exit(0)
