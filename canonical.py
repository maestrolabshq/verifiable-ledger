"""Canonical payload encoding and hash chaining. Standard library only."""
import hashlib
import json
import os

GENESIS_HASH = "0" * 64


def new_salt() -> bytes:
    return os.urandom(16)


def pick_payload(**kwargs) -> dict:
    return {k: v for k, v in sorted(kwargs.items()) if v is not None}


def canonical_json(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=True)


def commitment_hash(payload: dict, salt: bytes, prev_hash: str = GENESIS_HASH) -> str:
    """sha256( prev_hash_hex_ascii | canonical_json_utf8 | salt_bytes )"""
    h = hashlib.sha256()
    h.update(prev_hash.encode("ascii"))
    h.update(b"|")
    h.update(canonical_json(payload).encode("utf-8"))
    h.update(b"|")
    h.update(salt)
    return h.hexdigest()


def event_payload(pick_id: int, kind: str, reason: str, correction=None, created_by=None) -> dict:
    """Canonical payload for an append-only pick event."""
    return pick_payload(
        type="event",
        pick_id=str(pick_id),
        kind=kind,
        reason=reason,
        correction=correction,
        created_by=str(created_by) if created_by is not None else None,
    )


def chain_tip_query() -> str:
    """SQL fragment: the hash of the most recent chain entry (pick or event)."""
    return (
        "SELECT h FROM ("
        "  SELECT commitment_hash AS h, id, 0 AS prio FROM picks WHERE status IN ('committed','revealed')"
        "  UNION ALL"
        "  SELECT event_hash AS h, id, 1 AS prio FROM pick_events"
        ") t ORDER BY prio DESC, id DESC LIMIT 1"
    )


def verify_chain(entries: list) -> list:
    """Check an ordered list of dicts with keys: id, prev_hash, hash and,
    optionally, payload (dict) and salt (hex). Returns a list of problems
    (empty list means the chain is consistent)."""
    problems = []
    expected_prev = GENESIS_HASH
    for e in entries:
        if e["prev_hash"] != expected_prev:
            problems.append(f"#{e['id']}: prev_hash does not match previous entry (deleted or reordered pick?)")
        if e.get("payload") is not None and e.get("salt"):
            recomputed = commitment_hash(e["payload"], bytes.fromhex(e["salt"]), e["prev_hash"])
            if recomputed != e["hash"]:
                problems.append(f"#{e['id']}: hash does not match payload+salt (edited pick?)")
        expected_prev = e["hash"]
    return problems
