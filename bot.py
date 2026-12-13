"""Verifiable Telegram Betting Ledger - bot.

Commands: /start, /pick, /verify, /settle, /stats.
Commit-reveal: /pick seals a pick (hash anchored in the public channel),
the reveal worker posts payload + salt at kickoff, /settle records the result.
"""
import json
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from canonical import GENESIS_HASH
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
        "/stats - units, record and ROI"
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

    try:
        tipster_id = await db.get_or_create_tipster(user.id, handle)
        result = await db.commit_pick(tipster_id, handle, draft)
    except Exception as e:  # includes DB failures -> commit rolled back
        logger.exception("commit failed")
        await update.message.reply_text(f"❌ Pick was not committed: {e}")
        return

    await update.message.reply_text(
        f"✅ Pick #{result['pick_id']} sealed.\n\n"
        f"Hash: {result['hash'][:16]}…\n"
        f"Anchoring in {channel} within seconds (worker posts it).\n"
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
        if owner["telegram_user_id"] != user.id and user.id not in _id_set("ADMIN_IDS"):
            await update.message.reply_text("⛔ Only the tipster who made this pick or an admin can settle it.")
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
    # Grade becomes a PUBLIC event-chain entry; worker.py anchors it to the channel.
    try:
        handle = "@" + user.username if user.username else f"id:{user.id}"
        await db.add_event(pick_id, "graded", outcome, None, handle)
    except Exception:
        logger.exception("grading event not appended")
    await update.message.reply_text(f"📝 Pick #{pick_id} settled as {outcome}. See /stats.")


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    scope = (context.args[0].lower() if context.args else "")
    show_all = scope == "all"
    if context.args and not show_all:
        await update.message.reply_text("Usage: /stats [all]")
        return
    try:
        rows = await db.settled_rows(None if show_all else user.id)
        s = compute_stats(rows)
    except Exception as e:
        logger.exception("stats failed")
        await update.message.reply_text(f"Error: {e}")
        return
    total = s["wins"] + s["losses"] + s["voids"]
    if not total:
        await update.message.reply_text(
            "No settled picks yet. Settle with /settle first."
        )
        return
    units = s["units"]
    emoji = "📈" if units >= 0 else "📉"
    label = "global record" if show_all else f"record for @{user.username or user.first_name}"
    await update.message.reply_text(
        f"{emoji} {label} ({total} settled picks)\n"
        f"Wins: {s['wins']}  Losses: {s['losses']}  Void/push: {s['voids']}\n"
        f"Staked: {s['staked']} units\n"
        f"P/L: {units:+} units\n"
        f"ROI: {s['roi']}%"
    )


async def correct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/correct <pick id> void|correct <reason>
    Appends an on-chain event. Voiding pulls the pick out of the record;
    correcting attaches a replacement selection that supersedes the original."""
    user = update.effective_user
    if not context.args or len(context.args) < 3:
        await update.message.reply_text(
            "Usage: /correct <pick id> <void|correct> <reason>\n"
            'e.g. /correct 14 void "match postponed"\n'
            '      /correct 14 correct "market was 1st Half Corners"'
        )
        return
    try:
        pick_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Pick id must be a number.")
        return
    action = context.args[1].lower()
    if action not in ("void", "correct"):
        await update.message.reply_text("Action must be void or correct.")
        return
    reason = " ".join(context.args[2:]).strip('"')
    if not reason:
        await update.message.reply_text("A reason is required — it goes on the public record.")
        return

    try:
        owner = await db.get_pick_owner(pick_id)
        if not owner:
            await update.message.reply_text(f"Pick #{pick_id} not found.")
            return
        if owner["telegram_user_id"] != user.id and user.id not in _id_set("ADMIN_IDS"):
            await update.message.reply_text("⛔ Only the tipster who made this pick or an admin can correct it.")
            return
        if await db.has_event(pick_id, "voided"):
            await update.message.reply_text(f"Pick #{pick_id} is already voided — nothing further applies.")
            return
        if action == "void":
            # Void/push already settled: keep the settlement, add the why.
            if owner["result"]:
                await update.message.reply_text(
                    "Pick is already settled — grade it void via /settle instead; "
                    "use /correct only for pre-settlement voids (e.g. postponement).")
                return
            handle = "@" + user.username if user.username else f"id:{user.id}"
            ev = await db.add_event(pick_id, "voided", None, reason, handle)
            if owner["status"] != "revealed":
                pass  # voided before reveal: the pick still reveals, but is excluded from stats
            await db.settle_void(pick_id)
        else:  # correct
            corr = await db.effective_selection(pick_id)
            await update.message.reply_text(
                "Corrections attach to the original pick on-chain. Reply with the replacement:\n"
                "market, selection, odds — comma separated, e.g. "
                "'1st Half Corners, Over 9.5, 1.85'"
            )
            context.user_data["pending_correction"] = {
                "pick_id": pick_id, "reason": reason}
            return
    except Exception as e:
        logger.exception("correct failed")
        await update.message.reply_text(f"Error: {e}")
        return
    await update.message.reply_text(
        f"✅ Pick #{pick_id} {action}ed: {reason}\n"
        f"Event #{ev['event_id']} · hash {ev['event_hash'][:16]}… appended to the chain.")


async def correct_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Second half of /correct: receives the replacement market/selection/odds."""
    pend = context.user_data.get("pending_correction")
    if not pend:
        return  # not in a correction flow; ignore silently
    user = update.effective_user
    text = (update.message.text or "").strip()
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 3:
        await update.message.reply_text("Format: market, selection, odds — e.g. '1st Half Corners, Over 9.5, 1.85'")
        return
    try:
        odds = float(parts[2])
        assert odds > 1
    except Exception:
        await update.message.reply_text("Odds must be a number greater than 1.")
        return
    correction = {"market": parts[0], "selection": parts[1], "odds": odds}
    try:
        owner = await db.get_pick_owner(pend["pick_id"])
        if owner["telegram_user_id"] != user.id and user.id not in _id_set("ADMIN_IDS"):
            await update.message.reply_text("⛔ Session expired — authorisation changed.")
            return
        ev = await db.add_event(pend["pick_id"], "corrected", None, payload_note[:280], handle)
        del context.user_data["pending_correction"]
    except Exception as e:
        logger.exception("correct reply failed")
        await update.message.reply_text(f"Error: {e}")
        return
    channel = _channel_id()
    if channel:
        await context.bot.send_message(
            chat_id=channel,
            text=(f"🔧 Pick #{pend['pick_id']} corrected\n"
                  f"Was: {owner['market']}/{owner['selection']}\n"
                  f"Now: {parts[0]}/{parts[1]} @ {odds}\n"
                  f"Reason: {pend['reason']}\n"
                  f"Event #{ev['event_id']} · hash {ev['event_hash'][:16]}… appended — original stays visible."),
        )
    await update.message.reply_text(
        f"✅ Pick #{pend['pick_id']} corrected on-chain.\n"
        f"Correction: {parts[0]} / {parts[1]} @ {odds}")


# ------------------------------------------------------------ startup (no reveal worker: worker.py owns posting)


async def post_init(application):
    await db.connect()
    # Startup reconciliation: repair any picks left in `pending` by a crash.
    # A pending row means the DB holds the hash but the channel post may or
    # may not have landed. We cannot delete it (append-only), so we converge:
    # the same hash is (re-)posted to the channel and the row is stamped
    # committed. Idempotent — safe to run at every boot.
    try:
        rows = await db.pending_picks()
        for row in rows:
            try:
                channel = _channel_id()
                if channel:
                    msg = await application.bot.send_message(
                        chat_id=channel,
                        text=(
                            f"🔒 Pick #{row['id']} committed\n"
                            f"Hash: {row['commitment_hash']}\n"
                            f"Prev: {row['prev_hash']}\n\n"
                            "(re-anchored after restart — same hash, link intact)"
                        ),
                    )
                    await db.finalize_committed(row["id"], row["commitment_hash"], msg.message_id)
                    logger.info("reconciliation: pick #%s re-anchored", row["id"])
            except Exception:
                logger.exception("reconciliation failed for pick #%s", row["id"])
    except Exception:
        logger.exception("reconciliation scan failed")
    # NOTE: the reveal worker lived here; it moved to worker.py (the single
    # poster). The bot no longer posts to the channel at reveal time, so a
    # dead bot can never delay or duplicate a reveal.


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
    app.add_handler(CommandHandler("correct", correct))
    # Plain-text reply carrying a pending correction (market, selection, odds)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, correct_reply))
    app.add_error_handler(error_handler)
    logger.info("bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
