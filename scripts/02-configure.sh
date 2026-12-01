#!/usr/bin/env bash
# 02-configure.sh
# STEP 2 of 4 - Create your .env file by answering a few questions.
#
#   * Asks for BOT_TOKEN (typed hidden), CHANNEL_ID and ADMIN_IDS.
#   * Generates a random database password for you.
#   * Checks the token with Telegram (getMe) and that the bot can post to
#     your channel. The token is NEVER printed or logged.
#   * Writes .env with permissions 600 (only you can read it).
#   * Safe to run again: existing values are offered as defaults and the
#     database password is kept so your existing database keeps working.
#
# Usage: bash scripts/02-configure.sh
# Testing: TELEGRAM_API_BASE=http://127.0.0.1:8081 bash scripts/02-configure.sh
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

API_BASE="${TELEGRAM_API_BASE:-https://api.telegram.org}"

have curl    || die "curl is required." "Install it: sudo apt-get install -y curl"
have python3 || die "python3 is required." "Install it: sudo apt-get install -y python3"

# tg_call METHOD [extra curl --data-urlencode args...]
# The token is passed to curl through a config on stdin (printf is a shell
# builtin) so it never shows up in the process list or in your shell history.
tg_call() {
  local method="$1"; shift
  printf 'url = "%s/bot%s/%s"\n' "$API_BASE" "$BOT_TOKEN" "$method" \
    | curl -sS --max-time 20 -K - "$@" 2>/dev/null
}

# json_get 'python expression on d' - reads JSON on stdin
json_get() {
  python3 -c 'import sys,json
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(2)
v = eval(sys.argv[1])
print("" if v is None else v)' "$1"
}

phase 2 4 "Configure your bot"

if [[ -f "$ENV_FILE" ]]; then
  ok "Found an existing .env"
  if ! confirm "Re-run the questions and update it? (your database password is kept)" N; then
    info "Keeping the current .env. Next: bash scripts/03-start.sh"
    exit 0
  fi
  OLD_CHANNEL="$(env_get CHANNEL_ID)"; OLD_ADMIN="$(env_get ADMIN_IDS)"
  OLD_ALLOWED="$(env_get ALLOWED_USER_IDS)"; OLD_PASS="$(env_get DB_PASS)"
  OLD_TOKEN="$(env_get BOT_TOKEN)"
else
  OLD_CHANNEL=""; OLD_ADMIN=""; OLD_ALLOWED=""; OLD_PASS=""; OLD_TOKEN=""
fi

cat <<EOF

  Before you start, have these ready:
    1. Bot token       - message @BotFather in Telegram, send /newbot
    2. A PUBLIC channel - create one, then add your bot as an ADMIN that can post
    3. Your user id    - message @userinfobot in Telegram; it replies with a number

EOF

