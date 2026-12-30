#!/data/data/com.termux/files/usr/bin/bash
set -e
REPO_DIR="$HOME/ai-video-factory"
TOKEN_FILE="$HOME/.config/ai-video-factory/server.env"
if [ ! -s "$TOKEN_FILE" ]; then
  echo "Missing API token. Run termux/setup.sh first." >&2
  exit 1
fi
set -a
. "$TOKEN_FILE"
set +a
if [ "${#FACTORY_API_TOKEN}" -lt 32 ]; then
  echo "Invalid API token. Run termux/setup.sh again." >&2
  exit 1
fi
cd "$REPO_DIR"
termux-wake-lock || true
export FACTORY_HOST=0.0.0.0
exec python -m server.app
