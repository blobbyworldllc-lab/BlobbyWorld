# Muse Video Bridge

Muse has no API. It gave us a **file-queue bridge**: we drop job files in an
inbox, Muse's worker generates the clips and drops them in an outbox. Muse's
original files are kept in `docs/muse_bridge/` (`watcher-cron.md`,
`client.py`). Our side is `pipeline/muse_bridge.py`.

## How an episode runs

```
python pipeline/run_pipeline.py --episode ep007 --idea "..."   # script → story gate → shot prompts
python pipeline/muse_bridge.py run --episode ep007             # every shot through Muse, with QA
python pipeline/run_pipeline.py --episode ep007 --compile       # only if every shot passed
```

`muse_bridge.py run` works through the shots **in story order, one job per
shot**:

1. Submits `inbox/<job_id>.json` with 2 takes of the shot (same prompt),
   the reference images (character sheet + title image, copied into
   `<bridge>/assets/<episode>/`), the character locks as `character_bible`,
   and the **previous shot's `snapshot_id` as `resume_from_snapshot_id`**,
   so Muse continues the same characters and set.
2. Waits until `outbox/<job_id>/result.json` says `done` or `failed`.
   `partial` means the job spans watcher runs; it keeps waiting.
   (Muse's own `client.py wait` stops at the first `result.json`, even a
   partial one; that's why we don't use it as is.)
3. Downloads every take to `pipeline/downloads/<beat_id>_take<k>.mp4`.
4. QA's the takes in order: technical (length, resolution, black, frozen),
   then identity of every character on every locked trait, then continuity
   with the previous shot. The first passing take wins; its `snapshot_id`
   seeds the next shot.
5. If every take fails, it resubmits with QA's corrected prompt (up to the
   retry limit). If QA can't decide, it **stops and asks you**:
   ```
   python pipeline/muse_bridge.py approve ep007_beat_03 --take 2 --note "checked, looks right"
   python pipeline/muse_bridge.py reject  ep007_beat_03 --note "Viv too tall"   # edit the prompt first if needed
   ```
   then run `muse_bridge.py run` again; it carries on from there.

Everything is resumable: closing the laptop mid-run and running again picks
up the same in-flight job instead of submitting a duplicate.
`python pipeline/muse_bridge.py status --episode ep007` shows every shot.

## Why one shot at a time

Continuity needs the previous shot's `snapshot_id`, which only exists after
that shot is generated **and** has passed QA (otherwise a drifted shot would
seed every shot after it). So shots can't all be queued at once.

Cost of that: Muse's watcher runs every 15 minutes, so each shot takes at
least one run. A 9-shot episode is about **2.5 hours unattended** if every
shot passes first time, plus one run per retry. Muse's 6-clips-per-run cap
is not the limit here (each job is 2 takes).

## Setup (one time)

1. **Tell Muse to switch the watcher on.** Reply to Muse: *"Yes, turn on
   the watcher."* Muse's message said it is not installed until you approve.
2. **Make the bridge folder shared** between Muse's workspace and the
   machine running the pipeline. Muse's folder is
   `~/workspace/video-bridge` on Muse's side. Point ours at the synced copy
   with `VIDEO_BRIDGE_DIR`, or `muse.bridge_dir` in `pipeline/config.json`.
3. Optional: export 2-3 of Muse's saved screenshots per character into
   `branding/characters/<name>/` so QA can compare against them.
4. Claude Code installed and signed in with your Claude account on the same
   machine (run `claude` once). Vision QA runs on your subscription, not an
   API key. If you hit your plan's usage limit mid-episode, the run stops
   with "the quality check could not run"; run the same command again after
   the limit resets and it re-checks the same takes (nothing regenerated).

## Character corrections (Muse's `intermuse_context` file)

Muse already has every character saved (screenshots from every angle, plus
its `intermuse_context` file): Mom, Viv, Flamewelp (red dragon, fire),
Astrid (blue dragon, bubbles), Turbo (690-style robot vacuum), Bolt
(i3-style robot vacuum), Zoom-Bot, the Blobbies. So prompts **name**
characters and never re-describe them (`muse.describe_characters: false`).

