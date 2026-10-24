# Blobby World Automated Content Pipeline

Router-Worker architecture: Fable 5 does the expensive creative work once per
episode; everything else runs locally for free; Claude Cowork drives the Kling
AI web UI; Fable 5 vision closes the QA loop.

## Flow

```
idea
 └─ creative_director.py (claude-fable-5 API) ..... episodes/epNNN/master_script.json
     └─ timeline_parser.py (local) ................ episodes/epNNN/beats.json
         └─ token_qa_gate.py (local) .............. queue/approved/*.json  (+ flagged/)
             └─ [Claude Cowork + Chrome] .......... drives klingai.com per approved beat,
                                                    downloads MP4 -> downloads/<beat_id>.mp4,
                                                    then: token_qa_gate.py --commit <beat_id>
                 └─ qa_vision.py (ffmpeg + Fable 5) pass -> beat marked qa_passed
                                                    fail -> rewritten prompt in queue/retry/
                     └─ run_pipeline.py --compile . epNNN_final_4K.mp4 + upload_package.json
```

## Queue contract (for the UI Automator / Cowork)

Each `queue/approved/<beat_id>.json` contains:
- `kling_prompt` — paste into Kling's text-to-video prompt box verbatim
- `aspect_ratio` (16:9), `motion` (high), `clip_seconds`, `quality`
- Download the result to `pipeline/downloads/<beat_id>.mp4`
- After a generation is started, debit the budget:
  `python pipeline/token_qa_gate.py --commit <beat_id>`

`queue/retry/` beats (rewritten by vision QA) take priority over new beats.
`queue/flagged/` requires human review — never auto-generate those.

## Gates that fail closed (Phase A)

- `clip_gate.py <clip.mp4>` — technical QA (10-20 s, >=720p, not black, not
  frozen, readable). `qa_vision.py` runs it first on every clip.
- `run_pipeline.py --compile` builds only when EVERY beat is `qa_passed`.
- `run_pipeline.py --episode epNNN --status` — per-stage state from
  `episodes/epNNN/state.json`.
- Tests: `python -m pytest -q pipeline/tests` (also run in GitHub Actions).

## First time on a machine

```
python pipeline/setup_laptop.py
```
Checks and fixes everything it can (latest code, packages, ffmpeg, Claude Code, Muse
folders, daily analytics schedule), opens the Claude and YouTube sign-ins, and sends the
short list of anything left to Telegram. Safe to re-run; `--check` only reports.

## Episode flow (current)

```
run_pipeline.py --episode ep007 --idea "..."   script -> story gate -> AI story editor -> shot prompts
muse_bridge.py run --episode ep007             Muse shots, QA, corrections, chained by snapshot
(put the song at episodes/ep007/song.wav|mp3|m4a)
run_pipeline.py --episode ep007 --compile       master + cut review, then title/chapters/thumbnail/3 Shorts
run_pipeline.py --episode ep007 --publish       Telegram preview -> tap Publish -> YouTube
analytics.py                                     daily: snapshots + channel learnings
run_pipeline.py --episode ep008 --idea auto      next idea from what real viewers liked
```

Analytics needs the YouTube sign-in to include read-only Analytics access: re-run
`python blobby_pipeline/auth_youtube.py` once. Run `python pipeline/analytics.py` daily
(Windows Task Scheduler, or after each publish); it only queries videos whose 48h / 7d /
28d snapshot is due. `analytics.py --report` prints the numbers. History is kept in
pipeline/analytics/ and the lessons in pipeline/channel_learnings.json (both committed).

Publishing needs, once on the laptop: `python blobby_pipeline/auth_youtube.py` signed in
as the Blobby World channel (blobbyworldllc@gmail.com), and TELEGRAM_BOT_TOKEN /
TELEGRAM_CHAT_ID in blobby_pipeline/.env. Settings: config.json -> "publish"
(privacy, playlist, shorts_stagger_hours). Don't run blobby_pipeline/bot.py at the same
time as `--publish` (both read the Telegram taps); either one handles the Publish button.

## Hard rules baked in

1. **100% original** — banned-terms check in the QA gate; character bible is the
   only source of character descriptions; songs are always original.
2. **Dream world standard** — style suffix appended to every prompt; vision QA
   verifies warm lighting, sparkles, and depth per clip.
3. **Standards check before every render** — run a live web search for current
   YouTube/COPPA/algorithm rules before `--compile` (see
   `youtube_standards_checker.py` in the repo root).
4. **3000 Kling tokens/month** — enforced by `token_qa_gate.py`; ledger in
   `token_ledger.json`, debited only on `--commit`.

## Setup

- Script writing and vision QA run on your **Claude subscription** through the Claude Code
  CLI (`config.json` → `llm.backend: "claude_code"`, the default). One-time: install Claude
  Code, run `claude`, sign in with your Claude account. No API key, no extra bill; it counts
  toward your plan's usage limits. Any `ANTHROPIC_API_KEY` is ignored for these calls so
  nothing is billed by accident. (`llm.backend: "api"` switches to pay-per-token instead.)
- Chrome logged into Blobby World Official + Kling AI (for the Cowork stage).
- ffmpeg on PATH (already installed).
