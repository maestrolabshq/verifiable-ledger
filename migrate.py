#!/usr/bin/env python3
"""One-shot migration runner: applies migrations/*.sql in filename order.

Run inside a Fly machine (which can reach the DB over .flycast):
    python migrate.py            # apply all pending migrations
Used as the data-cutover path to the managed Postgres.
"""
import asyncio
import os
import sys

import asyncpg

HERE = os.path.dirname(os.path.abspath(__file__))


def resolve_dsn() -> str:
    """Fly sets DATABASE_URL; compose sets discrete DB_* vars. Accept either."""
    dsn = os.getenv("DATABASE_URL")
    if dsn:
        return dsn
    user = os.getenv("DB_USER", "ledger")
    pw = os.getenv("DB_PASS", "")
    name = os.getenv("DB_NAME", "ledger")
    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "5432")
    if pw:
        import urllib.parse
        pw = urllib.parse.quote(pw, safe="")
    return f"postgresql://{user}:{pw}@{host}:{port}/{name}"


def _ssl_kwargs(dsn: str) -> dict:
    """Force SSL only for Fly-style DATABASE_URL DSNs (no explicit sslmode
    and a *.flycast / *.internal host). Local DSNs — compose DB_* vars, CI
    services, LEDGER_E2E_DSN — point at plaintext Postgres containers.
    asyncpg does not parse sslmode from the query string, hence kwargs."""
    if "sslmode=" in dsn:
        return {}
    host = dsn.rsplit("@", 1)[-1].split("/")[0].split(":")[0]
    if ".flycast" in host or ".internal" in host:
        return {"ssl": "require"}
    return {}


async def main() -> int:
    dsn = resolve_dsn()
    conn = await asyncpg.connect(dsn=dsn, **_ssl_kwargs(dsn))
    migdir = os.path.join(HERE, "migrations")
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
        print(f"applied {name}")
    await conn.close()
    return 0


async def bootstrap() -> None:
    """Ensure _migrations table + baseline schema exist before migrations run."""
    dsn = resolve_dsn()
    conn = await asyncpg.connect(dsn=dsn, **_ssl_kwargs(dsn))
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS _migrations (name TEXT PRIMARY KEY, applied_at "
        "TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())")
    # Schema-state pre-mark for 005 only. A database that predates the runner
    # may already hold the NEW pick_events shape (005 was applied by hand).
    # Detected by shape (005 adds result + note), never by mere existence:
    # schema.sql still creates the OLD v4-shaped pick_events, and marking 005
    # on that would skip the rebuild and leave 006 failing on missing columns.
    # 003 (CREATE INDEX IF NOT EXISTS) and 006 (ALTER to fixed widths +
    # DROP VIEW IF EXISTS / CREATE VIEW) are safe to run on any shape, so
    # they are never pre-marked — 006 must run on every database.
    cols = await conn.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'pick_events'")
    if {"result", "note"} <= {r[0] for r in cols}:
        await conn.execute(
            "INSERT INTO _migrations (name) VALUES ('005_event_chain.sql') "
            "ON CONFLICT (name) DO NOTHING")
    # Baseline: if picks table is missing entirely, apply schema.sql as migration 000.
    exists = await conn.fetchval(
        "SELECT 1 FROM information_schema.tables WHERE table_name = 'picks'")
    if not exists:
        sql = open(os.path.join(HERE, "schema.sql")).read()
        async with conn.transaction():
            await conn.execute(sql)
            await conn.execute("INSERT INTO _migrations (name) VALUES ('000-schema.sql')")
        print("applied 000-schema.sql (baseline)")
    await conn.close()


if __name__ == "__main__":
    asyncio.run(bootstrap())
    sys.exit(asyncio.run(main()))
