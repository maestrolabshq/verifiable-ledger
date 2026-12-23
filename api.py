"""HTTP API over the ledger. All hashing stays in canonical.py / events.py.

Wire contract (v1):
  GET  /v1/health                       liveness probe
  POST /v1/picks                        commit a pick  (X-Tipster-Key, Idempotency-Key)
  GET  /v1/ledger                       the public ledger (?before= pagination)
  GET  /v1/ledger.json                  full export in verify.py --chain shape
  GET  /v1/picks/{seq}                  single entry incl. channel message url
  GET  /v1/chain/head                   {"seq":N,"hash":"…"} — last ANCHORED pick
  POST /v1/picks/{seq}/settle           grade a revealed pick (owner/admin)
  POST /v1/picks/{seq}/void             void a pick with a note (owner/admin)

Idempotency: a repeat POST /v1/picks with the same key AND body replays the
original entry (200/201/202). Same key with a DIFFERENT body -> 409. This is
safer for a phone on bad signal than erroring on every retry.
Errors are {"error":{"code":…,"message":…}} — no stack traces, no str(e).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional

import asyncpg
from fastapi import Depends, FastAPI, Header, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from db import db

log = logging.getLogger("api")
CENT = Decimal("0.01")
CACHE = {"Cache-Control": "public, max-age=30"}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


@asynccontextmanager
async def lifespan(app):
    await db.connect()
    yield
    await db.close()


app = FastAPI(title="Verifiable Ledger API", version="1", lifespan=lifespan,
              # Production: do not publish the endpoint schema to anonymous
              # callers. /docs, /redoc and /openapi.json all return 404.
              docs_url=None, redoc_url=None, openapi_url=None)

# Public read-only endpoints are consumed by the browser on tipstapbet.com
# (the site's Ledger tab fetches /v1/ledger + /v1/ledger.json directly).
# Writes stay key-authenticated (X-Tipster-Key), so CORS only needs the GETs.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://tipstapbet.com", "https://www.tipstapbet.com"],
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
    max_age=600,
)

# ---------------------------------------------------------------- rate limit
# Single-machine API: an in-process sliding window per client IP is enough to
# stop a script hammering the public read endpoints. Reads are generous (the
# site's Ledger tab fetches once per page view); writes get a much tighter
# budget on top of the per-tipster 30/hour DB limit, so a stolen key can't be
# brute-forced or a loop drained. /v1/health is exempt (Fly probes it).
_RL_WINDOW = 60.0
_RL_LIMITS = {"read": 120, "write": 20, "health": None}
_RL_HITS: dict[tuple[str, str], list[float]] = {}


def _rl_class(method: str, path: str) -> str:
    if path.startswith("/v1/health"):
        return "health"
    if method in ("POST", "PUT", "PATCH", "DELETE"):
        return "write"
    return "read"


def _rl_client(request) -> str:
    # Behind Cloudflare → Fly: CF-Connecting-IP is the real client. Fall back
    # to Fly-Client-IP, then the socket peer.
    h = request.headers
    ip = h.get("cf-connecting-ip") or h.get("fly-client-ip")
    if ip:
        return ip.strip()
    return request.client.host if request.client else "unknown"


@app.middleware("http")
async def _rate_limit(request, call_next):
    import time as _time

    if not request.url.path.startswith("/v1/"):
        return await call_next(request)
    cls = _rl_class(request.method, request.url.path)
    limit = _RL_LIMITS.get(cls)
    if limit is None:
        return await call_next(request)
    now = _time.monotonic()
    key = (_rl_client(request), cls)
    hits = _RL_HITS.get(key) or []
    hits = [t for t in hits if now - t < _RL_WINDOW]
    if len(hits) >= limit:
        _RL_HITS[key] = hits
        retry = int(_RL_WINDOW - (now - hits[0])) + 1
        return JSONResponse(status_code=429,
                            content={"error": {"code": "rate_limited",
                                               "message": "Too many requests — slow down."}},
                            headers={"Retry-After": str(retry)})
    hits.append(now)
    _RL_HITS[key] = hits
    # prune dead keys so a scan of random IPs cannot grow the dict forever
    if len(_RL_HITS) > 5000:
        for k in [k for k, v in _RL_HITS.items() if not v or now - v[-1] > _RL_WINDOW]:
            _RL_HITS.pop(k, None)
    return await call_next(request)


def _err(status, code, message):
    return JSONResponse(status_code=status,
                        content={"error": {"code": code, "message": message}})


@app.exception_handler(ApiError)
async def _on_api_error(request, exc):
    return _err(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def _on_validation(request, exc):
    return _err(422, "invalid_request", "Request body or headers failed validation.")


@app.exception_handler(Exception)
async def _on_crash(request, exc):
    log.exception("unhandled")
    return _err(500, "internal", "Internal error.")


# ------------------------------------------------------------------ auth

def _admins() -> set:
    raw = (os.getenv("ADMIN_IDS") or "").replace(";", ",")
    return {int(p) for p in (s.strip() for s in raw.split(",")) if p.isdigit()}


async def caller(x_tipster_key: str = Header(default="")) -> dict:
    want = os.getenv("API_KEY_SHA256", "")
    got = hashlib.sha256(x_tipster_key.encode()).hexdigest()
    if not want or not hmac.compare_digest(got, want):
        raise ApiError(401, "unauthorized", "Missing or invalid X-Tipster-Key.")
    return {"telegram_user_id": int(os.environ["API_TIPSTER_TELEGRAM_ID"]),
            "handle": os.environ["API_TIPSTER_HANDLE"]}


# ------------------------------------------------------------------ models

class PickIn(BaseModel):
    fixture: str = Field(min_length=1, max_length=140)
    market: str = Field(min_length=1, max_length=50)
    selection: str = Field(min_length=1, max_length=80)
    odds: str          # decimal STRING ("2.10"); floats are rejected
    stake_units: str
    kickoff_utc: datetime

    @field_validator("fixture", "market", "selection", mode="before")
    @classmethod
    def normalize_text(cls, value):
        return " ".join(value.split()) if isinstance(value, str) else value


class SettleIn(BaseModel):
    result: Literal["win", "loss", "void", "push"]


class VoidIn(BaseModel):
    note: str = Field(min_length=3, max_length=280)


def _dec(raw: str, field: str, lo: Decimal, hi: Decimal) -> Decimal:
    try:
        d = Decimal(raw)
    except InvalidOperation:
        raise ApiError(422, f"invalid_{field}", f"{field} must be a decimal string.")
    if not d.is_finite() or not (lo < d <= hi) or d != d.quantize(CENT):
        raise ApiError(422, f"invalid_{field}",
                       f"{field} must be > {lo} and <= {hi}, at most 2 decimals.")
    return d.quantize(CENT)


def to_draft(body: PickIn, now: datetime) -> dict:
    # Must produce exactly what parsing.parse_pick produces. Keep the limits in sync.
    k = body.kickoff_utc
    if k.tzinfo is None:
        raise ApiError(422, "invalid_kickoff", "kickoff_utc must include a timezone.")
    k = k.astimezone(timezone.utc).replace(microsecond=0)
    if not (now + timedelta(minutes=5) <= k <= now + timedelta(days=60)):
        raise ApiError(422, "invalid_kickoff", "Kickoff must be 5 minutes to 60 days ahead.")
    return {"fixture": body.fixture, "market": body.market,
            "selection": body.selection,
            "odds": _dec(body.odds, "odds", Decimal("1.00"), Decimal("1000")),
            "stake": _dec(body.stake_units, "stake_units", Decimal("0"), Decimal("100")),
            "kickoff": k}


# ------------------------------------------------------------------ shaping

def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def _channel_url(message_id):
    """Deep link to the anchor message in the public channel, or None.

    @name          -> https://t.me/name/<id>            (public channel)
    -100<internal> -> https://t.me/c/<internal>/<id>   (private channel; works
                      for members — Telegram's own link format for channel posts)
    Anything else  -> None (no link; the anchor badge still shows).
    """
    name = (os.getenv("CHANNEL_ID") or "").strip()
    if not message_id or not name:
        return None
    if name.startswith("@"):
        return f"https://t.me/{name[1:]}/{message_id}"
    numeric = name.lstrip("-")
    if numeric.isdigit():
        # Channel ids arrive as -100<internal id>; the t.me/c form drops the -100.
        internal = numeric[3:] if numeric.startswith("100") and len(numeric) > 3 else numeric
        return f"https://t.me/c/{internal}/{message_id}"
    return None


def _entry(r) -> dict:
    anchored, kickoff = r["anchored_at"], r["kickoff_at"]
    return {
        "seq": r["seq"], "hash": r["hash"], "prev_hash": r["prev_hash"],
        "status": r["status"], "result": r["result"],
        "committed_at": _iso(r["committed_at"]), "anchored_at": _iso(anchored),
        "kickoff_at": _iso(kickoff), "revealed_at": _iso(r["revealed_at"]),
        "reveal_lag_seconds": r["reveal_lag_seconds"],
        "anchor": "anchored" if r["channel_message_id"] else "pending",
        "late_anchor": bool(anchored and anchored >= kickoff),  # unproven: say so on the page
        "channel_url": _channel_url(r["channel_message_id"]),
        "payload": _json(r["payload"]), "salt": r["salt"],
    }


async def _wait_for_anchor(seq: int, tries: int = 10):
    row = await db.ledger_one(seq)
    while row["channel_message_id"] is None and tries:
        await asyncio.sleep(0.5)
        row, tries = await db.ledger_one(seq), tries - 1
    return row


async def _owned(seq: int, who: dict):
    owner = await db.get_pick_owner(seq)
    if not owner:
        raise ApiError(404, "not_found", f"Pick {seq} not found.")
    uid = who["telegram_user_id"]
    if owner["telegram_user_id"] != uid and uid not in _admins():
        raise ApiError(403, "forbidden", "Only the owner or an admin can do this.")
    return owner


# ------------------------------------------------------------------ writes

@app.post("/v1/picks")
async def create_pick(body: PickIn, who: dict = Depends(caller),
                      idempotency_key: str = Header(min_length=8, max_length=128)):
    req_hash = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    fresh = False
    prior = await db.idem_get(idempotency_key)
    if prior is None:
        if await db.writes_last_hour(who["telegram_user_id"]) >= 30:
            raise ApiError(429, "rate_limited", "Limit is 30 picks per hour.")
        draft = to_draft(body, datetime.now(timezone.utc))
        tipster_id = await db.get_or_create_tipster(who["telegram_user_id"], who["handle"])
        try:
            res = await db.commit_pick(tipster_id, who["handle"], draft,
                                       idem=(idempotency_key, req_hash))
            seq, fresh = res["pick_id"], True
        except asyncpg.UniqueViolationError:      # same key raced us; replay theirs
            prior = await db.idem_get(idempotency_key)
            if prior is None:
                raise
    if prior is not None:
        if prior["request_hash"] != req_hash:
            raise ApiError(409, "idempotency_conflict",
                           "This Idempotency-Key was used with a different body.")
        seq = prior["pick_id"]
    row = await _wait_for_anchor(seq)
    status = 202 if row["channel_message_id"] is None else (201 if fresh else 200)
    return JSONResponse(status_code=status, content=_entry(row))


async def _event(seq, kind, result, note, who):
    await _owned(seq, who)
    try:
        return await db.add_event(seq, kind, result, note, who["handle"])
    except LookupError:
        raise ApiError(404, "not_found", f"Pick {seq} not found.")
    except ValueError as e:
        msg = {"not_revealed": "Pick has not been revealed yet.",
               "already_settled": "Pick is already settled; void it with a note to override."}
        raise ApiError(409, str(e), msg.get(str(e), "Conflict."))


@app.post("/v1/picks/{seq}/settle", status_code=201)
async def settle_pick(seq: int, body: SettleIn, who: dict = Depends(caller)):
    return await _event(seq, "graded", body.result, None, who)


@app.post("/v1/picks/{seq}/void", status_code=201)
async def void_pick(seq: int, body: VoidIn, who: dict = Depends(caller)):
    return await _event(seq, "voided", None, body.note.strip(), who)


# ------------------------------------------------------------------ reads

@app.get("/v1/health")
async def health():
    return {"ok": True}


@app.get("/v1/chain/head")
async def chain_head():
    head = await db.chain_head()
    return JSONResponse(dict(head) if head else {"seq": 0, "hash": "0" * 64}, headers=CACHE)


@app.get("/v1/ledger")
async def ledger(before: Optional[int] = Query(default=None, ge=1),
                 limit: int = Query(default=50, ge=1, le=200)):
    rows = await db.ledger_page(before, limit)
    entries = [_entry(r) for r in rows]
    next_before = entries[-1]["seq"] if len(entries) == limit else None
    return JSONResponse({"entries": entries, "next_before": next_before}, headers=CACHE)


@app.get("/v1/ledger.json")
async def ledger_export():
    """Whole chain from genesis, in the shape verify.py --chain consumes."""
    out = []
    for r in await db.ledger_all():
        e = {"id": r["seq"], "prev_hash": r["prev_hash"], "hash": r["hash"],
             "status": r["status"]}
        if r["status"] == "revealed":
            e["payload"], e["salt"] = _json(r["payload"]), r["salt"]
        out.append(e)
    return JSONResponse(out, headers=CACHE)


@app.get("/v1/picks/{seq}")
async def get_pick(seq: int):
    row = await db.ledger_one(seq)
    if not row:
        raise ApiError(404, "not_found", f"Pick {seq} not found.")
    return JSONResponse(_entry(row), headers=CACHE)
