#!/usr/bin/env bash
# stop.sh - Stop the ledger. Your data is kept.
#
#   bash scripts/stop.sh          stop the containers (data kept; start again with 03-start.sh)
#   bash scripts/stop.sh --wipe   ALSO delete the database volume (asks you to type DELETE)
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

detect_docker
case "${1:-}" in
  "")
    step "Stopping the ledger"
    cmd "docker compose down"
    compose down
    ok "Stopped. Your data is safe. Start again with: bash scripts/03-start.sh"
    ;;
  --wipe)
    step "Delete ALL ledger data"
    warn "This permanently deletes the database, including every committed pick."
    warn "The public channel history remains, but you could not continue the chain."
    ask "Type DELETE to confirm"
    [[ "$REPLY" == "DELETE" ]] || die "Cancelled - nothing was deleted."
    compose down -v
    ok "Containers and database volume removed."
    ;;
  *) die "Unknown option: $1" "Usage: bash scripts/stop.sh [--wipe]" ;;
esac
