#!/data/data/com.termux/files/usr/bin/bash
set -e
pkg update -y
pkg install -y python ffmpeg git termux-api
python -m pip install --upgrade pip
REPO_DIR="$HOME/ai-video-factory"
if [ ! -d "$REPO_DIR/.git" ]; then
  git clone https://github.com/SilverWolf-D/SilverWolf-D-AI-Video-Factory.git "$REPO_DIR"
else
  git -C "$REPO_DIR" pull --ff-only
fi
python -m pip install -r "$REPO_DIR/server/requirements.txt"
CONFIG_DIR="$HOME/.config/ai-video-factory"
mkdir -p "$CONFIG_DIR"
TOKEN_FILE="$CONFIG_DIR/server.env"
if [ ! -s "$TOKEN_FILE" ]; then
  TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
  printf 'FACTORY_API_TOKEN=%s\n' "$TOKEN" > "$TOKEN_FILE"
  chmod 600 "$TOKEN_FILE"
fi
echo
echo "Termux server setup complete."
echo "Your private phone-server API token (enter this in the Android companion app):"
sed -n 's/^FACTORY_API_TOKEN=//p' "$TOKEN_FILE"
echo
echo "Start with: bash $REPO_DIR/termux/start-server.sh"
echo "Install Termux:Boot, disable battery optimization for Termux, and use termux-wake-lock."
echo "Keep this server on a trusted LAN. Do not port-forward it to the public internet."
