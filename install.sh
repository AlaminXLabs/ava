#!/bin/sh
# AVA installer by AlaminXLabs for Linux, macOS and Termux.
# Run it once. AVA then starts by itself after every restart of the computer or phone.
set -e
REPO="https://github.com/AlaminXLabs/ava.git"
DRY="${AVA_DRY_RUN:-}"
run() { echo "+ $*"; if [ -z "$DRY" ]; then "$@"; fi; }

echo "== AVA installer (AlaminXLabs) =="
PY=$(command -v python3 || command -v python || true)
if [ -z "$PY" ]; then
  echo "Python 3.8 or newer is needed."
  echo "Termux: pkg install python git | Ubuntu/Debian: sudo apt install python3 python3-venv python3-pip git | macOS: brew install python git"
  exit 1
fi
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' || { echo "Python 3.8 or newer is needed."; exit 1; }
command -v git >/dev/null 2>&1 || { echo "git is needed (Termux: pkg install git | Ubuntu/Debian: sudo apt install git)"; exit 1; }

if [ -n "$TERMUX_VERSION" ] || [ -d /data/data/com.termux ]; then
  run "$PY" -m pip install --upgrade "git+$REPO"
  AVA_PY="$PY"
else
  VENV="$HOME/.ava/venv"
  run mkdir -p "$HOME/.ava"
  run "$PY" -m venv "$VENV" || { echo "Could not make a virtual environment. Ubuntu/Debian: sudo apt install python3-venv"; exit 1; }
  run "$VENV/bin/python" -m pip install --upgrade pip
  run "$VENV/bin/python" -m pip install --upgrade "git+$REPO"
  AVA_PY="$VENV/bin/python"
  run mkdir -p "$HOME/.local/bin"
  for cmd in ava ava-run ava-doctor ava-cron ava-model ava-keys ava-memory ava-evolve ava-skills ava-tools ava-discord ava-autostart ava-update; do
    if [ -f "$VENV/bin/$cmd" ]; then
      run ln -sf "$VENV/bin/$cmd" "$HOME/.local/bin/$cmd"
    fi
  done
fi

run "$AVA_PY" -m ava.autostart enable
echo
echo "Installed. One last step, only once:   ava setup"
echo "If the command 'ava' is not found, add this line to your shell profile and reopen the terminal:"
echo '  export PATH="$HOME/.local/bin:$PATH"'
