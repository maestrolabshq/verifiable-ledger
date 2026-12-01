#!/usr/bin/env bash
# 01-install-docker.sh
# STEP 1 of 4 - Install Docker Engine + the Compose plugin (Debian / Ubuntu / Kali).
#
#   * Skips everything if Docker and "docker compose" already work.
#   * Uses Docker's official apt repository.
#   * Safe to run again at any time.
#
# Usage:   bash scripts/01-install-docker.sh
# Testing: DRY_RUN=1 bash scripts/01-install-docker.sh   (prints actions, changes nothing)
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

DRY_RUN="${DRY_RUN:-0}"
run() {
  if [[ "$DRY_RUN" == "1" ]]; then cmd "(dry-run) $*"; else cmd "$*"; "$@"; fi
}

phase 1 4 "Checking Docker"

if have docker && docker compose version >/dev/null 2>&1; then
  ok "Docker is already installed ($(docker --version | sed -E 's/^Docker version ([^,]*),.*/\1/'))"
  ok "Compose plugin is already installed: $(docker compose version --short 2>/dev/null || echo present)"
  info "Nothing to do. Next: bash scripts/02-configure.sh"
  exit 0
fi
if have sudo && have docker && sudo -n docker compose version >/dev/null 2>&1; then
  ok "Docker and Compose are installed (reachable with sudo)."
  info "Nothing to do. Next: bash scripts/02-configure.sh"
  exit 0
fi

# --- Detect the operating system -------------------------------------------
OS_RELEASE="${OS_RELEASE_FILE:-/etc/os-release}"
[[ -r "$OS_RELEASE" ]] || die "Cannot read $OS_RELEASE - unsupported system."
# shellcheck disable=SC1090
. "$OS_RELEASE"
ID_ALL=" ${ID:-} ${ID_LIKE:-} "

case "$ID_ALL" in
  *" ubuntu "*) REPO_OS="ubuntu"; CODENAME="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}" ;;
  *" debian "*|*" kali "*) REPO_OS="debian"
      # Kali (rolling) has no Docker repo of its own: use the Debian stable one.
      if [[ "${ID:-}" == "debian" && -n "${VERSION_CODENAME:-}" ]]; then CODENAME="$VERSION_CODENAME"
      else CODENAME="bookworm"; fi ;;
  *) die "Unsupported system: ${PRETTY_NAME:-unknown}." \
         "This script supports Debian, Ubuntu and Kali." \
         "Other systems: follow https://docs.docker.com/engine/install/" ;;
esac
[[ -n "$CODENAME" ]] || die "Could not work out your release codename."
info "Detected: ${PRETTY_NAME:-$ID} -> using the Docker '$REPO_OS' repository ($CODENAME)"

# --- Need root for apt ------------------------------------------------------
SUDO=""
if [[ "$(id -u)" -ne 0 ]]; then
  have sudo || die "You are not root and sudo is not installed." "Run this script as root."
  SUDO="sudo"
  info "You will be asked for your password by sudo."
fi
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"

step "Installing prerequisites"
run $SUDO apt-get update -y
run $SUDO apt-get install -y ca-certificates curl gnupg

step "Adding Docker's official apt repository"
run $SUDO install -m 0755 -d /etc/apt/keyrings
if [[ "$DRY_RUN" == "1" ]]; then
  cmd "(dry-run) curl -fsSL https://download.docker.com/linux/$REPO_OS/gpg | gpg --dearmor -> /etc/apt/keyrings/docker.gpg"
else
  curl -fsSL "https://download.docker.com/linux/$REPO_OS/gpg" \
    | $SUDO gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg \
    || die "Could not download Docker's signing key." "Check your internet connection and try again."
  $SUDO chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$ARCH signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/$REPO_OS $CODENAME stable" \
    | $SUDO tee /etc/apt/sources.list.d/docker.list >/dev/null
  ok "Repository added"
fi

step "Installing Docker Engine and the Compose plugin"
run $SUDO apt-get update -y
run $SUDO apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

step "Starting Docker"
if have systemctl; then run $SUDO systemctl enable --now docker; fi

if [[ -n "${SUDO_USER:-${USER:-}}" && "$(id -u)" -ne 0 ]]; then
  if ! id -nG | tr ' ' '\n' | grep -qx docker; then
    step "Letting your user run Docker without sudo"
    run $SUDO usermod -aG docker "$USER"
    warn "Log out and back in (or run: newgrp docker) for this to take effect."
    info "The next scripts fall back to sudo automatically, so you can carry on."
  fi
fi

if [[ "$DRY_RUN" == "1" ]]; then
  ok "Dry run finished - nothing was changed."
else
  ${SUDO:+$SUDO} docker --version >/dev/null 2>&1 || die "Docker did not install correctly."
  ok "Docker installed: $($SUDO docker --version)"
  ok "Compose: $($SUDO docker compose version --short 2>/dev/null || echo present)"
fi
info "Next: bash scripts/02-configure.sh"
