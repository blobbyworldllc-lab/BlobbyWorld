# Punch-in / micro-cut design (assembly stage, code only) — 2026-10-26

Design only; not implemented yet. Everything here runs AFTER every gate, on
QA-passed shots, and changes no gated file: master_script.json, Muse prompts,
story_ai_review.json and the queue records stay byte-identical. Zero model
calls.

## The evidence (pipeline/analytics/, 28d/7d snapshots)

Every measured episode loses its viewers in the first ~25 seconds:

| Episode | Views | Biggest drops (time, share lost) |
|---|---|---|
| Don't Kill Bugs, Herpet! | 396* | 0:05 −6.1%, 0:06 −3.8%, 0:17 −3.0% |
| The Grand Speedway Race! | 20 | 0:09 −11.1%, 0:07 −5.6%, 0:21 −5.6% |
| Zoom Around the Room! | 11 | 0:07 −9.1%, 0:10 −9.1%, 0:23 −9.1% |
| Oops, We Won! | 30 | 0:53 −51.7%, 0:34 −6.9%, 0:58 −6.9% |

\* friends-and-family views (registry views_note); the drop *times* are still
real behaviour. Caveat: 8–30 views per video is a tiny sample — treat the
pattern (early exits), not the exact percentages, as the signal.

The intro jingle is 5.04 s and the cold open is off ("cold_open": false,
ep007 feedback), so 0:05–0:10 drops in 3 of 4 episodes sit exactly at the
intro → first-scene handoff. Conclusion: **the problem window is the first
~30 seconds**, not a blanket "cut every 2.5 s" (an assumption with no number
behind it; blanket mechanical cutting is also what YouTube's July 2025
inauthentic-content rule targets).

## What gets built

### 1. `pipeline/punch_in.py` — deterministic punch-ins inside the window

Runs in `assemble_episode.py` after shots are normalised and beat-trimmed
(step 5, beat_sync), before captions are burned.

- A **visual change** = a shot cut (already on beats) or a punch-in.
- Inside the pacing window (default: first 30 s of the main body — the
  latest consistent drop is 0:23; configurable in config.json "punch_in"),
  compute the gap between consecutive visual changes. Where a gap exceeds
  `max_gap_seconds` (default: 2 bars of the detected song tempo via
  `beat_sync.detect_beats` — at ~115 BPM that is ~4.2 s), insert ONE
  punch-in at the nearest beat inside the gap.
- A punch-in is an ffmpeg `zoompan`/crop ramp on that shot's segment:
  scale 1.0 → 1.15 over ~0.3 s, alternating direction (in, out, in …) and
  alternating anchor (centre, upper third) so no two episodes carry the
  identical pattern. Never within 0.5 s of either end of a shot, at most one
  per shot, at most `max_events` (default 6) per episode, none outside the
  window.
- Shots are never re-ordered, trimmed, stretched or dropped; audio is
  untouched. The gated content is pixel-zoomed, nothing else.
- Writes `episodes/<ep>/punchin_report.json`: window, tempo, every event
  (time, shot, direction), and every gap it found — so the next analytics
  snapshot can be compared drop-by-drop against this record.

### 2. Code gate (fail loud, no model)

`cut_review` (episode_review's code checks) gains one check: inside the
pacing window of the finished master, no gap between visual changes may
exceed `max_gap_seconds` + 1 s. Visual changes are detected from the
assembler's own cut list + punchin_report.json (no video analysis needed).
A failing check fails assembly with the gap times named — so pacing can
never silently regress, per the fix-it-in-code rule.

### 3. The data loop (how "driven by our data" stays true)

- `punch_in.py` derives nothing from hunches at runtime: window and gap caps
  live in config.json "punch_in", and the defaults above each quote the
  number they rest on (drops ≤ 0:23; 115 BPM bias in beat_sync).
- After an episode with punch-ins has a 7d snapshot, compare its drops
  against punchin_report.json: a drop that still lands on a punched gap
  means the gap cap is wrong, a vanished 0:05–0:10 drop means the opening
  works. Lessons go to channel_learnings.json with the numbers quoted
  (test_idea_finder enforces that).
- Tests (CI only): gap computation, beat snapping of events, the per-shot /
  per-episode caps, window clamping, report shape, and the cut_review gap
  check — all pure functions, no ffmpeg needed except one tiny fixture.

## Explicitly out of scope

- No gag injection, no hardcoded gag library, no prompt edits — comedy stays
  in the writers' room gates.
- No fixed 2.5 s cut cadence: punch-ins only fill measured gaps inside the
  measured window.
- The 0:05 intro-handoff drop may really be an *intro problem* (5.04 s
  jingle). If the first punched episode still drops at 0:05, the next lever
  is shortening the intro asset, not more cutting — an owner decision, noted
  here so it isn't lost.
