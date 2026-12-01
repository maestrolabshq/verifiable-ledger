import json
import os

import asyncpg
from dotenv import load_dotenv

from canonical import GENESIS_HASH, commitment_hash, new_salt, pick_payload

load_dotenv()


class Database:
    def __init__(self):
        self.pool = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASS"),
            database=os.getenv("DB_NAME"),
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            min_size=1,
            max_size=10,
        )

    async def close(self):
        if self.pool:
            await self.pool.close()

    async def get_or_create_tipster(self, telegram_user_id: int, handle: str) -> int:
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                """
                INSERT INTO tipsters (telegram_user_id, handle) VALUES ($1, $2)
                ON CONFLICT (telegram_user_id) DO UPDATE SET handle = EXCLUDED.handle
                RETURNING id
                """,
                telegram_user_id, handle,
            )

    async def commit_pick(self, tipster_id: int, handle: str, draft: dict, anchor) -> dict:
        """Commit a pick onto the global hash chain.

        `anchor` is an async callable(pick_id, hash, prev_hash, committed_at) that posts the
        hash to the public channel and returns the message id. If it raises, the whole
        commit is rolled back so nothing exists that isn't publicly anchored."""
        salt = new_salt()
        kickoff = draft["kickoff"]
        payload = pick_payload(
            tipster=handle,
            fixture=draft["fixture"],
            market=draft["market"],
            selection=draft["selection"],
            odds=str(draft["odds"]),
            stake_units=str(draft["stake"]),
            kickoff_utc=kickoff.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                # Serialise writers so the chain has a single, well-defined tip.
                await conn.execute("SELECT pg_advisory_xact_lock(727001)")
                prev = await conn.fetchval(
                    "SELECT commitment_hash FROM picks ORDER BY id DESC LIMIT 1"
                ) or GENESIS_HASH
                c_hash = commitment_hash(payload, salt, prev)
                row = await conn.fetchrow(
                    """
                    INSERT INTO picks (tipster_id, fixture, market, selection, odds, stake_units,
                                       kickoff_at, commit_salt, prev_hash, commitment_hash, payload)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                    RETURNING id, committed_at
                    """,
                    tipster_id, draft["fixture"], draft["market"], draft["selection"],
                    draft["odds"], draft["stake"], kickoff, salt, prev, c_hash,
                    json.dumps(payload),
                )
                msg_id = await anchor(row["id"], c_hash, prev, row["committed_at"])
                await conn.execute(
                    "UPDATE picks SET channel_message_id = $1 WHERE id = $2", msg_id, row["id"]
                )
        return {"pick_id": row["id"], "hash": c_hash, "prev_hash": prev,
                "committed_at": row["committed_at"], "channel_message_id": msg_id}

    async def get_public(self, pick_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("SELECT * FROM pick_public WHERE id = $1", pick_id)

    async def due_picks(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                """
                SELECT id, payload, encode(commit_salt, 'hex') AS salt_hex, commitment_hash, prev_hash
                FROM picks WHERE status = 'committed' AND kickoff_at <= clock_timestamp()
                ORDER BY id
                """
            )

    async def mark_revealed(self, pick_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE picks SET status = 'revealed', revealed_at = clock_timestamp() "
                "WHERE id = $1 AND status = 'committed'", pick_id)

    async def get_pick_owner(self, pick_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT p.id, p.status, p.result, t.telegram_user_id "
                "FROM picks p JOIN tipsters t ON t.id = p.tipster_id WHERE p.id = $1", pick_id)

    async def settle(self, pick_id: int, result: str) -> bool:
        async with self.pool.acquire() as conn:
            status = await conn.execute(
                "UPDATE picks SET result = $2, settled_at = clock_timestamp() "
                "WHERE id = $1 AND status = 'revealed' AND result IS NULL", pick_id, result)
        return status.endswith("1")

    async def settled_rows(self, telegram_user_id=None):
        q = ("SELECT p.result, p.odds, p.stake_units FROM picks p JOIN tipsters t ON t.id = p.tipster_id "
             "WHERE p.result IS NOT NULL")
        args = []
        if telegram_user_id is not None:
            q += " AND t.telegram_user_id = $1"
            args.append(telegram_user_id)
        async with self.pool.acquire() as conn:
            return [(r[0], r[1], r[2]) for r in await conn.fetch(q, *args)]

    async def is_tipster(self, telegram_user_id: int) -> bool:
        async with self.pool.acquire() as conn:
            return bool(await conn.fetchval(
                "SELECT 1 FROM tipsters WHERE telegram_user_id = $1", telegram_user_id))


db = Database()
