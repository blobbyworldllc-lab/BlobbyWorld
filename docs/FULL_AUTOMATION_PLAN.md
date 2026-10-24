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

Human touchpoints are limited to: (4) feeding Muse until the browser bridge
exists, and (8) one-tap approve/reject on Telegram.

The goal is not "automated", it is **an episode good enough to reach 1M views**.
Automation only removes labour; the quality gates in §5 decide what ships.

## 2. Stage by stage

| # | Stage | Status | What to build / reuse |
|---|---|---|---|
| 1 | **Idea queue** | Partial | Weekly job that proposes ideas from `viral_formula/database.py` + `audit_channel_analytics.py` (what retained best). Writes `pipeline/ideas.json`. |
| 2 | **Script** | Exists | `pipeline/creative_director.py` → `master_script.json`. Add a retention-review pass: second model call scores hook / gag every 15–20 s / curiosity gap per `PRODUCTION_RULES.md`, rewrites weak beats before any clip is made. |
| 3 | **Shot list + Muse prompts** | Partial | `timeline_parser.py` currently targets Kling (10 s, 16:9). Add a **Muse profile** in `pipeline/config.json` (10–20 s clips, preservation-lock prefix, 3-part prompt anatomy from `docs/MUSE_PROMPT_ENGINEERING_GUIDE.md`, "last shot" anchor). Emit one `queue/approved/<beat_id>.json` per clip. |
| 4 | **Muse generation** | Manual | Behind a `ClipProvider` interface (see §3). |
| 5 | **Clip QA** | Phase A done | `clip_gate.py` (technical, runs first) → `qa_vision.py` (identity + continuity). Broken clip → retry same prompt; drift → rewritten prompt in `queue/retry/`. |
| 6 | **Assemble** | Many one-off scripts | Collapse `assemble_ep00X*.py` into one `assemble_episode.py` driven by `master_script.json`: concat clips, last-frame chaining (`extract_last_frame.py`), music from `audio/` + ducking (from `assemble_ep006_continuous_ducking.py`), captions (`subtitles/`), intro/outro cards. |
| 7 | **Package** | Exists | `seo_publisher.py`, `viral_engine.py` (titles/tags), thumbnail picker from `prepare_ep006_youtube_package.py`, `shorts_engine.py` for 3 vertical Shorts per episode. |
| 8 | **Review gate** | Exists | `blobby_pipeline/bot.py` + `telegram_notify.py`: send preview, approve/reject buttons. Nothing uploads without approval. |
| 9 | **Publish** | Exists | `upload_youtube.py`, `upload_all_shorts.py`, `manage_playlists.py`, `set_custom_thumbnail.py`. Merge into one `publish_episode.py`; schedule publish time. |
| 10 | **Analytics loop** | Partial | `audit_channel_analytics.py` runs daily, writes CTR/APV per video back to `viral_formula/database.py`, feeds stage 1. |

## 3. Muse: the one manual step

Muse runs in a browser on the laptop and has no known public API, so a
browser bridge is realistic. Build in this order:

1. **Drop-folder (works today).** Pipeline prints the next prompt and waits.
   You paste into Muse, drop the MP4 into `pipeline/downloads/<beat_id>.mp4`.
   A watcher (pattern already in `wait_and_upload.py`) picks it up and
   continues. Telegram pings you when a prompt is waiting.
2. **Browser bridge (laptop only).** Copy the pattern of `blobby_pipeline/gemini_web_engine.py`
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

## 5. Quality bar: analysis and planning for 1M views

Most of what decides views happens before the first Muse token is spent. Every
gate below fails closed: an idea, script or cut that does not clear it goes
back, it does not ship "good enough".

**Targets** (from `VIRAL_1M_VIEWS_PLAYBOOK.md`, to be re-baselined against
the channel's own analytics after a few releases — they are aims, not
guarantees): CTR 8–12%+, average percentage viewed 70–85%+ on long-form,
Shorts viewed-vs-swiped 80%+ and loops > 100%.

### 5.1 Before writing: concept analysis (`concept_score`)
- **Packaging first.** Write the title (≤ 4 punchy words + theme) and describe
  the thumbnail in one sentence *before* the script. If neither is instantly
  clickable to a parent scrolling with a toddler, drop the idea.
- **Demand check.** Score the idea against: what the channel's best videos
  have in common (from analytics), what top toddler channels published in the
  last 30 days, and evergreen search themes (vehicles, colours, counting,
  bedtime, helping). Vehicles + gadgets + slapstick already lead per `GEMINI.md`.
- **One-line hook.** The premise must fit one sentence with a visible goal and
  obstacle ("Zoom-Bot must clean the room before Mom opens the door").

### 5.2 Script review gate (`script_review` stage)
A second model pass scores the script against `PRODUCTION_RULES.md` and
`GEMINI.md`; any FAIL is rewritten before prompts are generated:
- Hook: something moving and surprising on screen in the first 3–5 s; no slow
  intro before the hook.
- New visual idea at least every 5–10 s; slapstick gag every 15–20 s.
- Every lyric that names an action has a beat that shows that exact action.
- Each shot ends on a curiosity gap; ending is satisfying and loopable.
- Stunts and collisions: joyful faces only (no bored/neutral reactions).
- Repetition: no clip reused verbatim; any repeated shot type < 20% of runtime.
- Toddler clarity: max 3 characters per shot, one action per shot.

### 5.3 Clip gate (`clip_qa` stage) — built in Phase A
- Level 1 technical (`clip_gate.py`): length 10–20 s, ≥ 720p, not black, not
  frozen, readable. Runs before any API call.
