# BLOBBY CONTENT FACTORY V2 — DESIGN ONLY (no implementation)
Produced 2026-08-23. This is an architecture proposal, not code. Nothing here has
been built, connected, or run. No canon changed, no credits spent, no files renamed.

---

## PHASE 3 — THE 80/20

Ranked by supporting evidence. Anything not directly measurable is labeled ESTIMATE.

1. **Character-consistency failure reaching the final render, undetected by QA —
   EVIDENCE-BACKED, likely the single biggest quality/trust problem.** You directly
   observed frame-to-frame character drift in the actual footage. `qa_vision.py`
   exists specifically to catch this and reported zero failures across all 11 ep003
   generations. A QA gate that silently passes the exact failure it exists to catch is
   worse than no gate — it creates false confidence. This alone could explain why
   episodes need human "days" of review/redo even after the technical pipeline
   finishes in ~70 minutes.
2. **Kling token budget consumption — EVIDENCE-BACKED, 44% of monthly budget on one
   episode.** 1,320 of 3,000 monthly tokens went to ep003 alone (11 generations × 120
   tokens). At that rate, roughly 2 episodes like ep003 are the realistic monthly
   ceiling under the current budget, full stop — this is a hard scaling wall, not a
   soft inefficiency.
3. **System A's broken partial-regeneration feature — EVIDENCE-BACKED (code-level
   bug, not estimate).** `feedback_processor.py` claims scene-level re-render but
   `generator.py` regenerates every scene regardless. Every revision costs a full
   re-render's worth of time, in the one system that's supposed to be the cheap/fast
   option.
4. **System A's crash-and-continue failure mode — EVIDENCE-BACKED.** The one real run
   on file crashed mid-render (scene_005, `ManimColor.interpolate` on a raw string)
   and the pipeline did not stop — it continued and exported an apparently-complete
   but actually-broken video. A human has to catch this by watching the output, since
   nothing in the pipeline flags it.
5. **System B's version mismatch (master_script.json v2 vs. the Kling-era artifacts
   actually on disk) — EVIDENCE-BACKED.** Whatever screenplay/generator standard is
   "current" is ambiguous right now. Building new automation on top of an
   internally-inconsistent system multiplies confusion.
6. **Manual Kling-UI operation per beat — ESTIMATE, plausible major time sink not
   directly measurable from files.** 11 real, separate human/agent actions (paste
   prompt, wait for render, download, verify) per episode, with no API automation.
   Even at a few minutes of attention each, this is real recurring labor that doesn't
   show up in the ~70-minute file-timestamp window if it happened across multiple
   sessions in practice.
7. **No cross-episode asset library — EVIDENCE-BACKED absence.** Within-episode reuse
   works (beat_07/08 saved 480 tokens on ep003 alone), but nothing persists a "Zoom-Bot
   hero shot" or "Herpet establishing shot" for *future* episodes to reuse — every new
   episode currently starts every non-chorus beat from zero, even when a near-identical
   shot (e.g., another "messy room reveal") may already exist from a prior episode.

**Ranking rationale:** #1 and #2 are ranked highest because they're both hard,
evidence-backed constraints that block scaling regardless of how much automation is
added on top — a broken QA gate erodes trust in every future episode, and a 44%
per-episode token burn rate caps total output no matter how efficient the rest of the
pipeline becomes. #6's true magnitude is unconfirmed and should be measured (not
assumed) before being treated as a top priority.

**8. Screenplay craft quality / repetitiveness — USER-REPORTED, not yet file-evidenced,
but treated as real and high-priority.** You flagged that the finished video feels
repetitive and boring in places, on top of the visual consistency problem — i.e., even
where the pipeline technically "worked" (11/11 beats passed QA, assembled cleanly), the
*writing* itself isn't good enough. Looking at `master_script_v1_backup.json`'s actual
structure, this tracks: the 10-beat template is rigid (hook → problem → exploration →
song → resolution → recap → interactive → goodbye) and the CHORUS-reuse pattern that
saves tokens (item in Phase 6/beat_07/beat_08 reuse) also means the *same visual beat
repeats 3 times verbatim* in one 2:35 episode — a real, structural tension between
"cheap via reuse" and "doesn't feel repetitive." This is not a QA-script problem, it's
a **screenplay-writing quality problem**, and it needs to be a first-class Gate 1/Gate 5
criterion, not just a safety/schema check (see Gate updates below). Ranked here rather
than at the top only because it isn't independently file-evidenced the way #1-#7 are —
but given how directly it targets the actual thing you watch and judge, it should be
treated as equally urgent in practice.

