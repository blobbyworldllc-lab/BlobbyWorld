# EP003 PRODUCTION TRACE
Produced 2026-08-23. Ep003 chosen per instruction — it is the furthest-developed
episode in System B (11 real Kling generations, a compiled reference render, and a
prepared upload package; ep001 has only 1 committed beat and no further artifacts).
All data below is drawn directly from `pipeline/episodes/ep003/beats.json`,
`master_script.json`, `token_ledger.json`, `assemble_ep003.py`, `upload_package.json`,
and real file-modification timestamps. **No file was modified to produce this trace.**

**IMPORTANT CORRECTION TO CONTEXT:** every artifact below (screenplay, beats, Kling
prompts, generated clips) was produced by your existing pipeline on **2026-07-11** —
over a month before this conversation began. Claude did not write these Kling prompts
and has not called Kling at any point. This matters for root-causing the character-
consistency problem you just reported (see the new finding at the bottom of this file).

---

## REAL TIMELINE (from file-modification timestamps, all 2026-07-11, UTC)

| Time | +min | Event |
|---|---|---|
| 01:14:36 | 0.0 | `pipeline/README.md` written (pipeline scaffolded) |
| 01:18:01 | 3.4 | `creative_director.py` / `qa_vision.py` written |
| 01:19:31 | 4.9 | `seo_publisher.py` written |
| 01:45:38 | 31.0 | `token_qa_gate.py` written |
| 01:47:55 | 33.3 | `master_script_v1_backup.json` — the screenplay actually used for generation |
| 01:48:06 | 33.5 | `beats.json` — shot breakdown for ep003 |
| 01:55:38 | 41.0 | `token_ledger.json` last updated (generations being committed) |
| 01:57:44 | 43.1 | `assemble_ep003.py` written |
| 02:02:29–02:02:40 | 47.9–48.1 | `config.json`, `timeline_parser.py`, `extract_last_frame.py` written |
| 02:04:29–02:16:47 | 49.9–62.2 | **All 11 Kling clips downloaded** (`downloads/ep003_beat_*.mp4`) |
| 02:24:58 | 70.4 | `BlobbyWorld_Episode3_v1.mp4` — final assembled reference render |
| 03:04:11 | 109.6 | `master_script.json` (current, v2) — rewritten to a *different* Gemini-Veo standard, ~40 min after the Kling version was already finished (see PRODUCTION_ECONOMICS_AUDIT.md's version-mismatch finding) |

**Real, timestamp-backed finding: the entire technical pipeline for ep003 — screenplay
through final assembled render — took approximately 70 minutes**, not days or weeks.
This is evidence, not an estimate. What it does *not* capture: idea development time
before 01:14, or any human review/decision time after 02:24.

---

## SCENE-BY-SCENE TRACE (from `beats.json`, cross-referenced against `token_ledger.json`)

| Beat | Time window | Characters | Content | Generation method | New generation? | Attempts | Cost | Reusable? |
|---|---|---|---|---|---|---|---|---|
| beat_01 | 00:00–00:05 | Mom, Herpet, Blobbies | Channel intro card | Static asset (`branding/channel_intro.mp4`) | No | — | 0 tokens | Already reused — plays unmodified on every episode |
| beat_02 | 00:05–00:13 | Herpet, Mom | Messy playroom reveal | Kling | Yes | 0 | 120 tokens | Could be reused for any future "messy room" cold open |
| beat_03 | 00:13–00:21 | Herpet, Zoom-Bot | Button-press wake-up, "3-2-1 power up" | Kling | Yes | 0 | 120 tokens | Reusable for any Zoom-Bot activation beat |
| beat_04 | 00:21–00:29 | Blobbies | Low dolly tour of mess | Kling | Yes | 0 | 120 tokens | Reusable establishing shot |
| beat_05 | 00:29–00:37 | Zoom-Bot | Hero shot of Zoom-Bot | Kling | Yes | 0 | 120 tokens | Strong reuse candidate — generic Zoom-Bot intro |
| beat_06 | 00:37–00:51 | Zoom-Bot, Herpet | Dust-bunny chase; **slow-motion applied in edit (1.4×, 10s→14s)** | Kling | Yes | 0 | 120 tokens | Episode-specific, low reuse value |
| beat_07 | 00:51–01:01 | Zoom-Bot, Herpet, Mom | CHORUS A — conga line | Kling | Yes | 0 | 120 tokens | **Reused 2× already** (beats 11, 14) |
| beat_08 | 01:01–01:11 | Herpet, Mom, Zoom-Bot | CHORUS B — pickup | Kling | Yes | 0 | 120 tokens | **Reused 2× already** (beats 12, 15) |
| beat_09 | 01:11–01:21 | Herpet, Blobbies | Block-basketball toss | Kling | Yes | 0 | 120 tokens | Episode-specific |
| beat_10 | 01:21–01:31 | Mom, Herpet, Zoom-Bot | Crayon shelf + robot zigzag | Kling | Yes | 0 | 120 tokens | Episode-specific |
| beat_11 | 01:31–01:41 | Zoom-Bot, Herpet, Mom | CHORUS 2 (= beat_07 clip) | **Reuse, `kling_prompt: null`** | **No** | — | 0 tokens | Already reusing |
| beat_12 | 01:41–01:51 | Herpet, Mom, Zoom-Bot | CHORUS 2 (= beat_08 clip) | **Reuse** | **No** | — | 0 tokens | Already reusing |
| beat_13 | 01:51–02:04 | Zoom-Bot, Herpet, Mom | Freeze dance; **slow-motion applied (1.3×)** | Kling | Yes | 0 | 120 tokens | Episode-specific |
| beat_14 | 02:04–02:14 | Zoom-Bot, Herpet, Mom | CHORUS 3 (= beat_07 clip) | **Reuse** | **No** | — | 0 tokens | Already reusing |
| beat_15 | 02:14–02:25 | Herpet, Mom, Zoom-Bot | CHORUS 3 (= beat_08 clip) | **Reuse** | **No** | — | 0 tokens | Already reusing |
| beat_16 | 02:25–02:35 | Herpet, Mom, Zoom-Bot | Ending — high five, robot docks, goodbye | Kling | Yes | 0 | 120 tokens | Reusable "goodbye" template for future episodes |

**Totals:** 16 beats → 11 real Kling generations (1,320 tokens, 44% of the monthly
budget) + 4 free reuses + 1 free static asset. Zero regeneration attempts recorded —
every generated beat's `beats.json` entry shows `"attempts": 0`.

---

## CRITICAL NEW FINDING — AUTOMATED QA DID NOT CATCH WHAT YOU SAW

You just told me the actual footage shows characters looking different frame to
frame — inconsistent, not matching between shots. This is a serious, credible
report, and it exposes a real gap in System B's own QA claims:

- `qa_vision.py` is supposed to check exactly this — "canonical character visual
  consistency across frames" — per clip, before a beat is allowed into the final cut.
- Every one of ep003's 11 generated beats shows `"attempts": 0` in `beats.json`,
  meaning **the automated QA gate reported first-try success on all of them** — no
  failures, no retries, no flagged inconsistency.
- Your direct observation of the actual rendered video contradicts that. **This means
  either `qa_vision.py` did not actually run for this episode (was bypassed, or the
  compile step didn't wait for it), or it ran and its consistency check is not
  strict/reliable enough to catch what a human eye catches immediately.**
- I cannot determine which from the files alone — `beats.json` doesn't log *whether*
  `qa_vision.py` was invoked, only the resulting `attempts`/`status` fields, which are
  consistent with either "never ran" or "ran and passed incorrectly."

**This is very likely a major contributor to your real production pain**, independent
of the prompt-writing question. It means the one gate specifically built to prevent
this exact problem (identity drift across generations) is not reliably working, and
nobody would know without watching the finished video — which is exactly what
happened. I'd flag this as a top candidate for the 80/20 analysis (see companion
report) and a priority target for Phase 5's QA gate redesign, ahead of building any
new generation automation.

**On why this happens technically:** `extract_last_frame.py`'s own docstring states
Kling "loses character context across independent generations" — meaning each of the
11 beats is a mostly-independent generation, only loosely anchored by text-prompt
character descriptions from `character_bible.json` plus (per the identity-anchor rule)
image-conditioning off `title_characters.png` or a chained last-frame. If that chaining
isn't consistently applied per beat — the beats.json data doesn't show explicit
per-beat evidence of which image conditioning was actually used — drift between
independently-generated beats is exactly the expected failure mode, chorus reuse
beats aside (those are literal reused footage, not new generations, so they cannot
drift by definition).
