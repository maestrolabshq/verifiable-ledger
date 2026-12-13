#!/usr/bin/env python3
"""Standalone verifier. Python standard library only: no database, no Telegram.

Single pick:
  python verify.py --payload '{"fixture":"..."}' --salt <hex> --prev <prev_hash> --hash <hash>
Whole chain (JSON list of {id, prev_hash, hash, status?, payload?, salt?}):
  python verify.py --chain export.json

Hash = sha256( prev_hash_hex | canonical_json(payload) | salt_bytes )
canonical_json = sorted keys, separators (',', ':'), ASCII-escaped.

A chain entry is only fully checked when it carries payload and salt. Entries
without them are checked for their link only, and the summary says how many.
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


def has_proof(e):
    """True when the entry carries what is needed to recompute its hash."""
    return e.get("payload") is not None and bool(e.get("salt"))


def check_chain(entries):
    problems, prev = [], GENESIS
    for e in entries:
        if e["prev_hash"] != prev:
            problems.append(f"#{e['id']}: broken link (a pick was removed or reordered)")
        if has_proof(e):
            if compute(e["payload"], e["salt"], e["prev_hash"]) != e["hash"]:
                problems.append(f"#{e['id']}: hash mismatch (pick was altered)")
        elif e.get("status") == "revealed":
            # A revealed pick must show its payload and salt. Hiding them is a failure.
            problems.append(f"#{e['id']}: marked revealed but payload/salt missing (cannot be checked)")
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
        with open(a.chain, encoding="utf-8") as f:
            entries = json.load(f)
        problems = check_chain(entries)
        if problems:
            print("\n".join(problems))
            return 1
        proven = sum(1 for e in entries if has_proof(e))
        sealed = len(entries) - proven
        print(f"OK: chain is consistent ({len(entries)} entries: "
              f"{proven} recomputed from payload+salt, {sealed} link-only)")
        if entries and proven == 0:
            print("NOTE: no entry carried payload and salt, so only the links were "
                  "checked. No pick content was verified.")
        return 0
    if not (a.payload and a.salt and a.hash):
        p.error("--payload, --salt and --hash are required (or use --chain)")
    got = compute(json.loads(a.payload), a.salt, a.prev)
    print(f"computed: {got}\nexpected: {a.hash}")
    ok = got == a.hash.lower()
    print("VALID" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
