# AI Video Factory

A separate free-first project for automated short-form video research, production, scheduling, and analytics, with Windows and Android companion interfaces.

## Project layout
- `server/`: Python API, RSS research, optional local Ollama script generation, FFmpeg/Pillow vertical video rendering, SQLite job history.
- `android/`: Android companion APK source. Connects to the home server over local Wi-Fi.
- `termux/`: scripts to run the lightweight API server on a spare Android phone.
- `.github/workflows/android-apk.yml`: builds a debug APK and uploads it as a GitHub Actions artifact.

## Current MVP status
Implemented:
- RSS topic discovery baseline (not a proprietary social trend feed).
- Optional local Ollama script generation with a fallback script.
- Original typography-card video renderer using FFmpeg + Pillow.
- SQLite job history and dashboard API.
- Browser dashboard and Android WebView companion.
- GitHub Actions APK build workflow.

Not yet implemented / deliberately disabled:
- Public YouTube publishing adapter and OAuth onboarding.
- TikTok direct-publishing adapter and OAuth onboarding.
- Real platform analytics ingestion.
- Windows installer/EXE packaging.
- Fully autonomous scheduler worker (job queue is the first milestone).

Publishing is fail-closed in this MVP. No account is posted to until official platform OAuth, permissions, review, and account settings are configured. Do not try to bypass platform requirements.

## Windows setup
1. Install Python 3.10+ and FFmpeg; ensure `ffmpeg` is on PATH.
2. Optionally install Ollama and pull a small model: `ollama pull qwen2.5:3b`.
3. In `server/`, create a virtual environment and install requirements:
   `python -m venv .venv`, activate it, then `pip install -r requirements.txt`.
4. Start the server from `server/`: `python app.py`.
5. Open `http://127.0.0.1:8765`.

## Spare Android phone server
1. Install Termux and Termux:Boot from F-Droid.
2. Copy `server/`, `config.json`, and the Termux scripts into `~/ai-video-factory/`.
3. Install requirements in `server/`: `pip install -r requirements.txt`.
4. Start with `bash termux/start-server.sh` (adjust paths to your chosen project location).
5. Set Termux battery usage to Unrestricted; keep the phone ventilated. Android/OEM battery policies may still stop background services.
6. Find the phone's LAN IP and enter it in the Android companion app. Do not expose port 8765 directly to the public internet; add authentication and TLS before remote access.

The phone is intended for lightweight research, API and queue work. Use the Victus or another machine for heavier rendering. Exact capability depends on phone model, RAM, Android version, storage and thermal condition.

## Build APK
Open GitHub Actions, choose **Build Android APK**, and run the workflow. Download the `ai-video-factory-debug-apk` artifact from the completed workflow run. This is a debug APK, not a Play Store release.

## Free-first policy
No mandatory paid AI service or per-video subscription. Internet, power, storage, platform developer approval, and optional hardware are still needed. Local AI uses your own hardware. This project does not promise viral results.
