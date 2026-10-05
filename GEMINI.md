# Blobby World — Workspace Guidelines & Rules

## Project Overview
Blobby World is a high-retention 3D animated children's channel combining lovable recurring characters, educational music, and Pixar-tier visuals.

## Strict Character Continuity (HARD RULE)
Refer to `CHARACTER_CONTINUITY_RULES.md` for full details:
- **Canonical Characters**: Mom (loving South Asian mother, dark sleek ponytail, warm tan skin, signature emerald green shirt) and Viv (4yo South Asian toddler, messy dark hair, matching green shirt).
- **Blob Friends**: Kawaii pastel jelly creatures (blue, yellow, pink, mint, peach) with simple dot eyes and happy smiles.
- **Reference Anchor**: Always supply `Blobby World.png` as reference for any visual generation. Never deviate from their established designs.

## Zero-Copyright Policy (HARD RULE)
Refer to `COPYRIGHT_FREE_POLICY.md` for full details:
- **Original Music Only**: All background music must be 100% mathematically synthesized via `music_engine.py` (zero external audio samples, zero Content ID risk).
- **Original Gemini Poetry & Scripts**: Never adapt or borrow melodies/lyrics from existing nursery rhymes or commercial franchises. Gemini must write 100% original rhymes and narration.
- **Copyright Pre-Flight Gate**: `copyright_guard.py` automatically blocks any copyrighted references before generation.

## Video Pipeline Standards
- **Dual Formats**:
  - **YouTube Shorts (`--mode shorts`, Default)**: 9:16 vertical (1080x1920), 15–18 seconds, 6 rapid kinetic cuts (2.5s each), bouncy 112 BPM synthetic BGM, animated karaoke captions. Engineered for >100% completion rate and viral algorithm distribution. Includes a snappy 1.2s trademark hook (`intro_snappy_hook.mp4`), automatically built on demand from `intro_master_vertical.mp4` if missing.
  - **Long-Form Episodes (`--mode episode`)**: 16:9 widescreen (1920x1080), 28–35 seconds, 4 scenes with Ken Burns zooms, 5-second trademark intro (`intro_master.mp4`), dreamy 96 BPM synthetic BGM.
- **Two-Tier Quality & Continuity Gate (`quality_gate.py`)**:
  - **Pre-Flight Prompt Screen**: Automatically blocks safety violations (violence, dark, scary, weapons) and third-party IP references, while preserving canonical phrases (e.g. "dark sleek ponytail"). Enriches prompts with canonical character tokens (Mom, Viv, Zoombot, Blobs) only when characters are actually referenced.
  - **Post-Flight Visual Audit**: Evaluates rendered images and video clips against the repo anchor `Blobby World.png` using Bhattacharyya histogram divergence, verifies minimum resolution and contrast, and confirms the signature emerald-green shirt hue. Integrated into `pipeline.py` (pre-flight blocks jobs; post-flight advises).
- **Karaoke Subtitle Scaling**:
  - SRT subtitles are converted to ASS with explicit script resolution (`PlayResX: 1080`, `PlayResY: 1920`) ensuring precise pixel sizing (`FontSize=64`, `MarginV=420`) in the safe lower-third of vertical Shorts.
- **Browser-Driven Generation Bridge (`gemini_web_engine.py`)**:
  - Autonomous Playwright bridge for web-based generation using an isolated user profile (`.browser_profile/gemini`), validated MP4 header checks, and automatic post-flight quality gate auditing.
- **Audio Consistency**: Always resample narration and BGM to 44.1kHz stereo AAC (`-ar 44100 -ac 2`) to ensure seamless timeline concatenation.
- **Video Assembly**: In episode mode, always use `filter_complex` concatenation for joining the trademark intro with episode body to maintain monotonic timestamps and flawless player compatibility.
- **Zero-Cost Public Streaming**: Cloudflare Tunnel daemon serves high-speed HTTPS preview streams (`https://...trycloudflare.com/...mp4`) with zero cloud bandwidth costs.
- **Telegram Bot Integration**: Telegram bot sends draft notifications with inline review buttons and direct video uploads up to 50MB.
- **Free Generation via Pro Plan**: Use Antigravity built-in Pro visual generation (`generate_image`) with `Blobby World.png` as reference for zero-cost, Pixar-quality scene generation.

