# Blobby World — Gemini / Antigravity Context

See [CLAUDE.md](CLAUDE.md) and [AGENTS.md](AGENTS.md) for full pipeline rules, character canon, and code checks.

## Live Production Standards (All Enforced in Code)
- **Repo & Budget:** `blobbyworldllc-lab/BlobbyWorld` (public, unlimited free GitHub Actions). Strictly **$0.00** free-tier defaults — never spend on paid APIs.
- **Strict 1-to-1 Channel Isolation:** Blobby World uses `blobbyworldllc@gmail.com` / `@BLOBBYWORLDOFFICIAL` / `BUFFER_BLOBBY_TOKEN` (IG + Pinterest). **Gus Asks Why** lives exclusively in `gusaskswhy-max/gusaskswhy-yt-shorts`.
- **Muse Account Rotation (`pipeline/muse_accounts.json` + `pipeline/blobby_auto_flow.py`):** Strict 10-account priority order (`jithrang@gmail.com` #1 -> `movovijay05@gmail.com` #10). Skip any account `>= 90%` until `resets_at`, then auto-reset to `0%`. Upload canonical character refs on every **new** Muse account BEFORE generating video.
- **Flagship-First Strategy (`pipeline/slice_shorts_from_master.py`):** One **16:9 routine-song master (2:00-2:15)** with subjects centered in the middle third -> auto-slice **2-3 vertical 9:16 Shorts** (1/day drip, `0.5s` fade-in, `1.5s` fade-out, `-14 LUFS`, exact phrase boundaries). Keep **zero duplicates** on `@BLOBBYWORLDOFFICIAL`.
- **720p-First -> Rate/Learn -> Free 4K Upscale:** Generate clips at **720p** (Muse fixed `720p/8s`), rate with 6-dim `qa_video.py` (`>= 9/10` incl. `kid_safety_score`), upscale approved master to **4K (`3840x2160`)** via free FFmpeg Lanczos + unsharp.
- **Song & Voice Canon:** **Warm woman (Mom) lead**, optional **7yo boy (Viv)** on hooks, **NEVER a man**. For Ep 8+, generate **2-3 song candidates** and pick only a **9+/10 earworm** matching ***Don't Kill Bugs, Herpet!*** (`7bB7O49AiN4`) and ***Zoom Around the Room!*** (`U3MRXiURp74`).
- **Creative Balance & Wonder Bar:** **40% Real / 25% Teach / 20% Play / 15% WOW** (earned magical climax, never constant screaming). Zero-idle `[0-2s] launch -> [2-5s] gag -> [5-8s] payoff`; pull fresh props from `pipeline/wow_prop_bank.json`.
- **Hard Logic & Safety Gates (Fail Closed):**
  - **Kid-Safety & Zero-Gross:** `BANNED_GROSS_TERMS` (`pipeline/blobby_shorts_blueprint.py`) + `kid_safety_score >= 9/10` (`qa_video.py`).
  - **Repetition Gate:** Max **2 uses** per clip; **12-16 unique clips** per 2-min song (`pipeline/edl_repetition_check.py`).
  - **Chronological & Time-of-Day Gate:** `PREP -> ACTION -> FOAM -> SWISH -> WASH -> DRY -> CHECK -> PUT AWAY -> CELEBRATE -> FINALE`; match window lighting to lyrics (evening/stars for *"see you in the morning"* / bedtime, daylight for morning!) (`pipeline/continuity_logic_check.py`).
  - **Lyric-to-Animation Match:** Transcribe timestamped lyrics and verify **`>= 85%` match** on assembled master before publishing.
- **Autonomous Self-Improving:** Never pause for human approval on scripts/prompts/edits — run multi-agent debate (`Claude CLI + Gemini + ChatGPT`) and code gates autonomously.
- **Analytics & Benchmarks:** `analytics.yml` and `benchmark.yml` are active; keep this file `< 12 KB`.
- **Magical Portal-Adventure Story Arc (Stand-Out Pixar Formula for Ep 8+):** Don't trap a whole song inside one plain room! Use: **1) Real-World Start -> 2) Magical Portal Jump into an imaginative themed world** (e.g., *Teeth World* inspecting giant tooth towers & popping goofy sugar-speck squads into stars; *Bubble Ocean* for hand-washing; *Cloud-Star Train* for bedtime) **-> 3) Wholesome Playful Mission -> 4) Portal Return -> 5) Complete Real-Life Finish** (wash off, towel dry, put away, celebrate & leave).
