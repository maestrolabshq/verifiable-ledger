#!/usr/bin/env bash
# 04-test.sh
# STEP 4 of 4 - Make your first test pick and verify it independently.
#
#   Part A: offline check of verify.py with a known sample (and a tampered one).
#   Part B: shows a ready-to-paste /pick command with a kickoff a few minutes away.
#   Part C: after the reveal appears in your channel, paste that message here
#           and verify.py proves the hash matches.
#
# Usage: bash scripts/04-test.sh
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

have python3 || die "python3 is required." "Install it: sudo apt-get install -y python3"
VERIFY="$ROOT_DIR/verify.py"
[[ -f "$VERIFY" ]] || die "verify.py not found in $ROOT_DIR."

GENESIS="0000000000000000000000000000000000000000000000000000000000000000"

phase 4 4 "Make and verify a first test pick"
step "Part A: offline verifier self-test"
info "A known sample must print VALID:"
cmd "python3 verify.py --payload '{\"a\":1}' --salt 00112233... --hash b3f8e082..."
if OUT="$(python3 "$VERIFY" --payload '{"a":1}' --salt 00112233445566778899aabbccddeeff \
      --prev "$GENESIS" --hash b3f8e082ba389484441233d1e9d9cac68b486e312a6166d8211df4ba3819d5f7)"; then
  ok "$(printf '%s' "$OUT" | tail -n1) - the verifier works"
else
  die "verify.py failed its own sample." "Re-extract the zip and try again."
fi
info "Now the same sample with one character changed must print MISMATCH:"
if python3 "$VERIFY" --payload '{"a":2}' --salt 00112233445566778899aabbccddeeff \
      --prev "$GENESIS" --hash b3f8e082ba389484441233d1e9d9cac68b486e312a6166d8211df4ba3819d5f7 \
      >/dev/null; then
  die "Tampered data was accepted - something is wrong."
else
  ok "MISMATCH detected - edited history is caught"
fi

step "Part B: make your first test pick in Telegram"
if have date && KICKOFF="$(date -u -d '+8 minutes' +%Y-%m-%dT%H:%M:00Z 2>/dev/null)"; then :; else
  KICKOFF="$(python3 -c 'import datetime as d;print((d.datetime.utcnow()+d.timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:00Z"))')"
fi
cat <<EOF

  1. Open a chat with your bot in Telegram (from the account in ADMIN_IDS).
  2. Send this message (it is a sample pick with a kickoff 8 minutes from now):

      ${CYAN}/pick "Test FC v Sample United" "Match Odds" "Test FC" 2.10 1 ${KICKOFF}${RESET}

  3. Your channel should immediately show a 🔒 "committed" post with a hash.
     The details stay sealed.
  4. After kickoff and the configured polling interval, the bot posts a
     🔓 "revealed" message with the payload and salt.

EOF
if ! confirm "Continue to Part C once the reveal has appeared?" Y; then
  info "No problem - run  bash scripts/04-test.sh  again any time."
  exit 0
fi

step "Part C: verify the reveal"
cat <<EOF
  Copy the whole 🔓 reveal message from your channel and paste it below.
  Then type END on a line by itself and press Enter.
EOF
LINES=()
finished=0
while IFS= read -r line; do
  if [[ "$line" == "END" ]]; then finished=1; break; fi
  LINES+=("$line")
done
[[ $finished -eq 1 ]] || die "Paste was not finished." "End the pasted message with END on its own line."
[[ ${#LINES[@]} -gt 0 ]] || die "Nothing was pasted." "Run this script again after copying the reveal message."

PARSED="$(printf '%s\n' "${LINES[@]}" | python3 -c '
import sys, re, json
t = sys.stdin.read()
salt = re.search(r"^[ \t]*Salt:[ \t]*([0-9a-fA-F]+)[ \t]*$", t, re.M)
payload = re.search(r"^[ \t]*Payload:[ \t]*", t, re.M)
if not salt or not payload:
    sys.exit(1)
try:
    value, _ = json.JSONDecoder().raw_decode(t[payload.end():].lstrip())
    bytes.fromhex(salt.group(1))
except ValueError:
    sys.exit(1)
if not isinstance(value, dict):
    sys.exit(1)
print(json.dumps({"payload": value, "salt": salt.group(1)}))
' 2>/dev/null)" || die "Could not find a valid JSON payload and hex salt in what you pasted." \
    "Paste the full reveal message that starts with 'Pick #N revealed'."

info "For this pick, get Prev hash from /verify <id> (or the previous channel commitment)."
ask "Previous hash (64 hex characters)"
PREV="$REPLY"
info "Get Hash from the original committed message in the public channel."
ask "Committed hash (64 hex characters)"
HASH="$REPLY"
[[ "$PREV" =~ ^[0-9a-f]{64}$ && "$HASH" =~ ^[0-9a-f]{64}$ ]] \
  || die "Hashes must each be 64 lowercase hexadecimal characters."

PAYLOAD="$(printf '%s' "$PARSED" | python3 -c 'import sys,json;print(json.dumps(json.load(sys.stdin)["payload"]))')"
SALT="$(printf '%s' "$PARSED" | python3 -c 'import sys,json;print(json.load(sys.stdin)["salt"])')"
if python3 "$VERIFY" --payload "$PAYLOAD" --salt "$SALT" --prev "$PREV" --hash "$HASH"; then
  echo
  ok "${GREEN}VALID${RESET} - the revealed pick matches the hash committed earlier."
  info "Anyone can repeat this check with verify.py; that is your proof."
else
  echo
  die "MISMATCH - the pasted text does not match its hash." \
      "Make sure you copied the exact message (no edits, nothing missing)."
fi
info "Done! Try /verify 1, /settle 1 win and /stats in the bot chat."
