# AI Video Factory

A local-first Windows application for researching multiple niches, producing vertical short videos, scheduling three daily production slots, publishing through official APIs, and collecting performance metrics. The Android project is a companion dashboard; a spare Android phone can run the lightweight API while the Victus/PC handles rendering.

## Features

- **Research:** combines configurable RSS research with optional YouTube Data API discovery by niche and country. Platform candidates carry source and market labels and receive a transparent 0-100 opportunity score using freshness, available view velocity, engagement, niche context and source type.
- **AI:** optional local Ollama model writes scripts and chooses among fact cards, myth-vs-fact, numbered list, mini-story, quiz and explainer formats. If Ollama is unavailable, an offline script and format fallback is used.
- **Video:** renders original 9:16 1080x1920 MP4 videos with distinct visual treatments for fact cards, myth-vs-fact, numbered lists, mini-stories, quizzes and explainers. Optional local Piper adds narration. Without Piper, videos are text-led and silent. Scripts receive the RSS story summary and source URL as constrained research notes; this is not independent fact-checking.
- **Scheduling:** three default local-time production slots: 09:00, 14:00 and 19:00. Change them in the dashboard.
- **Publishing:** YouTube Data API OAuth upload and TikTok Content Posting API Direct Post adapter.
- **Analytics:** stores available views, likes, comments and shares in a local SQLite database. Generated MP4 files can be downloaded from the dashboard.
- **Windows:** Tkinter desktop launcher and GitHub Actions Windows build.
- **Android:** companion WebView dashboard; it is not a full on-device video editor.

**Honest limitations:** YouTube discovery requires your own Data API key and quota; it samples recent niche videos and does not reproduce private YouTube Studio audience Trends data. TikTok trends are imported from the public Creative Center after review; the app does not scrape TikTok or assume Research API access. The renderer makes text-led motion-card videos, not synthetic cinematic footage. Ollama and Piper are optional local tools; no paid AI subscription is required. Platform developer credentials and approvals are still required for publishing.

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

## Platform trend discovery

The app keeps RSS research available without credentials. For optional YouTube discovery, enable YouTube Data API v3 in your Google Cloud project, create a restricted API key, then set it in the Windows user environment (never commit it):

```powershell
[Environment]::SetEnvironmentVariable("YOUTUBE_API_KEY", "YOUR_KEY", "User")
```

Restart the app, then request a scan of selected markets (ISO country codes):

```powershell
$body = @{ markets = @("DE", "US", "GB") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8765/api/trends/refresh" -ContentType "application/json" -Body $body
```

The current discovery pass samples up to three configured niches per market, finds recent videos, and enriches them with public view/like/comment counts. It is intentionally quota-bounded and is not equivalent to YouTube Studio's private audience-specific Trends tab or content-gap data. The score is a prioritisation heuristic, not a prediction of views.

For TikTok, open the [TikTok Creative Center Trends page](https://ads.tiktok.com/creative/creativeCenter/trends?region=DE), review the market and time range, and import the hashtag rows you want the factory to consider. Example local API payload:

```json
{
  "market": "DE",
  "items": [
    {"hashtag": "engineering", "posts": 1200, "views": 90000, "niche": "engineering"}
  ]
}
```

Send it to `POST /api/trends/import` as JSON. Imports are labelled as Creative Center data and retain their market; they are not silently represented as an official TikTok API feed. View candidates at `GET /api/trends`. All endpoints use the same local/remote API security rules as the rest of the dashboard.

## Unattended mode

1. Connect and authorize at least one platform.
2. Test a manual publish and verify the resulting post.
3. Enable **Automatically publish generated videos** and the platform toggles.
4. Keep the Windows PC/server awake at the three configured schedule times.

If no platform is enabled and authorized, generated videos remain local and can be downloaded from the dashboard; the app does not claim that a post succeeded. If one platform succeeds and another fails, the successful post is preserved and the dashboard offers a retry for the failed platform without uploading the successful post again.

## Analytics and privacy

### Safe publishing gate

New installs and upgraded existing installs start with automatic publishing disabled and test mode enabled. YouTube test uploads are forced to **private**; TikTok test uploads are forced to **SELF_ONLY**. The first upload on each platform must be opened and reviewed manually. In the dashboard's Safe publishing verification section, confirm each reviewed test. Only after every enabled platform is verified can you explicitly approve unattended publishing. That approval disables test mode and unlocks the configured privacy settings; it does not automatically make content public. Keep YouTube privacy at private/unlisted and TikTok at SELF_ONLY until you deliberately change those settings after reviewing the workflow.

The app preserves successful platform uploads on retries. It also writes an in-flight marker before contacting a platform. If the process crashes or the response is ambiguous, the app blocks another upload for that platform until you check the destination account. In the job card, use **Record existing post** and enter its video ID if it was posted, or **Confirm no post — allow retry** only after you have checked and confirmed it is absent. This fail-closed behavior avoids blindly duplicating a post.

The scheduler refreshes analytics twice per day. Changing publishing times or timezone in the dashboard now reloads the running schedule. YouTube uses Data API statistics. TikTok metrics require the appropriate user scope and a valid token. All job history and analytics are stored in local SQLite. Keep `youtube-client.json`, OAuth token files, API tokens and `.env` out of Git.

## Android companion and optional Termux host

**Recommended setup:** run the Windows desktop app on the Victus/PC so that the PC performs research, scheduling and video rendering. Use the Android app as a remote dashboard.

To allow the Android app to connect to the Windows PC over your trusted home Wi-Fi, open PowerShell and create a strong local API token:

```powershell
$token = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
[Environment]::SetEnvironmentVariable("FACTORY_API_TOKEN", $token, "User")
[Environment]::SetEnvironmentVariable("FACTORY_HOST", "0.0.0.0", "User")
$token
```

Restart AI Video Factory. If Windows Firewall prompts, allow access on **Private networks only**. In the Android companion app, enter the PC's LAN IP (for example `http://192.168.1.20:8765`) and the token printed by PowerShell. Loopback access on the PC itself remains available without the token; remote clients must provide it. Do not port-forward port 8765 or expose it to the public internet. The LAN connection uses HTTP, so only use it on a trusted network; use a properly configured VPN for remote access.

**Optional Termux mode:** a spare Android phone can run the complete server:

```bash
pkg update && pkg install git
git clone https://github.com/SilverWolf-D/SilverWolf-D-AI-Video-Factory.git ai-video-factory
cd ai-video-factory
bash termux/setup.sh
bash termux/start-server.sh
```

Copy the token printed during setup into the Android companion app. Termux mode runs the scheduler and video-rendering pipeline on the phone itself; it does **not** offload rendering to the Victus. Because Android devices can be slow or incompatible with some media binaries, the Windows PC is the recommended production host. Disable battery optimization for Termux, keep the phone powered and ventilated, and remember that Android/OEM policies may still stop background work.

## CI artifacts

Every push to `main` runs Python tests, packages the Windows app on a Windows runner, and builds the Android debug APK. Download artifacts from the completed workflow run. The APK is for direct testing, not Play Store distribution. The EXE is unsigned, so Windows SmartScreen may show an unknown-publisher warning.
