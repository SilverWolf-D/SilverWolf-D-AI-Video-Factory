#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/ai-video-factory/server"
termux-wake-lock || true
export FACTORY_HOST=0.0.0.0
exec python app.py
