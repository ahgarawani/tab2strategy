#!/bin/sh
# Prepare a Linux or macOS machine for the project, then set the project up.
#
#   1. installs the system tools: git, Python 3.10 or newer, the GitHub CLI
#   2. checks Docker (installing it is left to you: it needs a restart or a sign-in)
#   3. gets the code, unless this script already runs from a copy of it
#   4. runs ./init, which installs the Python packages, writes .env, starts the
#      warehouse and runs the tests
#
# Safe to run again: whatever is already in place is kept. On Windows, run
# bootstrap/windows.ps1 instead; it runs this script inside Ubuntu.
set -u

REPO_URL="https://github.com/ahgarawani/stc-tableau-strategy-migration.git"
FOLDER="$HOME/projects"
CHECK=0
ASK=1
INIT_ARGS=""

usage() {
  cat <<TEXT
Usage: sh bootstrap/linux-macos.sh [--check] [--yes] [--dir FOLDER] [--repo URL] [-- ./init OPTIONS]

  --check       report what is missing and change nothing
  --yes         install without asking (sudo may still ask for your password)
  --dir FOLDER  where to put the code when this script runs on its own
                (default: ~/projects)
  --repo URL    the repository to clone (default: $REPO_URL)
  -- OPTIONS    passed to ./init, for example: -- --live

Examples:
  sh bootstrap/linux-macos.sh                 from a copy of the project
  sh linux-macos.sh --dir ~/work              on its own: clones into ~/work
TEXT
}

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --yes|-y) ASK=0 ;;
    --dir) shift; FOLDER="${1:?--dir needs a folder}" ;;
    --repo) shift; REPO_URL="${1:?--repo needs a URL}" ;;
    --) shift; INIT_ARGS="$*"; break ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

if [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
  BOLD=$(printf '\033[1m'); GREEN=$(printf '\033[32m'); YELLOW=$(printf '\033[33m')
  RED=$(printf '\033[31m'); RESET=$(printf '\033[0m')
else
  BOLD=""; GREEN=""; YELLOW=""; RED=""; RESET=""
fi
step() { printf '\n%s%s%s\n' "$BOLD" "$1" "$RESET"; }
ok() { printf '  %sOK%s    %s\n' "$GREEN" "$RESET" "$1"; }
note() { printf '  %sNOTE%s  %s\n' "$YELLOW" "$RESET" "$1"; }
missing() { printf '  %sNEEDS%s %s\n' "$RED" "$RESET" "$1"; }
stop() { printf '\n%sStopped.%s %s\n' "$RED" "$RESET" "$1" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }
confirm() {
  [ "$ASK" -eq 0 ] && return 0
  [ -t 0 ] || return 0
  printf '%s [Y/n] ' "$1"
  read -r answer || return 1
  case "$answer" in [nN]*) return 1 ;; *) return 0 ;; esac
}
python_ok() {
  have python3 && python3 -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}

# ---------------------------------------------------------------------------------------
step "1. System tools"
OS=$(uname -s)
PACKAGES=""
case "$OS" in
  Linux)
    if grep -qi microsoft /proc/version 2>/dev/null; then ok "Linux (WSL)"; else ok "Linux"; fi
    if have apt-get; then MANAGER=apt
    elif have dnf; then MANAGER=dnf
    else MANAGER=""; note "No apt-get or dnf: install git, python3 (3.10+) with venv and pip yourself."
    fi ;;
  Darwin)
    ok "macOS $(sw_vers -productVersion 2>/dev/null)"
    MANAGER=brew
    if ! have brew; then
      for prefix in /opt/homebrew /usr/local; do
        [ -x "$prefix/bin/brew" ] && eval "$("$prefix/bin/brew" shellenv)" && break
      done
    fi
    if ! have brew; then
      missing "Homebrew, which installs the other tools"
      stop "Install Homebrew from https://brew.sh, open a new terminal, then run this script again."
    fi ;;
  *) stop "This script is for Linux and macOS. On Windows, run bootstrap/windows.ps1 in PowerShell." ;;
esac

if have git; then ok "git"; else missing "git"; PACKAGES="$PACKAGES git"; fi
if python_ok; then ok "$(python3 --version 2>&1)"; else
  if have python3; then missing "Python 3.10 or newer with venv (found $(python3 --version 2>&1))"
  else missing "Python 3.10 or newer"; fi
  case "$MANAGER" in
    apt) PACKAGES="$PACKAGES python3 python3-venv python3-pip" ;;
    dnf) PACKAGES="$PACKAGES python3 python3-pip" ;;
    brew) PACKAGES="$PACKAGES python@3.12" ;;
  esac
