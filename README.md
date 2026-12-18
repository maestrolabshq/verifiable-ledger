# Verifiable Telegram Betting Ledger

> **Tipster Lie Detector.** A Telegram bot that seals a pick *before* kickoff — cryptographically — and reveals it *at* kickoff. Picks and their later event records are kept in public, independently verifiable hash chains. Edits are mathematically impossible. Losses stay up.

> **New here?** [`START-HERE.md`](START-HERE.md) walks you through every click from zero. This page is the technical reference. **Looking for the web app?** That's [`tips-tap-bet`](https://github.com/maestrolabshq/tips-tap-bet) — the full tipping platform built on this engine.

**Why it exists:** every tipping "service" on the internet can edit its record after the fact. Delete the losers, inflate the winners, screenshot the survivors. This bot makes that impossible: the commitment hash is posted *before* kickoff, the salt and payload are revealed *at* kickoff, and anyone can recompute `sha256(prev_hash | payload | salt)` with a single Python file.

**Audit it yourself — that's the whole point:**
- Append-only SHA-256 hash chain, sealed before kickoff
- One-file verifier (`verify.py`) — recompute the entire pick chain from genesis, no trust required
- Owner-only commit authorization; channel can't see picks early
- PostgreSQL persistence (asyncpg) · python-telegram-bot · Docker Compose

```bash
# verify the public ledger of any deployment — no account, no trust, no permission
python verify.py
```

## Quick install

On Debian, Ubuntu or Kali:

```bash
unzip verifiable-ledger-v4.zip
cd verifiable-ledger
bash install.sh
```

Or step by step (each script is safe to re-run):

```bash
bash scripts/01-install-docker.sh   # Docker + Compose plugin (skips if present)
bash scripts/02-configure.sh         # token/channel/admin id → .env (chmod 600)
bash scripts/03-start.sh             # builds, starts, waits until healthy
bash scripts/04-test.sh             # first test pick + verify.py
```

Day to day:

```bash
bash scripts/stop.sh                # stop (data kept)
bash scripts/update.sh              # back up the database, rebuild, restart
docker compose logs -f bot          # watch the logs
```

The scripts never print your bot token.

## How the commit-reveal works

1. Tipster sends the pick to the bot (owner-only)
2. Bot computes `commit = sha256(prev_hash | payload | salt)` with a fresh random salt
3. Commit hash is posted to the channel **before kickoff** — pick contents hidden
4. At kickoff, salt + payload are revealed
5. Anyone runs `verify.py` to recompute the chain — one bit changed anywhere breaks every hash after it

Deleting a loser shifts the sequence and fails instantly. Backdating is impossible — the commitment predates the event. Even the operator can't cheat. That's the product.

## Publish your visual track record

```bash
bash scripts/05-publish.sh          # reads the database, writes ledger-out/
bash scripts/05-publish.sh --demo   # sample data, no Docker needed
```

