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
             ├─ muse_bridge.py (Muse AI Bridge) ... inbox/ -> outbox/ multi-take generation,
             │                                      continuity chaining (snapshot_id) & QA loop
             └─ [Claude Cowork + Chrome] .......... drives klingai.com per approved beat,
                                                    downloads MP4 -> downloads/<beat_id>.mp4,
                                                    then: token_qa_gate.py --commit <beat_id>
                 └─ qa_vision.py (ffmpeg + Fable 5) pass -> beat marked qa_passed
                                                    fail -> rewritten prompt in queue/retry/
                     └─ run_pipeline.py --compile . epNNN_final_4K.mp4 + upload_package.json
```

## Muse Bridge (Automated Generation & Continuity Engine)

For automated generation using Muse AI:
- `python pipeline/muse_bridge.py --episode epNNN`
- Dispatches jobs to `inbox/`, waits for worker completion (handling the client partial-status bug), downloads all takes, runs sequential QA, and chains character continuity via `resume_from_snapshot_id`.
- Manual approval / review commands:
  - `python pipeline/muse_bridge.py approve <beat_id> --take <N>`
  - `python pipeline/muse_bridge.py reject <beat_id>`
  - `python pipeline/muse_bridge.py status --episode epNNN`
- See [`docs/MUSE_BRIDGE.md`](../docs/MUSE_BRIDGE.md) for full setup and architecture details.

## Queue contract (for the UI Automator / Cowork)

Each `queue/approved/<beat_id>.json` contains:
- `kling_prompt` — paste into Kling's text-to-video prompt box verbatim
- `aspect_ratio` (16:9), `motion` (high), `clip_seconds`, `quality`
- Download the result to `pipeline/downloads/<beat_id>.mp4`
- After a generation is started, debit the budget:
  `python pipeline/token_qa_gate.py --commit <beat_id>`

`queue/retry/` beats (rewritten by vision QA) take priority over new beats.
`queue/flagged/` requires human review — never auto-generate those.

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

- Claude Code installed (`npm install -g @anthropic-ai/claude-code`) and logged into your Pro account (`claude`). No API key needed and zero extra billing (Pro by default). Opt-in pay-per-token API is available by setting `"backend": "api"` in `config.json`.
- Chrome logged into Blobby World Official + Kling AI (for the Cowork stage).
- ffmpeg on PATH (already installed).
