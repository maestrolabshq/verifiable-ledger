"""Single poster: pick anchors, event anchors, reveals. Run exactly one.

The reveal no longer depends on the bot being up: this worker owns ALL channel
posting. Anchors must reach the channel in chain order (a failure raises and
the sweep retries); reveals are best-effort per pick and retried next sweep.
"""
import asyncio
import json
import logging
import os

from dotenv import load_dotenv
from telegram import Bot

from canonical import GENESIS_HASH
from db import db
from messages import anchor_text, event_text, reveal_text

load_dotenv()
log = logging.getLogger("worker")
CHANNEL = (os.getenv("CHANNEL_ID") or "").strip()
INTERVAL = float(os.getenv("WORKER_INTERVAL_SECONDS", "2"))
LAG_ALERT = int(os.getenv("REVEAL_LAG_ALERT_SECONDS", "300"))


async def anchor_sweep(bot):
    # A failure raises out of the loop: channel order must equal chain order.
    for r in await db.pending_anchors():
        msg = await bot.send_message(
            chat_id=CHANNEL, text=anchor_text(r["id"], r["commitment_hash"], r["kickoff_at"]))
        await db.mark_anchored(r["id"], msg.message_id, msg.date)  # Telegram's clock, not ours


async def event_sweep(bot):
    for r in await db.pending_event_anchors():
        msg = await bot.send_message(chat_id=CHANNEL, text=event_text(r))
        await db.mark_event_anchored(r["id"], msg.message_id, msg.date)


async def reveal_sweep(bot):
    for r in await db.due_picks():
        try:
            payload = json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
            prev = r["prev_hash"] or GENESIS_HASH
            await bot.send_message(
                chat_id=CHANNEL,
                text=reveal_text(r["id"], r["salt_hex"], payload,
                                  prev_hash=prev, commitment_hash=r["commitment_hash"]),
                disable_web_page_preview=True)
            lag = await db.mark_revealed(r["id"])  # post first, mark second
            if lag and lag > LAG_ALERT:
                log.warning("pick #%s revealed %ss late", r["id"], lag)
        except Exception:
            log.exception("could not reveal pick #%s (will retry)", r["id"])


def _bot_kwargs() -> dict:
    """Let the worker talk to a non-Telegram endpoint for tests.

    TELEGRAM_BASE_URL (e.g. http://127.0.0.1:8099/bot) points python-telegram-bot
    at a mock Bot API. Unset in production: the library's default Telegram URL.
    """
    base = (os.getenv("TELEGRAM_BASE_URL") or "").strip()
    return {"base_url": base} if base else {}


async def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    await db.connect()
    async with db.pool.acquire() as lock_conn, Bot(os.environ["BOT_TOKEN"], **_bot_kwargs()) as bot:
        if not await lock_conn.fetchval("SELECT pg_try_advisory_lock(727002)"):
            raise SystemExit("another worker is already running")
        log.info("worker started (channel=%s, interval=%ss)", CHANNEL, INTERVAL)
        while True:
            for sweep in (anchor_sweep, event_sweep, reveal_sweep):
                try:
                    await sweep(bot)
                except Exception:
                    log.exception("%s failed (will retry)", sweep.__name__)
            await asyncio.sleep(INTERVAL)


if __name__ == "__main__":
    asyncio.run(main())
