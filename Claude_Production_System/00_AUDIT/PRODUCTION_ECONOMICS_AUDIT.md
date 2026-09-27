# PRODUCTION ECONOMICS AUDIT — SYSTEM A vs SYSTEM B
Produced 2026-08-23. Evidence-based; no files modified, no canon changed, no
generation triggered. Every claim below cites its source file. Where no evidence
exists, this document says so explicitly rather than estimating silently.

---

## SYSTEM A — Manim Engine (free, local, no AI video)

**Pipeline (from `main.py` + `generate_video.py`/`generator.py`):**
idea → `idea_to_storyboard()` (screenplay) → viral-formula check → safety check →
`youtube_standards_checker.py` (NOT a live check — see below) → layout validation →
storyboard saved as JSON → `generate_all_assets()` (Phase 1: Edge-TTS audio + procedural
music; Phase 2: Manim-rendered scene video) → assemble + subtitles + watermark →
export 4K MP4.

1. **How an episode is created, start to finish:** Fully scripted, `asyncio`-driven,
   zero external AI APIs. Confirmed by exhaustive search: no `kling`, `openai`,
   `anthropic`, `gemini`, or any `requests`/HTTP call exists anywhere in this system's
   code (only incidental hit: a documentation URL for downloading ffmpeg).
2. **Automated vs. manual:** Steps 0–8 run unattended once `--idea` is given. Manual
   work is: writing the idea string, running `--feedback` to request a revision, and
   in the separate legacy `assemble.py` script, physically copying rendered clips into
   `Input\Scenes` and rerunning — that script's own output literally tells the human
   to "decide which scenes to keep."
3. **Expensive AI generation:** None. Voice = Edge-TTS (free, Microsoft). Music =
   procedurally generated Python. Video = Manim-rendered shapes, not AI image/video
   generation.
4. **Regeneration:** `feedback_processor.py`'s own header claims it re-renders "ONLY
   changed scenes," but its actual code (`generator.py`) **never reads** the
   `scene["assets"]["generated"]` flag it sets — every scene regenerates on every run
   regardless of what changed. **This is a real bug, not a design limitation** — the
   partial-re-render feature described in `QUICKSTART.md` does not function as
   documented.
5. **Human time:** Only one timestamp exists in the sole real run log
   (`generation_log.txt`, `Started: 2026-05-30 21:22:53`) — the log is truncated
   mid-render with no completion time. **Real wall-clock time for a full System A run
   is NOT FOUND IN FILES.**
6. **Failures:** The one real run on file **crashed**: `Manim render failed for
   scene_005: AttributeError: 'str' object has no attribute 'interpolate'`. Root cause
   evidence points to a structural issue, not a one-off typo — `config.py`'s `PALETTE`
   stores every color as a raw hex string, and Manim's color-interpolation functions
   expect `ManimColor` objects, not strings. Since `PALETTE` is used project-wide, this
   is a **systemic fragility**, not an isolated bug, and no retry/recovery exists — the
   crash is caught somewhere upstream, printed, and the run **continues to completion
   anyway with a broken/missing scene_005**, producing an incomplete-but-exported video.
7. **Reusable assets:** The signature jingle/card and the watermark PNG are generated
   once per run and reused for both intro and outro. Everything else (narration, song
   vocals, per-scene video) regenerates from zero every episode — there is no
   cross-episode asset reuse in this system at all (no persisted pose/expression/scene
   library; `scenes/*.py` are code templates, not cached renders).
8. **`youtube_standards_checker.py`:** Not a live check. Its own code comment states
   it "would call the WebSearch tool/API" in production but currently just prints
   search queries for a human/agent to run manually, then reads a local cached JSON
   file. The log's "Cache is 0 day(s) old — still current" line confirms this is a
   local-cache read, not a real-time policy check.
9. **Cost per episode:** **$0 in generation fees** (everything is local/free), but
   real cost = engineer/creator time to write the idea, debug crashes like the one
   above, and manually complete the broken partial-render feature by hand.
10. **Realistic human time per episode:** **NOT FOUND IN FILES with confidence.**
    Given the crash evidence and the non-functional partial-regeneration feature, a
    reasonable inference (labeled ESTIMATE, not measured) is that a human currently
    has to manually diagnose/patch failures and manually redo full runs for any
    revision — this could plausibly account for meaningful chunks of the "days" in
    your stated pain point, but this is an estimate, not a log-derived number.

---

## SYSTEM B — Kling Pipeline (real AI video generation)

