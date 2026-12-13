#!/usr/bin/env python3
"""Issue (or rotate) a per-tipster API key for the verifiable-ledger HTTP API.

Usage:
  python scripts/make_api_key.py <telegram_user_id>

Prints the plaintext key ONCE (store it in your password manager); only its
sha256 hash lands in the database, so a leaked DB never yields usable keys.
Requires the same .env the bot uses (DB_* settings).
"""
import hashlib
import os
import secrets
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import db  # noqa: E402


async def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print(__doc__)
        raise SystemExit(2)
    tg_id = int(sys.argv[1])
    await db.connect()
    raw = "vl_" + secrets.token_hex(24)
    try:
        await db.issue_api_key(tg_id, hashlib.sha256(raw.encode()).hexdigest())
    except LookupError as e:
        print(e)
        print("Tipsters are created on their first /pick in the bot.")
        raise SystemExit(1)
    print(f"API key issued for telegram user {tg_id}:")
    print(f"  {raw}")
    print("Store it now — it is not recoverable. Use as: Authorization: Bearer <key>")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
