# EP003 COWORK VISUAL QA REPORT

Produced 2026-08-23. Fresh, independent visual inspection — not a substitute for a
real `qa_vision.py` run, and not a reuse of Round 2's earlier manual assessment.

---

## Environment

**No external API was called. No `anthropic` package. No `ANTHROPIC_API_KEY`.**

One correction to how the task described this session: I am Claude, running inside
this Cowork session — not literally "ChatGPT." There is no separate "ChatGPT vision"
service wired into this environment. What actually happened: I extracted keyframes
from the 11 real `pipeline/downloads/ep003_beat_*.mp4` clips with `ffmpeg` (read-only
— frames written to a new scratch folder, source clips never opened for writing),
staged them plus `branding/title_characters.png` into this session, and then looked
at each image directly with my own built-in multimodal vision (the same capability
I use to read any image in this session) — no network call, no third-party model,
no billing of any kind, Anthropic or otherwise. If that's not an acceptable
substitute for what you meant by "Cowork/ChatGPT vision," say so and I will stop
here rather than let the distinction pass unstated.

**Frame extraction method** (mirrors `qa_vision.py`'s own `extract_keyframes()`
exactly, per `config.json`'s `qa.keyframes_per_clip = 4`): for each clip, 4 evenly
spaced timestamps at `duration * (i+0.5) / 4` for i in 0..3, one JPEG per timestamp
via `ffmpeg -ss <ts> -frames:v 1`. 44 frames total (11 clips × 4), plus the reference
image, all viewed directly. Source MP4s confirmed byte-identical (size + mtime,
checked against the device before and after) — nothing was written to them.

## Rubric traced from `pipeline/qa_vision.py` (read-only, not modified)

- **Reference**: `branding/title_characters.png`, loaded once, shown as ground truth
  ahead of every clip frame. **It depicts only Mom and Vroom** — there is no
  photographic reference for Zoom-Bot or the Blobbies; their only "canon" is the text
  `visual`/`visual_short` fields in `character_bible.json`. I've kept that
  distinction visible below: Mom/Vroom findings are against a real photo; Zoom-Bot
  findings are against a text description only, and I've marked those judgments
  lower-confidence accordingly.
- **Four axes per frame**: (A) `character_present`, (B) `identity_correct` (same
  specific character as reference, not just "a child"/"a woman"), (C) six named
  `traits` — `hair, clothing, clothing_colors, body_proportions,
  facial_characteristics, distinctive_features` — each `match | mismatch |
  insufficient_evidence | not_applicable`, (D) `confidence` (`high|medium|low`).
- **Aliases**: `character_bible.json`'s `vroom.aliases = ["Herpet"]` — every beat's
  `characters` field still says `"Herpet"` (historical, unmodified, as expected);
  I've resolved that to Vroom and used only "Vroom" below, per the rubric's own rule.
- **Fail-closed rollup** (`_rollup()`): any frame with `character_present=false`,
  `identity_correct=false`, or any trait `mismatch` → beat-level **FAIL**. Failing
  that, any frame with `low` confidence or any trait `insufficient_evidence` → beat
  level **NEEDS_MANUAL_REVIEW**. Only if every frame is clean and confident → **PASS**.
  One bad frame is never averaged away by good ones (worst-of, not mean-of). I've
  applied this exact logic by hand below.
- `dream_world_ok` (warm lighting/sparkle/depth, no dark or scary content) is a
  clip-level judgment; I found no beat that violates it, so it doesn't change any
  verdict below — noted per-beat anyway for completeness.

## Per-beat QA table

| Beat | Presence | Identity | Traits | Keyframe evidence | Confidence | Recommendation |
|---|---|---|---|---|---|---|
| ep003_beat_02 | Vroom + Mom present, all 4 frames | Vroom: **mismatch**. Mom: mismatch (partial view) | hair: mismatch; facial_characteristics: mismatch; clothing: mismatch (badge graphic); clothing_colors: borderline | 4/4 usable | high | **FAIL** |
| ep003_beat_03 | Vroom present 3/4 frames (f1 = hand/robot only) | Vroom: **mismatch** | hair: mismatch; facial_characteristics: mismatch | 3/4 usable, f1 insufficient (face not shown) | high | **FAIL** |
| ep003_beat_04 | Only Blobbies expected; present all 4 | n/a (no photo-referenced character) | Blobbies traits vs text desc: match | 4/4 usable | high | **PASS** |
| ep003_beat_05 | Zoom-Bot only, present all 4 | n/a (no photo reference) | distinctive_features: uncertain vs text desc; design differs from Zoom-Bot's own appearance elsewhere in the episode | 4/4 usable but judgment is text-only | low-medium | **REVIEW/UNKNOWN** |
| ep003_beat_06 | Vroom visible only in f3; f0-f2 show Zoom-Bot/feet only | Vroom (f3): **mismatch** | hair: mismatch (f3); f0-f2 insufficient evidence for identity | 1/4 frames show his face | high (on f3) | **FAIL** |
| ep003_beat_07 | Vroom + Mom + Zoom-Bot present, all 4 frames | Vroom: **mismatch**. Mom: **mismatch, high-confidence** — figure reads as child-proportioned, not adult | hair: mismatch; facial_characteristics: mismatch (both); body_proportions: mismatch (Mom) | 4/4 usable | high | **FAIL** |
| ep003_beat_08 | Vroom + Mom + Zoom-Bot present, all 4 frames | Vroom: mismatch. Mom: **severe mismatch** — figure is unambiguously a second child with pigtails, not an adult woman | hair, facial_characteristics, body_proportions: mismatch (Mom, severe) | 4/4 usable | high | **FAIL** |
| ep003_beat_09 | Vroom present 3/4 (f2 = motion-blurred close-up) | Vroom: **mismatch** | hair: mismatch; facial_characteristics: mismatch | 3/4 usable, f2 insufficient evidence | high | **FAIL** |
| ep003_beat_10 | Mom + Vroom + Zoom-Bot present, all 4 frames | Mom: **mismatch** — child-like proportions/face. Vroom: mismatch | hair: mismatch (both); body_proportions: mismatch (Mom) | 4/4 usable | high | **FAIL** |
| ep003_beat_13 | Zoom-Bot + Vroom + Mom present, all 4 frames | Vroom: mismatch. Mom: **mismatch** — same child-proportioned figure pattern | hair: mismatch; body_proportions: mismatch (Mom) | 4/4 usable, Zoom-Bot partially obscured | high | **FAIL** |
| ep003_beat_16 | Vroom + Mom + Zoom-Bot present, all 4 frames | Vroom: mismatch. Mom: **mismatch** — same pattern | hair: mismatch; body_proportions: mismatch (Mom); Zoom-Bot: 4th distinct design this episode | 4/4 usable | high | **FAIL** |

## Detailed evidence

**Vroom (the boy), every beat he appears in (02, 03, 06, 07, 08, 09, 10, 13, 16):**
consistently rendered with short, messy, dark curly/wavy hair and a lighter
mint-green t-shirt bearing a round or oval badge/patch graphic. The reference image
shows a boy with thick chestnut-brown hair swooped to one side (no curls), a plain
solid dark-green tee with no visible graphic, and a rounder, softer face shape. This
is not a one-off rendering fluke — it is the *same* wrong design in every single
clip, meaning the generation consistently drifted to a different character model
for the protagonist across the entire episode, not just in isolated frames.

**Mom, every beat she appears in (02, 07, 08, 10, 13, 16):** the figure standing in
for Mom is consistently shorter, rounder-faced, and proportioned like a second
child rather than an "early 30s" adult woman. Her hairstyle is a mid-height or high
ponytail/bun, not the reference's low side ponytail. In beat_08 specifically this is
unmistakable — the figure has pigtails and unambiguously reads as a young girl, not
a parent. This is a more severe, more consistent finding than Round 2's earlier
manual spot-check reported (which flagged "drift" in two beats); this fresh
full-episode pass finds the same category-level failure — child standing in for
adult — in every beat where Mom is supposed to appear, 6 out of 6.

**Zoom-Bot:** no photographic reference exists for this character, so all judgments
here are against the text description only and are correspondingly lower-confidence.
I observed at least three, arguably four, visibly different robot designs across
the 11 clips: a flat white/mint "vacuum-puck" with two blue rectangular LED lights
(beat_03, 06, 08, 10, and partially 13); a domed, chrome-fronted "car-bot" with
actual cartoon eyeball graphics rather than LED-style eyes (beat_05); a dark/black
boxy variant (beat_07); and a sleek toy-car-shaped variant entering a wall-socket
charging dock (beat_16). Whether any single one of these constitutes a "mismatch"
against the text description is a closer call than the Mom/Vroom findings — I'm not
confident enough to call it a clean FAIL for that reason alone, which is why beat_05
is marked REVIEW rather than FAIL. But the inter-clip inconsistency itself (four
different sculpts for the same character within one episode) is a real, visually
obvious problem, even though it falls under continuity/consistency rather than the
per-clip identity check the wired rubric runs. `qa_vision.py`'s continuity function
exists (Round 2, Phase 7) but is not wired into `process()`, so nothing in the
current pipeline would have caught this either.

**Blobbies (beat_04, beat_09):** consistently match the bible's text description —
small pastel jelly creatures, rosy cheeks, dot eyes, in the pink/blue/yellow/peach
palette. No identity concerns found here.

## Failed / Review beats

**FAIL (9 of 11):** ep003_beat_02, ep003_beat_03, ep003_beat_06, ep003_beat_07,
ep003_beat_08, ep003_beat_09, ep003_beat_10, ep003_beat_13, ep003_beat_16 — every one
for a high-confidence Vroom and/or Mom identity mismatch against the photographic
reference image, as detailed above. These are not "uncertain" findings I'm
softening into a review — the differences (hair texture and color, face shape,
Mom's apparent age/proportions) are clearly visible and consistent, so per the
rubric's own fail-closed rule ("a definite, high-confidence mismatch is reported as
FAIL, not softened into a review request"), FAIL is the correct call, not REVIEW.

**REVIEW/UNKNOWN (1 of 11):** ep003_beat_05 — Zoom-Bot's design differs from its
text description and from its own appearance elsewhere in the episode, but with no
photo reference to check against, I don't have the basis to call this a confident
FAIL. Flagging it honestly as uncertain rather than manufacturing false confidence
either direction.

## Passed beats

**PASS (1 of 11):** ep003_beat_04 — the only beat whose expected character list
(`Blobbies`) contains no photo-referenced character, and the Blobbies present match
their text description across all 4 frames with no mismatches or uncertain traits.

## Assembly readiness

**Not eligible for `assemble_ep003.py`.** I did not touch that script, its gate, or
any `queue/approved/*.json` status field this round — this is a plain statement of
what the existing gate would do given the evidence above, nothing more.

The Round 3 gate requires the literal status `qa_passed` in each beat's
`queue/approved/*.json` record before that beat can be assembled. All 11 beats
still read `status: "approved"` (unchanged — verified again just now against the
device, matching Round 3 and Round 4 exactly). A visual PASS/FAIL judgment from this
report is not the same thing as that status field, and I did not write to any of
those files. Separately, and independently of the status field: even if someone were
to manually flip all 11 to `qa_passed` right now, the visual evidence above says 9 of
those 11 clips have a real, clearly visible identity defect that a human reviewer
would almost certainly reject — so this episode is not actually ready for assembly
on the merits either, not just on the technicality of an unset status field.

## Integrity / changes made

- **Source MP4s**: unmodified. Confirmed by size + mtime match against the device,
  checked immediately before and immediately after frame extraction — identical in
  both checks. `ffmpeg` was run in read-only extraction mode only (`-frames:v 1` to
  a brand-new scratch JPEG per timestamp), the same operation `qa_vision.py` itself
  performs for every real QA run; the source files were never opened for writing.
- **Final render**: not touched, not regenerated, not referenced.
- **Queue status (`queue/approved/*.json`)**: not modified — confirmed unchanged
  (size + mtime identical) against the device. All 11 beats still `status:
  "approved"`.
- **`pipeline/qa_vision.py`**: read only, not modified.
- **`pipeline/character_bible.json`**: read only, not modified.
- **`pipeline/config.json`**: read only, not modified.
- **`pipeline/assemble_ep003.py`**: not opened, not run, not modified.
- **`pipeline/run_pipeline.py`**: not opened, not modified.
- **Screenplay**: not opened, not modified.
- **Kling**: not invoked. No generation credits spent.
- **Content factory**: not started.
- **API key**: none added. **No external API billing incurred** — this entire round
  used only local `ffmpeg` frame extraction and my own built-in image-reading
  capability, both free of any per-call cost in this environment.

---

**STOP. This report is the entire deliverable for Round 5. No further engineering
was performed. No file-writing action (queue status, assembly, rendering) was taken
without your review, per the explicit file-safety rule in your instructions.**