**Pipeline (from `pipeline/README.md` + code):**
idea → `creative_director.py` (Anthropic API, writes full `master_script.json` once)
→ `timeline_parser.py` (local, splits into `beats.json`, zero API cost) →
`token_qa_gate.py` (local, budget/complexity/banned-term gate) → **Kling generation —
manually driven through the Kling website in Chrome by a human/Cowork agent, not by
any API in this codebase** → `qa_vision.py` (vision-model consistency check per clip)
→ `run_pipeline.py --compile` (ffmpeg assembly) → `seo_publisher.py` (builds upload
metadata, but explicitly refuses to automate the actual upload).

1. **How an episode is created, start to finish:** Confirmed above. The single most
   important fact: **there is no Kling API client anywhere in this codebase.** Every
   Kling generation is a manual "paste this prompt into klingai.com, download the
   result" action — the system generates the *instructions* for that action, not the
   video itself.
2. **Automated vs. manual:** Screenplay, beat-splitting, budget/safety gating, vision
   QA, ffmpeg assembly, and SEO metadata are all script-automated. Kling generation
   itself and the final YouTube upload are both manual by design (the upload gate
   explicitly states: "Do NOT upload until a human has watched the full video").
3. **Expensive AI generation:** Kling video generation — 120 tokens per 10-second
   clip, 3,000 tokens/month cap (25 clips/month max). This is the only paid generation
   step in either system.
4. **Regeneration:** Real mechanism exists (unlike System A): `qa_vision.py` checks
   character consistency + "dream-world standard" per clip; on failure, `attempts`
   increments, and up to `max_regeneration_attempts: 2` retries are allowed with an
   automatically rewritten prompt before a beat is marked `qa_failed_final` and needs
   manual review. **For ep003 specifically, no beat actually needed a retry** — all 11
   generated beats show `attempts: 0` in `beats.json`, i.e., this episode's Kling
   generations succeeded on the first try, with zero evidence of wasted regeneration
   spend for this particular episode.
5. **Human time:** See the EP003_PRODUCTION_TRACE.md companion report for the full
   timestamped reconstruction. Headline: file-modification timestamps show the entire
   ep003 technical pipeline (screenplay through final render) spans only **~70
   minutes**, real filesystem evidence, not an estimate. This is a genuinely
   surprising finding relative to your "days or weeks" framing — see the "Open
   question" note at the end of this document.
6. **Failures:** None found in the ep003 artifacts specifically. The one real
   documented risk category is external, not technical: `standards_check_latest.json`
   flags that AI-generated Made-for-Kids content is under heavy 2026 YouTube scrutiny,
   which is why the human-review-before-upload gate exists.
7. **Reusable assets:** Real, code-confirmed, working reuse (unlike System A's broken
   claim) — `beats.json` shows beat_07 and beat_08 (CHORUS A) are each generated once
   and reused twice more (as CHORUS 2 and CHORUS 3) via `reuse_of` references with
   `kling_prompt: null`, costing zero additional Kling tokens. This saved 480 tokens
   (4 avoided generations) on ep003 alone — real evidence that in-episode reuse
   already works in this system.
8. **Cost per episode:** ep003 consumed **1,320 Kling tokens** (11 generations × 120)
   — **44% of the entire monthly 3,000-token budget for a single episode.** No
   USD-per-token figure exists anywhere in the codebase; **the real dollar cost of
   Kling is NOT FOUND IN FILES** and must come from you/your Kling subscription plan,
   not from anything in this project.
9. **Realistic human time per episode:** ~70 minutes of *technical pipeline* time is
   real-evidence-backed (see trace doc). This almost certainly does not capture idea
   development, waiting on/operating the Kling browser UI in real time (each of the 11
   generations requires a human or agent to be actively present at klingai.com), or the
   human-review-before-upload step, none of which leave file timestamps.

---

## THE MOST IMPORTANT SINGLE FINDING: SYSTEM B HAS AN INTERNAL VERSION MISMATCH

