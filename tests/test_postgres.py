import asyncio
import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import asyncpg
import pytest

from canonical import GENESIS_HASH, commitment_hash
from db import Database
import seed_fly

ROOT = Path(__file__).resolve().parents[1]
DSN = os.getenv("LEDGER_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="LEDGER_TEST_DATABASE_URL is not set")


@asynccontextmanager
async def isolated_schema():
    conn = await asyncpg.connect(DSN)
    schema = "ledger_test_" + uuid.uuid4().hex
    await conn.execute(f'CREATE SCHEMA "{schema}"')
    try:
        await conn.execute(f'SET search_path TO "{schema}"')
        await conn.execute((ROOT / "schema.sql").read_text())
        yield conn, schema
    finally:
        await conn.execute(f'DROP SCHEMA "{schema}" CASCADE')
        await conn.close()


async def apply_migrations(conn):
    for path in sorted((ROOT / "migrations").glob("*.sql")):
        async with conn.transaction():
            await conn.execute(path.read_text())


def test_legacy_void_is_preserved_in_public_record():
    async def run():
        async with isolated_schema() as (conn, schema):
            await conn.execute(
                "INSERT INTO tipsters (telegram_user_id, handle) VALUES (42, '@tipster');"
                "INSERT INTO picks (tipster_id, fixture, market, selection, odds, stake_units, "
                "kickoff_at, commit_salt, prev_hash, commitment_hash, payload, status, result) "
                "VALUES (1, 'A v B', 'Market', 'A', 2, 1, now() - interval '1 day', "
                "decode(repeat('01', 16), 'hex'), repeat('0', 64), repeat('a', 64), "
                "'{}', 'revealed', 'win');"
                "INSERT INTO pick_events (pick_id, kind, reason, event_salt, prev_hash, "
                "event_hash, payload, created_by) VALUES "
                "(1, 'voided', 'postponed', decode(repeat('02',16),'hex'), repeat('0',64), "
                "repeat('b',64), '{}', 42)")
            await apply_migrations(conn)
            assert await conn.fetchval("SELECT result FROM ledger_public WHERE seq=1") == "void"
            assert await conn.fetchval("SELECT reason FROM pick_events_legacy") == "postponed"
            publish_script = (ROOT / "scripts" / "05-publish.sh").read_text()
            publish_sql = publish_script.split('-At -v ON_ERROR_STOP=1 -c "', 1)[1].split(
                ';" > "$RAW"', 1)[0]
            exported = json.loads(await conn.fetchval(publish_sql))
            assert exported[0]["id"] == 1 and exported[0]["result"] == "void"
            with pytest.raises(asyncpg.RaiseError, match="read-only archive"):
                await conn.execute("DELETE FROM pick_events_legacy")
            with pytest.raises(asyncpg.RaiseError, match="read-only archive"):
                await conn.execute("TRUNCATE pick_events_legacy")

            db = Database()
            db.pool = await asyncpg.create_pool(DSN, server_settings={"search_path": schema})
            try:
                assert (await db.get_pick_owner(1))["result"] == "void"
                assert await db.has_event(1, "voided")
                with pytest.raises(ValueError, match="already_settled"):
                    await db.add_event(1, "graded", "win", None, "@tipster")
                await db.add_event(1, "corrected", None, "note", "@tipster")
                pick = await db.commit_pick(1, "@tipster", {
                    "fixture": "C v D", "market": "Market", "selection": "C",
                    "odds": Decimal("2.00"), "stake": Decimal("1.00"),
                    "kickoff": datetime.now(timezone.utc) + timedelta(days=1),
                })
                assert pick["prev_hash"] == "a" * 64
            finally:
                await db.close()
    asyncio.run(run())


def test_upgrade_without_legacy_event_table():
    async def run():
        async with isolated_schema() as (conn, _):
            await conn.execute("DROP TABLE pick_events")
            await apply_migrations(conn)
            assert await conn.fetchval("SELECT count(*) FROM pick_events_legacy") == 0
    asyncio.run(run())


def test_ambiguous_legacy_correction_stops_upgrade():
    async def run():
        async with isolated_schema() as (conn, _):
            await conn.execute(
                "INSERT INTO tipsters (telegram_user_id, handle) VALUES (42, '@tipster');"
                "INSERT INTO picks (tipster_id, fixture, market, selection, odds, stake_units, "
                "kickoff_at, commit_salt, prev_hash, commitment_hash, payload) "
                "VALUES (1, 'A v B', 'Market', 'A', 2, 1, now(), "
                "decode(repeat('01',16),'hex'), repeat('0',64), repeat('a',64), '{}');"
                "INSERT INTO pick_events (pick_id, kind, reason, correction, event_salt, prev_hash, "
                "event_hash, payload, created_by) VALUES "
                "(1, 'corrected', 'changed', '{\"selection\":\"B\"}', "
                "decode(repeat('02',16),'hex'), repeat('0',64), repeat('b',64), '{}', 42)")
            with pytest.raises(asyncpg.RaiseError, match="manual reconciliation"):
                await apply_migrations(conn)
            assert await conn.fetchval("SELECT count(*) FROM pick_events_legacy") == 1
            with pytest.raises(asyncpg.RaiseError, match="read-only archive"):
                await conn.execute("DELETE FROM pick_events_legacy")
    asyncio.run(run())


def test_seed_preserves_anchor_and_tipster(tmp_path, monkeypatch):
    async def run():
        async with isolated_schema() as (conn, _):
            await apply_migrations(conn)
            payload = {"fixture": "A v B", "market": "Market", "selection": "A",
                       "odds": "2.00", "stake_units": "1.00",
                       "kickoff_utc": "2026-12-05T15:00:00Z"}
            salt = bytes(range(16))
            entry = {
                "id": 8, "prev_hash": GENESIS_HASH,
                "hash": commitment_hash(payload, salt), "payload": payload, "salt": salt.hex(),
                "status": "revealed", "tipster_telegram_user_id": 42, "tipster_handle": "@tipster",
                "committed_at": "2026-12-01T12:00:00Z", "anchored_at": "2026-12-01T12:00:01Z",
                "channel_message_id": 123, "revealed_at": "2026-12-05T15:00:00Z",
                "result": "win", "settled_at": "2026-12-05T18:00:00Z",
            }
            path = tmp_path / "seed.json"
            path.write_text(json.dumps([entry]))
            monkeypatch.setattr(seed_fly, "SEED_FILE", str(path))
            await seed_fly.seed(conn)
            row = await conn.fetchrow(
                "SELECT p.channel_message_id, p.anchored_at, p.odds, p.result, t.telegram_user_id "
                "FROM picks p JOIN tipsters t ON t.id=p.tipster_id")
            assert row["channel_message_id"] == 123 and row["telegram_user_id"] == 42
            assert row["anchored_at"].isoformat() == "2026-12-01T12:00:01+00:00"
            assert row["odds"] == Decimal("2.00") and row["result"] == "win"
            assert await conn.fetchval(
                "SELECT count(*) FROM picks WHERE channel_message_id IS NULL") == 0
            assert await conn.fetchval("SELECT nextval(pg_get_serial_sequence('picks','id'))") > 8
            with pytest.raises(ValueError, match="must not contain picks"):
                await seed_fly.seed(conn)
    asyncio.run(run())
