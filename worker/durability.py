#!/usr/bin/env python3
"""Nightly durability job for the verifiable-ledger — runs on the worker machine.

1. pg_dump the database to a timestamped file, gzip it, upload to object storage
   (S3-compatible: Fly's Tigris or any bucket). Retention is handled by the
   bucket lifecycle rule (recommend 30 days).
2. Compute the Merkle root of the current chain and post it to the Telegram
   channel as a public checkpoint.
3. Stamp the Merkle root with OpenTimestamps (independent Bitcoin-anchored
   timestamp) — the DB itself becomes provable against a public anchor.

Run nightly on the worker machine (fly machine run/cron or systemd timer):
    python durability.py
Env:
    DATABASE_URL      postgres connection string (same as the app)
    TG_BOT_TOKEN      for the checkpoint post
    TG_CHANNEL_ID     the public channel
    AWS_S3_ENDPOINT   S3-compatible endpoint, e.g. Fly Tigris or Wasabi
    AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY / AWS_S3_BUCKET
"""
import asyncio
import hashlib
import hmac
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

import httpx


def merkle_root_from_hashes(hashes: list) -> str:
    """Standard binary Merkle root; duplicates last element on odd counts."""
    if not hashes:
        return hashlib.sha256(b"genesis-empty").hexdigest()
    level = [bytes.fromhex(h) for h in hashes]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(level[i] + level[i + 1]).digest()
                 for i in range(0, len(level), 2)]
    return level[0].hex()


async def fetch_chain_hashes(dsn: str) -> list:
    import asyncpg
    kwargs = {}
    if "sslmode=" not in dsn:
        kwargs["ssl"] = "require"
    conn = await asyncpg.connect(dsn=dsn, **kwargs)
    rows = await conn.fetch(
        "SELECT h FROM ("
        "  SELECT commitment_hash AS h, id, 0 AS prio FROM picks WHERE status IN ('committed','revealed')"
        "  UNION ALL"
        "  SELECT event_hash AS h, id, 1 AS prio FROM pick_events"
        ") t ORDER BY prio, id")
    await conn.close()
    return [r["h"] for r in rows]


def pg_dump_gzip(dsn: str) -> bytes:
    out = subprocess.run(
        ["pg_dump", "--no-owner", "--no-privileges", "--dbname", dsn],
        capture_output=True, check=True)
    import gzip
    return gzip.compress(out.stdout)


def upload_to_s3(key: str, data: bytes) -> None:
    """Put-object with AWS SigV4, stdlib only (S3-compatible endpoint)."""
    endpoint = os.environ["AWS_S3_ENDPOINT"].rstrip("/")
    bucket = os.environ["AWS_S3_BUCKET"]
    ak = os.environ["AWS_ACCESS_KEY_ID"]
    sk = os.environ["AWS_SECRET_ACCESS_KEY"]
    region = os.environ.get("AWS_REGION", "us-east-1")
    url = f"{endpoint}/{bucket}/{key}"
    body = data
    amz_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    datestamp = amz_date[:8]
    payload_hash = hashlib.sha256(body).hexdigest()
    host = endpoint.split("//")[1]

    canonical = (
        f"PUT\n/{bucket}/{key}\n\n"
        f"host:{host}\n"
        f"x-amz-content-sha256:{payload_hash}\n"
        f"x-amz-date:{amz_date}\n\n"
        "host;x-amz-content-sha256;x-amz-date\n"
        f"{payload_hash}"
    )
    scope = f"{datestamp}/{region}/s3/aws4_request"
    string_to_sign = (
        f"AWS4-HMAC-SHA256\n{amz_date}\n{scope}\n{hashlib.sha256(canonical.encode()).hexdigest()}"
    )

    def _h(key, msg):
        return hmac.new(key, msg.encode() if isinstance(msg, str) else msg, hashlib.sha256).digest()

    k = _h(("AWS4" + sk).encode(), datestamp)
    for part in (region, "s3", "aws4_request"):
        k = _h(k, part)
    sig = hmac.new(k, string_to_sign.encode(), hashlib.sha256).hexdigest()

    req = urllib.request.Request(url, data=body, method="PUT", headers={
        "Host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": f"AWS4-HMAC-SHA256 Credential={ak}/{scope}, SignedHeaders=host;x-amz-content-sha256;x-amz-date, Signature={sig}",
        "Content-Type": "application/octet-stream",
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        assert resp.status in (200, 201), f"S3 upload failed: {resp.status}"
    print(f"backup uploaded: {key} ({len(data)} bytes gz)")


def ots_stamp(root: str) -> str:
    """Stamp the root with OpenTimestamps if `ots` CLI is available."""
    try:
        tmp = f"/tmp/merkle-{root[:12]}.txt"
        with open(tmp, "w") as f:
            f.write(root)
        subprocess.run(["ots", "stamp", tmp], check=True, timeout=180,
                       capture_output=True)
        return open(tmp, "rb").read().hex()
    except FileNotFoundError:
        print("ots CLI not present — root posted unstamped; pip install opentimestamps-client")
        return ""
    except Exception as e:
        print(f"ots stamp failed (non-fatal): {e}")
        return ""


async def post_checkpoint(root: str, count: int, ots_proof_hex: str) -> None:
    token = os.environ["TG_BOT_TOKEN"]
    channel = os.environ["TG_CHANNEL_ID"]
    text = (
        f"🌲 DAILY CHAIN CHECKPOINT\n"
        f"Merkle root of all {count} chain entries:\n"
        f"{root}\n\n"
        + ("Stamped via OpenTimestamps — Bitcoin-anchored timestamp attached.\n\n" if ots_proof_hex else "")
        + "Anyone can recompute: verify.py --chain against /v1/ledger.json.\n"
          "Proof, not promises."
    )
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": channel, "text": text})
        r.raise_for_status()


async def main() -> None:
    dsn = os.environ["DATABASE_URL"]
    hashes = await fetch_chain_hashes(dsn)
    root = merkle_root_from_hashes(hashes)
    print(f"chain head: {len(hashes)} entries, merkle root {root}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    if all(os.environ.get(k) for k in ("AWS_S3_ENDPOINT", "AWS_S3_BUCKET",
                                       "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")):
        data = pg_dump_gzip(dsn)
        upload_to_s3(f"ledger-{stamp}.sql.gz", data)
    else:
        print("S3 env incomplete — skipping backup (checkpoint still runs)")

    ots_proof_hex = ots_stamp(root)
    await post_checkpoint(root, len(hashes), ots_proof_hex)
    print("daily checkpoint complete")


if __name__ == "__main__":
    asyncio.run(main())
