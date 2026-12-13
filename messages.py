"""Channel message texts, shared by worker.py (the single poster).

anchor_text and reveal_text are moved verbatim from bot.py so the channel
history stays uniform across the cutover.
"""
from datetime import datetime, timezone


def _utc(dt) -> str:
    if dt is None:
        return "?"
    if isinstance(dt, str):
        return dt
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def anchor_text(pick_id: int, c_hash: str, kickoff_at) -> str:
    return (
        f"🔒 Pick #{pick_id} committed\n"
        f"Hash: {c_hash}\n"
        f"Kickoff: {_utc(kickoff_at)}\n\n"
        f"Details are sealed until kickoff. Keep this message: "
        f"the timestamp is the proof of when the pick was made."
    )


def reveal_text(pick_id: int, salt_hex: str, payload: dict,
                prev_hash: str = "", commitment_hash: str = "") -> str:
    import json
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=True)
    lines = [
        f"🔓 Pick #{pick_id} revealed",
        f"Salt: {salt_hex}",
    ]
    if prev_hash:
        lines.append(f"Prev: {prev_hash}")
    if commitment_hash:
        lines.append(f"Hash: {commitment_hash}")
    lines += [
        f"Payload: {body}",
        "",
        "Verify: python verify.py --payload '<payload>' --salt <salt> "
        "--prev '<prev>' --hash '<hash>'",
    ]
    return "\n".join(lines)


def event_text(r: dict) -> str:
    """r: pick_id (seq), kind, event_hash, prev_hash, payload (dict or JSON string)."""
    import json
    from events import canonical
    payload = json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
    return (
        f"📝 Event on pick #{r['pick_id']}\n"
        f"Kind: {r['kind']}\n"
        f"Event hash: {r['event_hash']}\n"
        f"Prev event hash: {r['prev_hash']}\n"
        f"Payload: {canonical(payload)}"
    )