When QA finds Muse got a character wrong and every take fails, the retake
job carries:

- the **original short prompt** plus one line:
  `CORRECTION from your last attempt (fix these, keep everything else the same): Viv: shirt is purple instead of green; ...`
- `character_corrections`: the character fixes only, e.g.
  `["Viv: shirt is purple instead of green", "Flamewelp: fire is dark and scary instead of playful"]`
- `muse_instructions`: *"You got these characters wrong in the last attempt.
  Save each correction to your intermuse_context file so it sticks for every
  future clip, then generate the clips below."*

Broken clips (black, frozen, too short) are retaken with the same prompt
and no correction. Every correction sent is appended to
`pipeline/muse_corrections_log.jsonl`, which shows which characters drift
most.

**Tell Muse once** (paste):

> Update the watcher: when a job has `character_corrections` and
> `muse_instructions`, follow the instructions first: save each correction
> to intermuse_context, then generate the clips.

QA compares clips with `Blobby World.png` and, if present, screenshots in
`branding/characters/<name>/` (`mom`, `viv`, `flamewelp`, `astrid`,
`turbo`, `bolt`, ...). Exporting 2-3 of Muse's saved screenshots per
character there makes QA's checks for the dragons and robots much stronger.

## Settings (`pipeline/config.json` → `muse`)

| Key | Default | Meaning |
|---|---|---|
| `bridge_dir` | `~/workspace/video-bridge` | Bridge folder (`VIDEO_BRIDGE_DIR` overrides) |
| `takes_per_beat` | 2 | Takes per shot; QA keeps the first that passes |
| `poll_seconds` | 60 | How often to check `result.json` |
| `job_timeout_minutes` | 180 | Give up waiting (watcher off / sync broken); re-run to keep waiting |

## What Muse confirmed (docs/muse_bridge/README.md, watcher-cron.md)

- **Watcher is not installed yet.** Its file says "Install only after Vijay
  approves"; Muse offers it as a one-tap install in chat. Until you tap it,
  nothing in `inbox/` is processed.
- **Clips are ~10 s, length not controllable.** Scripts now plan 10 s shots
  (story gate allows 8-12 s; technical QA the same).
- **Clips come with Muse's own synthesized sound**; a song file can't be
  attached. Our assembly lays the episode song over the stitched clips.
- **Reference images are relative paths.** Placed in `inbox/<job-id>/images/`
  next to the job file and referenced with relative paths (e.g. `images/ref1.png`).
  Never use a laptop absolute path — Muse cannot read it. For continuity between
  clips, pass the previous clip's `snapshot_id` as `resume_from_snapshot_id` instead of images.
- **Watcher limits (hard):** max 6 clips per watcher run (~10 seconds each); a bigger
  job is processed across runs, in order. Text + still images only — no video-to-video,
  no audio files, no song requests (Muse cannot compose music or render native 4K).
- **Character continuity:** Viv is a 6-year-old boy (not a toddler). Standing
  character bibles and saved corrections in `intermuse_context/` always win over prompts.
- **`partial` = some clips failed** (retry those names), not "still running".
  Clips over the 6-per-run cap show as `pending`; we wait for those.
- **`character_corrections`** is a list of `{character, correction}`;
  Muse saves each to `intermuse_context/` as `<character>-<date>.json`
  before generating.
- **Muse's own checker** marks a clip `needs_fix` when it breaks a saved
  correction. We skip our QA on those (saves your plan's usage) and feed
  Muse's reason into the retake.
- **Transport**: same machine, rsync over SSH, or a shared git repo for
  `inbox/`/`outbox/`. Still to be set up.

## Still open

1. **Reference screenshots** for Astrid, Flamewelp, Turbo and
   Bolt are in Anusha's Muse updates, not on Muse's side or ours. Both
   checkers need 2-3 per character in `branding/characters/<name>/`.
2. **Muse's example prompt** describes Viv as "a tiny toddler ... yellow
   helmet"; canon is a 6-year-old. The correction loop will fix this the
   first time it shows up, but worth telling Muse once.
