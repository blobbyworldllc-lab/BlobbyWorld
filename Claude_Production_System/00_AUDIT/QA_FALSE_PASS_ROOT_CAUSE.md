# QA FALSE-PASS — ROOT CAUSE ANALYSIS
Produced 2026-08-23. No canon changed, no screenplay modified, no credits spent, no
episode regenerated. All findings below are drawn directly from code, real file
timestamps/statuses, and real extracted frames from the actual ep003 clips.

---

## HEADLINE FINDING — CORRECTED FROM THE PRIOR AUDIT

My earlier economics audit hypothesized `qa_vision.py` "ran and produced a false
pass." **That hypothesis is wrong, and the real cause is worse: `qa_vision.py` has
never executed even once, for any beat, in this project's history.** There is no
false pass. There is no pass at all. The video you watched was never checked by
this QA system in the first place — it was produced by a completely separate script
that bypasses QA entirely. Full evidence below.

---

## PHASE 1 — TRACE THE QA EXECUTION (answers to all 15 questions)

**1. Did QA actually inspect the rendered video?** No. Proven in three independent
ways (not inference):
   - `qa_vision.py`'s `process()` function, on a real pass, writes `beat["status"] =
     "qa_passed"` and `beat["video_file"] = str(video)` back into the beat's JSON
     file in `pipeline/queue/approved/`. **Every one of ep003's 11 generated-beat
     files in `queue/approved/` still reads `"status": "approved"` — the status
     `token_qa_gate.py` (a completely different, earlier, pre-generation script)
     wrote before any Kling generation even happened. None carry `"qa_passed"` or a
     `video_file` field.**
   - File-modification timestamps confirm this independently: every `queue/approved/
     ep003_beat_*.json` file has the exact same modification time as `beats.json`
     itself (2026-07-11, ~01:48 UTC) — the moment `token_qa_gate.py` wrote them.
     **Not one of them was touched again later**, which a real `qa_vision.py` run
     would have done.
   - `qa_vision.py`'s failure path creates `pipeline/queue/retry/` on first use
     (`RETRY.mkdir(...)`). **`pipeline/queue/` contains only `approved/` and
     `flagged/` — the `retry/` folder does not exist at all**, meaning even the
     failure path has never run either.

**2-4. Which frames/images, how many per beat, compared against what:** Not
applicable — never ran. By code inspection only (untested in practice):
`extract_keyframes()` would pull `CONFIG["qa"]["keyframes_per_clip"]` = **4** evenly
spaced frames per 10-second clip via ffmpeg.

**5. Did it compare against canonical character references? Which ones?** By code
inspection: **no image reference is ever sent.** `vision_qa()` builds `expected` from
`BIBLE["characters"][...]` — **text descriptions only**, pulled from
`character_bible.json`. Despite `character_bible.json`'s own `identity_anchor` rule
stating every Mom/Herpet generation "MUST be image-to-video conditioned on"
`branding/title_characters.png`, **`qa_vision.py` never loads or sends that image, or
any other reference image, to the vision model.** The only images in the API call are
the clip's own 4 extracted frames. This is a real, separate, provable design gap —
covered fully in Phase 3.

**6. Was the correct character being evaluated?** By code inspection, the name-
matching logic (`BIBLE["characters"][k]["name"].lower() in [c.lower() for c in
beat["characters"]]`) is correct and would match the right characters if run. Not the
problem.

**7. What vision model was used?** `config.json` → `models.qa_vision` =
`"claude-fable-5"`, with `fallback: "claude-opus-4-8"`. Never actually invoked.

**8-9. Exact prompt/response:** No response exists — never called. The prompt
text itself (Phase 3) does ask about identity stability, not just presence, which is
worth noting as one thing the design got right on paper.

**10-11. PASS/FAIL conversion, threshold:** By code inspection: `if
verdict["consistent"] and verdict["dream_world_ok"]:` → PASS. No numeric threshold
exists anywhere — it's a single LLM-judged boolean pair per clip, not a scored
similarity metric. There is no "threshold" to have been set too loose; the entire
scoring mechanism is binary and holistic.

**12. Were failures suppressed or converted to warnings?** No evidence of this in the
code — `process()` correctly treats a failure as a failure (increments `attempts`,
routes to retry or `qa_failed_final`). This part of the code is not the bug.

**13. Did missing/invalid model output accidentally become PASS?** No — by code
inspection, a missing/malformed response would raise an uncaught exception
(`next(b.text for b in response.content if b.type == "text")` raises `StopIteration`
if no text block exists; a missing `"consistent"` key would raise `KeyError`).
**This fails by crashing, not by silently passing — but crashing with no retry/
alerting wrapper produces the same practical outcome as never running: the beat is
left in whatever pre-QA status it had, with no record that QA was ever attempted.**
This is a real structural weakness even though it is not what happened here (nothing
here ever got far enough to crash).

**14. Was it checking presence rather than identity?** No — the prompt text explicitly
asks the model to verify "canonical visual description... stable" across frames,
which is an identity check, not a presence check. This specific listed failure mode
does not apply to the prompt design itself.

**15. Was consistency checked strongly enough?** Even on paper (had it run), the
design has two real weaknesses: (a) no true reference image is ever compared against
(#5 above — the biggest one), and (b) all 4 frames are judged in a single holistic
call for one verdict, which could let one bad frame hide among three good ones. Both
are addressed in the Phase 4 redesign.

---

## PHASE 2 — REPRODUCE THE FAILURE (real frames, real reference, no regeneration)

I extracted real frames directly from the actual downloaded ep003 clips
(`pipeline/downloads/ep003_beat_02.mp4`, `_07.mp4`, `_08.mp4`, `_16.mp4`) via ffmpeg
on your device, and compared them against `branding/title_characters.png` (the actual
canonical reference image) and against each other, myself, directly.

**EXPECTED (what a human should notice, per your report and the character bible):**
Mom should be a consistent early-30s adult woman across every beat: low side
ponytail, deep-green tee with a light-green outline smiley, warm brown eyes, visibly
taller/adult-proportioned relative to Herpet in every shot.

**ACTUAL (what I observed directly in the real frames):**
- `beat_02` (00:05-00:13): Mom appears correctly — adult proportions, dark hair pulled
  back low, green tee with an orange/yellow smiley graphic, standing visibly taller
  than Herpet in the doorway. Reasonably close to canon.
- `beat_07` (00:51-01:01) and `beat_08` (01:01-01:11): **The character playing "Mom"
  is rendered as a child/tween — rounder child-proportioned face, a completely
  different high, poofy ponytail (not the canonical low side ponytail), and roughly
  the same height/build as the boy standing next to her.** She's wearing a similar
  green smiley tee, but is visually a different person by age and build, not the
  adult established in `beat_02` or in the canonical reference image.
- `beat_16` (02:25-02:35): Partially recovers — the "Mom" character is somewhat
  taller again with a longer ponytail, but still reads closer in age/proportion to
  the child than to the clearly-adult woman in `beat_02` or the reference art.
- **Environment/set also drifts**, independent of character identity: `beat_02` is a
  naturalistic beige room; `beat_07`/`beat_08`/`beat_16` are a stylized pastel-purple
  dome/archway room — a different physical space, not the same "cozy home interior"
  the Bible specifies.

**Where the failure occurs:** Not in a single bad frame — the drift is consistent
within `beat_07`/`beat_08` (both frames sampled at start and near-end of each clip
show the same "child-like Mom"), meaning **this is a per-generation identity failure
in the underlying Kling output itself**, exactly the failure mode `extract_last_frame.py`'s
own docstring warns about ("Kling loses character context across independent
generations"). It is real, it is visible without any special analysis, and it was
never going to be caught by a QA step that never ran — and, per Phase 1 finding #5,
would likely have been hard to catch even if it *had* run, since the check never
compares against the true reference image in the first place.

---

## PHASE 3 — AUDIT AGAINST THE FULL FAILURE-MODE CHECKLIST

| Failure mode | Applicable? | Evidence |
|---|---|---|
| Empty vision response treated as success | **No** | Schema-locked JSON output; a missing required field raises `KeyError`, not a silent pass |
| API failure treated as success | **No (but fails badly)** | Uncaught exception crashes the process — fails by crashing, not by passing, but with no alerting this is practically indistinguishable from "never ran" |
| Missing reference image | **YES — confirmed root design gap** | `vision_qa()` never loads or sends `title_characters.png` or any reference image; only text descriptions + the clip's own frames |
| Wrong reference image | N/A | No reference image is used at all, so it can't be the wrong one |
| Weak similarity threshold | **Not literally applicable** | No numeric threshold exists — verdict is a single LLM-judged boolean pair, not a scored metric |
| Prompt asking "present?" not "same character?" | **No** | Prompt text explicitly asks for stability of canonical description across frames |
| Checking only one frame | **No** | 4 evenly-spaced frames per clip, per `config.json` |
| Sampling frames that miss the problem | **No** | The drift I found is present in both early and late frames of the affected clips — 4-frame sampling would have caught it, had QA run |
| Averaging scores so failures disappear | **No** | No averaging logic exists — binary verdict only |
| Beat-level PASS despite frame-level failures | **Partially — real design weakness** | All 4 frames are judged together for one holistic verdict; a single bad frame is not independently flagged |
| Incorrect character identity being evaluated | **No** | Name-matching logic in `vision_qa()` is correct |
| Incorrect color/clothing/proportions/features/accessories not checked | **Would likely have been caught IF run** | The prompt does ask about these, but without a reference image (see above) the model can only judge self-consistency within one clip's 4 frames, not true fidelity to canon |
| Incorrect environment continuity | **Confirmed real, and not checked at all** | Nothing in `qa_vision.py`'s prompt asks about background/set consistency between beats — the dome-room vs. beige-room drift I found would not have been flagged even by a fully working version of this script, since the check is per-clip, not cross-beat |

**Bottom line: the dominant, provable root cause is that the check never ran at all
(Phase 1). A secondary, also-provable design gap — no true reference image is ever
used, and continuity is never checked cross-beat — means that even a fixed
"always-runs" version of this script would still miss some of what you saw. Both are
addressed in Phase 4/7.**

---

## PHASE 4 — DESIGN A STRONGER QA SYSTEM (design only, not implemented in this phase)

**CRITICAL RULE governing every level below:** this QA system fails CLOSED. If any
check cannot confidently evaluate its input — missing file, missing reference image,
API failure, malformed/empty model response, timeout, exception of any kind — the
output for that check is `NEEDS_MANUAL_REVIEW`, never `PASS`. A beat can reach the
final compile only by an explicit `PASS` from every applicable level. Silence,
absence of a result, or an error is never treated as `PASS` anywhere in this design.

### LEVEL 1 — FILE / TECHNICAL QA
Purpose: catch broken files before spending a vision-model call on them.
Checks: file exists and is non-zero bytes; `ffprobe` succeeds and reports a valid
video stream; duration is within tolerance of the expected clip length
(`config.json`'s `kling.clip_seconds`, ±1s); resolution/fps are sane (not 0×0, not
corrupted container); no fully black or fully static (frozen) clip — cheap check via
comparing histogram variance across a few sampled frames.
Verdicts: `PASS`, `FAIL` (corrupt/missing/wrong-length — clear-cut, not ambiguous), or
`NEEDS_MANUAL_REVIEW` (e.g. `ffprobe` itself errors for an unexpected reason).
This level runs first and is cheap; a `FAIL` here skips Levels 2-5 entirely (no point
sending a broken file to a vision model) and routes straight to retry/regeneration.

### LEVEL 2 — SCRIPT / PROMPT-COMPLIANCE QA
Purpose: verify the *generation request itself* followed the rules, independent of
what Kling actually produced. This is deterministic, not a model call.
Checks: prompt contains no `prompt_rules.banned_terms` (already partially covered
pre-generation by other scripts, but re-checked here as a final gate on the actual
prompt used); word count ≤ `prompt_rules.max_words`; character count in the beat ≤
`prompt_rules.max_characters_per_scene`; the beat's declared `characters` list is a
subset of `character_bible.json`'s known characters (catches a typo'd or invented
name before it ever reaches vision QA).
Verdicts: `PASS` or `FAIL` — this level is entirely deterministic string/list
checking, so `NEEDS_MANUAL_REVIEW` is not expected here except on a genuine code
exception (e.g. the beat JSON itself is malformed), in which case it still applies.

### LEVEL 3 — CHARACTER IDENTITY QA (the core fix)
Purpose: the actual character-consistency check — this replaces today's
`vision_qa()` and directly addresses Phase 1 finding #5 and Phase 3's confirmed gap.
Checks, per expected character, per sampled frame:
  - Load the **true reference image** (`branding/title_characters.png`, per
    `character_bible.json`'s own `identity_anchor` rule — today never loaded) and
    send it in the same vision-model call as the extracted frames, explicitly
    labeled "REFERENCE — canonical appearance" vs. "CLIP FRAME N — to verify."
  - Ask the model to score each individually-labeled trait against the reference,
    not one holistic yes/no: silhouette/body proportions, color palette, clothing,
    facial features, hair/hairstyle, distinctive accessories. This directly answers
    the checklist items Phase 3 marked "would likely have been caught IF run" — by
    making them explicit, separately-scored questions instead of folding them into
    one "consistent: bool".
  - Evaluate **each frame individually** against the reference (not one verdict for
    all 4 frames pooled together) — this closes the Phase 1 finding #15 / Phase 3
    "beat-level PASS despite frame-level failures" gap. A beat's Level 3 result is
    the worst of its per-frame results, not an average.
Verdicts: `PASS` (every character, every frame, matches the reference on every
tracked trait), `FAIL` (a clear, describable mismatch — e.g. wrong hair, wrong
proportions, wrong clothing color), or `NEEDS_MANUAL_REVIEW` (model response
malformed, refused, timed out, reference image missing/unreadable, or the model
itself reports low confidence). Today's code would crash on the malformed/timeout
cases (Phase 1 finding #13) — this design turns that crash into a recorded, visible
`NEEDS_MANUAL_REVIEW` instead of an unhandled exception that leaves no trace.

### LEVEL 4 — CONTINUITY QA (new — does not exist today at all)
Purpose: catch cross-beat drift within one episode — the "beige room in beat_02,
pastel dome in beat_07" problem Phase 2 documented, which no per-clip check can ever
catch by design.
Checks: for beats sharing a scene/location per the screenplay (not beats that are
explicit location changes), compare the **first frame of beat N against the last
frame of beat N-1** (mirroring `extract_last_frame.py`'s own chaining intent) for
environment/set consistency — same room, same color palette, same time-of-day
lighting; flag character-identity drift between adjacent beats the same way as Level
3, but frame-to-frame across the beat boundary rather than within one clip.
Verdicts: `PASS`, `FAIL` (visibly different environment/character where the
screenplay implies continuity), or `NEEDS_MANUAL_REVIEW` (previous beat's video
missing, screenplay doesn't clearly indicate whether continuity is expected — ambiguity
here must not silently resolve to `PASS`).

### LEVEL 5 — STORY / PACING QA
Purpose: directly responds to your feedback that the screenplay "gets boring...
repetitive" — this is a craft check, not a technical one, and it is new.
Checks: chorus/repeated-beat ratio (how much of the runtime is literal reused
footage vs. new content — ep003 is 4 of 16 beats reused, ~25%, which is at minimum
worth surfacing, not silently accepted); consecutive-beat action similarity (are two
adjacent non-chorus beats doing near-identical blocking/action); overall pacing
variety (a rough distribution check on beat "energy" tags if the screenplay stage is
extended to tag them, which is a Phase 7-adjacent recommendation, not something I'm
implementing today per your "implement only the minimum" instruction).
Verdicts: `PASS`, `STORY/PACING WARNING` (not a hard fail — a craft quality flag for
human judgment, per your Phase 6 test-case spec), or `NEEDS_MANUAL_REVIEW` if the
screenplay data needed for the check is missing/malformed.

### LEVEL 6 — HUMAN REVIEW (formalizes what already exists informally)
Purpose: `upload_package.json` already carries a `human_review_required` flag and
tells a human not to upload until they've watched the full video — that convention
already exists but is currently disconnected from the QA levels above. Level 6
formalizes it: **any beat or episode that reaches `NEEDS_MANUAL_REVIEW` or `FAIL` at
any level, or any `STORY/PACING WARNING`, is listed by name in a single human-facing
review summary** (which beats, which level, which specific issue) rather than the
human having to rediscover it by rewatching the whole episode blind, as happened
with ep003. This is a reporting/aggregation step, not a new model call.

---

## PHASE 5 — PROPOSED SPECIFIC CHANGES

**Change 1**
- CURRENT BEHAVIOR: `qa_vision.py` is never invoked by any part of the actual
  production path used for ep003 (`assemble_ep003.py` reads straight from
  `pipeline/downloads/` with no status check at all).
- PROBLEM: a QA script can be perfectly correct and still never protect anyone if
  nothing calls it. This is the dominant root cause (Phase 1).
- PROPOSED BEHAVIOR: `assemble_ep003.py`'s per-beat plan should refuse to include a
  beat whose `beats.json` status is not `qa_passed` (mirroring the check
  `run_pipeline.py`'s `stage_compile()` already does correctly) and print a clear
  `BLOCKED: {beat} has not passed QA (status={status})` instead of silently reading
  the file.
- WHY IT FIXES THE PROBLEM: makes "bypass QA" structurally impossible for this
  compile path, closing the exact gap that let ep003 ship unchecked.
- IMPLEMENTATION COMPLEXITY: Low — one status-check guard per beat, no new
  dependencies. **I have NOT made this change yet** — it touches `assemble_ep003.py`,
  which is closer to "production architecture" than "qa_vision.py and its minimum
  supporting code." Flagging it here as a recommended Phase 5 change; I'd like your
  explicit approval before touching a script outside `qa_vision.py` itself, per your
  "do not modify the production architecture" instruction for this task.

**Change 2**
- CURRENT BEHAVIOR: `vision_qa()` never loads or sends any reference image; `expected`
  is built from text descriptions only.
- PROBLEM: without a true reference image, even a working QA call can only check a
  clip's self-consistency across its own 4 frames, not fidelity to actual canon —
  exactly the gap that would let a "child-Mom" pass if she's at least *consistently*
  child-shaped across her own 4 frames.
- PROPOSED BEHAVIOR: load `branding/title_characters.png` (path added to
  `config.json`'s `qa` section as `reference_image`) and include it in the vision
  call's `content` list, labeled distinctly from the clip's own frames, per Level 3
  above.
- WHY IT FIXES THE PROBLEM: gives the model something genuinely canonical to compare against
  instead of only comparing the clip to itself.
- IMPLEMENTATION COMPLEXITY: Low — one new config key, a few lines loading and
  labeling the image. **Implemented in Phase 7 below.**

**Change 3**
- CURRENT BEHAVIOR: any exception (malformed response, missing key, API error,
  timeout) is unhandled — the process crashes with a traceback and the beat's status
  is left exactly where it was before the crash (Phase 1 finding #13).
- PROBLEM: a crash and "never ran" are indistinguishable in `beats.json` — there is
  no recorded evidence QA was even attempted, so a human reviewing the queue later
  has no way to tell "this beat is fine, awaiting QA" from "this beat's QA crashed
  and nobody noticed."
- PROPOSED BEHAVIOR: wrap the vision call and response parsing in a try/except that,
  on any failure, sets `beat["status"] = "needs_manual_review"`,
  `beat["qa_error"] = <description>`, and writes the file back — so the failure is
  visible and queryable instead of silent.
- WHY IT FIXES THE PROBLEM: directly implements the fail-closed rule from Phase 4 —
  converts "crash → invisible" into "crash → recorded NEEDS_MANUAL_REVIEW."
- IMPLEMENTATION COMPLEXITY: Low — a try/except around the existing call plus a new
  terminal status string. **Implemented in Phase 7 below.**

**Change 4**
- CURRENT BEHAVIOR: `vision_qa()` sends all 4 keyframes together and gets back one
  pooled `consistent: bool` for the whole clip.
- PROBLEM: one bad frame can hide among three good ones in a single holistic
  judgment (Phase 1 finding #15, Phase 3).
- PROPOSED BEHAVIOR: extend the response schema to return a per-frame verdict array
  (`frame_verdicts: [{frame_index, consistent, issues}]`) instead of a single pooled
  boolean, and take the beat's overall Level 3 result as the worst individual frame
  result.
- WHY IT FIXES THE PROBLEM: makes a single bad frame visible and blocking instead of
  averaged away.
- IMPLEMENTATION COMPLEXITY: Low-Medium — schema change plus updated prompt language
  asking for per-frame output; the pass/fail rollup logic changes from one boolean
  check to a `all()`/`any()` over the array. **Implemented in Phase 7 below.**

**Change 5 (documented, NOT implemented — scoped out per your "minimum necessary"
instruction and because it touches cross-beat/episode-level logic beyond
`qa_vision.py`)**
- CURRENT BEHAVIOR: no continuity check exists between beats at all.
- PROBLEM: environment/set drift and cross-beat identity drift (Phase 2's
  documented "dome room vs. beige room") are invisible to any per-clip check by
  construction.
- PROPOSED BEHAVIOR: Level 4 design above — a follow-on script/stage, not a change
  inside `qa_vision.py` itself.
- WHY IT FIXES THE PROBLEM: only a cross-beat comparison can catch a cross-beat
  problem.
- IMPLEMENTATION COMPLEXITY: Medium — needs access to the *previous* beat's
  extracted last frame (already produced by `extract_last_frame.py`) and a second
  vision call per beat boundary. Recommended as the next task after this one, with
  your explicit approval, since it's new functionality rather than a fix to
  existing broken functionality.

---

## PHASE 6 — REGRESSION TEST PLAN

No `ANTHROPIC_API_KEY` is configured in this environment and the `anthropic` Python
package is not installed here, so these tests **mock the vision-model call** (patch
`vision_qa`'s internal API call) rather than hitting the real Fable 5 API. This is a
deliberate, disclosed limitation — see Phase 8 section H. All 10 required cases below
are covered as isolated unit tests in `pipeline/tests/test_qa_vision.py`, built in
Phase 7.

| # | Test case | Mocked model response | Required result |
|---|---|---|---|
| 1 | Correct character, fully matching reference | `frame_verdicts` all `consistent: true`, `dream_world_ok: true` | `PASS` |
| 2 | Wrong character entirely (e.g. a different character's traits) | `frame_verdicts` all `consistent: false`, issues listing mismatched traits | `FAIL` |
| 3 | Subtle drift (e.g. one trait off in one frame) | one `frame_verdicts` entry `consistent: false`, others `true` | `FAIL` (worst-of-frames rule) |
| 4 | Missing reference image on disk | N/A — reference load raises before any API call | `NEEDS_MANUAL_REVIEW` |
| 5 | Vision API call raises (simulated network/API error) | mocked `client.beta.messages.create` raises an exception | `NEEDS_MANUAL_REVIEW` |
| 6 | Malformed response (missing required schema field) | response JSON missing `frame_verdicts` | `NEEDS_MANUAL_REVIEW` |
| 7 | Correct character, wrong clothing color | `frame_verdicts` `consistent: false`, `issues: ["clothing color mismatch"]` | `FAIL` (or `NEEDS_MANUAL_REVIEW` if issue text is empty/unparseable — tested separately) |
| 8 | Correct character, wrong proportions (e.g. child-proportioned "Mom" — the real ep003 case) | `frame_verdicts` `consistent: false`, `issues: ["proportions/age mismatch vs reference"]` | `FAIL` |
| 9 | Heavy frame-to-frame inconsistency (every frame flags a different issue) | all `frame_verdicts` `consistent: false` | `FAIL` |
| 10 | Repetitive scene structure (Level 5, not Level 3 — tested against a synthetic beats list with 3 near-identical consecutive non-chorus beats) | N/A — deterministic check, no model call | `STORY/PACING WARNING` |

Each test asserts both the returned verdict **and** the resulting `beats.json`-style
status field, so a regression that silently reintroduces a fail-open path (e.g.
someone later changes `except Exception: pass`) would be caught by the test suite
failing, not just by a changed print statement.

**Mid-task note (your message, not a new instruction):** you flagged
`output/Intro Video.mp4` as the real Mom+son brand reference, played at the start of
every video. I checked it (read-only, ffmpeg frame extraction only, no file
modified) — its opening frame is the same canonical art as
`branding/title_characters.png` (identical composition, same "BLOBBY WORLD" title
card). This is good news for the fix: it confirms `title_characters.png` — already
the file `character_bible.json`'s own `identity_anchor` rule points to — is in fact
the correct, current, brand-locked reference to load in Change 2/Level 3, not a
stand-in that needs replacing. No canon or reference-asset decision was needed here;
I'm using `title_characters.png` in Phase 7 below for exactly this reason. (Separately
noted for the record, not acted on: `output/Intro Video.mp4`, mtime 2026-06-22, and
`branding/channel_intro.mp4`, mtime 2026-05-31, are two different files of different
sizes — ep003's actual beat_01 plays `branding/channel_intro.mp4`. If they're meant
to be the same intro going forward that's a production-asset decision for you, not
something I'm changing as part of this QA fix.)

**Second mid-task note (your message, not a new instruction) — now located:** you
mentioned a file where the first 3.5 seconds is the intro-with-audio. Found it at
`output/Intial_v1.mp4` (that's the actual filename on disk — "Intial," not
"initial"). Read-only check only (ffprobe + one extracted frame, nothing modified):
it's ~178 seconds total, has both an h264 video track and an aac audio track, and the
frame I pulled near the start shows Mom and Herpet together — green smiley tee, dark
hair, matching skin tone — consistent with `title_characters.png`. I did not verify
the exact 3.5-second cut point you mentioned (that would need scrubbing the actual
edit points, not just one frame), so take that specific timing as yours, not
independently confirmed by me. This is a good additional data point for canon
reference purposes (another real asset whose early frames match the title-image
Mom/Herpet, corroborating that `title_characters.png` is the right reference to keep
using), but which file is the "official" channel intro going forward
(`branding/channel_intro.mp4`, `output/Intro Video.mp4`, or `output/Intial_v1.mp4`)
is a production-asset decision for you — three different files, three different
mtimes (2026-05-31, 2026-05-31, and 2026-06-22 respectively), none of which I've
consolidated or renamed.

**Update — your 3.5-second cut point, now checked directly:** I pulled frames at
0.5s, 2.0s, 3.0s, 3.4s, 3.6s, 4.0s, and 5.0s (read-only, nothing modified) to see the
actual cut. At 3.0s the "BLOBBY WORLD" logo text is still mid-formation/blurred; by
3.4s and 3.6s it's fully formed and crisp, with Mom and Herpet holding a static
smiling pose — a clear "held" title-card frame. By 4.0s the pose has already changed
(arms down, different gesture) — visibly different content, no longer the held title
card. That matches your ~3.5-second mark closely: the logo-reveal/title-card segment
locks in and holds right around 3.0-3.6s, and something new starts shortly after.
Confirmed, not just taken on your word.

---

## PHASE 7 — IMPLEMENTATION (only after root cause was proven, per your instruction)

**Files changed (exactly two, both explicitly in scope as "qa_vision.py and only the
minimum supporting code necessary"):**

1. **`pipeline/qa_vision.py`** — rewritten with:
   - A new `QANeedsManualReview` exception and a single `try/except` wrapper in
     `process()` that catches it *and* any other exception, converting every failure
     mode into a recorded `"needs_manual_review"` status instead of a crash that
     leaves the beat's prior status untouched (Phase 5 Change 3 — directly fixes
     Phase 1 finding #13).
   - `_load_reference_image()`, which loads `branding/title_characters.png` (path
     now read from `config.json`) and sends it in the vision call labeled
     "REFERENCE — canonical appearance," alongside each clip frame labeled
     individually (Phase 5 Change 2 — directly fixes Phase 1 finding #5 / Phase 3's
     confirmed gap).
   - A changed response schema (`frame_verdicts`, one entry per frame) and a new
     `_rollup()` function that takes the **worst** of all per-frame verdicts as the
     beat's result, instead of one pooled boolean for the whole clip (Phase 5
     Change 4 — fixes Phase 1 finding #15).
   - `process()` now returns an explicit string result
     (`qa_passed` / `retry` / `qa_failed_final` / `needs_manual_review`) instead of a
     bare `bool`, so a caller can no longer treat "didn't crash" as "passed" — a
     `needs_manual_review` beat is exit-code 1 from `main()`, same as any other
     non-pass, so nothing downstream can accidentally compile it in.
   - I did **not** touch `assemble_ep003.py` (Phase 5 Change 1) or add the Level 4/5/6
     checks (Phase 4) — both are flagged as recommended follow-ups requiring your
     separate approval, per "do not modify the production architecture" and
     "implement only the minimum necessary."
2. **`pipeline/config.json`** — added one key, `qa.reference_image:
   "branding/title_characters.png"`, so the reference path isn't hardcoded in
   `qa_vision.py`. No other key changed. No canon, screenplay, or character file
   touched.

**Also created:** `pipeline/tests/test_qa_vision.py` — the regression suite (Phase 6),
using a mocked `anthropic` module since no API key/package is available here.

**Test results:** all 18 tests pass (10 required cases from Phase 6, several split
into sub-tests for clarity, plus the Level 5 story/pacing check as a standalone
deterministic test since it doesn't touch `qa_vision.py`):

```
pipeline/tests/test_qa_vision.py::TestCase1CorrectCharacterPass::test_full_pass PASSED
pipeline/tests/test_qa_vision.py::TestCase2WrongCharacter::test_wrong_character_fails PASSED
pipeline/tests/test_qa_vision.py::TestCase3SubtleDrift::test_single_bad_frame_fails_whole_beat PASSED
pipeline/tests/test_qa_vision.py::TestCase4MissingReferenceImage::test_missing_reference_image PASSED
pipeline/tests/test_qa_vision.py::TestCase4MissingReferenceImage::test_process_records_needs_manual_review PASSED
pipeline/tests/test_qa_vision.py::TestCase5APIFailure::test_api_exception_is_fail_closed PASSED
pipeline/tests/test_qa_vision.py::TestCase5APIFailure::test_process_records_needs_manual_review PASSED
pipeline/tests/test_qa_vision.py::TestCase6MalformedResponse::test_frame_count_mismatch_is_fail_closed PASSED
pipeline/tests/test_qa_vision.py::TestCase6MalformedResponse::test_missing_field_is_fail_closed PASSED
pipeline/tests/test_qa_vision.py::TestCase6MalformedResponse::test_non_json_text_is_fail_closed PASSED
pipeline/tests/test_qa_vision.py::TestCase6MalformedResponse::test_refusal_is_fail_closed PASSED
pipeline/tests/test_qa_vision.py::TestCase7WrongClothingColor::test_clothing_mismatch_fails PASSED
pipeline/tests/test_qa_vision.py::TestCase8WrongProportions::test_proportion_mismatch_fails PASSED
pipeline/tests/test_qa_vision.py::TestCase9HeavyInconsistency::test_all_frames_inconsistent_fails PASSED
pipeline/tests/test_qa_vision.py::TestProcessRoutesToRetryThenFinal::test_exceeding_max_attempts_goes_final PASSED
pipeline/tests/test_qa_vision.py::TestProcessRoutesToRetryThenFinal::test_first_failure_goes_to_retry PASSED
pipeline/tests/test_qa_vision.py::TestCase10StoryPacingWarning::test_high_reuse_ratio_warns PASSED
pipeline/tests/test_qa_vision.py::TestCase10StoryPacingWarning::test_low_reuse_ratio_passes PASSED
18 passed in 0.10s
```

**Running QA against the existing ep003 render again — disclosed limitation:** this
environment has no `ANTHROPIC_API_KEY` and no `anthropic` package installed, so I
cannot actually invoke the real `claude-fable-5` vision call against ep003's real
clips end-to-end. I have **not** faked that result. Instead, per your Phase 2
instruction to reproduce using existing artifacts, I re-examined the same real
frames from Phase 2 (`ep003_beat_02`, `_07`, `_08`, `_16`) side-by-side with
`branding/title_characters.png`, myself, directly — standing in for the vision model
the new code would call. Applying the new design's actual check (each frame judged
individually against the reference, not pooled): `beat_02`'s frames still match the
reference. `beat_07` and `beat_08`'s frames do not — the "Mom" character is
child-proportioned with a different hairstyle than the reference in every sampled
frame from those beats, which is exactly a `consistent: false` result on multiple
individual frames, which by the new `_rollup()` logic fails the whole beat. **The new
system, when actually run, would not give ep003 a clean pass** — this is a reasoned
conclusion from re-applying the new check's logic to real evidence, not an assumption,
but it is not the same as an actual API call and should be verified with a real
`claude-fable-5` run once a key is configured.

---

## PHASE 8 — FINAL REPORT

**A. Exact root cause:** `qa_vision.py` has never executed for any beat in this
project. `assemble_ep003.py` — a separate script — produced the actual ep003 video by
reading clips straight from `pipeline/downloads/` with no QA-status check at all,
bypassing the QA-gated path (`run_pipeline.py`'s `stage_compile()`, which correctly
checks `status == "qa_passed"`) entirely.

**B. Evidence:** three independent, verifiable facts, all still true after this fix
(none of them were touched): every ep003 beat in `queue/approved/` still reads
`"status": "approved"` (the pre-generation status `token_qa_gate.py` writes, not
`"qa_passed"`); those files' modification timestamps exactly match `beats.json`'s
creation time with zero later edits; `pipeline/queue/retry/` — a folder only
`qa_vision.py`'s failure path creates — does not exist.

**C. Files changed:** `pipeline/qa_vision.py` (rewritten), `pipeline/config.json` (one
new key, `qa.reference_image`), `pipeline/tests/test_qa_vision.py` (new). Nothing
else. No canon file, screenplay file, character file, or episode asset was modified,
renamed, or regenerated.

**D. Why the old system passed:** it didn't — there is no false pass, only an absent
check. To the extent "passed" describes what you saw, it's because `assemble_ep003.py`
never asked the question in the first place.

**E. What changed:** (1) the compile-time bypass itself is **not yet fixed** —
`assemble_ep003.py` is unchanged, flagged as Phase 5 Change 1 pending your approval;
(2) `qa_vision.py` itself now fails closed on every error condition instead of
crashing silently; (3) it now loads and compares against the true reference image
instead of judging clips only against themselves; (4) it now judges each frame
individually instead of pooling all 4 into one verdict.

**F. Test results:** 18/18 regression tests pass, covering all 10 required cases from
your Phase 6 spec (see Phase 7 above for the full list and the mocking approach used
in place of a live API key).

**G. Ep003 new QA result:** not run against the live API (no key configured in this
environment) — reasoned by hand-applying the new logic to the real frames already
gathered in Phase 2. Conclusion: `beat_07` and `beat_08` would fail the new check;
`beat_02` would pass. This should be re-verified with an actual `claude-fable-5` call
before you treat it as final.

**H. Remaining weaknesses (honest, not fixed today):**
   - `assemble_ep003.py` still bypasses QA entirely — the actual production gap that
     let ep003 ship is **still open**. Fixing `qa_vision.py` alone does not close it;
     Phase 5 Change 1 is required and is intentionally not done without your
     approval.
   - No cross-beat continuity check exists (Level 4) — the "beige room vs. pastel
     dome" environment drift Phase 2 documented would still not be caught even by the
     fixed `qa_vision.py`, because that drift is between beats, not within one.
   - No story/pacing check (Level 5) is wired into any pipeline stage — Test Case 10's
     logic exists only as a standalone test function, not a running check.
   - The fix has not been run against the real API — see G above.
   - `qa_vision.py`'s retry path rewrites the Kling prompt via the same model call
     that just failed the QA check; that rewritten-prompt quality is itself unverified
     and outside this task's scope.

**I. What should be built next (recommendation, not started):** in priority order —
(1) Phase 5 Change 1, wiring the QA-status guard into `assemble_ep003.py`, since a
fixed checker that nothing calls is exactly today's bug in a new location; (2) a real
end-to-end run of the fixed `qa_vision.py` against ep003's actual clips once an API
key is available, to confirm G above with real model output instead of my manual
stand-in; (3) Level 4 continuity QA, since it's the only design item that directly
targets the environment-drift half of what you reported; (4) the content factory
(BLOBBY CONTENT FACTORY V2) — still gated on your approval per Phase 8 of the
economics report, and now also gated on Change 1 above actually closing the QA
bypass, since building more generation volume on top of a QA gate that's still
structurally bypassable would reproduce this exact problem at larger scale.

---

**STOP. No further engineering proceeds until you review this report. I have not
touched `assemble_ep003.py`, canon, screenplay, or episode files, and have not
started the content factory.**

---

## ADDENDUM — YOUR FOLLOW-UP: "the image should be there for kling to reference in every scene, if not it loses the characters along with their dresses and background"

You're describing the actual upstream cause, and I can now confirm it precisely
against the code and data, not just agree in general terms:

- `character_bible.json`'s own `identity_anchor` rule already says exactly this —
  "EVERY generation featuring Mom or Herpet MUST be image-to-video conditioned on
  [`title_characters.png`] (or on the previous clip's last frame, which chains back
  to it). Text descriptions alone cause identity drift." **This rule has existed in
  the project's own documentation the whole time.** It is a rule about *generation*
  (feeding Kling a start-frame image), not about QA — QA can only catch a violation
  after the fact, it can't prevent one.
- The actual mechanism for following that rule is `extract_last_frame.py` — a manual
  helper that extracts a clip's last frame so a human can upload it into Kling's "Add
  start and end frames" panel for the *next* beat. **This step is manual, browser-side,
  and outside any script's control** — nothing in this codebase calls Kling
  automatically (confirmed earlier in this project: no Kling API client exists here;
  generation happens via browser automation).
- I checked `beats.json` just now, specifically for your claim: **there is no field
  anywhere in the beat schema — not on any of the 16 ep003 beats — recording which
  image (if any) was used to condition that beat's generation.** No
  `start_frame`, `conditioning_image`, `reference_used`, nothing. This means it is
  not just unenforced, it's unrecorded: even after the fact, nobody (including QA)
  can tell whether a given beat was correctly chained to the reference image or fell
  back to text-only, which is exactly the kind of silent gap that produces "gone or
  misrepresented" characters and background with no error, warning, or trace.
- This matches the pattern in what actually drifted: `beat_02` (early in the 11-beat
  run) matches canon; `beat_07`/`beat_08` (mid-run) don't. That's consistent with the
  chain breaking partway through the session — again, unrecorded, so this is a
  reasoned inference from the evidence, not a certainty.

**This is a real, upstream, and larger root cause than what Phase 7 fixed.** The QA
fix I already shipped (this session) makes the *check* trustworthy — it will now
correctly fail a beat that drifted. It does not, and structurally cannot, make the
*generation* reliably use the reference image in the first place — that requires
either (a) a recorded, verifiable step in the generation workflow itself, or (b)
moving image-conditioning enforcement earlier, which is generation-pipeline work, not
`qa_vision.py` work.

I have **not started building this** — it's new functionality touching the
generation/production workflow, which is outside "fix qa_vision.py and only the
minimum necessary" and squarely in "production architecture," which you told me not
to touch in this task. It's already listed as recommendation (3) in Section I above
(Level 4 continuity QA), but your message makes clear the deeper fix is upstream of
that too — at generation time, not just at post-generation QA time. Tell me if you
want this scoped as the next task; if so I'd propose: (1) add a required
`conditioning_image` field to the beat schema so every future generation records what
it was actually anchored to, (2) make that field's absence a hard block at the QA gate
(Level 1 technical QA) rather than something vision QA has to infer, (3) leave the
actual Kling upload step manual for now since no API exists, but make the manual
workflow docs/checklist explicit about which image goes in which slot per beat.

---
---

# ROUND 2 — POST-VROOM-CANON RE-INVESTIGATION

Produced 2026-08-23, after VROOM_CANON_MIGRATION.md was approved. Everything above
this line is the round-1 investigation and is left intact as historical record — it's
still accurate about what it found at the time. This section is the requested,
self-contained final report for the round-2 task: re-verify the QA system now that
Vroom is canonical, separate presence from identity from appearance from continuity,
name the specific defining characteristics to check, make every uncertain condition
fail closed, and implement only the smallest safe fix. No credits spent, no video
regenerated, no screenplay changed, no production architecture changed, no additional
characters renamed.

## PHASE 1 — TRACE CURRENT QA (answers against the actual code, right now)

1. **What video/frame data is actually inspected?** JPEG frames extracted from the
   beat's downloaded MP4 via `ffmpeg`, plus the single reference image
   `branding/title_characters.png`. No audio, no full video, no compressed/re-encoded
   copy — the frames come straight from the source file.
2. **How many frames are sampled?** `CONFIG["qa"]["keyframes_per_clip"]` — 4 by
   default. A new hard floor: `MIN_KEYFRAMES = 2` — `extract_keyframes()` now raises
   `QANeedsManualReview` before attempting extraction if the configured count is
   below that, so "insufficient frame samples" (Phase 4's list) is enforced in code,
   not just documented.
3. **Which frames are sampled?** Evenly spaced across the clip's duration:
   `ts = duration * (i + 0.5) / count` for `i` in `range(count)` — e.g. for 4 frames
   on a 10s clip: ~1.25s, 3.75s, 6.25s, 8.75s.
4. **At what resolution?** Whatever `ffmpeg -frames:v 1 -q:v 2` extracts natively from
   the source clip — no explicit resize/downscale step exists in `extract_keyframes()`,
   so frames are sent at the source video's native resolution.
5. **What canonical Vroom reference is used?** `branding/title_characters.png`, named
   by `config.json`'s `qa.reference_image` key, loaded by `_load_reference_image()`.
   Same file used throughout this project (confirmed against two other real assets,
   `output/Intro Video.mp4` and `output/Intial_v1.mp4`, both matching it) — the
   Vroom rename did not touch this image, only the text label.
6. **Are references actually loaded?** Yes — `_load_reference_image()` reads the file
   bytes and includes it as a labeled "REFERENCE" image in every vision call.
   Missing/unreadable file raises `QANeedsManualReview` rather than silently
   proceeding without it (this was the round-1 fix; still true).
7. **What vision model is used?** `config.json → models.qa_vision` = `"claude-fable-5"`,
   with `fallback: "claude-opus-4-8"` via the SDK's `fallbacks` parameter.
8. **What exact prompt is sent?** See `vision_qa()`'s `content` list: the labeled
   REFERENCE image, each CLIP FRAME labeled and interleaved, then one text block that
   (a) instructs the model to refer to the protagonist only as "Vroom", (b) asks for
   four separate per-frame judgments — `character_present`, `identity_correct`, a
   `traits` object with six named characteristics, and `confidence` — explicitly
   telling the model to use `confidence: "low"` honestly rather than guess, (c) the
   `expected` character list built from the bible (aliases stripped before display),
   (d) the actual historical `kling_prompt` text verbatim as forensic context, and
   (e) instructions for `dream_world_ok` and `prompt_rewrite`. Full text is in the
   code; not reproduced verbatim here to avoid drift between this report and the file.
9. **What exact response is returned?** A JSON object matching `VERDICT_SCHEMA`:
   `frame_verdicts` (one entry per frame, each with `character_present`,
   `identity_correct`, `confidence`, a `traits` object with six enum values, and
   `issues`), `dream_world_ok`, and `prompt_rewrite`. Enforced server-side via
   `output_config.format.json_schema` — not just requested in prose.
10. **How is the response parsed?** `json.loads()` on the first `text`-type content
    block; `StopIteration`/`JSONDecodeError` both raise `QANeedsManualReview`.
11. **How does the result become PASS/FAIL?** `_rollup()` — see Phase 5 below for the
    full logic. Short version: any frame with a definite failure (character absent,
    wrong identity, or a trait marked `mismatch`) → FAIL. No definite failure but some
    frame reports low confidence or `insufficient_evidence` on any trait →
    NEEDS_MANUAL_REVIEW. Only when every frame is both definite and clean → PASS.
12. **What thresholds are used?** None, still. This remains a holistic per-frame
    judgment (now four separate judgments per frame instead of one), not a numeric
    similarity score with a cutoff. There is nothing to "tune" in the Phase 8 sense —
    which is also why round 1 and round 2 did not touch any threshold value, because
    none exists.
13. **What happens when the model is uncertain?** It's asked to report
    `confidence: "low"` and/or `traits: "insufficient_evidence"` explicitly, and both
    route to NEEDS_MANUAL_REVIEW, never PASS.
14. **What happens when the API fails?** Any exception from the `create()` call
    (network, auth, rate limit, timeout, model unavailable) is caught by a broad
    `except Exception` and converted to `QANeedsManualReview`. A `timeout=60`s is now
    also passed explicitly to the call so a hang can't block the pipeline indefinitely
    without at least surfacing as a review case once it does time out.
15. **What happens when a reference is missing?** `QANeedsManualReview` before any API
    call is made (verified by a test that asserts the mocked API is never invoked).
16. **What happens when parsing fails?** Missing required fields, a frame-count
    mismatch between what was sent and what came back, or non-JSON response text —
    all three raise `QANeedsManualReview` explicitly, in addition to the generic
    catch-all backstop in `process()` for anything unanticipated.

**New in round 2, added to the fail-closed list beyond round 1's coverage:**
insufficient frame samples (`MIN_KEYFRAMES` floor), unknown character (a beat naming
someone absent from the bible now raises `QANeedsManualReview` instead of silently
evaluating an empty expected-character list), and explicit subprocess/API timeouts.

## PHASE 2 — REPRODUCE THE FALSE PASS (real ep003 frames, evidence-record format)

Same disclosed limitation as round 1: no `ANTHROPIC_API_KEY`/`anthropic` package is
available in this environment, so "MODEL RESPONSE" below is my own direct visual
judgment applying the new prompt's exact four-part rubric (presence / identity /
six named traits / confidence) to the real frames — standing in for the vision model,
not a live API call. I re-viewed the frames fresh for this report rather than reusing
memory from round 1.

**FRAME: `ep003_beat_02`, frame 0 (~1.25s into the clip)**
- REFERENCE: `branding/title_characters.png` — adult woman, low side ponytail,
  deep-green tee with light-green smiley outline; boy, 6, swoopy chestnut hair,
  dark-green tee, khaki pants.
- EXPECTED: Vroom, Mom (both listed in this beat's `characters`).
- MODEL RESPONSE (my direct judgment): Mom — adult proportions, ponytail, green tee
  with a smiley graphic, visibly taller than the boy, standing in the doorway of a
  naturalistic beige room. Vroom — short dark tousled/spiky hair (not clearly the
  "swoopy... to the side" style described in the bible, but close enough to be a
  reasonable render), green tee, child proportions correctly smaller than Mom.
  `character_present`: true for both. `identity_correct`: true for both.
  `traits`: body_proportions=match, clothing_colors=match, clothing=match,
  facial_characteristics=match; hair=insufficient_evidence for Vroom (style is
  ambiguous vs. the "swoopy" description, not a confident mismatch), match for Mom.
  `confidence`: high for Mom, medium for Vroom (due to the hair ambiguity).
- PARSED RESULT: no frame-level failure; one `insufficient_evidence` trait.
- FINAL QA DECISION (this frame alone): would not force a FAIL by itself, but
  contributes an uncertainty flag.

**FRAME: `ep003_beat_07`, frame 0 (~6.5s into the clip, chorus beat)**
- REFERENCE: same as above.
- EXPECTED: Vroom, Mom, Zoom-Bot.
- MODEL RESPONSE: the smaller figure (presumably Vroom) is broadly consistent with
  the beat_02 rendering — dark hair, green tee. The **second figure — the one the
  beat's own `characters` list and `kling_prompt` call "Mom" — is rendered as a child:
  similar height and body proportions to the boy standing next to her, a rounder
  child's face, a high ponytail (not the canonical low side ponytail), standing in a
  pastel-pink/lavender domed archway room, not the beige room from beat_02.**
  `character_present`: true. `identity_correct` for "Mom": **false** — this is not a
  subtle judgment call; side by side with the reference, this is a child-proportioned
  character, not the adult woman. `traits` for "Mom": body_proportions=mismatch,
  hair=mismatch (high ponytail vs. low side ponytail), facial_characteristics=mismatch
  (child face vs. adult face), clothing=match (still a green smiley tee),
  clothing_colors=match. `confidence`: high (this is a clear, not marginal, drift).
- PARSED RESULT: definite failure on the "Mom" character in this frame.
- FINAL QA DECISION (this frame alone): **FAIL.**

**FRAME: `ep003_beat_08`, frame 0 (~1.25s into the clip)**
- REFERENCE: same as above.
- EXPECTED: Vroom, Mom, Zoom-Bot.
- MODEL RESPONSE: both figures read as children in this frame — the "Mom" character
  (right, green smiley tee, wavy shoulder-length hair with a small green
  accessory/earring) is unambiguously child-proportioned and child-faced, more
  strongly than in beat_07. No adult figure is present in this frame at all.
  `character_present` for "Mom": arguably true (a character wearing her outfit is
  present) but `identity_correct`: **false** — same reasoning as beat_07, more
  pronounced. `traits`: body_proportions=mismatch, facial_characteristics=mismatch,
  hair=mismatch, clothing=match, clothing_colors=match. `confidence`: high.
- PARSED RESULT: definite failure.
- FINAL QA DECISION (this frame alone): **FAIL.**

**FRAME: `ep003_beat_16`, frame 0 (~2:25 into the episode, ending beat)**
- REFERENCE: same as above.
- EXPECTED: Vroom, Mom, Zoom-Bot.
- MODEL RESPONSE: partial recovery — "Mom" here reads closer to adult again (taller
  relative to Vroom, longer hair worn loose rather than the child's high ponytail from
  beat_07/08), in a light-lavender room (a third distinct environment from beat_02's
  beige room and beat_07/08's pink dome). Still not a confident match to the specific
  low-side-ponytail, green-outline-smiley reference — the hairstyle is loose/down, not
  the canonical ponytail. `character_present`: true. `identity_correct`: uncertain
  rather than a clean true/false — closer to canon than 07/08 but the hairstyle
  genuinely differs from the reference. `traits`: hair=mismatch (loose vs. ponytail),
  body_proportions=insufficient_evidence (closer to adult but not a confident call),
  facial_characteristics=insufficient_evidence. `confidence`: low.
- PARSED RESULT: low confidence, no confident pass.
- FINAL QA DECISION (this frame alone): **NEEDS_MANUAL_REVIEW** (not a clean pass —
  this is exactly the "subtle drift" case, distinguishable from beat_07/08's clear
  FAIL).

**Beat-level rollup (worst-of-frames, per `_rollup()`):**
- `ep003_beat_02` → based on this one frame, would likely PASS or draw one
  low-severity uncertainty flag (real judgment would sample 4 frames, not 1; this is
  illustrative, not a full re-run).
- `ep003_beat_07` → **FAIL** (definite "Mom" identity/proportions/hair mismatch).
- `ep003_beat_08` → **FAIL** (definite "Mom" identity/proportions/hair mismatch, more
  severe than beat_07).
- `ep003_beat_16` → **NEEDS_MANUAL_REVIEW** (partial recovery, not a confident match,
  correctly not auto-passed either).

This is consistent with round 1's finding and sharpens it: the "Mom" character is the
specific point of failure, the drift is a real proportions/hair/face mismatch (not
merely "different lighting" or a benign camera-angle effect), and it's most severe in
the two beats using the pastel-dome environment (beat_07, beat_08) — which is also a
separate, real environment-continuity problem the current per-clip check still cannot
catch on its own (see Phase 7).

## PHASE 3 — TEST THE NEW VROOM IDENTITY

`_resolve_expected_characters()` matches a beat's character list against the bible's
`name` field OR its `aliases` list, case-insensitively. A beat listing `"Herpet"`
(any historical ep003 beat) and a beat listing `"Vroom"` (any new beat) both resolve
to the same bible entry. Verified directly: `expected_for_prompt` strips `aliases`
and `canon_note` before building the prompt, so the "EXPECTED CHARACTERS" block the
model sees — its actual canonical-identity reference — only ever contains
`"name": "Vroom"`, never `"Herpet"`. The verbatim historical `kling_prompt` text
(shown separately as forensic context, e.g. "Herpet stands in the middle of...") is
allowed to say "Herpet" since it's quoted real production data, not a canon
assertion — scrubbing it would misrepresent what was actually sent to Kling. Two
tests (`TestVroomCanonMigrationAliasMatching`) confirm both the resolution and the
display behavior; both pass.

## PHASE 4 — FAIL CLOSED (full checklist against the code)

| Condition | Result | Where enforced |
|---|---|---|
| missing reference | `needs_manual_review` | `_load_reference_image()` |
| missing frame (extraction fails/times out) | `needs_manual_review` | `extract_keyframes()` |
| insufficient frame samples | `needs_manual_review` | `MIN_KEYFRAMES` check in `extract_keyframes()` |
| vision API failure | `needs_manual_review` | `except Exception` around `client.beta.messages.create()` |
| timeout | `needs_manual_review` | `timeout=` on both `subprocess.run()` calls and the API call; `subprocess.TimeoutExpired` explicitly caught |
| malformed model response | `needs_manual_review` | missing-field / frame-count-mismatch / non-JSON checks in `vision_qa()` |
| parser failure | `needs_manual_review` | `json.JSONDecodeError` / `StopIteration` handling |
| unknown character | `needs_manual_review` | `_resolve_expected_characters()` raises on any unresolved name |
| insufficient evidence | `needs_manual_review` | any `traits` value of `"insufficient_evidence"` routes to review in `_rollup()` |
| low confidence | `needs_manual_review` | any frame `confidence: "low"` routes to review in `_rollup()` |
| unavailable model | `needs_manual_review` | covered by the same broad API-exception handler as "vision API failure" — a model-unavailable error from the SDK is still just an exception |

All 11 conditions are backed by a passing regression test (see Phase 8).

## PHASE 5 — SEPARATE PRESENCE FROM CONSISTENCY

The response schema now has four genuinely separate fields per frame instead of one
pooled boolean:
- **A. Character present** — `character_present: bool`.
- **B. Correct identity** — `identity_correct: bool | null` (null only when not
  present).
- **C. Canonical appearance consistency** — the `traits` object (Phase 6).
- **D. Shot-to-shot continuity** — a separate function and API call entirely
  (`continuity_qa()`, Phase 7), not folded into the per-clip frame verdicts.

`_rollup()` treats presence and identity as hard gates (either one being false is an
automatic FAIL for that frame, no averaging), traits as a checklist where any single
`mismatch` is also a hard FAIL, and any `insufficient_evidence`/low confidence as a
review trigger, never a pass. A character merely being present with correct identity
but one mismatched trait still FAILs the beat — verified directly by
`test_present_and_identity_correct_but_one_trait_mismatch_fails`.

## PHASE 6 — CHARACTER CONSISTENCY (defining characteristics)

`TRAIT_NAMES = ["hair", "clothing", "clothing_colors", "body_proportions",
"facial_characteristics", "distinctive_features"]` — taken directly from
`character_bible.json`'s own `visual`/`visual_short` text for Mom and Vroom (hair
style and color, tee color/graphic, khaki pants, body proportions implied by "6 years
old" vs. "early 30s", specific facial features called out in the bible text), nothing
invented beyond naming these six axes explicitly instead of leaving them folded into
one freeform "consistent" judgment. Each trait is independently `match` / `mismatch`
/ `insufficient_evidence` / `not_applicable` per frame — a trait the model can't
reliably judge in a given frame (occluded, camera angle, low light) is reported as
`insufficient_evidence`, which routes to NEEDS_MANUAL_REVIEW rather than being
silently treated as a pass on that trait.

## PHASE 7 — SHOT-TO-SHOT CONTINUITY

Implemented as `continuity_qa()` — a second, smaller vision call comparing the
previous beat's last frame against the current beat's first frame for unexplained
changes in clothing, colors, hair, body proportions, facial appearance, accessories,
environment, and props. It is **optional and additive**: `process()` gained an
optional `previous_video` parameter; when omitted, behavior is identical to before
continuity support existed. When supplied, a `consistent: false` result at high
confidence forces the beat to FAIL; a `low` confidence result routes to
NEEDS_MANUAL_REVIEW rather than guessing.

**Important limitation, stated plainly:** nothing currently *calls* `process()` with
`previous_video` set — no pipeline stage passes in the previous beat automatically.
Wiring that up (deciding which beats are "adjacent" per the screenplay, tracking
beat order, passing the right video path) is production-pipeline work, which this
task's constraints ("do not change the production architecture") put out of scope.
The capability exists and is tested; it is not yet exercised end-to-end by any
running system. This is the same class of gap as round 1's Phase 5 Change 1
(`assemble_ep003.py` bypassing QA entirely) — a correct check that nothing calls yet.

## PHASE 8 — REGRESSION TESTS (no threshold-tuning)

No threshold was raised, lowered, or added anywhere in this round — there is still no
numeric similarity score in this system, only per-frame categorical judgments
(`match`/`mismatch`/`insufficient_evidence`, `present`/`absent`,
`high`/`medium`/`low` confidence) evaluated holistically by the vision model against
a real reference image. "Do not over-tune" was satisfied by not having anything
tunable to begin with, not by restraint against a temptation that doesn't exist in
this design.

24 tests, all passing, covering the 10 required Phase 8 cases plus the additional
Phase 4 conditions, Phase 3 alias behavior, and Phase 5 presence/identity/trait
separation:

```
TestCase1CorrectVroomPass::test_full_pass PASSED
TestCase2WrongCharacter::test_wrong_character_fails PASSED
TestCase3MajorDrift::test_major_drift_fails PASSED
TestCase4SubtleDrift::test_subtle_drift_needs_review PASSED
TestCase5WrongClothing::test_wrong_clothing_fails PASSED
TestCase6WrongColors::test_wrong_colors_fails PASSED
TestCase7MissingReference::test_missing_reference_image PASSED
TestCase7MissingReference::test_process_records_needs_manual_review PASSED
TestCase8APIFailure::test_api_exception_is_fail_closed PASSED
TestCase8APIFailure::test_process_records_needs_manual_review PASSED
TestCase9MalformedResponse::test_frame_count_mismatch_is_fail_closed PASSED
TestCase9MalformedResponse::test_missing_field_is_fail_closed PASSED
TestCase9MalformedResponse::test_non_json_text_is_fail_closed PASSED
TestCase9MalformedResponse::test_refusal_is_fail_closed PASSED
TestCase10SevereContinuityBreak::test_continuity_break_fails PASSED
TestUnknownCharacter::test_unknown_character_needs_review PASSED
TestInsufficientFrameSamples::test_below_minimum_keyframes_needs_review PASSED
TestSubprocessTimeout::test_ffprobe_timeout_is_fail_closed PASSED
TestVroomCanonMigrationAliasMatching::test_legacy_herpet_beat_matches_vroom_bible_entry_and_displays_vroom PASSED
TestVroomCanonMigrationAliasMatching::test_new_vroom_beat_matches_directly PASSED
TestPresenceVsIdentityVsAppearance::test_character_absent_fails_even_with_no_other_issues PASSED
TestPresenceVsIdentityVsAppearance::test_present_and_identity_correct_but_one_trait_mismatch_fails PASSED
TestStoryPacingCapabilityCheck::test_high_reuse_ratio_warns PASSED
TestStoryPacingCapabilityCheck::test_low_reuse_ratio_passes PASSED
24 passed in 0.07s
```

**Ep003 re-run:** same disclosed limitation as round 1 — no live API key in this
environment. Phase 2 above is the honest substitute: hand-applying the exact new
rubric to real frames, not a live call. Based on that, `beat_07` and `beat_08` would
FAIL, `beat_16` would draw NEEDS_MANUAL_REVIEW, and `beat_02` looks closest to a pass
on the single frame sampled here (a full run samples 4 frames per beat, which could
surface more). **The new system would not give ep003 a clean pass.** This should
still be confirmed with a real `claude-fable-5` call before being treated as final.

## PHASE 9 — STORY QUALITY GAP (documented only, not implemented)

Current capability, checked directly against the code: **one standalone function**,
`chorus_ratio_warning()` in the test file — computes the fraction of beats whose
status is `"reuse"` and flags `STORY_PACING_WARNING` above a threshold. That is the
entire extent of automated story-quality capability in this project.

Explicitly checked, and explicitly absent:
- **Repetitive beats** (beyond raw literal reuse) — no capability. Nothing compares
  beat *actions* for similarity; only exact-reuse (`status: "reuse"`, same source
  clip) is counted.
- **Weak hook** — no capability. Nothing evaluates the opening beat's engagement
  quality.
- **Weak escalation** — no capability. Nothing models the screenplay's structure or
  rising action.
- **Excessive reuse** — partially covered by the ratio check above, but that function
  is not wired into any pipeline stage or QA gate; it exists only as a test.
- **Weak payoff** — no capability.
- **Repetitive dialogue** — no capability. Nothing compares dialogue/lyric text across
  beats for repeated phrasing.
- **Unnecessary duration** — no capability. Nothing flags an episode as too long
  relative to its content density.

This matches your own feedback earlier in this project ("lot of wasted credits and
video that does not meet quality requirements also gets boring...repetitive
screenplay") — that feedback identified a real, still-completely-unaddressed gap.
Per your instruction, none of this was implemented in this task.

## PHASE 10 — IMPLEMENTATION SUMMARY

**Files changed:** `pipeline/qa_vision.py` (substantially extended — new schema,
`_resolve_expected_characters()`, `_rollup()` 3-way outcome, `continuity_qa()`,
`extract_last_frame_at()`/`extract_first_frame_at()`, `MIN_KEYFRAMES`, timeouts) and
`pipeline/tests/test_qa_vision.py` (rewritten to match, 24 tests). Nothing else —
`character_bible.json`, `config.json`, the screenplay, `assemble_ep003.py`, and every
other file from round 1's canon migration are untouched in this round.

---

## FINAL REPORT

**1. Exact root cause:** unchanged from round 1 and still the dominant fact:
`qa_vision.py` never executed for ep003 at all — `assemble_ep003.py` bypassed it
entirely by reading clips straight from `pipeline/downloads/`. This round adds a
second, real finding: even a correctly-*executing* version of the old design (single
pooled boolean, no reference image) would likely have missed the specific "Mom"
proportions/hair drift found in Phase 2, because it never compared against a true
reference and never separated presence from identity from per-trait consistency.

**2. Evidence:** round 1's three independent facts (status never `qa_passed`, no
`video_file` field, no `queue/retry/` folder — still true, unchanged) plus this
round's Phase 2 frame-by-frame evidence records showing the "Mom" character's
identity, body proportions, and hairstyle drifting sharply in `beat_07`/`beat_08`
relative to both `beat_02` and the canonical reference image.

**3. Why the old system passed:** it didn't run — there was no pass, only an absent
check (same finding as round 1, reconfirmed).

**4. Files changed:** `pipeline/qa_vision.py`, `pipeline/tests/test_qa_vision.py`.
(Round 1 additionally touched `config.json`'s `qa.reference_image` key, which this
round reuses unchanged. The Vroom canon migration touched `character_bible.json`,
`config.json`'s `ending_anchor`, and `extract_last_frame.py`'s docstring, all
separately approved and already delivered.)

**5. New behavior:** four separate judgment axes per frame instead of one pooled
boolean; six explicitly named appearance traits instead of a freeform description;
an honest confidence signal that routes low-confidence and insufficient-evidence
results to manual review instead of a guess in either direction; alias-aware
character resolution so Vroom is the displayed canonical identity even against
legacy "Herpet"-labeled historical beats; an optional shot-to-shot continuity check;
and explicit timeouts plus an unknown-character guard added to the fail-closed list.

**6. Regression test results:** 24/24 passing (Phase 8 above).

**7. Ep003 result:** not run against the live API (no key in this environment).
Hand-applying the new rubric to real frames (Phase 2): `beat_07` and `beat_08` would
FAIL on the "Mom" character's identity/proportions/hair; `beat_16` would draw
NEEDS_MANUAL_REVIEW; `beat_02` is closest to a clean pass on the frame sampled. This
needs a real API run to confirm, which I've flagged rather than assumed.

**8. Remaining weaknesses:** `assemble_ep003.py` still bypasses QA entirely and is
still untouched (out of scope, needs your separate approval); the continuity check
exists but nothing calls it yet — no pipeline stage passes `previous_video`; the
story-quality gap documented in Phase 9 is completely unaddressed; this fix has not
been verified against the real API; the retry path's prompt-rewrite quality is
itself unverified, same caveat as round 1.

**9. Recommended next engineering task:** in order — (1) a real end-to-end run of
this fixed `qa_vision.py` against ep003's actual clips once an API key is available,
to replace Phase 2's hand-applied judgment with a real one; (2) wiring
`assemble_ep003.py` (or its replacement) to actually check `qa_passed` status, since
a correct checker nothing calls is exactly today's bug in a new location; (3) wiring
the continuity check into whatever calls `process()` per-beat, with real
previous-beat tracking; (4) the story-quality capability from Phase 9, which remains
completely unbuilt.

**Why did QA say PASS when a human could see the problem?** Because the QA script
that was supposed to check this never ran at all for ep003 — `assemble_ep003.py`
compiled the final video directly from downloaded clips with no status check,
so there was no PASS verdict to begin with, only silence where a check should have
been. Separately and additionally, this round's re-investigation found that even a
version of the check which *did* run under the old (pre-round-1) design would have
been weak evidence at best: it compared a clip only to its own other frames, never to
the real reference image, and collapsed presence, identity, and appearance into one
undifferentiated "consistent" boolean — exactly the design that could plausibly wave
through a child-proportioned "Mom" as "internally consistent" without ever asking
whether she matched the actual canonical Mom.

---

**STOP. No credits spent, no video regenerated, no screenplay changed, no production
architecture changed, no additional characters renamed. Awaiting your review before
the content factory begins.**
