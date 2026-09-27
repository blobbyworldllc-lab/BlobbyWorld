# Blobby World — Hard Global Production Rules
These rules apply to EVERY episode, EVERY shot, and every ChatGPT/Kling generation from now on.
Do not skip or "simplify" these even if a shot seems fine without them.

## 1. Screenplay / Creative Standard (applies to ChatGPT and any screenplay work)
- Act as the world's best kids'-animation screenwriter and showrunner on every pass, not just a
  competent one. Never settle for "safe but boring."
- The #1 goal is a single coherent, flowing episode — never a set of disconnected clips stitched
  together. Every shot must clearly follow from the one before it (visually and story-wise).
- Every episode must be genuinely fun, funny, and exciting for kids — real jokes, real stakes,
  real payoffs, not generic "cute mascot" filler.
- Optimize explicitly for YouTube watch-time/retention/views:
  - Shot 01 needs a strong, specific hook (not just "here's a mess").
  - Each shot should end on a curiosity gap that pulls the viewer into the next shot.
  - Aim for a joke, twist, or visual surprise roughly every 15-20 seconds of screen time.
  - The ending must be satisfying AND shareable/rewatchable.
- Before generating video for a shot list, always run a final gut-check pass with ChatGPT framed
  around these retention/coherence/fun goals — catch weak hooks or soft beats BEFORE spending
  Kling credits, not after.
- Always explicitly remind ChatGPT of this standard when asking it for screenplay/shot work — do
  not assume it remembers from earlier in the conversation.

## 2. Kling Video Generation — Continuity Rule ("last shot" rule)
- Every shot's FINAL beat must be a close-up or medium close-up of Vroom and Mom together, with
  the room's background clearly visible behind them. Never end a shot on: a wide shot, a character
  alone, an empty room, or an isolated prop.
- That final frame must HOLD as a brief, near-static pause for the last 0.5-1 second (minimal
  camera motion, minimal character motion, no fast blur) so a clean, sharp frame can be grabbed
  from it.
- The user screenshots/frame-grabs that final close-up from the finished Kling video and sends it
  back — THAT image becomes the starting reference image for the NEXT shot's Kling generation,
  instead of restarting from the original title/intro reference image. This is what makes the
  episode feel like one continuous sequence instead of independently-generated AI clips.
- Every Kling prompt file must include this ending requirement explicitly and in bold/flagged
  language so it's never missed when a prompt is written or reused.
- Standard settings baseline (matching Shot 02/03): 1080p, 8s, 16:9, 1 output, Video 3.0 model on
  Kling's web UI, single reference (start-frame) image per generation.
- Safe prompt-entry method for the Kling web compose page (do not deviate): verify exactly one
  `[contenteditable="true"]` element exists on the page via JS, then use
  `document.execCommand('insertText', false, text)` via the JS tool — never use the raw `type`
  action on Kling's prompt box, since keystrokes can leak into page-level shortcuts and silently
  change settings (Number of Outputs, Multi-Shot, etc.) without submitting anything.
- Always verify settings (mode/length/outputs) and the attached reference image via screenshot
  and/or JS query immediately before clicking Generate.
- COHESION RULE (found via Shot 03 QA): Kling can let a secondary character drop out of frame for
  several seconds mid-shot and then have both characters suddenly "pop back in" together right at
  the required ending close-up — this reads as jarring/disconnected. Every prompt must include an
  explicit COHESION REQUIREMENT: both Vroom and Mom stay visibly present in frame together for the
  entire shot, no extended disappear-then-reappear, no unmotivated jump cuts.
- After every download, actually inspect the video content (extract a handful of frames across
  the timeline with ffmpeg, e.g. `fps=1`, and view as a contact sheet) — do not just trust the
  final end-frame grab. The end frame can be correct while the middle of the shot still has a
  continuity problem.
- Full automation flow (no manual steps for the user): click Download on Kling myself → file lands
  in the user's Downloads folder (device bridge, folder access already granted) → device_stage_files
  → ffmpeg extracts the end frame (and a fps=1 contact sheet for QA) → feed straight into the next
  shot's Kling generation. Only interruption should be transient Chrome-extension reconnects, which
  are retried automatically, not something the user needs to do anything about.
- Poll generation status frequently (every ~60-90s) rather than assuming a long wait — Kling jobs
  for this project have been completing in a few minutes, not 15+.

## Status log
- Shot 02: generated (Kling, 1080p/8s). User-confirmed true final frame captured and used as
  Shot 03's reference image.
- Shot 03: generated (Kling, 1080p/8s, 96 credits) using Shot 02's confirmed end-frame as
  reference. Awaiting user's end-frame grab to chain into Shot 04.
- Shots 04-07: screenplay locked (see episode3_full_screenplay.md), Kling prompts written
  (shot04_prompt.txt - shot07_prompt.txt) with the continuity/hold rule baked in. Not yet
  generated — pending Shot 03's end-frame and any revisions from the retention/coherence
  gut-check pass.