# --- 1. Bot token ------------------------------------------------------------
step "Bot token"
BOT_TOKEN=""
while true; do
  if [[ -n "$OLD_TOKEN" && "$OLD_TOKEN" != 123456:replace* ]]; then
    info "Press Enter to keep the token already saved in .env."
  fi
  read -r -s -p "  ${BOLD}?${RESET} Paste your bot token (input is hidden): " BOT_TOKEN || BOT_TOKEN=""
  echo
  if [[ -z "$BOT_TOKEN" && -n "$OLD_TOKEN" && "$OLD_TOKEN" != 123456:replace* ]]; then BOT_TOKEN="$OLD_TOKEN"; fi
  if [[ ! "$BOT_TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{20,}$ ]]; then
    err "That does not look like a bot token (expected  123456789:AAH...  )."
    confirm "Try again?" Y || die "Cancelled."
    continue
  fi
  RESP="$(tg_call getMe || true)"
  if [[ "$(printf '%s' "$RESP" | json_get 'd.get("ok")' 2>/dev/null || true)" == "True" ]]; then
    BOT_NAME="$(printf '%s' "$RESP" | json_get 'd["result"].get("username")')"
    ok "Token accepted by Telegram - your bot is @${BOT_NAME}"
    break
  fi
  if [[ -z "$RESP" ]]; then
    err "Could not reach Telegram ($API_BASE). Check your internet connection."
  else
    err "Telegram rejected the token: $(printf '%s' "$RESP" | json_get 'd.get("description")' 2>/dev/null || echo unknown)"
    info "Copy it again from @BotFather (send /mybots > your bot > API Token)."
  fi
  confirm "Try again?" Y || die "Cancelled - nothing was written."
done

# --- 2. Channel -------------------------------------------------------------
step "Public channel"
info "Use @yourchannel for a public channel, or the numeric id (-100...)."
while true; do
  ask "Channel (e.g. @my_ledger_channel)" "$OLD_CHANNEL"
  CHANNEL_ID="${REPLY// /}"
  if [[ ! "$CHANNEL_ID" =~ ^(@[A-Za-z][A-Za-z0-9_]{3,}|-100[0-9]+)$ ]]; then
    err "Use @channelname (5+ letters/numbers/underscores) or -100 followed by digits."
    continue
  fi
  info "I will post one short test message to the channel and delete it again."
  RESP="$(tg_call sendMessage \
      --data-urlencode "chat_id=$CHANNEL_ID" \
      --data-urlencode "text=Setup check: the Verifiable Ledger bot can post here. (This message is deleted automatically.)" || true)"
  if [[ "$(printf '%s' "$RESP" | json_get 'd.get("ok")' 2>/dev/null || true)" == "True" ]]; then
    MSG_ID="$(printf '%s' "$RESP" | json_get 'd["result"]["message_id"]')"
    ok "The bot can post to $CHANNEL_ID"
    if tg_call deleteMessage --data-urlencode "chat_id=$CHANNEL_ID" \
         --data-urlencode "message_id=$MSG_ID" >/dev/null; then
      ok "Test message removed"
    else
      warn "Could not delete the test message - delete it by hand in Telegram."
    fi
    break
  fi
  DESC="$(printf '%s' "$RESP" | json_get 'd.get("description")' 2>/dev/null || true)"
  err "The bot cannot post to $CHANNEL_ID${DESC:+ ($DESC)}"
  info "Fix: open the channel > Administrators > add @${BOT_NAME} > allow 'Post messages'."
  info "Make sure the channel name or id is spelled correctly."
  confirm "Try again?" Y || die "Cancelled - nothing was written."
done

# --- 3. Admin ids -------------------------------------------------------------
step "Who may commit picks?"
info "Your numeric Telegram id (from @userinfobot). Several ids: separate with commas."
while true; do
  ask "Admin user id(s)" "$OLD_ADMIN"
  ADMIN_IDS="${REPLY// /}"
  if [[ "$ADMIN_IDS" =~ ^[0-9]+(,[0-9]+)*$ ]]; then break; fi
  err "Enter digits only, e.g. 123456789 or 123456789,987654321"
done
ALLOWED_USER_IDS="$OLD_ALLOWED"

# --- 4. Database password -------------------------------------------------------
step "Database password"
if [[ -n "$OLD_PASS" && "$OLD_PASS" != "change-me" ]]; then
  DB_PASS="$OLD_PASS"; ok "Keeping your existing database password"
else
  if have openssl; then DB_PASS="$(openssl rand -hex 24)"
  else DB_PASS="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"; fi
  ok "Generated a random database password (stored only in .env)"
fi

# --- Write .env (permissions set BEFORE any secret is written) -----------------
step "Writing .env"
if [[ -f "$ENV_FILE" ]]; then
  ( umask 077; cp "$ENV_FILE" "$ENV_FILE.bak" ); ok "Previous file saved as .env.bak"
fi
TMP="$(umask 077; mktemp "$ROOT_DIR/.env.XXXXXX")"
trap 'rm -f "$TMP"' EXIT
{
  echo "# Generated by scripts/02-configure.sh - keep this file private."
  echo "BOT_TOKEN=$BOT_TOKEN"
  echo "CHANNEL_ID=$CHANNEL_ID"
  echo "ADMIN_IDS=$ADMIN_IDS"
  echo "ALLOWED_USER_IDS=$ALLOWED_USER_IDS"
  echo "DB_USER=$(env_get DB_USER | grep . || echo ledger)"
  echo "DB_PASS=$DB_PASS"
  echo "DB_NAME=$(env_get DB_NAME | grep . || echo ledger)"
  echo "DB_HOST=localhost"
  echo "DB_PORT=5432"
} > "$TMP"
chmod 600 "$TMP"
mv "$TMP" "$ENV_FILE"
trap - EXIT
ok ".env written (permissions: $(stat -c '%a' "$ENV_FILE") - only you can read it)"
warn "Never share .env or post it anywhere. If the token leaks, revoke it in @BotFather."
info "Next: bash scripts/03-start.sh"