`pipeline/episodes/ep003/master_script.json` currently on disk is **version 2**, and
its own `production_notes` describe a **different production standard** than what was
actually used to make the existing ep003 clips: it specifies "Google Gemini (Veo)"
as the generator (not Kling), 8-second clips (not Kling's 10-second), and an explicit
"no_slowdowns" rule ("Never stretch clips with slow motion — v1 lag complaint").

But the actual artifacts on disk — `beats.json`, the token ledger, `upload_package.json`,
and `assemble_ep003.py` — are all internally consistent with an **earlier, Kling-based
standard**: 10-second clips, and `assemble_ep003.py`'s own edit plan explicitly applies
slow-motion stretching to beat_06 (1.4×) and the beat_08 reuses (1.1–1.3×) — directly
contradicting the "no_slowdowns" rule the current master_script.json states.

File-timestamp evidence explains the sequence: `master_script.json` was last modified
about 40 minutes *after* the final ep003 render was already assembled — meaning
**someone/something rewrote the screenplay to a new Gemini-Veo standard after the Kling
version was already finished**, and the Kling-made clips were never regenerated to
match. **This means System B is not one stable pipeline right now — it's mid-migration
between two different generation standards, and the file that's supposed to be the
single source of truth for the episode (`master_script.json`) currently describes a
process that was not actually used to make what's in `downloads/` and the final render.**
This needs your attention before any new automation is layered on top of System B.

---

## OPEN QUESTION: WHERE DOES "DAYS OR WEEKS" ACTUALLY GO?

The evidence here doesn't fully explain your stated pain point. Ep003's *technical*
pipeline (screenplay → 11 Kling generations → assembled render) spans only ~70 minutes
by real file timestamps — that's fast, not slow. Three honest possibilities, none of
which I can confirm from files alone:
1. This 70-minute run was itself an unusually efficient agent/Cowork-driven session,
   and a fully solo/manual attempt (finding good prompts by trial and error, manually
   babysitting the Kling UI) takes much longer per generation than what's captured here.
2. The real time sink is *outside* the technical pipeline entirely: idea development,
   the human-review-before-upload gate sitting unreviewed, or revision cycles that
   don't show up as file timestamps.
3. Ep001 (only 1 beat ever committed) may represent a much slower, earlier, more
   manual attempt before the pipeline matured to what produced ep003 — i.e., the
   "days or weeks" describes ep001-era effort, not the current state of System B.

**Recommend you confirm which of these (or something else) matches your actual
experience** — it materially changes where Phase 4's new pipeline should focus.

---

## COMPARISON TABLE

| Dimension | System A (Manim) | System B (Kling) |
|---|---|---|
| Quality potential | Low-medium — flat vector "math animation" look, does not match the soft 3D clay-jelly style in the visual anchor | High — real AI-generated video matching the intended visual style, when it works |
| Production time | Unknown (no complete timestamped run exists); one known run crashed mid-render | ~70 min technical pipeline (real evidence, ep003) + unknown manual Kling-UI operating time |
| Production cost | $0 generation cost; cost is entirely engineer time to fix bugs/complete broken features | 1,320 Kling tokens per episode like ep003 (44% of monthly budget); real $ cost unknown — not in files |
| Automation level | High on paper, but the flagship "partial re-render" feature is broken — every revision re-renders everything | Medium — screenplay/beats/QA/assembly/SEO automated; Kling generation and upload are manual by design |
| Visual consistency | Enforced trivially (same code renders every character identically) but doesn't match target visual style | Enforced via `qa_vision.py` + character bible + identity-anchor image conditioning; ep003 passed with zero retries |
| Character consistency | High within-system (deterministic code), but a *different* 5-character roster (Blobby/Wobble/Zap/Grumble/Tiny) than System B | High (Mom/Herpet/Zoom-Bot bible), actively QA-checked per clip |
| Screenplay complexity | Simple, template-driven 10-beat structure baked into code | Richer — full `master_script.json` with scene/beat granularity, though currently in a v1/v2 mismatch (see finding above) |
| Regeneration rate | Effectively 100% (every scene regenerates every run due to the unimplemented partial-render feature) | 0% for ep003 specifically (all beats passed QA first try); mechanism exists for future episodes that fail |
| Reusable assets | Signature card + watermark only; no scene/pose/expression library | Real, working: 2 of 11 unique generations reused 3× each within ep003, saving 480 tokens |
| Scalability | Poor as-is (broken regeneration + crash risk); would scale well ($0/ep) once fixed | Hard-capped by the 3,000 token/month budget — roughly 2 ep003-sized episodes per month at most |
| Technical complexity | Moderate (Manim rendering, custom color/animation code) | Higher (multi-stage pipeline, external API, browser-driven generation step, vision QA loop) |
| Likely best use | Cheap prototyping / non-hero shots / episodes that don't need AI-video quality, once the color-string crash and the broken regeneration feature are fixed | Hero shots and full episodes where visual quality matters and the token budget allows it |

---

## EVIDENCE GAPS (explicitly, not filled with guesses)
- Real elapsed wall-clock time for a full successful System A run: not in files.
- Real USD cost of a Kling generation/token: not in files — comes from your Kling plan.
- Real human time actually spent operating the Kling browser UI per generation: not
  in files (only download timestamps, which show clips arriving ~30–90 seconds apart
  in a burst — consistent with either fast sequential generation or a batch of
  already-queued downloads; can't distinguish from timestamps alone).
- Whether ep001 or ep002 represent earlier, slower attempts explaining "days or
  weeks": not fully confirmable from the files available (ep001 has only 1 committed
  beat; no ep002 pipeline artifacts were found in `pipeline/episodes/`).
