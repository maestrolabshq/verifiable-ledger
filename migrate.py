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


async def main() -> int:
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        print("DATABASE_URL not set", file=sys.stderr)
        return 2
    if "sslmode=" not in dsn:
        # asyncpg: ssl in query string is not parsed; pass via kwargs
        conn = await asyncpg.connect(dsn=dsn, ssl="require")
    else:
        conn = await asyncpg.connect(dsn=dsn)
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
    dsn = os.getenv("DATABASE_URL")
    kwargs = {} if "sslmode=" in dsn else {"ssl": "require"}
    conn = await asyncpg.connect(dsn=dsn, **kwargs)
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS _migrations (name TEXT PRIMARY KEY, applied_at "
        "TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp())")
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
