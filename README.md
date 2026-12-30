# AI Video Factory

A local-first Windows application for researching multiple niches, producing vertical short videos, scheduling three daily production slots, publishing through official APIs, and collecting performance metrics. The Android project is a companion dashboard; a spare Android phone can run the lightweight API while the Victus/PC handles rendering.

## Features

- **Research:** aggregates configurable RSS feeds across science, technology, history, psychology, business, nature, space and engineering; deduplicates stories and scores freshness.
- **AI:** optional local Ollama model writes scripts and chooses among fact cards, myth-vs-fact, numbered list, mini-story, quiz and explainer formats. If Ollama is unavailable, an offline script and format fallback is used.
- **Video:** renders original 9:16 1080x1920 MP4 videos with Pillow and the FFmpeg binary supplied by imageio-ffmpeg. Optional local Piper adds narration. Without Piper, videos are text-led and silent.
- **Scheduling:** three default local-time production slots: 09:00, 14:00 and 19:00. Change them in the dashboard.
- **Publishing:** YouTube Data API OAuth upload and TikTok Content Posting API Direct Post adapter.
- **Analytics:** stores available views, likes, comments and shares in a local SQLite database.
- **Windows:** Tkinter desktop launcher and GitHub Actions Windows build.
- **Android:** companion WebView dashboard; it is not a full on-device video editor.

**Honest limitations:** the trend source is RSS, not private TikTok trend scraping. The renderer makes text-led motion-card videos, not synthetic cinematic footage. Ollama and Piper are optional local tools; no paid AI subscription is required. Platform developer credentials and approvals are still required for publishing.

## Windows app

Download the **AI-Video-Factory-Windows** artifact from the latest successful [GitHub Actions run](https://github.com/SilverWolf-D/SilverWolf-D-AI-Video-Factory/actions), extract it, and run `AI-Video-Factory.exe`. The app stores settings, database, OAuth tokens and videos under `%LOCALAPPDATA%\AI Video Factory`.

Build from source:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python desktop.py
```

## Local AI and voice

- Install [Ollama](https://ollama.com/) and run `ollama pull qwen2.5:3b`. This small model is a reasonable starting point on a 12 GB RAM computer.
- For offline narration, install [Piper](https://github.com/rhasspy/piper), download a voice model, and set `piper_executable` and `piper_model` in `%LOCALAPPDATA%\AI Video Factory\config.json`.
- No cloud AI subscription or paid stock-footage library is needed.

## YouTube Shorts publishing

1. Create a Google Cloud project, enable YouTube Data API v3 and create an OAuth **Desktop app** client.
2. Save its JSON file as `youtube-client.json` in `%LOCALAPPDATA%\AI Video Factory`.
3. Enable YouTube in the dashboard. The first upload opens Google's OAuth consent flow; the token is stored locally.
4. Test one upload and check its privacy before enabling unattended publishing.

Uploads use YouTube Data API `videos.insert`. Google developer credentials and API quota are outside this repository.

## TikTok publishing

1. Register an app in TikTok for Developers, add Content Posting API and request approval for `video.publish`.
2. Complete TikTok's app audit to enable public visibility. Unaudited clients are restricted to private posts.
3. Obtain an authorized user access token with `video.publish` and set `TIKTOK_ACCESS_TOKEN` in the Windows user environment.
4. Enable TikTok in the dashboard and select a privacy level allowed by the creator account.

The adapter queries creator privacy options before upload. Never commit tokens or OAuth files. Restart the app after changing environment variables. TikTok approval is controlled by TikTok, not by this project.

## Unattended mode

1. Connect and authorize at least one platform.
2. Test a manual publish and verify the resulting post.
3. Enable **Automatically publish generated videos** and the platform toggles.
4. Keep the Windows PC/server awake at the three configured schedule times.

If no platform is enabled and authorized, generated videos remain local; the app does not claim that a post succeeded.

## Analytics and privacy

The scheduler refreshes analytics twice per day. Changing publishing times or timezone in the dashboard now reloads the running schedule. YouTube uses Data API statistics. TikTok metrics require the appropriate user scope and a valid token. All job history and analytics are stored in local SQLite. Keep `youtube-client.json`, OAuth token files, API tokens and `.env` out of Git.

## Spare Android phone (authenticated LAN mode)

The Android app is a WebView dashboard; the phone can run the lightweight Python API while the Victus/PC handles rendering. The Termux setup now clones the complete repository, installs the server dependencies, and creates a random API token:

```bash
pkg update && pkg install git
git clone https://github.com/SilverWolf-D/SilverWolf-D-AI-Video-Factory.git ai-video-factory
cd ai-video-factory
bash termux/setup.sh
bash termux/start-server.sh
```

Copy the token printed by setup into the Android companion app together with the phone's LAN URL (for example `http://192.168.1.20:8765`). The API refuses non-loopback binding unless `FACTORY_API_TOKEN` is set to at least 32 characters. Keep the phone and PC on a trusted local network; this lightweight setup uses HTTP, so do not port-forward it or expose it to the public internet. For access outside your home network, use a properly configured VPN rather than a public port.

Disable battery optimization for Termux, keep the phone powered and ventilated, and remember that Android/OEM policies may still stop background work. The phone is suitable for the API, scheduler and research; it is not the recommended video-rendering device.

## CI artifacts

Every push to `main` runs Python tests, packages the Windows app on a Windows runner, and builds the Android debug APK. Download artifacts from the completed workflow run. The APK is for direct testing, not Play Store distribution. The EXE is unsigned, so Windows SmartScreen may show an unknown-publisher warning.
