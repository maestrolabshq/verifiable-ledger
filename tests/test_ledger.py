import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import canonical as c
import parsing as p
import verify as v
from api import PickIn, to_draft
from db import TIP_QUERY
from stats import compute_stats

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
PAYLOAD = {"fixture": "A v B", "odds": "2.10", "stake_units": "2.00"}
SALT = bytes(range(16))


def test_hash_deterministic_and_key_order_independent():
    a = c.commitment_hash({"b": 1, "a": 2}, SALT)
    assert a == c.commitment_hash({"a": 2, "b": 1}, SALT)
    assert len(a) == 64


def test_hash_known_vector_matches_standalone_verifier():
    h = c.commitment_hash(PAYLOAD, SALT, "ab" * 32)
    assert v.compute(PAYLOAD, SALT.hex(), "ab" * 32) == h


def test_hash_changes_with_payload_salt_or_prev():
    base = c.commitment_hash(PAYLOAD, SALT)
    assert base != c.commitment_hash({**PAYLOAD, "odds": "2.20"}, SALT)
    assert base != c.commitment_hash(PAYLOAD, b"x" * 16)
    assert base != c.commitment_hash(PAYLOAD, SALT, "1" * 64)


def make_chain(n=3):
    out, prev = [], c.GENESIS_HASH
    for i in range(1, n + 1):
        pl = {**PAYLOAD, "n": i}
        h = c.commitment_hash(pl, SALT, prev)
        out.append({"id": i, "prev_hash": prev, "hash": h, "payload": pl, "salt": SALT.hex()})
        prev = h
    return out


def test_chain_valid():
    chain = make_chain()
    assert c.verify_chain(chain) == []
    assert v.check_chain(chain) == []


def test_chain_detects_deletion_and_edit():
    chain = make_chain()
    assert c.verify_chain([chain[0], chain[2]])
    edited = make_chain()
    edited[1]["payload"]["odds"] = "9.99"
    assert any("altered" in x or "edited" in x for x in c.verify_chain(edited))
    assert v.check_chain(edited)


def test_pick_chain_tip_excludes_independent_event_chain():
    assert "pick_events" not in TIP_QUERY


def test_cli_roundtrip():
    e = make_chain(1)[0]
    cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "verify.py"),
           "--payload", json.dumps(e["payload"]), "--salt", e["salt"],
           "--prev", e["prev_hash"], "--hash", e["hash"]]
    assert subprocess.run(cmd, capture_output=True).returncode == 0
    cmd[-1] = "0" * 64
    assert subprocess.run(cmd, capture_output=True).returncode == 1


GOOD = '"Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z'


def test_parse_ok():
    d = p.parse_pick(GOOD, NOW)
    assert d["fixture"] == "Arsenal v Chelsea" and d["odds"] == Decimal("2.10")
    assert d["kickoff"] == datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)


def test_parse_phone_smart_quotes():
    curly = GOOD.replace('"Arsenal v Chelsea"', "\u201cArsenal v Chelsea\u201d").replace('"Match Odds"', "\u201cMatch Odds\u201d")
    assert p.parse_pick(curly, NOW) == p.parse_pick(GOOD, NOW)


def test_parse_uses_configured_fixture_and_selection_widths():
    fixture, selection = "F" * 100, "S" * 70
    text = f'"{fixture}" Market "{selection}" 2.00 1 2026-12-05T15:00:00Z'
    draft = p.parse_pick(text, NOW)
    assert draft["fixture"] == fixture
    assert draft["selection"] == selection


