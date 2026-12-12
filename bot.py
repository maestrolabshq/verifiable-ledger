"""Verifiable Telegram Betting Ledger - bot.

Commands: /start, /pick, /verify, /settle, /stats.
Commit-reveal: /pick seals a pick (hash anchored in the public channel),
the reveal worker posts payload + salt at kickoff, /settle records the result.
"""
import asyncio
import json
import logging
import math
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from db import db
from parsing import PickError, parse_pick
from stats import compute_stats

load_dotenv()

logger = logging.getLogger("bot")

# ---------------------------------------------------------------- logging


def configure_logging():
    """Root at INFO; keep httpx/httpcore at WARNING so the bot token
    (sent in their headers by these libraries) can never leak via logs."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


# ---------------------------------------------------------------- env


def _id_set(name: str) -> set[int]:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return set()
    out = set()
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            out.add(int(part))
    return out


def _may_commit(user_id: int) -> bool:
    allowed = _id_set("ADMIN_IDS") | _id_set("ALLOWED_USER_IDS")
    return bool(allowed) and user_id in allowed


def _channel_id() -> str:
    return (os.getenv("CHANNEL_ID") or "").strip()


def _reveal_interval() -> float:
    try:
        interval = float(os.getenv("REVEAL_INTERVAL_SECONDS") or 30)
        if math.isfinite(interval):
            return max(5.0, interval)
    except ValueError:
        pass
    logger.warning("Invalid REVEAL_INTERVAL_SECONDS; using 30 seconds")
    return 30.0


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


# ---------------------------------------------------------------- commands


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔒 Verifiable Pick Ledger\n\n"
        "Every pick is sealed with a cryptographic fingerprint before kickoff,\n"
        "then revealed automatically at kickoff. Nobody can edit history.\n\n"
        "Commands:\n"
        "/pick <fixture> <market> <selection> <odds> <stake> <kickoff UTC>\n"
        '  e.g. /pick "Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z\n'
        "/verify [pick id] - show the cryptographic proof\n"
        "/settle <pick id> <win|loss|void|push> - record the result\n"
        "/stats - your record and ROI (/stats all for the whole ledger)"
    )


async def pick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user is None or not _may_commit(user.id):
        await update.message.reply_text(
            "⛔ You are not authorised to commit picks. Ask the ledger owner."
        )
        return
    channel = _channel_id()
    if not channel:
        await update.message.reply_text(
            "⚠️ CHANNEL_ID is not configured. Run scripts/02-configure.sh first."
        )
        return

    text = update.message.text or ""
    parts = text.split(maxsplit=1)
    arg_text = parts[1] if len(parts) > 1 else ""
    try:
        draft = parse_pick(arg_text, datetime.now(timezone.utc))
    except PickError as e:
        await update.message.reply_text(str(e))
        return

    handle = "@" + user.username if user.username else f"id:{user.id}"

    async def anchor(pick_id: int, c_hash: str, prev_hash: str, committed_at) -> int:
        msg = await context.bot.send_message(
            chat_id=channel,
            text=(
                f"🔒 Pick #{pick_id} committed\n"
                f"Hash: {c_hash}\n"
                f"Kickoff: {_utc(draft['kickoff'])}\n\n"
                f"Details are sealed until kickoff. Keep this message: "
                f"the timestamp is the proof of when the pick was made."
            ),
        )
        return msg.message_id

    try:
        tipster_id = await db.get_or_create_tipster(user.id, handle)
        result = await db.commit_pick(tipster_id, handle, draft, anchor)
    except Exception as e:  # includes channel failures -> commit rolled back
        logger.exception("commit failed")
        await update.message.reply_text(f"❌ Pick was not committed: {e}")
        return

    await update.message.reply_text(
        f"✅ Pick #{result['pick_id']} committed.\n\n"
        f"Hash: {result['hash'][:16]}…\n"
        f"Anchored in {channel} (message {result['channel_message_id']}).\n"
        f"Kickoff: {_utc(draft['kickoff'])}\n\n"
        f"The details are sealed until kickoff. "
        f"Use /verify {result['pick_id']} to check the proof."
    )


async def verify(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /verify [pick id]")
        return
    try:
        pick_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Please provide a valid number.")
        return
    try:
        row = await db.get_public(pick_id)
    except Exception as e:
        logger.exception("verify failed")
        await update.message.reply_text(f"Error: {e}")
        return
    if not row:
        await update.message.reply_text(f"Pick #{pick_id} not found.")
        return

    payload = row["payload"]
    if payload is not None and isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (TypeError, ValueError):
            pass
    lines = [
        f"🔍 Verification for pick #{pick_id}",
        f"Status: {row['status'].capitalize()}",
        f"Committed: {_utc(row['committed_at'])}",
        f"Kickoff: {_utc(row['kickoff_at'])}",
        f"Hash: {row['commitment_hash']}",
        f"Prev hash: {row['prev_hash']}",
    ]
    if row["status"] == "revealed":
        pretty = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
        lines += ["Salt: " + (row["salt_hex"] or ""), "", "Payload:", pretty,
                  "", "Recompute sha256(prev|canonical payload|salt) with "
                  "verify.py and compare with the hash above."]
    else:
        lines += ["", "Payload and salt are sealed until kickoff."]
    await update.message.reply_text("\n".join(lines))


async def settle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user is None:
        return
    if not context.args or len(context.args) != 2:
        await update.message.reply_text(
            "Usage: /settle <pick id> <win|loss|void|push>"
        )
        return
    try:
        pick_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Pick id must be a number.")
        return
    outcome = context.args[1].lower()
    if outcome not in ("win", "loss", "void", "push"):
        await update.message.reply_text("Result must be win, loss, void or push.")
        return

    try:
        owner = await db.get_pick_owner(pick_id)
        if not owner:
            await update.message.reply_text(f"Pick #{pick_id} not found.")
            return
        is_owner = owner["telegram_user_id"] == user.id
        is_admin = user.id in _id_set("ADMIN_IDS")
        if not (is_owner or is_admin):
            await update.message.reply_text(
                "⛔ Only the tipster who made this pick, or a ledger admin, can settle it."
            )
            return
        if owner["status"] != "revealed":
            await update.message.reply_text("This pick has not been revealed yet.")
            return
        if owner["result"]:
            await update.message.reply_text("This pick is already settled.")
            return
        if not await db.settle(pick_id, outcome):
            await update.message.reply_text("Could not settle (already settled?).")
            return
    except Exception as e:
        logger.exception("settle failed")
        await update.message.reply_text(f"Error: {e}")
        return
    logger.info("pick #%s settled as %s by user %s (%s)",
                pick_id, outcome, user.id, "owner" if is_owner else "admin")
    await update.message.reply_text(f"📝 Pick #{pick_id} settled as {outcome}. See /stats.")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if user is None:
        return
    show_all = bool(context.args) and context.args[0].lower() == "all"
    try:
        rows = await db.settled_rows(None if show_all else user.id)
        s = compute_stats(rows)
    except Exception as e:
        logger.exception("stats failed")
        await update.message.reply_text(f"Error: {e}")
        return
    total = s["wins"] + s["losses"] + s["voids"]
    if not total:
        if show_all:
            await update.message.reply_text("No settled picks yet. Settle with /settle first.")
        else:
            await update.message.reply_text(
                "You have no settled picks yet. Settle with /settle first, "
                "or use /stats all for the whole ledger."
            )
        return
    units = s["units"]
    emoji = "📈" if units >= 0 else "📉"
    await update.message.reply_text(
        f"{emoji} Track record - {'all tipsters' if show_all else 'your picks'} ({total} settled picks)\n"
        f"Wins: {s['wins']}  Losses: {s['losses']}  Void/push: {s['voids']}\n"
        f"Staked: {s['staked']} units\n"
        f"P/L: {units:+} units\n"
        f"ROI: {s['roi']}%"
    )


# ---------------------------------------------------------------- reveal worker


async def reveal_worker(bot_obj):
    """Posts payload + salt to the channel once kickoff passes, then marks
    the pick revealed. Posting happens BEFORE marking: a crash in between
    can duplicate a channel post on retry, but never loses the proof."""
    interval = _reveal_interval()
    logger.info("reveal worker running (every %ss)", interval)
    while True:
        try:
            for row in await db.due_picks():
                pick_id = row["id"]
                try:
                    payload = json.loads(row["payload"]) if isinstance(row["payload"], str) else row["payload"]
                    salt_hex = row["salt_hex"]
                    pretty = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
                    await bot_obj.send_message(
                        chat_id=_channel_id(),
                        text=(
                            f"🔓 Pick #{pick_id} revealed\n\n"
                            f"Salt: {salt_hex}\n\n"
                            f"Payload:\n{pretty}\n\n"
                            f"Verify: recompute sha256(prev_hash | canonical payload | salt) "
                            f"and compare with the commitment hash posted at commit time "
                            f"(python verify.py)."
                        ),
                        disable_web_page_preview=True,
                    )
                    await db.mark_revealed(pick_id)
                    logger.info("revealed pick #%s", pick_id)
                except Exception:
                    logger.exception("could not reveal pick #%s (will retry)", pick_id)
        except Exception:
            logger.exception("reveal sweep failed")
        await asyncio.sleep(interval)


async def post_init(application):
    await db.connect()
    # Plain asyncio task (created once the loop is running): avoids the
    # PTBUserWarning from Application.create_task during post_init and needs
    # no extra dependency. Keep a reference so it is never garbage-collected.
    global _reveal_task
    _reveal_task = asyncio.create_task(reveal_worker(application.bot))


# ---------------------------------------------------------------- main


async def error_handler(update, context):
    logger.error("unhandled error: %s", context.error)


def main():
    configure_logging()
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN is not set - run scripts/02-configure.sh first.")
    app = ApplicationBuilder().token(token).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler(["help", "usage"], start))
    app.add_handler(CommandHandler("pick", pick))
    app.add_handler(CommandHandler("verify", verify))
    app.add_handler(CommandHandler("settle", settle))
    app.add_handler(CommandHandler("stats", stats))
    app.add_error_handler(error_handler)
    logger.info("bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
