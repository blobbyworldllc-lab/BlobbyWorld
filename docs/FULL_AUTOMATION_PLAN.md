# Blobby World — Full Automation Plan (Muse clips in, YouTube out)

Muse is the only generation step you operate: it makes 10–20 s clips. Everything
before it (ideas, scripts, prompts) and after it (QA, editing, music, captions,
Shorts, thumbnails, upload, analytics) should run without you.

This plan reuses what already exists in the repo and names what is missing.

## 1. Target flow

```
 IDEA ─► SCRIPT ─► SHOT LIST + MUSE PROMPTS ─► [MUSE] ─► CLIP QA ─► ASSEMBLE ─► PACKAGE ─► REVIEW ─► PUBLISH ─► ANALYTICS
  (1)      (2)              (3)                (4)       (5)         (6)         (7)        (8)        (9)         (10)
```

Human touchpoints are limited to: (4) feeding Muse until an API/browser bridge
exists, and (8) one-tap approve/reject on Telegram.

## 2. Stage by stage

| # | Stage | Status | What to build / reuse |
|---|---|---|---|
| 1 | **Idea queue** | Partial | Weekly job that proposes ideas from `viral_formula/database.py` + `audit_channel_analytics.py` (what retained best). Writes `pipeline/ideas.json`. |
| 2 | **Script** | Exists | `pipeline/creative_director.py` → `master_script.json`. Add a retention-review pass: second model call scores hook / gag every 15–20 s / curiosity gap per `PRODUCTION_RULES.md`, rewrites weak beats before any clip is made. |
| 3 | **Shot list + Muse prompts** | Partial | `timeline_parser.py` currently targets Kling (10 s, 16:9). Add a **Muse profile** in `pipeline/config.json` (10–20 s clips, preservation-lock prefix, 3-part prompt anatomy from `docs/MUSE_PROMPT_ENGINEERING_GUIDE.md`, "last shot" anchor). Emit one `queue/approved/<beat_id>.json` per clip. |
| 4 | **Muse generation** | Manual | Behind a `ClipProvider` interface (see §3). |
| 5 | **Clip QA** | Exists, weak | `qa_vision.py` + `blobby_pipeline/quality_gate.py`. Audit docs say the gate false-passed drift; fix first (§5). On fail, write a rewritten prompt to `queue/retry/`. |
| 6 | **Assemble** | Many one-off scripts | Collapse `assemble_ep00X*.py` into one `assemble_episode.py` driven by `master_script.json`: concat clips, last-frame chaining (`extract_last_frame.py`), music from `audio/` + ducking (from `assemble_ep006_continuous_ducking.py`), captions (`subtitles/`), intro/outro cards. |
| 7 | **Package** | Exists | `seo_publisher.py`, `viral_engine.py` (titles/tags), thumbnail picker from `prepare_ep006_youtube_package.py`, `shorts_engine.py` for 3 vertical Shorts per episode. |
| 8 | **Review gate** | Exists | `blobby_pipeline/bot.py` + `telegram_notify.py`: send preview, approve/reject buttons. Nothing uploads without approval. |
| 9 | **Publish** | Exists | `upload_youtube.py`, `upload_all_shorts.py`, `manage_playlists.py`, `set_custom_thumbnail.py`. Merge into one `publish_episode.py`; schedule publish time. |
| 10 | **Analytics loop** | Partial | `audit_channel_analytics.py` runs daily, writes CTR/APV per video back to `viral_formula/database.py`, feeds stage 1. |

## 3. Muse: the one manual step

Muse has no known public API, so build in this order and stop at the first
that works:

1. **Drop-folder (works today).** Pipeline prints the next prompt and waits.
   You paste into Muse, drop the MP4 into `pipeline/downloads/<beat_id>.mp4`.
   A watcher (pattern already in `wait_and_upload.py`) picks it up and
   continues. Telegram pings you when a prompt is waiting.
2. **Browser bridge.** Copy the pattern of `blobby_pipeline/gemini_web_engine.py`
   (Playwright, dedicated browser profile, `--login` once): paste prompt,
   wait, download. Brittle if Muse changes its UI, so keep (1) as fallback.
3. **API** if Muse ever exposes one.

All three implement `generate(prompt, ref_images, prev_clip) -> Path`.

## 3a. Using the generous Muse allowance (1M tokens/week)

Because credits are not the bottleneck, spend them on quality:

- **Multi-take selection:** generate 2–3 takes per beat and let clip QA pick
  the best (character match, joyful faces, no drift). This replaces the old
  "reuse chorus clips to save tokens" trick that made episodes repetitive.
- **Aggressive retry:** failed QA auto-retries up to 3 times with a rewritten
  prompt before alerting you.
- **Unique shots per beat:** no verbatim reuse of a clip within an episode.
- **Shorts from fresh footage:** generate dedicated vertical-friendly clips for
  Shorts instead of only cutting the long episode.
- **Weekly counter:** log tokens per generation (even an estimate) so you know
  roughly how many episodes fit in a week.

The real limit is now your time pasting prompts, which makes the browser
bridge (phase F) the highest-value later step.

## 4. Orchestration

- One state file per episode, `pipeline/episodes/epNNN/state.json`, recording
  each stage as `pending | running | done | failed` with timestamps, so any
  crash resumes instead of restarting.
- `python pipeline/run_pipeline.py --episode ep007 --idea "..."` (or
  `--auto` to pull from `ideas.json`) runs stages in order.
- Scheduling: GitHub Actions cron (existing `render_video.yml`) for script,
  package, publish and analytics. Assembly needs ffmpeg and disk, so run it on
  the Actions runner or your PC. Never run Muse steps in the cloud.
- `budget_guard.py` stays as the daily episode cap. Muse has 1M tokens per
  week, so the Kling-style ledger becomes a soft weekly counter that warns at
  80%, not a hard gate (see §3a).
- Failures go to Telegram with the stage name and log tail.

## 5. Prerequisites (fix before adding automation)

From your own audits (`00_AUDIT/`):

1. QA false-pass (`QA_FALSE_PASS_ROOT_CAUSE.md`): add a known-bad test clip to
   `pipeline/tests/` that the gate must fail.
2. Crash-and-continue: assembly must stop and alert on any failed scene.
3. Paths: configs hard-code `C:/Users/movov/...`. Make all paths repo-relative
   or env-driven so the same code runs on Actions.
4. Secrets: YouTube OAuth, Telegram, Anthropic/Gemini keys in env or Actions
   secrets only. Confirm none are committed.
5. Repetition: encode "no same visual beat 3× in one episode" as a check in the
   stage-2 review pass.

## 6. Build order

| Phase | Deliverable | Result |
|---|---|---|
| A | Fix QA false-pass, repo-relative paths, state file | Safe foundation |
| B | Muse profile + drop-folder provider + watcher | Script → prompts → clips with no manual file shuffling |
| C | `assemble_episode.py` (replaces per-episode scripts) | Clips → finished master automatically |
| D | Package + Shorts + Telegram approval + `publish_episode.py` | One-tap publish |
| E | Idea queue + analytics loop + cron | Runs weekly with no input |
| F | Muse browser bridge | Removes last manual step |

After phase D your effort per episode is: paste prompts into Muse, tap approve.
After phase F it is: tap approve.

## 7. Open questions

- Does Muse offer an API, or only a web UI?
- Target cadence (episodes per week, Shorts per episode)?
- Does assembly run on your PC or in Actions?