@pytest.mark.parametrize("text", [
    "",
    "a b c 2.0 1",
    '"A v B" M S 1.00 1 2026-12-05T15:00:00Z',
    '"A v B" M S abc 1 2026-12-05T15:00:00Z',
    '"A v B" M S 2.123 1 2026-12-05T15:00:00Z',
    '"A v B" M S 2.0 0 2026-12-05T15:00:00Z',
    '"A v B" M S 2.0 500 2026-12-05T15:00:00Z',
    '"A v B" M S nan 1 2026-12-05T15:00:00Z',
    '"A v B" M S 2.0 1 2026-11-30T15:00:00Z',
    '"A v B" M S 2.0 1 2026-12-01T12:02:00Z',
    '"A v B" M S 2.0 1 2026-12-05T15:00:00',
    '"A v B" M S 2.0 1 tomorrow',
    '"A v B" M S 2.0 1 2027-06-05T15:00:00Z',
    '"unclosed M S 2.0 1 2026-12-05T15:00:00Z',
])
def test_parse_rejects(text):
    with pytest.raises(p.PickError):
        p.parse_pick(text, NOW)


def test_api_pick_text_matches_bot_normalization_and_limits():
    body = PickIn(
        fixture="  Arsenal\t v  Chelsea ",
        market=" Match   Odds ",
        selection=" Arsenal ",
        odds="2.10",
        stake_units="2",
        kickoff_utc=NOW + timedelta(hours=1),
    )
    draft = to_draft(body, NOW)
    assert (draft["fixture"], draft["market"], draft["selection"]) == (
        "Arsenal v Chelsea", "Match Odds", "Arsenal")

    with pytest.raises(ValidationError):
        PickIn(fixture="   ", market="Market", selection="A", odds="2.10",
               stake_units="1", kickoff_utc=NOW + timedelta(hours=1))


def test_bot_settle_appends_event_without_mutating_legacy_result(monkeypatch):
    import bot

    class FakeDatabase:
        def __init__(self):
            self.events = []

        async def get_pick_owner(self, pick_id):
            return {"telegram_user_id": 7, "status": "revealed", "result": None}

        async def add_event(self, pick_id, kind, result, note, actor):
            self.events.append((pick_id, kind, result))
            return {"event_id": 1, "hash": "a" * 64}

        async def settle(self, pick_id, result):
            raise AssertionError("legacy result update must not run")

    fake_db = FakeDatabase()
    monkeypatch.setattr(bot, "db", fake_db)
    replies = []

    class Message:
        async def reply_text(self, text):
            replies.append(text)

    update = SimpleNamespace(
        effective_user=SimpleNamespace(id=7, username="tipster"),
        message=Message(),
    )
    context = SimpleNamespace(args=["1", "win"])
    asyncio.run(bot.settle(update, context))

    assert fake_db.events == [(1, "graded", "win")]
    assert "settled as win" in replies[-1]


def test_stats():
    s = compute_stats([("win", "2.10", "2"), ("loss", "1.90", "1"), ("push", "2.0", "5")])
    assert s["units"] == Decimal("1.20") and s["staked"] == Decimal("3.00")
    assert s["roi"] == Decimal("40.00") and s["voids"] == 1
    assert compute_stats([])["roi"] == 0


def test_http_loggers_do_not_leak_token():
    import logging
    pytest.importorskip("telegram")
    import bot
    bot.configure_logging()
    for n in ("httpx", "httpcore"):
        assert logging.getLogger(n).getEffectiveLevel() >= logging.WARNING


# ---- read-only viewer ----
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "viewer"))
import render as r  # noqa: E402


def test_viewer_demo_chain_is_valid_and_tampering_is_flagged():
    entries = r.demo_entries()
    assert r.check(entries)[1] == 0
    edited = json.loads(json.dumps(entries))
    edited[2]["payload"]["odds"] = "9.99"
    assert r.check(edited)[1] == 1
    assert r.check(entries[:2] + entries[3:])[1] == 1  # removed pick breaks the link


def test_viewer_handles_empty_ledger():
    assert r.guide_slides([], {}) == []


def test_viewer_handles_ledger_with_only_sealed_picks():
    assert r.guide_slides([r.demo_entries()[-1]], {}) == []


def test_fly_seed_rejects_unrevealed_public_export():
    from seed_fly import validate_seed_entries

    entry = {
        "id": 1,
        "prev_hash": c.GENESIS_HASH,
        "hash": "a" * 64,
        "status": "committed",
    }
    with pytest.raises(ValueError, match="lacks payload or salt"):
        validate_seed_entries([entry])


