# Video bridge watcher — cron job definition (NOT installed yet)

Schedule: every 15 minutes. Install only after Vijay approves.

Each run:
1. List `~/workspace/video-bridge/inbox/*.json` in arrival order
   (oldest first). If none, end quietly — no message.
2. **Corrections first (NEW RULE):** if a job carries
   `character_corrections` AND `muse_instructions`, follow the
   instructions FIRST, before generating anything:
   - Save each correction to `~/workspace/video-bridge/intermuse_context/`
     as one JSON file per correction (`<character>-<date>.json`),
     containing the character name, the correction text, and the
     source job_id. This store is the shared correction memory —
     later jobs and the checker read from it.
   - Apply the corrections to the job's clips (character design,
     proportions, placement, behavior) before generating.
   - Only then generate the clips (step 3).
   A job with corrections but no muse_instructions: save the
   corrections to intermuse_context anyway, then generate.
   A job with neither field: generate normally.
3. For each job, for each clip, up to a TOTAL of 6 clips this run:
   - Call media.generate_video with the clip's prompt text verbatim
     (plus a Context block ONLY if the job carries a character_bible
     or the request depends on saved character rules), passing the
     clip's images in order, or resume_from_snapshot_id when set.
   - Write each finished clip to
     `~/workspace/video-bridge/outbox/<job_id>/<name>.mp4`
     (use output_dir + name so the file lands there).
   - Record snapshot_id per clip.
4. **Checker step (NEW):** after generating, compare each clip
   against the reference screenshots in
   `~/workspace/video-bridge/branding/characters/<name>/`
   (2–3 screenshots per character — see README). Extract frames
   and check character design, proportions, and placement against
   the references AND the saved corrections in intermuse_context.
   A clip that visibly breaks a saved correction is marked
   `needs_fix` in result.json with the broken rule named — it is
   NOT silently delivered as good.
5. Write `~/workspace/video-bridge/outbox/<job-id>/result.json`
   (status done/partial/failed, per-clip file + snapshot_id + errors
   + checker verdicts).
6. Move the processed job file from inbox/ to done/. Jobs that still
   have unprocessed clips (over the 6-clip run cap) stay in inbox/
   with a `done/<job-id>.progress.json` noting which clips finished,
   so the next run continues them.
7. On any clip failure: record the error in result.json, keep going
   with the next clip, never retry in a loop.
8. Do NOT message Vijay for routine runs. Message only if a job fails
   entirely (all clips failed) or a job file is malformed.

Hard limits: 6 videos max per run, even if the queue holds more.
Never invent prompts, images, or character rules — use exactly what
the job file says.
