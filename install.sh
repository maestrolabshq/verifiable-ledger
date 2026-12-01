#!/usr/bin/env bash
# install.sh - One command to set everything up: runs steps 1-4 in order.
#
#   bash install.sh
#
# Each step can also be run on its own (see scripts/). Safe to re-run: finished
# steps are skipped or ask before changing anything.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
# shellcheck source=scripts/lib.sh
source scripts/lib.sh

printf '\n  %sVerifiable Telegram Betting Ledger%s  %s·  guided install%s\n' "$BOLD" "$RESET" "$DIM" "$RESET"
cat <<EOF

  This will:
    1. Install Docker (if missing)
    2. Ask for your bot token, channel and user id
    3. Start the bot and database
    4. Walk you through a first test pick

EOF
confirm "Ready to begin?" Y || { info "Cancelled."; exit 0; }

for s in 01-install-docker 02-configure 03-start 04-test; do
  bash "scripts/$s.sh" || die "Step '$s' did not finish." \
      "Fix the problem shown above, then run:  bash install.sh   (finished steps are skipped)"
done
step "All done"
ok "Your ledger is live. Stop it with: bash scripts/stop.sh"
