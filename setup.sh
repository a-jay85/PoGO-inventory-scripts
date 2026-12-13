#!/bin/bash
# One-step setup for a friend's Mac (SETUP.md). Safe to run again: it skips what's done and never writes over a file.
#
#   curl -fsSL https://raw.githubusercontent.com/a-jay85/PoGO-inventory-scripts/main/setup.sh | bash
#   bash ~/PoGO-inventory-scripts/setup.sh        the same, from a clone
#
# It installs Homebrew (it asks for the Mac password once), Python, Pillow, deno and adb, gets the scripts into
# ~/PoGO-inventory-scripts (POGO_DIR: somewhere else), then skills/shared/setup.py asks for your names and phone.
set -euo pipefail

REPO_URL="https://github.com/a-jay85/PoGO-inventory-scripts.git"
DIR="${POGO_DIR:-$HOME/PoGO-inventory-scripts}"
# answers come from the keyboard even when this script itself comes through a pipe (curl | bash)
if [ -t 0 ]; then TTY=/dev/stdin; elif [ -r /dev/tty ] && : 2>/dev/null </dev/tty; then TTY=/dev/tty; else TTY=/dev/stdin; fi

say() { printf '\n== %s\n' "$1"; }

[ "$(uname -s)" = Darwin ] || { echo "These scripts run on a Mac only (they read the screen with macOS's text reader)."; exit 1; }

say "Homebrew (installs the rest)"
if ! command -v brew >/dev/null; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
if ! command -v brew >/dev/null; then
  echo "Installing Homebrew. It asks for your Mac password, and installs Apple's build tools too (a few minutes)."
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" <"$TTY"
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do [ -x "$b" ] && eval "$("$b" shellenv)"; done
fi
command -v brew >/dev/null || { echo "Homebrew didn't install. Install it from https://brew.sh, then run this again."; exit 1; }
# new Terminal windows find Homebrew's python3 first (macOS's own is too old)
line="eval \"\$($(command -v brew) shellenv)\""
grep -qsF "$line" "$HOME/.zprofile" || { echo "$line" >>"$HOME/.zprofile"; echo "added Homebrew to ~/.zprofile"; }
echo "ok: $(brew --version | head -1)"

say "Python, Pillow, deno, adb"
for f in python pillow deno; do
  brew list --formula "$f" >/dev/null 2>&1 && echo "ok: $f" || brew install "$f"
done
brew list --cask android-platform-tools >/dev/null 2>&1 && echo "ok: adb" || brew install --cask android-platform-tools
PY="$(brew --prefix)/bin/python3"
"$PY" -c 'import PIL' || { echo "Pillow won't load in $PY. Try: brew reinstall pillow"; exit 1; }

say "The scripts"
here="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$here" ] && [ -f "$here/pogo.py" ] && [ -f "$here/skills/shared/setup.py" ]; then
  DIR="$here"  # run from a clone: use it
  echo "ok: $DIR"
elif [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only -q && echo "ok: $DIR (updated)"
else
  git clone -q "$REPO_URL" "$DIR" && echo "ok: $DIR"
fi

say "Your names and phone"
exec "$PY" "$DIR/skills/shared/setup.py" <"$TTY"
