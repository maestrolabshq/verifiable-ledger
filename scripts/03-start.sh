#!/usr/bin/env bash
# 03-start.sh
# STEP 3 of 4 - Build and start the bot and its database with Docker.
#
#   * Runs "docker compose up -d --build".
#   * Waits until the database reports healthy and the bot stays running.
#   * Tells you how to read the logs.
#   * Safe to run again (it simply applies any changes).
#
# Usage: bash scripts/03-start.sh
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

phase 3 4 "Starting the ledger"
need_env_file
detect_docker

if [[ "$(stat -c '%a' "$ENV_FILE")" != "600" ]]; then
  chmod 600 "$ENV_FILE" && ok "Tightened .env permissions to 600"
fi

info "Building and starting (the first run downloads images and can take a few minutes)..."
cmd "docker compose up -d --build"
if ! compose up -d --build; then
  die "docker compose failed to start." \
      "Scroll up for the first error line." \
      "Missing DB_PASS?  Run: bash scripts/02-configure.sh" \
      "Port or name clash?  Run: bash scripts/stop.sh and try again."
fi

container_of() { compose ps -q "$1" 2>/dev/null | head -n1; }
inspect() { "${DOCKER[@]}" inspect -f "$2" "$1" 2>/dev/null || echo ""; }

step "Waiting for the database to become healthy"
DB_C="$(container_of db)"
[[ -n "$DB_C" ]] || die "The database container was not created." "Run: docker compose ps"
for i in $(seq 1 60); do
  H="$(inspect "$DB_C" '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}')"
  [[ "$H" == "healthy" ]] && break
  printf '\r    waiting... %ss (database: %s)  ' "$((i*2))" "${H:-unknown}"
  sleep 2
done
echo
[[ "${H:-}" == "healthy" ]] || die "The database did not become healthy in 2 minutes." \
    "See why:  docker compose logs db"
ok "Database is healthy"

step "Checking the bot stays up"
BOT_C="$(container_of bot)"
[[ -n "$BOT_C" ]] || die "The bot container was not created." "Run: docker compose ps"
STABLE=0
for i in $(seq 1 15); do
  RUNNING="$(inspect "$BOT_C" '{{.State.Running}}')"
  RESTARTING="$(inspect "$BOT_C" '{{.State.Restarting}}')"
  if [[ "$RUNNING" == "true" && "$RESTARTING" != "true" ]]; then STABLE=$((STABLE+1)); else STABLE=0; fi
  [[ "$STABLE" -ge 6 ]] && break
  sleep 2
done
if [[ "$STABLE" -lt 6 ]]; then
  err "The bot keeps stopping. Last log lines:"
  compose logs --tail 15 bot >&2 || true
  die "The bot is not running." \
      "Most common cause: wrong BOT_TOKEN or CHANNEL_ID.  Fix with: bash scripts/02-configure.sh" \
      "Then run: bash scripts/03-start.sh"
fi
ok "Bot is running"

compose ps
cat <<EOF

  ${GREEN}${BOLD}The ledger is running.${RESET}

  Watch the live logs (press Ctrl+C to stop watching - the bot keeps running):
      ${CYAN}docker compose logs -f bot${RESET}

  Next: bash scripts/04-test.sh
EOF