def test_fly_seed_requires_and_accepts_complete_pick_metadata():
    from seed_fly import validate_seed_entries

    payload = {
        "fixture": "A v B",
        "market": "Match Odds",
        "selection": "A",
        "odds": "2.00",
        "stake_units": "1.00",
        "kickoff_utc": "2026-12-05T15:00:00Z",
    }
    salt = SALT.hex()
    entry = {
        "id": 1,
        "prev_hash": c.GENESIS_HASH,
        "hash": c.commitment_hash(payload, SALT),
        "status": "committed",
        "payload": payload,
        "salt": salt,
    }
    with pytest.raises(ValueError, match="missing operational metadata"):
        validate_seed_entries([entry])
    entry.update({
        "tipster_telegram_user_id": 42,
        "tipster_handle": "@tipster",
        "committed_at": "2026-12-01T12:00:00Z",
        "revealed_at": None,
        "channel_message_id": 123,
        "anchored_at": "2026-12-01T12:00:01Z",
        "result": None,
        "settled_at": None,
    })
    validate_seed_entries([entry])
    entry["anchored_at"] = None
    with pytest.raises(ValueError, match="incomplete anchor"):
        validate_seed_entries([entry])


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="node not installed")
def test_browser_verifier_matches_python(tmp_path):
    """The JS in ledger.html must agree with canonical.py, including non-ASCII text."""
    entries = r.demo_entries()
    salt = bytes([7]) * 16
    pl = c.pick_payload(fixture="Atlético v Zürich 日本", odds="2.00", stake_units="1.00")
    entries.append({"id": 99, "prev_hash": entries[-1]["hash"], "hash": c.commitment_hash(pl, salt, entries[-1]["hash"]),
                    "status": "revealed", "payload": pl, "salt": salt.hex()})
    html = r.build_html(entries, {"title": "t", "subtitle": "", "channel": "", "channel_url": "", "demo": True, "generated_at": ""})
    script = html.split('<script>')[1].split('</script>')[0].split("const fmt=")[0]
    data = html.split('type="application/json">')[1].split("</script>")[0]
    js = ("const document={getElementById:()=>({textContent:%s})};" % json.dumps(data)) + script + \
         "(async()=>{const a=await verifyAll();E[0].payload.odds='9';const b=await verifyAll();" \
         "console.log(JSON.stringify([a.every(x=>x.link&&x.hash!==false),b[0].hash,sha256Fallback(new TextEncoder().encode('abc'))]))})()"
    (tmp_path / "t.js").write_text(js)
    out = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, check=True).stdout
    ok, tampered, fb = json.loads(out)
    assert ok is True and tampered is False
    assert fb == __import__("hashlib").sha256(b"abc").hexdigest()


def test_channel_url_handles_public_and_numeric_channel_ids(monkeypatch):
    """The anchor link must exist for both @name and -100<numeric> channel ids."""
    from api import _channel_url
    monkeypatch.setenv("CHANNEL_ID", "@OddsMaestroProof")
    assert _channel_url(42) == "https://t.me/OddsMaestroProof/42"
    monkeypatch.setenv("CHANNEL_ID", "-1001234567890")
    assert _channel_url(42) == "https://t.me/c/1234567890/42"
    monkeypatch.setenv("CHANNEL_ID", "")
    assert _channel_url(42) is None
    assert _channel_url(None) is None
    monkeypatch.setenv("CHANNEL_ID", "@OddsMaestroProof")
    assert _channel_url(None) is None


def test_worker_bot_kwargs_only_sets_base_url_when_configured(monkeypatch):
    """TELEGRAM_BASE_URL lets tests point the worker at a mock Bot API."""
    import worker
    monkeypatch.delenv("TELEGRAM_BASE_URL", raising=False)
    assert worker._bot_kwargs() == {}
    monkeypatch.setenv("TELEGRAM_BASE_URL", "http://127.0.0.1:8099/bot")
    assert worker._bot_kwargs() == {"base_url": "http://127.0.0.1:8099/bot"}