---

## PHASE 4 — BLOBBY CONTENT FACTORY V2 (design only)

```
IDEA
  → CHEAP STORY TEST        ($0, text only)
  → CHEAP VISUAL PROTOTYPE  (near-$0, reused/placeholder assets only)
  → PERFORMANCE/QUALITY GATE (human or lightweight automated check)
  → FULL SCREENPLAY         ($0–low, one Claude call, schema-locked to the Bible)
  → ASSET REUSE PASS        ($0 — checks the asset library BEFORE any new shot is planned)
  → MINIMUM EXPENSIVE SHOTS (only what reuse genuinely cannot cover)
  → FINAL VIDEO             (assembly, same ffmpeg-based approach already proven in assemble_ep003.py)
  → ANALYTICS               (real YouTube data on the finished, published episode)
  → LEARNING                (feeds winning patterns back into IDEA scoring)
```

Core principle enforced structurally, not just by policy: **a screenplay existing is
never sufficient to trigger expensive generation.** Every shot must pass through the
asset-reuse check first; only shots that fail reuse *and* pass the Gate 3 cost
estimate proceed to Gate 4. This directly targets 80/20 items #2 and #7 above.

The QA failure (80/20 item #1) is addressed structurally too: Gate 5 in this design
is not a rubber-stamp — see Phase 5 below for why it must include an independent
consistency check separate from whatever check produced the false-pass on ep003.

---

## PHASE 5 — COST GATES

**GATE 0 — IDEA.** Cost: $0. Output: a scored concept (reusing the scoring rubric
already built in `03_CONTENT_ENGINE/SCORING_RUBRIC.md`). No generation of any kind.

**GATE 1 — STORY.** Cost: $0. A short beat outline / table-read text only (Tier 0 of
the existing `04_PROTOTYPE_SYSTEM/PROTOTYPE_PLAYBOOK.md`). Tests premise clarity and
payoff before anything visual exists. **Per your feedback, this gate must explicitly
score writing craft, not just premise/safety**: is the pacing varied (not the same
beat-shape as the last 3 episodes), is the humor actually funny read aloud, does the
reused-chorus structure (Phase 6/8) risk feeling repetitive in THIS specific story,
and would a strong children's writer call this scene boring. A screenplay that is
technically safe and schema-valid but reads flat should fail this gate, not just a
schema check — this is the direct fix for your "boring/repetitive" report.

**GATE 2 — 10–15 SECOND PROTOTYPE.** Cost: extremely low. Built from existing/reused
assets wherever possible (System A renders, or previously-generated Kling clips from
the asset library — Phase 6). Only a genuinely novel hook shot would need a single new
cheap generation here, and only if nothing in the asset library is close enough.

**GATE 3 — FULL PREPRODUCTION.** Still $0 in generation spend. Outputs: full
screenplay, shot list, an explicit asset plan (which shots map to reusable library
assets vs. need new generation), and a cost estimate in tokens/dollars. This is where
the "screenplay exists ≠ generate everything" rule is enforced on paper before Gate 4.

**GATE 4 — EXPENSIVE GENERATION.** Only shots the Gate 3 asset plan marked as
genuinely new proceed here. Before any generation starts, display:
```
TOTAL SHOTS:            <n>
REUSABLE:                <n>  (from asset library, $0)
CHEAP:                   <n>  (System A / placeholder, near-$0)
EXPENSIVE:               <n>  (require new Kling/Flow generation)
EXPECTED GENERATION ATTEMPTS:  <n × avg attempts, historically ~1.0 per ep003 evidence>
EXPECTED COST:           <n × 120 tokens (real $ unknown — see economics audit gap)>
EXPECTED HUMAN TIME:     <estimate, labeled as such — no hard data exists yet to compute this precisely>
```
Requires explicit human approval before a single generation credit is spent — this is
non-negotiable per your standing rule from the Bible (section 7.7, human review before
publish) extended one step earlier, to before spend.

**GATE 5 — FINAL QA.** Must check, at minimum: character consistency, continuity,
screenplay adherence, visual quality, audio, pacing, copyright/IP risk, repetitive-
content risk. **Given the ep003 finding, this gate cannot be "run qa_vision.py and
trust the attempts count."** It needs either (a) a second, independent consistency
check (different method/model than whatever ran on ep003) or (b) a mandatory human
visual spot-check on top of the automated pass, specifically because the existing
automated check already demonstrated a false pass on real footage.

**GATE 6 — PUBLISH.** Human approval required, matching the existing
`upload_package.json` human-review gate and Bible section 7.7. Not automated in V2,
by design, matching the existing repeated-content/AI-scrutiny risk noted in
`standards_check_latest.json`.

---

## PHASE 6 — ASSET LIBRARY (design only, nothing generated)

| Category | What should eventually exist | Notes from evidence |
|---|---|---|
| Characters | Canonical reference images/clips per character, per system (System A blob renders; System B Kling identity-anchor frames) | `title_characters.png` already serves this role for Mom/Herpet in System B — extend the pattern to Zoom-Bot and to System A's roster |
| Expressions | Happy/sad/excited/curious/scared/loving, per character | System A already has this as *code* (`EMOTIONS` dict in `characters/config.py`) — genuinely reusable today, $0 cost, just needs to be exposed to System B's planning step too |
| Poses | Standing, sitting, reaching, waving, etc. | Not currently cataloged in either system — new work |
| Actions | Button-press, chase, high-five, freeze-dance, etc. | ep003 already generated several of these (beat_03 button-press, beat_16 high-five) — should be the first library entries, since they're proven-good, paid-for footage sitting unused after this one episode |
| Environments | Playroom, garden, forest, meadow, night sky, etc. | System A's `scenes/*.py` already covers 9 environments as reusable code templates — real existing asset, currently invisible to System B's planning |
| Props | Toy box, crayons, magnifying glass, etc. | Not cataloged — new work |
| Camera movements | Low dolly, hero shot push-in, chase-follow | ep003's beats already demonstrate several (beat_04 dolly, beat_05 hero shot) — catalog from existing prompts before writing new ones |
| Transitions | Cut, cross-dissolve, wipe | `config.py` already defines `TRANSITION_DURATION` — extend into a named library |
| SFX | Beeps, whirs, sparkle chimes | Not cataloged — new work |
| Music | Signature jingle (already reused), song beds per mood | Signature jingle proven reusable today (System A); per-mood song beds are new work |
| Voice elements | Character voice profiles (Edge-TTS voice IDs already defined in `config.py` `VOICES`) | Already exists as config — just needs to be treated as a first-class library asset, not buried in a settings file |

**Guiding goal restated:** every new episode should get cheaper to plan than the last
one, because more of its shot list resolves to "already have this" rather than "must
generate this." Nothing above should be generated yet — this is the catalog to build
toward.

---

## PHASE 7 — MODEL ASSIGNMENT

| Tool | Assigned role | Why (evidence-based) |
|---|---|---|
| **Claude** | Showrunner, story, screenplay, continuity, production planning, QA orchestration | Already the role `creative_director.py` gives to an Anthropic model (`claude-fable-5`) in System B — extend this, don't replace it |
| **Gemini** | Trend research, competitor analysis, audience/topic research, analytics analysis, alternative concepts | No existing pipeline code currently does any of this — genuine gap Gemini can fill, per the integration plan already scoped in `06_GEMINI_WORKFLOWS/GEMINI_INTEGRATION.md` (no direct Claude↔Gemini connector exists; browser-automation or API-key path required) |
| **Flow** | Visual generation *where it provides a meaningful advantage for a specific shot* | Not yet evaluated against Kling on any real shot in this project — no evidence either way yet. Do not assume it's better or worse; the first real test should be a like-for-like comparison on one already-proven-good ep003 shot type (e.g., re-attempt beat_05's Zoom-Bot hero shot in Flow and compare cost/quality/consistency against the existing Kling version) |
| **Kling** | Only when it provides a meaningful advantage for a specific shot | Currently the *only* video generator actually used in System B, with real proven output (ep003) but also the real character-consistency problem you just reported and the hard 3,000-token/month cei64ng. Should remain in the toolkit, not be assumed default, once Flow is genuinely evaluated |

**Explicitly not assumed:** neither Flow nor Kling is treated as automatically
superior. Ep003 is the only real evidence available, and it's Kling-only — there is
no comparative data yet. The first concrete Flow-vs-Kling test belongs in the next
engineering task list, not decided here.
