# Upstream project review

Reviewed on 2026-12-30. These repositories are design references, not dependencies copied into AI Video Factory. Their current code, licensing and resource requirements differ from this project's local-first Windows/12 GB target.

## Best ideas to adopt

### 1. Trend research and source health — SocialPulse
Repository: https://github.com/thrishi1011/SocialPulse

Useful design ideas:
- Normalize items from different sources into one trend-signal schema.
- Cluster related headlines into a shared story instead of treating every RSS title independently.
- Track source health, fetch duration, failures and freshness.
- Save periodic snapshots so trend momentum can be measured over time.

Important limitation: the repository metadata does not declare an SPDX license and no LICENSE file was present during this review. Do not copy its source code unless the owner clarifies licensing. Its README also describes prototype limitations and sample-data behavior. Use the architecture ideas only.

### 2. Short-video production stages and media QA — Video Generation Automation
Repository: https://github.com/Zulgo/video-generation-automation

Useful design ideas:
- Keep research, script, narration, visuals, subtitles, rendering, review and publishing as separately testable stages.
- Add a quality gate before upload: verify MP4 metadata with ffprobe, sample frames, inspect audio levels, and check subtitle timing.
- Record why a provider or media asset was selected.

Important limitation: this project is licensed AGPL-3.0. Its code should not be copied into this repository without deliberately accepting and complying with the license obligations. The staged workflow and QA checklist can be independently implemented.

### 3. Local-first script-to-video architecture — AI Video Generator
Repository: https://github.com/zonixl/ai-video-generator

Useful design ideas:
- Separate script generation from the renderer.
- Support reusable visual templates and editable scene definitions.
- Add knowledge-base context and word-timed subtitles as optional stages.

Important limitation: it is MIT-licensed, but its documented stack includes Python 3.13+, Node.js, Remotion, HyperFrames, Whisper, embeddings and a vector database. That is a much heavier footprint than the current Python/Pillow/FFmpeg build. Do not transplant the complete stack into the current Windows release.

### 4. Voiceover, captions and reusable footage — AI Shorts Generator
Repository: https://github.com/AbdullahNaveed/ai-shorts-generator

Useful design ideas:
- Reuse previously downloaded clips through a searchable local media library.
- Add word-by-word captions aligned to narration.
- Keep a clear distinction between generated visuals and licensed stock footage.

Important limitation: MIT-licensed, but its documented premium visual path uses external paid APIs and its voice path requires an API key. The free stock route still depends on third-party developer keys and usage terms. It is not a zero-configuration, fully offline solution.

### 5. Programmatic composition — Remotion
Repository: https://github.com/remotion-dev/remotion

Useful design idea: template-driven animated scenes and repeatable batch rendering.

Important limitation: Remotion has its own licensing model and commercial restrictions in some use cases. Review its current license before adopting it. The current FFmpeg renderer remains the lighter default.

## Recommended implementation order

1. **Reliability and security:** keep authenticated LAN access, schedule validation/reload, atomic publish claiming and isolated rendering. Keep these covered by regression tests.
2. **Research quality:** add normalized source records, per-source health, cross-feed story clustering, and persisted trend snapshots. Score only signals the app actually collects; do not label RSS popularity as TikTok virality.
3. **Content QA:** add ffprobe checks, frame sampling, audio checks, minimum script/scene coverage, and a manual review option before first public publishing.
4. **Production quality:** add optional local Piper narration and word-timed captions, then a rights-aware local media library with attribution/source metadata.
5. **Renderer decision:** prototype a Remotion/HTML scene renderer as an optional extra only after measuring install size, render time and RAM use against the current FFmpeg path.

## Compatibility rule

Prefer MIT/BSD/Apache-2.0 dependencies for code reuse, and check the license of every dependency and media asset. AGPL/GPL or custom-licensed components require a deliberate compatibility review. Do not add paid cloud providers as mandatory dependencies; keep local/offline fallbacks working.
