import json
import os
import subprocess
import sys
import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import canonical as c
import parsing as p
import verify as v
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


def test_cli_roundtrip():
    e = make_chain(1)[0]
    cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "verify.py"),
           "--payload", json.dumps(e["payload"]), "--salt", e["salt"],
           "--prev", e["prev_hash"], "--hash", e["hash"]]
    assert subprocess.run(cmd, capture_output=True).returncode == 0
    cmd[-1] = "0" * 64
    assert subprocess.run(cmd, capture_output=True).returncode == 1


@pytest.mark.parametrize("missing", ["payload", "salt"])
def test_missing_revealed_proof_fails_all_python_checkers(missing):
    entry = {**make_chain(1)[0], "status": "revealed", missing: None}
    assert v.check_chain([entry])
    assert c.verify_chain([entry])
    assert r.check([entry])[1] == 1
    entry["status"] = "committed"
    assert not v.check_chain([entry])
    assert not c.verify_chain([entry])
    assert r.check([entry])[1] == 0


def test_chain_cli_counts_link_only_entries(tmp_path):
    first, second = make_chain(2)
    second.update(status="committed", payload=None, salt=None)
    path = tmp_path / "chain.json"
    path.write_text(json.dumps([first, second]))
    cmd = [sys.executable, os.path.join(os.path.dirname(__file__), "..", "verify.py"), "--chain", str(path)]
    result = subprocess.run(cmd, text=True, capture_output=True)
    assert result.returncode == 0 and "1 recomputed" in result.stdout and "1 link-only" in result.stdout
    second["status"] = "revealed"
    path.write_text(json.dumps([first, second]))
    assert subprocess.run(cmd, capture_output=True).returncode == 1
    second.pop("status")
    path.write_text(json.dumps([second | {"prev_hash": c.GENESIS_HASH}]))
    result = subprocess.run(cmd, text=True, capture_output=True)
    assert result.returncode == 0 and "No pick content was verified" in result.stdout


@pytest.mark.parametrize("tamper", [False, True])
def test_interactive_verification_accepts_multiline_reveal(tamper):
    entry = make_chain(1)[0]
    payload = entry["payload"] | ({"odds": "9.99"} if tamper else {})
    reveal = (f"🔓 Pick #1 revealed\n\nSalt: {entry['salt']}\n\nPayload:\n"
              f"{json.dumps(payload, indent=2)}\n\nVerify: instructions\n")
    inputs = f"y\n{reveal}END\n{entry['prev_hash']}\n{entry['hash']}\n"
    path = os.path.join(os.path.dirname(__file__), "..", "scripts", "04-test.sh")
    result = subprocess.run(["bash", path], input=inputs, text=True, capture_output=True)
    assert result.returncode == int(tamper), result.stdout + result.stderr
    assert ("MISMATCH" if tamper else "VALID") in result.stdout + result.stderr


def test_interactive_verification_rejects_unterminated_paste():
    path = os.path.join(os.path.dirname(__file__), "..", "scripts", "04-test.sh")
    result = subprocess.run(["bash", path], input="y\npartial reveal\n", text=True, capture_output=True)
    assert result.returncode != 0 and "not finished" in result.stderr


@pytest.mark.parametrize("user_id,admin_ids,allowed", [(1, "", True), (2, "2", True), (3, "2", False)])
def test_settle_owner_admin_or_other(monkeypatch, user_id, admin_ids, allowed):
    import bot
    monkeypatch.setenv("ADMIN_IDS", admin_ids)
    owner = {"telegram_user_id": 1, "status": "revealed", "result": None}
    monkeypatch.setattr(bot.db, "get_pick_owner", AsyncMock(return_value=owner))
    settle = AsyncMock(return_value=True)
    monkeypatch.setattr(bot.db, "settle", settle)
    reply = AsyncMock()
    update = SimpleNamespace(effective_user=SimpleNamespace(id=user_id), message=SimpleNamespace(reply_text=reply))
    asyncio.run(bot.settle(update, SimpleNamespace(args=["1", "win"])))
    assert settle.await_count == int(allowed)
    assert ("settled as win" if allowed else "Only the tipster") in reply.await_args.args[0]


def test_settle_rejects_unrevealed_and_already_settled(monkeypatch):
    import bot
    monkeypatch.setenv("ADMIN_IDS", "2")
    owner = {"telegram_user_id": 1, "status": "committed", "result": None}
    monkeypatch.setattr(bot.db, "get_pick_owner", AsyncMock(return_value=owner))
    settle = AsyncMock(return_value=True)
    monkeypatch.setattr(bot.db, "settle", settle)
    reply = AsyncMock()
    update = SimpleNamespace(effective_user=SimpleNamespace(id=2), message=SimpleNamespace(reply_text=reply))
    asyncio.run(bot.settle(update, SimpleNamespace(args=["1", "win"])))
    assert "not been revealed" in reply.await_args.args[0]
    owner.update(status="revealed", result="loss")
    asyncio.run(bot.settle(update, SimpleNamespace(args=["1", "win"])))
    assert "already settled" in reply.await_args.args[0]
    settle.assert_not_awaited()


