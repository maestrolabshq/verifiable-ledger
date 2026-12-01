#!/usr/bin/env python3
"""Standalone verifier. Python standard library only: no database, no Telegram.

Single pick:
  python verify.py --payload '{"fixture":"..."}' --salt <hex> --prev <prev_hash> --hash <hash>
Whole chain (JSON list of {id, prev_hash, hash, payload?, salt?}):
  python verify.py --chain export.json

Hash = sha256( prev_hash_hex | canonical_json(payload) | salt_bytes )
canonical_json = sorted keys, separators (',', ':'), ASCII-escaped.
"""
import argparse
import hashlib
import json
import sys

GENESIS = "0" * 64


def compute(payload, salt_hex, prev):
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=True)
    h = hashlib.sha256()
    h.update(prev.encode("ascii") + b"|" + body.encode("utf-8") + b"|" + bytes.fromhex(salt_hex))
    return h.hexdigest()


def check_chain(entries):
    problems, prev = [], GENESIS
    for e in entries:
        if e["prev_hash"] != prev:
            problems.append(f"#{e['id']}: broken link (a pick was removed or reordered)")
        if e.get("payload") is not None and e.get("salt"):
            if compute(e["payload"], e["salt"], e["prev_hash"]) != e["hash"]:
                problems.append(f"#{e['id']}: hash mismatch (pick was altered)")
        prev = e["hash"]
    return problems


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--payload", help="payload JSON as posted in the reveal")
    p.add_argument("--salt", help="salt (hex) as posted in the reveal")
    p.add_argument("--prev", default=GENESIS, help="previous pick's hash (default: genesis)")
    p.add_argument("--hash", help="commitment hash that was anchored in the channel")
    p.add_argument("--chain", help="JSON file with a list of entries")
    a = p.parse_args()

    if a.chain:
        with open(a.chain) as f:
            problems = check_chain(json.load(f))
        print("\n".join(problems) if problems else "OK: chain is consistent")
        return 1 if problems else 0
    if not (a.payload and a.salt and a.hash):
        p.error("--payload, --salt and --hash are required (or use --chain)")
    got = compute(json.loads(a.payload), a.salt, a.prev)
    print(f"computed: {got}\nexpected: {a.hash}")
    ok = got == a.hash.lower()
    print("VALID" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
