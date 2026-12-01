#!/usr/bin/env bash
# update.sh - Update to a newer version and restart. Your .env and data are kept.
#
#   bash scripts/update.sh                      rebuild with current files + newer base images
#   bash scripts/update.sh path/to/new.zip      copy files from a newer release zip first
#
# A database backup is saved to backups/ before anything changes.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

ZIP="${1:-}"
step "Updating the ledger"
need_env_file
detect_docker

if [[ -n "$ZIP" ]]; then
  [[ -f "$ZIP" ]] || die "File not found: $ZIP"
  have unzip || die "unzip is required." "Install it: sudo apt-get install -y unzip"
fi

step "Backing up the database"
DB_USER="$(env_get DB_USER)"; DB_USER="${DB_USER:-ledger}"
DB_NAME="$(env_get DB_NAME)"; DB_NAME="${DB_NAME:-ledger}"
mkdir -p "$ROOT_DIR/backups"
BACKUP="$ROOT_DIR/backups/ledger-$(date +%Y%m%d-%H%M%S).sql"
if [[ -n "$(compose ps -q db 2>/dev/null)" ]]; then
  ( umask 077; compose exec -T db pg_dump -U "$DB_USER" "$DB_NAME" > "$BACKUP" ) \
    || { rm -f "$BACKUP"; die "Backup failed - not updating." "Check: docker compose ps"; }
  ok "Saved $BACKUP"
else
  info "Database is not running - no backup needed."
fi

if [[ -n "$ZIP" ]]; then
  step "Copying files from $ZIP"
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  unzip -q "$ZIP" -d "$TMP"
  SRC="$(find "$TMP" -maxdepth 2 -name docker-compose.yml -printf '%h\n' | head -n1)"
  [[ -n "$SRC" ]] || die "That zip does not look like a ledger release."
  # .env is never part of a release, and is skipped explicitly as well.
  ( cd "$SRC" && tar --exclude=.env --exclude=./venv -cf - . ) | ( cd "$ROOT_DIR" && tar -xf - )
  chmod +x "$ROOT_DIR"/scripts/*.sh 2>/dev/null || true
  ok "Files updated (your .env was not touched)"
fi

step "Rebuilding and restarting"
compose pull db || warn "Could not pull a newer database image (continuing with the local one)."
compose up -d --build
ok "Updated. Check it with: docker compose logs -f bot"