@pytest.mark.parametrize("args,expected,scope", [([], 42, "your picks"), (["all"], None, "all tipsters")])
def test_stats_scope(monkeypatch, args, expected, scope):
    import bot
    rows = AsyncMock(return_value=[("win", "2", "1")])
    monkeypatch.setattr(bot.db, "settled_rows", rows)
    reply = AsyncMock()
    update = SimpleNamespace(effective_user=SimpleNamespace(id=42), message=SimpleNamespace(reply_text=reply))
    asyncio.run(bot.stats(update, SimpleNamespace(args=args)))
    rows.assert_awaited_once_with(expected)
    assert scope in reply.await_args.args[0]


def test_stats_empty_personal_scope(monkeypatch):
    import bot
    monkeypatch.setattr(bot.db, "settled_rows", AsyncMock(return_value=[]))
    reply = AsyncMock()
    update = SimpleNamespace(effective_user=SimpleNamespace(id=42), message=SimpleNamespace(reply_text=reply))
    asyncio.run(bot.stats(update, SimpleNamespace(args=[])))
    assert "You have no settled picks" in reply.await_args.args[0]
    assert "/stats all" in reply.await_args.args[0]


@pytest.mark.parametrize("raw,expected", [("", 30), ("3", 5), ("12.5", 12.5), ("bad", 30), ("nan", 30), ("inf", 30)])
def test_reveal_interval(monkeypatch, raw, expected):
    import bot
    monkeypatch.setenv("REVEAL_INTERVAL_SECONDS", raw)
    assert bot._reveal_interval() == expected


def test_reveal_worker_posts_before_marking_and_uses_interval(monkeypatch):
    import bot
    monkeypatch.setenv("CHANNEL_ID", "@ledger")
    monkeypatch.setenv("REVEAL_INTERVAL_SECONDS", "7")
    events = []
    entry = make_chain(1)[0]
    row = {"id": 1, "payload": json.dumps(entry["payload"]), "salt_hex": entry["salt"]}
    monkeypatch.setattr(bot.db, "due_picks", AsyncMock(return_value=[row]))

    async def send_message(**kwargs):
        events.append(("send", kwargs))

    async def mark_revealed(pick_id):
        events.append(("mark", pick_id))

    async def sleep(interval):
        events.append(("sleep", interval))
        raise asyncio.CancelledError

    monkeypatch.setattr(bot.db, "mark_revealed", mark_revealed)
    monkeypatch.setattr(bot.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(bot.reveal_worker(SimpleNamespace(send_message=send_message)))
    assert [event[0] for event in events] == ["send", "mark", "sleep"]
    assert events[0][1]["chat_id"] == "@ledger" and entry["salt"] in events[0][1]["text"]
    assert events[1][1] == 1 and events[2][1] == 7


GOOD = '"Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z'


def test_parse_ok():
    d = p.parse_pick(GOOD, NOW)
    assert d["fixture"] == "Arsenal v Chelsea" and d["odds"] == Decimal("2.10")
    assert d["kickoff"] == datetime(2026, 12, 5, 15, 0, tzinfo=timezone.utc)


def test_parse_phone_smart_quotes():
    curly = GOOD.replace('"Arsenal v Chelsea"', "\u201cArsenal v Chelsea\u201d").replace('"Match Odds"', "\u201cMatch Odds\u201d")
    assert p.parse_pick(curly, NOW) == p.parse_pick(GOOD, NOW)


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
         "E[1].payload=null;const missingPayload=await verifyAll();E[2].salt=null;const missingSalt=await verifyAll();" \
         "console.log(JSON.stringify([a.every(x=>x.link&&x.hash!==false),b[0].hash,missingPayload[1].hash,missingSalt[2].hash,sha256Fallback(new TextEncoder().encode('abc'))]))})()"
    (tmp_path / "t.js").write_text(js)
    out = subprocess.run(["node", str(tmp_path / "t.js")], capture_output=True, text=True, check=True).stdout
    ok, tampered, missing_payload, missing_salt, fb = json.loads(out)
    assert ok is True and tampered is False and missing_payload is False and missing_salt is False
    assert fb == __import__("hashlib").sha256(b"abc").hexdigest()
