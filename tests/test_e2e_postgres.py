"""End-to-end lifecycle test against a REAL Postgres.

The stdlib-only unit tests can't catch integration bugs: the v5 incident
(stuck pending rows, view/column dependency failures, stale imports) all
only reproduced against a live database. This test covers the full path:

    migrate -> seal (x2) -> chain check -> anchor -> reveal -> settle
    -> stats -> verify (recompute hash) -> idempotent replay -> void

Runs only when LEDGER_E2E_DSN is set (CI provides a Postgres service;
locally: LEDGER_E2E_DSN='postgresql://e2e:...@localhost:55434/...' with a
throwaway container). Skipped otherwise, so `pytest` stays green with no
database. No pytest-asyncio needed: the test drives its own event loop.
"""
import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytestmark = pytest.mark.skipif(
    not os.getenv("LEDGER_E2E_DSN"),
    reason="LEDGER_E2E_DSN not set; needs a live Postgres (CI provides one)",
)


def _draft(kickoff_minutes: float):
    return {
        "fixture": "Rosario Central v Boca Juniors",
        "market": "Match Odds",
        "selection": "Rosario Central",
        "odds": 2.10,
        "stake": 1.00,
        "kickoff": datetime.now(timezone.utc) + timedelta(minutes=kickoff_minutes),
    }


async def _lifecycle():
    # ---- 0. Real migration runner against a live, EMPTY database ---------
    # Wipe leftovers from any previous run so the chain starts at genesis.
    os.environ["DATABASE_URL"] = os.environ["LEDGER_E2E_DSN"]
    import asyncpg
    admin = await asyncpg.connect(dsn=os.environ["LEDGER_E2E_DSN"])
    for tbl in ("api_idempotency", "_migrations", "pick_events",
                "pick_events_legacy", "picks",
                "tipsters", "api_keys", "ledger_public", "pick_public"):
        await admin.execute(f'DROP TABLE IF EXISTS "{tbl}" CASCADE')
        await admin.execute(f'DROP VIEW IF EXISTS "{tbl}" CASCADE')
    # Drop every guard/trigger function the schema created, whatever it's named.
    fns = await admin.fetch(
        "SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
        "WHERE n.nspname = 'public' AND prokind = 'f' "
        "AND proname LIKE '%guard%' OR proname LIKE '%no_truncate%'")
    for fn in fns:
        await admin.execute(f'DROP FUNCTION IF EXISTS "{fn[0]}"() CASCADE')
    await admin.close()

    import migrate
    await migrate.bootstrap()
    rc = await migrate.main()
    assert rc == 0, "migration runner failed"

    from db import db
    await db.connect()
    try:
        # ---- 1. Seal two picks; the second must chain onto the first ----
        t1 = await db.get_or_create_tipster(1001, "@e2e_tipster")
        r1 = await db.commit_pick(t1, "@e2e_tipster", _draft(30))
        r2 = await db.commit_pick(t1, "@e2e_tipster", _draft(-1))  # already kicked off
        assert r2["prev_hash"] == r1["hash"], "second pick did not chain onto the first"
        p1, p2 = r1["pick_id"], r2["pick_id"]

        # Atomicity invariant: committed rows exist; no pending rows ever.
        async with db.pool.acquire() as conn:
            statuses = dict(await conn.fetch(
                "SELECT id, status FROM picks WHERE id IN ($1, $2)", p1, p2))
            assert set(statuses.values()) == {"committed"}, f"bad statuses: {statuses}"

        # ---- 2. Worker phase 1: anchors queue and get stamped -------------
        anchors = {a["id"] for a in await db.pending_anchors()}
        assert p1 in anchors and p2 in anchors, "committed picks missing from anchor queue"
        now = datetime.now(timezone.utc)
        await db.mark_anchored(p1, 111, now)
        await db.mark_anchored(p2, 112, now)
        assert await db.pending_anchors() == [], "anchored picks still in queue"

        # Guard: the append-only triggers must reject tampering.
        async with db.pool.acquire() as conn:
            with pytest.raises(Exception, match="append-only"):
                await conn.execute("DELETE FROM picks WHERE id = $1", p1)
            with pytest.raises(Exception):
                await conn.execute("UPDATE picks SET odds = 99 WHERE id = $1", p2)

        # ---- 3. Reveal: only the kicked-off, anchored pick is due ---------
        due = {r["id"]: r for r in await db.due_picks()}
        assert p2 in due and p1 not in due, "due_picks ignored kickoff or anchor state"
        row = due[p2]
        assert row["prev_hash"] == r1["hash"]
        # Recompute the commitment hash exactly like verify.py does.
        payload = row["payload"]
        if isinstance(payload, str):  # JSONB arrives as a JSON string
            payload = json.loads(payload)
        body = json.dumps(payload, separators=(",", ":"),
                          sort_keys=True, ensure_ascii=True)
        h = hashlib.sha256(
            row["prev_hash"].encode() + b"|" + body.encode("utf-8")
            + b"|" + bytes.fromhex(row["salt_hex"])).hexdigest()
        assert h == row["commitment_hash"], "commitment hash does not verify"

        await db.mark_revealed(p2)

        # ---- 4. Settle: graded event chains and feeds stats --------------
        ev = await db.add_event(p2, "graded", "win", None, "@e2e_tipster")
        assert len(ev["hash"]) == 64 and ev["prev_hash"] != ev["hash"]
        rows = await db.settled_rows(1001)
        assert rows and rows[0][0] == "win", f"settled_rows: {rows}"

        # Double-settle is rejected atomically.
        with pytest.raises(ValueError):
            await db.add_event(p2, "graded", "loss", None, "@e2e_tipster")

        # ---- 5. Idempotent API replay writes one pick, one row -----------
        r3 = await db.commit_pick(
            t1, "@e2e_tipster", _draft(30), idem=("e2e-key-1", "deadbeef" * 8))
        prior = await db.idem_get("e2e-key-1")
        assert prior and prior["pick_id"] == r3["pick_id"], "idempotency row not in same tx"
        with pytest.raises(Exception):
            await db.commit_pick(t1, "@e2e_tipster", _draft(30),
                                 idem=("e2e-key-1", "deadbeef" * 8))

        # ---- 6. Void: an unsettled pick voids cleanly via event chain ----
        ev2 = await db.add_event(p1, "voided", None, "e2e: postponed", "@e2e_tipster")
        assert ev2["kind"] == "voided"
        async with db.pool.acquire() as conn:
            v = await conn.fetchval("SELECT result FROM ledger_public WHERE seq = $1", p1)
            assert v == "void", f"ledger_public void resolution: {v}"

        print("E2E OK: seal -> anchor -> reveal -> settle -> verify -> void")
    finally:
        await db.close()


def test_full_lifecycle():
    asyncio.run(_lifecycle())
