#!/usr/bin/env bash
# 05-publish.sh
# Build your public, read-only track record from the live database.
#
#   * Reads every pick from the database (no editing, read-only query).
#   * Re-checks the whole hash chain with verify.py.
#   * Writes ledger-out/: ledger.html, ledger.pdf, ledger.json, card.png, guide-1..5.png
#   * Tells you exactly what to post in Telegram.
#
# Usage:
#   bash scripts/05-publish.sh            # real data
#   bash scripts/05-publish.sh --demo     # sample data, clearly labelled, no Docker needed
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

DEMO=0
[[ "${1:-}" == "--demo" ]] && DEMO=1
OUT="$ROOT_DIR/ledger-out"
[[ $DEMO -eq 1 ]] && OUT="$ROOT_DIR/ledger-demo"

have python3 || die "python3 is required." "Install it: sudo apt-get install -y python3"

printf -v RULE '%*s' 56 ''; RULE="${RULE// /$S_RULE}"
printf '\n  %sPUBLISH YOUR LEDGER%s\n  %s%s%s\n' "$GREEN" "$RESET" "$DIM" "$RULE" "$RESET"

ARGS=(--out "$OUT")
if [[ $DEMO -eq 1 ]]; then
  warn "Demo mode: sample picks only. Never publish these as a real record."
  ARGS+=(--demo)
else
  need_env_file
  detect_docker
  step "Reading picks from the database"
  DB_USER="$(env_get DB_USER)"; DB_NAME="$(env_get DB_NAME)"
  mkdir -p "$OUT"
  RAW="$OUT/.export.json"
  compose exec -T db psql -U "${DB_USER:-ledger}" -d "${DB_NAME:-ledger}" -At -v ON_ERROR_STOP=1 -c "
    SELECT COALESCE(json_agg(json_build_object(
      'id', id, 'prev_hash', prev_hash, 'hash', commitment_hash, 'status', status,
      'committed_at', committed_at, 'kickoff_at', kickoff_at, 'revealed_at', revealed_at,
      'channel_message_id', channel_message_id, 'result', result, 'settled_at', settled_at,
      'payload', payload, 'salt', salt_hex) ORDER BY id), '[]'::json)
    FROM pick_public;" > "$RAW" \
    || die "Could not read the database." "Is it running?  bash scripts/03-start.sh"
  ok "Read $(python3 -c 'import json,sys;print(len(json.load(open(sys.argv[1]))))' "$RAW") picks"

  TITLE="$(env_get LEDGER_TITLE)"
  if [[ -z "$TITLE" ]]; then
    ask "Name shown on your ledger" "Tipster Track Record"
    TITLE="$REPLY"
    printf 'LEDGER_TITLE=%s\n' "$TITLE" >> "$ENV_FILE"
  fi
  ARGS+=(--input "$RAW" --title "$TITLE" --channel "$(env_get CHANNEL_ID)")
fi

step "Building the visuals"
set +e
python3 "$ROOT_DIR/viewer/render.py" "${ARGS[@]}"
RC=$?
set -e
rm -f "$OUT/.export.json"
[[ $RC -eq 0 ]] || die "The chain check found a problem (see above)." \
    "Open $OUT/ledger.html: the failing pick is marked red." \
    "Do not publish until you know why."

step "Independent check with verify.py"
python3 "$ROOT_DIR/verify.py" --chain "$OUT/ledger.json" | sed 's/^/    /'

[[ -f "$OUT/card.png" ]] || warn "No PNG/PDF made. Install Chromium for those:  sudo apt-get install -y chromium"

step "Done. Your files are in ${OUT#"$ROOT_DIR/"}/"
cat <<EOF

    ${BOLD}Post in Telegram${RESET}
      1. Send ${CYAN}card.png${RESET} to your channel, then pin it.
      2. Send ${CYAN}ledger.html${RESET} (or ${CYAN}ledger.pdf${RESET}) as a file. Followers open it on their phone.
      3. Optional: send ${CYAN}guide-1.png${RESET} to ${CYAN}guide-5.png${RESET} as one album, so followers learn to verify.

    ${BOLD}Keep it honest${RESET}
      - Re-run this script after each settled pick, then post the new card.
      - Never delete channel posts. The channel history is the proof.

EOF