Output in `ledger-out/`: `ledger.html` (read-only page that re-verifies every pick in the viewer's browser), `ledger.pdf`, `card.png` (share card), `guide-1..5.png` (Telegram how-to slides) and `ledger.json` (for `verify.py --chain`). PNG and PDF need Chromium (`sudo apt-get install -y chromium`); the HTML never does. Post `card.png`, pin it, and share `ledger.html`. The page is only a view: the proof is the public channel, so compare the chain tip shown on the page with it.

## How it works

1. `/pick` builds a canonical JSON payload (tipster, fixture, market, selection, odds, stake, kickoff) and a random 16-byte salt.
2. Commitment hash = `sha256( prev_hash | canonical_json | salt )`, where `prev_hash` is the previous pick's hash (the first pick uses 64 zeros). Corrections and grades are recorded in a separate event hash chain.
3. The hash — never the details — is posted to your public Telegram channel. Telegram's message timestamp is the external time anchor.
4. At the real kickoff time a background worker posts the payload and salt to the channel. Anyone can recompute the hash with `verify.py` (standard library only, no database or Telegram).
5. The database is append-only (triggers block DELETE, TRUNCATE and edits of committed fields), and `pick_public` hides payload and salt until the pick is revealed.

Migration 007 retains pre-cutover event rows in the read-only `pick_events_legacy`
archive and includes legacy voids in the public record. It stops for manual
reconciliation if a legacy grade lacks its result or a legacy correction contains
a replacement selection; it will not silently misstate the historical record.

An older release could link a pick to an event hash. Updating prevents new bad
links but cannot repair existing ones without invalidating the public commitments.
Keep the original channel posts and database backup; the verifier will flag the
affected links rather than silently rewriting history.

## Trust model — and its limits

What it gives you:
- A pick can't be changed after the fact without the hash no longer matching the one in the channel.
- Removing or reordering picks breaks the chain, so cherry-picking winners is detectable by anyone who has the channel history.
- Corrections and grades are linked in their own event chain and do not alter the pick chain.
- Time of commitment is attested by Telegram, not just by your own server.

What it does **not** give you:
- It is not a blockchain and has no consensus. The operator controls the bot, the channel and the database; a database superuser can disable triggers. Trust comes from the *public channel history*, so don't delete channel messages.
- It proves *when* you committed, not that the odds were actually available at a bookmaker, or that results are honest. Settlement (`/settle`) is entered by the tipster.
- A tipster can still make many commits and only publicise some; the chain only proves order and integrity of what was committed. Publish the channel link and encourage followers to check it.
- Kickoff time and the hash chain links are visible before reveal; fixture, market, selection, odds and stake are not.
- Salt is 128-bit random; a pick's details cannot be brute-forced from the hash.

## Manual setup (Docker)

You need Docker with the Compose plugin, a bot token from @BotFather, a **public** Telegram channel with the bot added as an admin who can post, and your numeric Telegram user id (e.g. from @userinfobot).

1. Unzip and enter the folder:

```bash
unzip verifiable-ledger-v4.zip
cd verifiable-ledger
```

2. Create your config and edit it (set `BOT_TOKEN`, `CHANNEL_ID`, `ADMIN_IDS`, `DB_PASS`):

```bash
cp .env.example .env
nano .env
```

3. Start the bot and database (`schema.sql` is applied automatically the first time the database volume is created):

```bash
docker compose up -d --build
```

4. Check that it is running:

```bash
docker compose ps
docker compose logs -f bot
```

5. Run the tests (no Docker, database or Telegram needed):

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
```

6. Try the offline verifier (prints `VALID`):

```bash
python3 verify.py --payload '{"a":1}' --salt 00112233445566778899aabbccddeeff --prev 0000000000000000000000000000000000000000000000000000000000000000 --hash b3f8e082ba389484441233d1e9d9cac68b486e312a6166d8211df4ba3819d5f7
```

## Manual setup (without Docker)

1. Create a virtualenv and install dependencies:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Create the database (adjust names/passwords; they must match `.env`):

```bash
sudo -u postgres psql -c "CREATE USER ledger WITH PASSWORD 'change-me';"
sudo -u postgres psql -c "CREATE DATABASE ledger OWNER ledger;"
```

3. Configure and apply the baseline and migrations:

```bash
cp .env.example .env
nano .env
set -a; . ./.env; set +a
python migrate.py
```

4. Run the bot and, in a separate terminal with the virtualenv activated, the
single posting worker. Both need the same `.env`; keep both running:

```bash
python bot.py
# Separate terminal:
python worker.py
```

For an existing ledger, back up PostgreSQL and test the upgrade on a restored
copy before migrating. Use a database backup/restore to move an existing ledger:
public JSON exports omit sealed details, owners, anchors and event history, and
`seed_fly.py` imports complete pick records only, not the event history.

## Configuration

| Variable | Purpose |
|---|---|
| `BOT_TOKEN` | Telegram bot token |
| `CHANNEL_ID` | Public channel for hash anchors and reveals (required) |
| `ADMIN_IDS` | Comma-separated Telegram user ids; may commit and settle any pick |
| `ALLOWED_USER_IDS` | Comma-separated ids allowed to commit and settle their own picks |
| `DB_USER` `DB_PASS` `DB_NAME` `DB_HOST` `DB_PORT` | PostgreSQL connection |
| `WORKER_INTERVAL_SECONDS` | Posting worker poll interval (default 2) |

If both user lists are empty, nobody can commit (deny by default).

## Commands

- `/pick <fixture> <market> <selection> <odds> <stake> <kickoff ISO UTC>` — e.g. `/pick "Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z`. Odds are decimal (>1.00), stake is in units (≤100), kickoff must be 5 minutes to 60 days in the future and include a timezone. If posting fails, the committed pick stays queued for the worker to retry; a late anchor does not prove a pre-kickoff commitment.
- `/verify <id>` — full hash, previous hash, and after kickoff the payload and full salt.
- `/settle <id> win|loss|void|push` — authorised users, revealed picks only, once.
- `/stats [all]` — record, units and ROI (win = stake×(odds−1), loss = −stake, void/push = 0; ROI on win+loss stakes). Defaults to your own picks.

## Verifying independently

```bash
python verify.py --payload '{"fixture":"..."}' --salt <hex> --prev <prev_hash> --hash <hash>
python verify.py --chain export.json     # list of {id, prev_hash, hash, payload?, salt?}
```

## Using the bot

Send these to the bot in Telegram:

```text
/pick "Arsenal v Chelsea" "Match Odds" Arsenal 2.10 2 2026-12-05T15:00:00Z
/verify 1
/settle 1 win
/stats
```

`/pick` posts only the hash to the channel; the details appear at kickoff. `/settle` works after the reveal.

## Troubleshooting

- **A setup script failed.** Read the red `ERROR` line and the `→` hint under it, fix that, and run the same script again; finished work is skipped.
- **Token exposed in logs or chat?** Revoke it in @BotFather (`/revoke`, or Bot Settings > API Token) and put the new token in `.env`. The bot keeps httpx/httpcore logging at WARNING so tokens are not logged, but older logs or other tools may have recorded one.
- **"You are not authorised to commit picks."** Put your numeric Telegram id in `ADMIN_IDS` in `.env`, then `docker compose up -d` to apply.
- **"Commit failed (nothing was recorded)."** The bot could not post to the channel. Check `CHANNEL_ID` and that the bot is a channel admin allowed to post (`docker compose logs bot`).
- **Bot exits with "BOT_TOKEN and CHANNEL_ID must be set".** Fill in `.env`.
- **`DB_PASS` error from compose.** Set `DB_PASS` in `.env`.
- **Database password changes have no effect.** The password is fixed when the volume is first created; reset with `docker compose down -v` (this deletes all data).
- **Kickoff rejected.** Use ISO 8601 with a timezone, e.g. `2026-12-05T15:00:00Z`, 5 minutes to 60 days ahead.

## DISCLAIMER
This is a generic, self-hosted record-keeping tool: it timestamps and hash-chains entries so they can be verified later. The seller does not provide tips, betting advice or financial advice, and does not operate any service you run with it. Gambling and tipster laws vary by jurisdiction, and you, the buyer, are solely responsible for legal compliance. The software is provided "as is" without warranty of any kind.

**Source-available, noncommercial** (PolyForm Noncommercial style — see [LICENSE](LICENSE)). Read it, run it, fork it, learn from it for personal and educational use — free and encouraged. Commercial use (running it for a business, or shipping it in a commercial product) needs a [commercial license](https://oddsmaestro.gumroad.com/) — one flat fee, deployment freedom, includes setup support via Telegram.

## Built as part of

**Tips, Tap & Bet** — the complete tipping platform: Liga Profesional 2026 database, margin-killer calculators, voice team lookup, and this ledger at its core. Proof, Not Promises.

## Disclaimer

Educational software. Betting involves risk of loss. 18+ only where legal. No sponsored tips — the ledger would record the broken promise.
