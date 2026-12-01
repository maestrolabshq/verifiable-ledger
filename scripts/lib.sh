#!/usr/bin/env bash
# lib.sh - shared helpers for the Verifiable Ledger setup scripts.
# Not meant to be run directly; the numbered scripts "source" it.

# Folder that contains docker-compose.yml (the parent of scripts/).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env"

# Colours only when writing to a terminal and NO_COLOR is not set (https://no-color.org).
if [[ -t 1 && -z "${NO_COLOR:-}" && "${TERM:-dumb}" != "dumb" ]]; then
  RED=$'\033[31m'; GREEN=$'\033[38;5;220m'; YELLOW=$'\033[38;5;208m'; BLUE=$'\033[38;5;214m'
  CYAN=$'\033[38;5;221m'; BOLD=$'\033[1m'; DIM=$'\033[2m'; RESET=$'\033[0m'
else
  RED=""; GREEN=""; YELLOW=""; BLUE=""; CYAN=""; BOLD=""; DIM=""; RESET=""
fi

# Fancy symbols only on UTF-8 terminals; plain ASCII otherwise.
case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
  *[Uu][Tt][Ff]-8*|*[Uu][Tt][Ff]8*) S_OK="✔"; S_ERR="✘"; S_WARN="!"; S_STEP="▸"; S_ARROW="→"; S_RULE="─" ;;
  *)                                 S_OK="OK"; S_ERR="X";  S_WARN="!"; S_STEP=">"; S_ARROW="->"; S_RULE="-" ;;
esac

# phase N TOTAL "Title"  - big header for one of the numbered scripts
phase() {
  local rule; printf -v rule '%*s' 56 ''; rule="${rule// /$S_RULE}"
  printf '\n  %sSTEP %s OF %s%s  %s%s%s\n  %s%s%s\n' "$GREEN" "$1" "$2" "$RESET" "$BOLD" "$3" "$RESET" "$DIM" "$rule" "$RESET"
}
step()  { printf '\n  %s%s%s %s%s%s\n' "$BLUE" "$S_STEP" "$RESET" "$BOLD" "$*" "$RESET"; }
info()  { printf '    %s\n' "$*"; }
ok()    { printf '    %s%s%s %s\n' "$GREEN" "$S_OK" "$RESET" "$*"; }
warn()  { printf '    %s%s%s %s\n' "$YELLOW" "$S_WARN" "$RESET" "$*" >&2; }
err()   { printf '    %s%s Error:%s %s\n' "$RED" "$S_ERR" "$RESET" "$*" >&2; }
cmd()   { printf '      %s$ %s%s\n' "$CYAN" "$*" "$RESET"; }
die()   { err "$1"; shift; for hint in "$@"; do printf '      %s%s %s%s\n' "$DIM" "$S_ARROW" "$hint" "$RESET" >&2; done; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }

# ask "Question" [default]  -> answer in $REPLY (empty input returns the default)
ask() {
  local prompt="$1" default="${2:-}" suffix=""
  [[ -n "$default" ]] && suffix=" [$default]"
  read -r -p "    ${CYAN}?${RESET} ${prompt}${suffix}: " REPLY || REPLY=""
  [[ -z "$REPLY" ]] && REPLY="$default"
  return 0
}

# confirm "Question" [Y|N]  -> returns 0 for yes
confirm() {
  local default="${2:-Y}" hint="[Y/n]"
  [[ "$default" == "N" ]] && hint="[y/N]"
  local ans
  read -r -p "    ${CYAN}?${RESET} $1 $hint: " ans || ans=""
  ans="${ans:-$default}"
  [[ "$ans" =~ ^[Yy] ]]
}

# Read one KEY from .env without executing it. Prints the value (may be empty).
env_get() {
  [[ -f "$ENV_FILE" ]] || return 0
  grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2- || true
}

# Pick a working docker command: plain "docker", or "sudo docker" right after a
# fresh install when your user is not yet in the docker group.
DOCKER=()
detect_docker() {
  have docker || die "Docker is not installed." "Run: bash scripts/01-install-docker.sh"
  if docker info >/dev/null 2>&1; then
    DOCKER=(docker)
  elif have sudo && sudo docker info >/dev/null 2>&1; then
    DOCKER=(sudo docker)
  else
    die "Docker is installed but not running or not reachable." \
        "Start it:  sudo systemctl start docker" \
        "Then log out and back in (or run: newgrp docker) if you were just added to the docker group."
  fi
  "${DOCKER[@]}" compose version >/dev/null 2>&1 \
    || die "The Docker Compose plugin is missing." "Run: bash scripts/01-install-docker.sh"
}

# compose <args>  - run docker compose inside the project folder
compose() { (cd "$ROOT_DIR" && "${DOCKER[@]}" compose "$@"); }

need_env_file() {
  [[ -f "$ENV_FILE" ]] || die "No .env file found in $ROOT_DIR." "Run: bash scripts/02-configure.sh"
}
