# Blobby World — Gemini / Antigravity Context

See [CLAUDE.md](CLAUDE.md) (and [AGENTS.md](AGENTS.md)) for the single source of truth on all Blobby World pipeline rules, gates, character canon, and code checks.

## Key Reminders
- **Repo:** `blobbyworldllc-lab/BlobbyWorld` (public, unlimited free GitHub Actions).
- **Strict 1-to-1 Isolation:** This repo is strictly for **Blobby World** (`blobbyworldllc@gmail.com` / `@BLOBBYWORLDOFFICIAL`). **Gus Asks Why** lives exclusively in `gusaskswhy-max/gusaskswhy-yt-shorts` — never re-enable Gus crons here.
- **Buffer Secret:** `BUFFER_BLOBBY_TOKEN` (Blobby World's own Buffer account under `blobbyworldllc@gmail.com`).
- **Analytics:** `analytics.yml` and `benchmark.yml` are active; real retention/APV snapshots live in `pipeline/analytics/` and lessons in `pipeline/channel_learnings.json`.
- **Budget:** Follow `BUDGET_AND_CREDIT_PLAN.md` (`$0.00` free-tier defaults; never call paid endpoints without explicit `--allow-paid`).
- **Context Size:** Keep this file concise (`< 12 KB`) — never append historical logs here.
- **Singing Voice Canon (HARD RULE):** Lead singing voice MUST always be a warm, cheerful **woman (Mom)** — NEVER a man or anyone else. Optional **7-year-old boy (Viv)** backing/duet lines are allowed, mostly Mom singing.
- **Zero-Idle Action-on-the-Beat Rule:** NEVER let characters stand still smiling/idling. Every shot MUST follow `[0-2s] big launch verb -> [2-5s] literal lyric-matched gag with squash-and-stretch -> [5-8s] payoff reaction` and trim idling tails into **2.5s-4s** beat-synced cuts.
- **Flagship-First Strategy (16:9 -> Auto-Slice 9:16 Shorts):** Generate **ONE** high-quality **16:9 routine-song video (2:00-2:15)** keeping Mom, Viv, and jelly blobs centered in the middle third, then auto-slice **2-3 vertical 9:16 Shorts** via `pipeline/slice_shorts_from_master.py` (1 Short/day drip, zero burst dilution, zero extra credits). Keep **no duplicates** on `@BLOBBYWORLDOFFICIAL`.
- **Autonomous Self-Improving Rule (NO Human Approval Pauses):** Never stop to ask the owner to approve scripts, prompts, or Shorts. Run `pipeline/blobby_shorts_blueprint.py debate` (Claude + Gemini) to auto-upgrade until `>= 9.0/10`, then render, pass `qa_video.py` (`>= 9/10`), and publish cleanly (replacing older duplicates).
- **Kid-Safety & Zero-Gross Rule (HARD GATE):** ZERO gross scenes (no spitting close-ups, drool, slime, snot, poop, scary faces, violence, or non-kid-appropriate visuals). Enforced in code by `BANNED_GROSS_TERMS` (`pipeline/blobby_shorts_blueprint.py`) and `kid_safety_score >= 9/10` (`qa_video.py`).
- **Escalating WOW-Factor Rule:** ZERO repetitive scenes. Every scene MUST introduce a **NEW surprising, wholesome visual element** (e.g., Zoom-Bot bubble drone, glowing xylophone keys, mini rainbow toy train, sparkling foam castle, floating music notes) so kids stay mesmerized — matching our top episode's scene-by-scene surprise energy.
- **Spielberg / Pixar Wonder Bar:** Every shot must transport viewers into Blobby World, spark immediate intrigue, and hold unbroken attention for every single second (cinematic lighting, layered depth, magical surprise, crisp acting, zero filler).
- **720p-First Draft -> Rate/Learn -> Free 4K Final Upscale:** Always generate clips at **720p** (fastest, fewest credits), rate each clip via 6-dim `qa_video.py` (regenerating weak clips and recording prompt lessons), then upscale the approved final master to **4K (3840x2160 16:9 / 2160x3840 9:16)** using free tools (FFmpeg Lanczos + unsharp / Real-ESRGAN).
- **Clean Phrase-Boundary & Soft Audio Start (Shorts):** Never start any Short mid-word or with an abrupt/blaring hit. Cut on exact musical phrase openings with a **0.5s fade-in**, **1.5s fade-out**, and **-14 LUFS** normalization (`pipeline/slice_shorts_from_master.py`).
- **Lyric-to-Animation Match Gate (>= 85%):** Before publishing any music video, transcribe timestamped lyrics, build a beat-matched EDL, and verify **`lyric_to_animation_match_pct >= 85`** + **`kid_safety_score >= 9`** on the assembled master.
- **EDL Repetition Gate (MAX 2 USES):** Never repeat the same clip 3+ times in a video. Plan **12-16 UNIQUE clips** for a 2:00-2:15 song (including EVERY routine step — e.g. faucet sparkle, playful cheek-swish/gargle, towel pat-dry, mirror check, caddy put-away). Enforced by `pipeline/edl_repetition_check.py`.
