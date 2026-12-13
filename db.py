import json
import os
from datetime import datetime, timezone

import asyncpg
from dotenv import load_dotenv

from canonical import GENESIS_HASH, commitment_hash, new_salt, pick_payload, chain_tip_query
from events import event_hash, event_payload

load_dotenv()


class Database:
    def __init__(self):
        self.pool = None

    async def connect(self):
        dsn = os.getenv("DATABASE_URL")
        if dsn:  # Fly.io managed postgres (postgres:// or postgresql://)
            kwargs = {}
            if "sslmode=" not in dsn:
                kwargs["ssl"] = "require"
            self.pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=10, **kwargs)
            return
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

    async def commit_pick(self, tipster_id: int, handle: str, draft: dict, idem=None,
                          anchor=None) -> dict:
        """Commit a pick onto the global hash chain.

        Two phases so the channel and the DB can never disagree:

        Phase 1 (its own transaction): insert a durable `pending` row with the
        salt, chaining from the last ANCHORED hash (i.e. any committed/revealed
        pick — never another pending row). The row survives any later failure.

        Phase 2 (its own transaction): post the anchor to the public channel,
        then stamp the row `committed` with the final hash and message id. If
        the bot dies mid-phase-2, startup reconciliation repairs the row —
        the channel never holds an orphaned hash."""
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

        # ---- Phase 1: durable pending row ----------------------------------
        # The advisory lock is held ONLY for the insert. No network I/O ever
        # happens under it: the anchor post is a separate phase, so a slow
        # Telegram round-trip can never stall other writers or hog the pool.
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                # Serialise writers so the chain has a single, well-defined tip.
                await conn.execute("SELECT pg_advisory_xact_lock(727001)")
                prev = await conn.fetchval(chain_tip_query()) or GENESIS_HASH
                c_hash = commitment_hash(payload, salt, prev)
                row = await conn.fetchrow(
                    """
                    INSERT INTO picks (tipster_id, fixture, market, selection, odds, stake_units,
                                       kickoff_at, commit_salt, prev_hash, commitment_hash, payload,
                                       status)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,'pending')
                    RETURNING id, committed_at
                    """,
                    tipster_id, draft["fixture"], draft["market"], draft["selection"],
                    draft["odds"], draft["stake"], kickoff, salt, prev, c_hash,
                    json.dumps(payload),
                )

        # ---- Phase 2: anchor, then stamp committed --------------------------
        # Outside the phase-1 transaction. If the anchor raises we still hold
        # the pending row and its hash, so reconciliation re-posts the SAME
        # hash rather than minting a different one — no fork.
        if idem:
            await conn.execute(
                "INSERT INTO api_idempotency (key, request_hash, pick_id) VALUES ($1,$2,$3)",
                idem[0], idem[1], row["id"])
        return {"pick_id": row["id"], "hash": c_hash, "prev_hash": prev,
                "committed_at": row["committed_at"], "channel_message_id": None}

    async def finalize_committed(self, pick_id: int, c_hash: str, msg_id) -> None:
        """Stamp a pending pick as committed once its anchor is public."""
        async with self.pool.acquire() as conn:
            status = await conn.execute(
                "UPDATE picks SET status = 'committed', commitment_hash = $2, channel_message_id = $3 "
                "WHERE id = $1 AND status = 'pending'",
                pick_id, c_hash, msg_id)
            if not status.endswith("1"):
                raise RuntimeError(f"pick #{pick_id} could not be finalized")

    async def pending_picks(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT id, commitment_hash, prev_hash, payload, committed_at "
                "FROM picks WHERE status = 'pending' ORDER BY id")

    async def get_public(self, pick_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("SELECT * FROM pick_public WHERE id = $1", pick_id)

    async def due_picks(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                """
                SELECT id, payload, encode(commit_salt, 'hex') AS salt_hex, commitment_hash, prev_hash
                FROM picks
                WHERE status = 'committed' AND kickoff_at <= clock_timestamp()
                  AND channel_message_id IS NOT NULL
                ORDER BY id
                """
            )

    async def mark_revealed(self, pick_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                "UPDATE picks SET status = 'revealed', revealed_at = clock_timestamp() "
                "WHERE id = $1 AND status = 'committed' "
                "RETURNING reveal_lag_seconds", pick_id)

    async def get_pick_owner(self, pick_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT p.id, p.status, p.result, p.market, p.selection, t.telegram_user_id "
                "FROM picks p JOIN tipsters t ON t.id = p.tipster_id WHERE p.id = $1", pick_id)

    async def settle(self, pick_id: int, result: str) -> bool:
        async with self.pool.acquire() as conn:
            status = await conn.execute(
                "UPDATE picks SET result = $2, settled_at = clock_timestamp() "
                "WHERE id = $1 AND status = 'revealed' AND result IS NULL", pick_id, result)
        return status.endswith("1")

    async def settled_rows(self, telegram_user_id=None):
        # Read via ledger_public so /stats sees event-graded picks, not just
        # the legacy picks.result column.
        q = ("SELECT lp.result, p.odds, p.stake_units "
             "FROM ledger_public lp JOIN picks p ON p.id = lp.seq "
             "JOIN tipsters t ON t.id = p.tipster_id "
             "WHERE lp.result IS NOT NULL")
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

    async def add_event(self, pick_id, kind, result, note, actor) -> dict:
        """Append to the PUBLIC event chain: no salt, sha256(b"event|"+prev|payload)."""
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(727003)")
                pick = await conn.fetchrow(
                    "SELECT commitment_hash, status, result FROM picks WHERE id = $1", pick_id)
                if pick is None:
                    raise LookupError("not_found")
                if kind == "graded":
                    if pick["status"] != "revealed":
                        raise ValueError("not_revealed")
                    if pick["result"] is not None or await conn.fetchval(
                            "SELECT 1 FROM pick_events WHERE pick_id = $1 "
                            "AND kind IN ('graded','voided') LIMIT 1", pick_id):
                        raise ValueError("already_settled")
                prev = await conn.fetchval(
                    "SELECT event_hash FROM pick_events ORDER BY id DESC LIMIT 1") or GENESIS_HASH
                now = datetime.now(timezone.utc).replace(microsecond=0)
                payload = event_payload(
                    pick_id=pick_id, pick_hash=pick["commitment_hash"], kind=kind,
                    result=result, note=note, actor=actor,
                    created_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
                e_hash = event_hash(payload, prev)
                event_id = await conn.fetchval(
                    "INSERT INTO pick_events (pick_id, kind, result, note, actor, payload, "
                    "prev_hash, event_hash, created_at) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) "
                    "RETURNING id",
                    pick_id, kind, result, note, actor, json.dumps(payload), prev, e_hash, now)
        return {"event_id": event_id, "seq": pick_id, "kind": kind, "result": result,
                "note": note, "hash": e_hash, "prev_hash": prev}

    async def has_event(self, pick_id: int, kind: str) -> bool:
        async with self.pool.acquire() as conn:
            return bool(await conn.fetchval(
                "SELECT 1 FROM pick_events WHERE pick_id = $1 AND kind = $2", pick_id, kind))

    async def effective_selection(self, pick_id: int) -> dict:
        """Latest corrected selection/market/odds for a pick, if any (payload JSON)."""
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT payload->'correction' AS correction FROM pick_events
                WHERE pick_id = $1 AND kind = 'corrected' AND payload ? 'correction'
                ORDER BY id DESC LIMIT 1
                """, pick_id)
        return (row["correction"] if row and row["correction"] else None)

    async def settle_void(self, pick_id: int) -> bool:
        """Void a not-yet-graded pick so it drops out of the stats record."""
        async with self.pool.acquire() as conn:
            status = await conn.execute(
                "UPDATE picks SET result = 'void', settled_at = clock_timestamp() "
                "WHERE id = $1 AND result IS NULL", pick_id)
        return status.endswith("1")

    # ------------------------------------------------------ API auth + reads

    async def tipster_for_key(self, key_hash: str):
        """Resolve an api-key hash to its tipster (id, handle, telegram id)."""
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                """
                SELECT t.id, t.handle, t.telegram_user_id
                FROM api_keys k JOIN tipsters t ON t.id = k.tipster_id
                WHERE k.key_hash = $1 AND NOT k.revoked
                """, key_hash)

    async def issue_api_key(self, telegram_user_id: int, key_hash: str) -> None:
        """Attach (or rotate) the api key for a tipster. Owner-side only."""
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                tipster = await conn.fetchrow(
                    "SELECT id FROM tipsters WHERE telegram_user_id = $1", telegram_user_id)
                if not tipster:
                    raise LookupError(f"no tipster with telegram id {telegram_user_id}")
                await conn.execute(
                    "DELETE FROM api_keys WHERE tipster_id = $1", tipster["id"])
                await conn.execute(
                    "INSERT INTO api_keys (tipster_id, key_hash) VALUES ($1,$2)",
                    tipster["id"], key_hash)

    async def public_chain(self):
        """All chain-visible picks, oldest first (for GET /ledger)."""
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT * FROM pick_public ORDER BY id")

    # ------------------------------------------------------ outbox (worker.py)

    async def pending_anchors(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT id, commitment_hash, kickoff_at FROM picks "
                "WHERE channel_message_id IS NULL ORDER BY id")

    async def mark_anchored(self, pick_id, message_id, anchored_at):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE picks SET channel_message_id = $2, anchored_at = $3 "
                "WHERE id = $1 AND channel_message_id IS NULL", pick_id, message_id, anchored_at)

    async def pending_event_anchors(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT id, pick_id, kind, payload, prev_hash, event_hash FROM pick_events "
                "WHERE channel_message_id IS NULL ORDER BY id")

    async def mark_event_anchored(self, event_id, message_id, anchored_at):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE pick_events SET channel_message_id = $2, anchored_at = $3 "
                "WHERE id = $1 AND channel_message_id IS NULL", event_id, message_id, anchored_at)

    # ------------------------------------------------------ reads (ledger_public)

    async def ledger_page(self, before=None, limit=50):
        async with self.pool.acquire() as conn:
            return await conn.fetch(
                "SELECT * FROM ledger_public WHERE ($1::int IS NULL OR seq < $1) "
                "ORDER BY seq DESC LIMIT $2", before, limit)

    async def ledger_one(self, seq):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("SELECT * FROM ledger_public WHERE seq = $1", seq)

    async def ledger_all(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("SELECT * FROM ledger_public ORDER BY seq")

    async def chain_head(self):
        # Last ANCHORED pick: the head on the page must match the channel.
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT id AS seq, commitment_hash AS hash FROM picks "
                "WHERE channel_message_id IS NOT NULL ORDER BY id DESC LIMIT 1")

    # ------------------------------------------------------ idempotency + rate

    async def idem_get(self, key):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow(
                "SELECT request_hash, pick_id FROM api_idempotency WHERE key = $1", key)

    async def writes_last_hour(self, telegram_user_id):
        async with self.pool.acquire() as conn:
            return await conn.fetchval(
                "SELECT count(*) FROM picks p JOIN tipsters t ON t.id = p.tipster_id "
                "WHERE t.telegram_user_id = $1 "
                "AND p.committed_at > clock_timestamp() - interval '1 hour'", telegram_user_id)


db = Database()
