#!/bin/sh
# AVA installer: Termux, Debian/Ubuntu, macOS (Homebrew)
set -e

REPO_URL="https://github.com/AlaminXLabs/ava.git"
DIR="$HOME/ava"

echo "== AVA installer =="

if [ -n "$TERMUX_VERSION" ] || [ -d /data/data/com.termux ]; then
  pkg update -y
  pkg install -y python git
elif command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y python3 git
elif command -v brew >/dev/null 2>&1; then
  brew install python git
else
  echo "Unknown system. Install python3 and git yourself, then run this again."
fi

if ! command -v python3 >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
  echo "python3 and git are required."
  exit 1
fi

if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only
else
  git clone "$REPO_URL" "$DIR"
fi

BIN_DIR="${PREFIX:-$HOME/.local}/bin"
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/ava" <<LAUNCH
#!/bin/sh
export PYTHONPATH="$DIR:\$PYTHONPATH"
exec python3 -m ava "\$@"
LAUNCH
chmod +x "$BIN_DIR/ava"

echo "Installed. Next: ava setup"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "Add to PATH: export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
