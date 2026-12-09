#!/data/data/com.termux/files/usr/bin/bash
set -e
pkg update -y
pkg install -y python ffmpeg git termux-api
python -m pip install --upgrade pip
mkdir -p "$HOME/ai-video-factory"
echo "Copy the project server/ and config.json into ~/ai-video-factory, then:"
echo "cd ~/ai-video-factory/server && pip install -r requirements.txt"
echo "FACTORY_HOST=0.0.0.0 python app.py"
echo "Install Termux:Boot, disable battery optimization for Termux, and use termux-wake-lock."
