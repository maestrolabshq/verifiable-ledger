#!/usr/bin/env bash
# setup-vps.sh — one-shot server setup for the Verifiable Pick Ledger.
#
# Run this ONCE on a fresh Debian 12 / Ubuntu 22+ server, as root or via sudo:
#
#   bash setup-vps.sh
#
# What it does:
#   1. Installs Docker + git
#   2. Pulls your private repo from GitHub (needs the server's SSH key added
#      to GitHub first — see instructions it prints)
#   3. Starts the stack (db + bot) with restart:unless-stopped
#   4. Verifies the bot connected to Telegram
#
# Everything after step 4 is already automated by your Docker Compose file:
# containers restart on reboot/crash automatically.
#
# === STEP 0 — on YOUR KALI BOX, add the server's key to GitHub ===
# The repo is PRIVATE, so the server needs access. On the server run:
#     ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
#     cat ~/.ssh/id_ed25519.pub
# Then paste that key at: github.com → Settings → SSH and GPG keys → New SSH key
# (it can be a read-only Deploy Key: repo → Settings → Deploy keys → Add)
# ====================================================================

set -euo pipefail

REPO="git@github.com:maestrolabshq/verifiable-ledger.git"
DIR="$HOME/verifiable-ledger"

echo "==> 1/4 Installing Docker + git..."
if ! command -v docker >/dev/null 2>&1; then
    apt-get update -qq
    apt-get install -y -qq docker.io docker-compose-v2 git ca-certificates
    systemctl enable --now docker
else
    echo "    docker already installed — skipping"
fi

echo "==> 2/4 Cloning repo from GitHub..."
if [ ! -d "$DIR" ]; then
    git clone "$REPO" "$DIR"
else
    echo "    $DIR already exists — pulling latest"
    git -C "$DIR" pull --ff-only || true
fi
cd "$DIR"

if [ ! -f .env ]; then
    echo
    echo "!!  No .env found in the repo (it's gitignored by design — correct!)."
    echo "!!  Copy it from your Kali box now, in ANOTHER terminal:"
    echo
    echo "      scp ~/Downloads/Projects/verifiable-ledger/.env root@$(hostname -I | awk '{print $1}'):~/verifiable-ledger/.env"
    echo
    echo "    (run that FROM Kali, replacing hostname/IP with this server's IP)"
    echo "    Then re-run: bash setup-vps.sh"
    exit 1
fi

echo "==> 3/4 Starting stack (db + bot, auto-restart on boot/crash)..."
docker compose down --remove-orphans 2>/dev/null || true
docker compose up -d --build

echo "==> 4/4 Waiting for the bot to connect to Telegram..."
sleep 20

if docker logs "$DIR"-"bot"-1 2>/dev/null | grep -q "Application started" \
   || docker compose logs --tail 20 bot 2>/dev/null | grep -q "Application started"; then
    echo
    echo "=========================================================="
    echo "  ✅ BOT IS LIVE ON THE SERVER"
    echo "  @LedgerMaestroBot now answers 24/7 from this machine."
    echo "  Laptop can be closed. Reboots auto-recover."
    echo "=========================================================="
else
    echo
    echo "⚠️  Bot didn't report 'Application started' yet. Check logs:"
    echo "      docker compose logs --tail 30 bot"
    echo "  (Most common cause: .env missing/wrong — see the scp hint above.)"
fi
