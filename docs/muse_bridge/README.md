# Video bridge — drive Muse's video generation from your code

## Why a bridge, not an API

Muse's video tool only runs inside an agent turn — there is no HTTP
endpoint your code can POST to, and no public Muse Video API exists.
So the bridge is a file-based job queue:

```
your code  →  inbox/<job-id>.json  →  Muse worker (cron or chat)
                                        →  outbox/<job-id>/clip.mp4 + result.json
your code  →  poll outbox/<job-id>/result.json
```

The worker is an agent (a scheduled cron job), because only an agent can
call the video tool. A plain Python script cannot call it directly.

## Limits (hard, from the tool itself)

- Max **6 clips per worker run** (per user message for chat-driven runs).
  A job asking for more is split across runs; `result.json` reports
  `completed` / `pending` per clip.
- Each clip is ~10 seconds, length not controllable. Longer videos =
  multiple clips stitched by your code (ffmpeg concat works).
- Video-to-video input is NOT supported. Text + still images only.
- Clips come with synthesized sound; describe the mood in text
  ("upbeat electronic music") — you cannot attach a song file.

## Job file format — inbox/<job-id>.json

```json
{
  "job_id": "blobby-ep12-scene3",
  "clips": [
    {
      "name": "scene3",
      "prompt": "Viv, a tiny toddler in a green smiley t-shirt and yellow helmet, waves hello in a sunny living room. Upbeat playful music.",
      "images": ["/absolute/path/to/reference.png"],
      "resume_from_snapshot_id": null
    }
  ],
  "character_bible": "optional free text the worker appends as Context (e.g. Blobby World / Fast Track brand rules)",
  "callback": "optional note, ignored by the worker"
}
```

- `job_id`: letters, digits, `-`, `_` only.
- `images`: absolute paths the worker can read. Reference frames
  (character bibles, cast-master frames) go here; the worker passes
  them as generation inputs in order.
- `resume_from_snapshot_id`: pass a previous clip's `snapshot_id` to
  continue the same visual context instead of resending images.
- `character_corrections`: list of {character, correction} objects.
  The worker saves each to `intermuse_context/` and applies them
  before generating.
- `muse_instructions`: free text. When present WITH
  character_corrections, the worker follows these instructions FIRST
  (save corrections, then generate).
- `capability_request`: free text (sent about every 14 days). When
  present, also answer it in this job's result.json (see `capabilities`
  below): what you render reliably and what tends to fail. The pipeline
  plans every episode around that answer.
- `usage_request`: free text (every job). Also add a top-level `usage` object
  to result.json from your account's credit/usage page:
  `{"percent_used": 0-100, "remaining": "<what is left>", "resets_at": "<ISO date or null>"}`
  (`null` if you can't see it). The pipeline switches to another Muse account at
  90%; each account is its own bridge folder and its own watcher. If a clip
  fails because the account is out of credits, say so in the clip's `error`
  ("usage limit reached", "out of credits"): the shot moves to the next account.
- `probe: true` + `probe_request`: a TEST render (job id starts with
  `probe-`). Generate it as usual, then add `probe_report` to result.json
  (see below). Test clips are only for learning; they never go into the
  episode.
- One job = one scene's clips. Keep jobs small; the worker processes
  jobs in arrival order.

## Character references + checker

- Drop 2–3 reference screenshots per character into
  `branding/characters/<name>/` (e.g. `branding/characters/astrid/`,
  `branding/characters/flamewelp/`, `branding/characters/turbo/`,
  `branding/characters/bolt/`). The worker's checker step compares
  each generated clip's frames against these references and against
  the saved corrections in `intermuse_context/`, and flags any clip
  that breaks a saved rule as `needs_fix` instead of delivering it
  as good.
- NOTE (2026-10-24): the reference folders are created but EMPTY —
  no screenshots of Astrid/Flamewelp/Turbo/Bolt exist on this side;
  the names come from Anusha's Muse updates. The screenshots must be
  exported from that side (or sent here) before the checker can use
  them.

## Result file — outbox/<job-id>/result.json

```json
{
  "job_id": "blobby-ep12-scene3",
  "status": "done",
  "clips": [
    {"name": "scene3", "file": "scene3.mp4", "snapshot_id": "...", "status": "ok"}
  ],
  "errors": []
}
```

`status` is `done`, `partial` (some clips failed — retry those names
in a new job), or `failed`. Clip files sit next to `result.json`.

Optional, any time (always when the job had `capability_request`):

```json
"capabilities": {
  "easy": ["big full-body moves: jumping, waving, dancing", "..."],
  "hard": [{"what": "pouring liquids", "avoid_phrases": ["pours", "splash"],
            "instead": "hold the full cup up and smile"}]
}
```

On a `probe` job, also:

```json
"probe_report": {"rendered_cleanly": false,
                 "problems": ["toothbrush merges with the hand"],
                 "easy_parts": ["the big yawn"],
                 "rewrite": "how you would word this shot so it renders cleanly"}
```

The pipeline (pipeline/muse_capabilities.py) merges every report into
pipeline/muse_capabilities.json; the story planner never plans a `hard`
item and prompt QA rejects any prompt containing its `avoid_phrases`.
Your `needs_fix` reasons on clips are counted there too.

## Transport — how your code reaches the queue

The queue lives in this workspace (`~/workspace/video-bridge/`).
Pick the transport that fits where your code runs:

1. **Same machine / SSH reach to this VM:** point the client at the
   queue dir directly (see `client.py` — `BRIDGE_DIR`).
2. **Oracle VM or laptop:** sync the `inbox/` and `outbox/` dirs
   (rsync over the existing SSH tunnel, or commit job files to a
   shared git repo and let the worker pull/push). The protocol is
   just files, so any sync works.
3. **Chat fallback:** paste a job JSON here and I process it in-chat.

## Watcher

`watcher-cron.md` is the cron job definition: every 15 minutes it
checks `inbox/`, processes up to 6 clips total, writes outputs +
`result.json`, and moves the job file to `done/`. Install is one tap
(offered in chat) — it is NOT installed by just having these files.
