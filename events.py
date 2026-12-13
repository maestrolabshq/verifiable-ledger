"""Event chain: separate from the pick chain, public immediately, no salt.

Events (grades, voids, corrections, notes) hash with a distinct formula so an
event hash can never be confused with a pick hash:

    event_hash = sha256( b"event|" + prev_hash | canonical(payload) )

No salt: event payloads are public from the moment they are written. The
payload freezes actor, kind, result, note, the pick's commitment hash and the
second-precision UTC time, so a grade cannot be quietly rewritten.
"""
import hashlib
import json


def canonical(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), sort_keys=True, ensure_ascii=True)


def event_payload(*, pick_id, pick_hash, kind, result, note, actor, created_utc) -> dict:
    return {"actor": actor, "created_utc": created_utc, "kind": kind, "note": note,
            "pick_hash": pick_hash, "pick_id": pick_id, "result": result}


def event_hash(payload: dict, prev: str) -> str:
    # "event|" prefix: an event hash can never be confused with a pick hash.
    return hashlib.sha256(
        b"event|" + prev.encode("ascii") + b"|" + canonical(payload).encode("utf-8")
    ).hexdigest()