- Level 3–4 vision (`qa_vision.py`): character identity per frame against the
  reference image, continuity with the previous beat.
- With 2 takes per beat, the best-scoring take is kept.

### 5.4 Cut review (`assemble` → `review`)
- No dead air (audio silence > 1 s), no shot longer than ~8 s without a cut or
  camera move, music on the downbeat at every cut.
- Telegram review sends the first 30 s separately: if the first 30 s are not
  gripping, the episode does not ship.

### 5.5 After publishing: learn (`analytics` loop)
- At 48 h and 7 days record CTR, APV, first-30 s retention and the biggest
  retention drop timestamp per video.
- Map each drop back to its beat in `master_script.json`; feed "what lost
  viewers" and "what held them" into the concept score and script review.
- Use YouTube's thumbnail Test & Compare on every long-form upload.

## 5b. Character consistency and clean flow — built

The two things a viewer notices first: characters that change looks between
shots, and a story that is hard to follow. Root causes found in the repo:

- **Five different descriptions** of the same characters (bible, two guards,
  `GEMINI.md`, continuity rules): Viv was 4 or 6, chestnut or dark hair,
  shorts or long pants; Mom's shirt three different greens. Every prompt used
  whichever copy its script had. Now: one canon in
  `pipeline/character_bible.json` (`locks`), read by everything through
  `pipeline/canon.py`, pasted word for word into every prompt. A test fails
  if a guard carries its own character text again.
- **Waist-up reference only**: legs, shoes and height were invented each
  shot. Now: a one-time full-body character sheet
  (`docs/CHARACTER_SHEET_PROMPT.md`) is required before any shot is queued.
- **Shots planned independently**: now each Muse prompt starts from the
  previous shot's `end_state` and its last frame, unless the script has an
  explicit transition, and ends on a held frame that seeds the next shot.
- **No story check**: `pipeline/story_lint.py` now rejects scripts with
  location jumps without a transition, characters popping in or out,
  more than one action per shot, repeated shots, more than 3 characters, or
  a story that goes backwards (hook → setup → problem → attempt/setback →
  solution → celebration).
- **Vision QA judged frames, not characters**: now each character in each
  frame is scored on face, skin, eyes, hair, top, bottoms, shoes, relative
  height, proportions and accessories, plus a clone/duplicate check.

## 5a. Prerequisites — Phase A (done)

Fixed in Phase A, from your own audits (`00_AUDIT/`):

1. **QA gate**: `pipeline/clip_gate.py` adds Level 1 technical QA and a shared
   `require_qa_passed()` guard. `run_pipeline.py --compile` now refuses to
   build unless every beat is `qa_passed` (it used to silently drop the rest).
   Real known-bad clips (black, half-black, frozen, too short/long, low-res,
   corrupt, empty) are rendered in `pipeline/tests/test_clip_gate.py` and must
   all fail.
2. **Crash-and-continue**: `generator.py` and `renderer/assembler.py` now stop
   on any failed or missing scene instead of skipping it.
3. **Paths**: `pipeline/paths.py`; no `C:\Users\movov\...` paths remain in
   code. Override with `BLOBBY_ROOT` / `BLOBBY_PREVIEW_DIR`.
4. **Secrets**: the committed Telegram bot token was moved to
   `blobby_pipeline/.env`. It is still in git history, so it must be revoked
   with @BotFather and replaced.
5. **State file**: `pipeline/episode_state.py` (`state.json` per episode);
   `run_pipeline.py --status` prints it.
6. **CI**: `.github/workflows/tests.yml` runs `pipeline/tests` on every push.

Still open: the ep004–ep006 one-off assemblers bypass QA; they are replaced
by the single `assemble_episode.py` in Phase D rather than patched one by one.

## 6. Build order

| Phase | Deliverable | Result |
|---|---|---|
| A ✅ | Clip gate, fail-closed compile, repo-relative paths, state file, secrets out, CI | Safe foundation |
| B ✅ | Character canon, story flow gate, chained Muse shot prompts, per-character QA | Consistent characters, followable story |
| B2 ✅ | Muse bridge, subscription-based QA, names-only prompts with corrections saved to Muse's `intermuse_context` | No API bill; Muse learns from each mistake |
| C ✅ | AI story editor (hook, clarity, logic, comedy, characters, stakes, payoff, freshness) with rewrite loop, on the Claude subscription | Only strong scripts reach Muse |
| D ✅ | `assemble_episode.py`: intro + QA-passed shots + song + captions + fade + YouTube loudness, then cut review (dead air, black frames, length, resolution) | Clips → finished master automatically |
| E ✅ | `package_episode.py` (AI title/description/chapters/tags, AI-picked thumbnail, 3 Shorts, YouTube-limit checks) + `publish_episode.py` (Telegram preview, owner-only approval, Made for Kids + synthetic-media upload, thumbnail, playlist, Shorts one per day, resumable) | One-tap publish |
| F ✅ | `analytics.py`: 48h/7d/28d snapshots for every video (incl. older episodes), retention drop-offs and holds mapped to scenes, AI channel learnings fed into the Creative Director, story editor and packaging; `--idea auto` uses the idea queue | Each release improves the next |

The browser bridge moved up to Phase B because Muse runs in a laptop browser.
After Phase E your effort per episode is: tap approve.

## 7. Open questions

- Target cadence (episodes per week, Shorts per episode)?
- Does assembly run on your PC or in Actions?