fi
if have gh; then ok "GitHub CLI"; else note "GitHub CLI (gh) not installed: it signs you in to GitHub to get the code."; PACKAGES="$PACKAGES gh"; fi

if [ -n "$PACKAGES" ]; then
  if [ "$CHECK" -eq 1 ]; then
    note "Would install:$PACKAGES"
  elif [ -z "$MANAGER" ]; then
    stop "Install$PACKAGES, then run this script again."
  elif confirm "Install$PACKAGES now?"; then
    # shellcheck disable=SC2086  # the package list splits into words on purpose
    case "$MANAGER" in
      apt) sudo apt-get update -qq && sudo apt-get install -y $PACKAGES ;;
      dnf) sudo dnf install -y $PACKAGES ;;
      brew) brew install $PACKAGES ;;
    esac || stop "Installing$PACKAGES failed; see the messages above."
    hash -r 2>/dev/null || true
    python_ok || stop "Python 3.10 or newer is still not the python3 on your PATH. Open a new terminal and run this script again."
    ok "Installed:$PACKAGES"
  else
    stop "Install$PACKAGES, then run this script again."
  fi
fi

# ---------------------------------------------------------------------------------------
step "2. Docker (runs the local warehouse)"
if ! have docker; then
  missing "Docker"
  case "$OS" in
    Darwin) note "Install Docker Desktop: brew install --cask docker, then open it once." ;;
    *) if grep -qi microsoft /proc/version 2>/dev/null; then
         note "Install Docker Desktop on Windows and turn on WSL integration for this distribution."
       else
         note "Install Docker Engine (https://docs.docker.com/engine/install/), then:"
         note "sudo usermod -aG docker \$USER, and sign out and in again."
       fi ;;
  esac
  note "Setup carries on; the warehouse step is skipped until Docker works."
elif ! docker info >/dev/null 2>&1; then
  missing "Docker is installed but not running, or you lack permission (docs/troubleshooting.md)."
  note "Start Docker (Docker Desktop on macOS and Windows), then run this script again."
else
  ok "Docker $(docker version --format '{{.Server.Version}}' 2>/dev/null)"
  docker compose version >/dev/null 2>&1 || note "'docker compose' is missing; update Docker."
fi

# ---------------------------------------------------------------------------------------
step "3. The code"
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)
if [ -n "$HERE" ] && [ -f "$HERE/../init" ] && [ -f "$HERE/../migrate" ]; then
  PROJECT=$(CDPATH= cd -- "$HERE/.." && pwd)
  ok "Using this copy: $PROJECT"
else
  NAME=$(basename "$REPO_URL" .git)
  PROJECT="$FOLDER/$NAME"
  if [ -f "$PROJECT/init" ]; then
    ok "Already cloned: $PROJECT"
  elif [ "$CHECK" -eq 1 ]; then
    note "Would clone $REPO_URL into $PROJECT"
  else
    case "$PROJECT" in
      /mnt/[a-z]/*) stop "Clone inside Linux's own file system, not on the Windows drive ($PROJECT)." ;;
    esac
    if have gh && ! gh auth status >/dev/null 2>&1; then
      note "The repository is private: sign in to GitHub first."
      gh auth login --git-protocol https --web || stop "GitHub sign-in did not finish."
      gh auth setup-git >/dev/null 2>&1 || true
    fi
    mkdir -p "$FOLDER" || stop "Cannot create $FOLDER."
    git clone "$REPO_URL" "$PROJECT" || stop "Cloning failed. Ask the project owner to add your GitHub account, then try again."
    ok "Cloned into $PROJECT"
  fi
fi

# ---------------------------------------------------------------------------------------
step "4. Project setup (./init)"
if [ "$CHECK" -eq 1 ]; then
  note "Would run: ./init $INIT_ARGS"
  printf '\nNothing was changed (--check).\n'
  exit 0
fi
if [ -n "$(git -C "$PROJECT" config --get user.email 2>/dev/null)" ]; then :; else
  note "git does not know your name yet. Before your first commit, run:"
  note "git config --global user.name \"Your Name\"; git config --global user.email you@example.com"
fi
cd "$PROJECT" || stop "Cannot open $PROJECT."
# shellcheck disable=SC2086
exec ./init $INIT_ARGS
