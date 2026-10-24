# Muse Bridge Setup & Operational Guide

## Overview
Muse's bridge integrates Muse AI's video generation engine with the Blobby World automated production pipeline.
It manages automated job dispatching, multi-take generation, continuity chaining via `snapshot_id`, and rigorous quality assurance gating.

---

## 1. How It Fits Into Blobby World
- **Protocol**:
  - We write job JSONs into `inbox/`.
  - Muse's worker wakes up every 15 minutes, generates up to 6 clips per cycle, writes `outbox/<job_id>/<name>.mp4` along with `result.json`, and records a persistent `snapshot_id` for every clip.
- **Continuity & Chaining**:
  - Passing the previous clip's `snapshot_id` as `resume_from_snapshot_id` in the next job keeps characters, styling, and set geometry consistent.
  - Chaining only works if each shot is submitted after the previous one is finished and passed through QA.
  - The bridge drives one shot at a time: **Submit → Wait → Download All Takes → QA in Order → Chain Snapshot**.
- **Fix for Bug in Muse's `client.py`**:
  - Muse's reference `client.py` exits `wait()` the instant `result.json` appears on disk.
  - Because multi-clip or multi-take jobs can span multiple 15-minute cycles, the worker writes `result.json` with `"status": "partial"`.
  - Our bridge driver (`pipeline/muse_bridge.py`) continuously polls until the status is definitively `"done"` or `"failed"`.
  - Muse's original files are saved in `docs/muse_bridge/`.

---

## 2. Take Management & QA Execution
1. **Download All Takes First**:
   - To avoid leaving uninspected takes stranded if an earlier take is ambiguous, all takes are downloaded to `pipeline/downloads/` upfront before running QA.
2. **Sequential QA Verification**:
   - **Technical Check**: Verifies the video is non-empty, decodable, and matches target duration.
   - **Character Traits Check**: Evaluates presence, identity, hair, clothing, color, proportions, and expressions against `character_bible.json`.
   - **Continuity Check**: Compares first frame against the previous shot's last frame.
3. **Automated Take Selection Logic**:
   - The first passing take (`qa_passed`) wins and seeds the next shot.
   - **Unclear vs. Clean Pass**: If Take 1 is unclear (`needs_manual_review`) but Take 2 passes cleanly (`qa_passed`), the bridge **automatically chooses Take 2**.
   - **Human Escalation**: It only halts for manual human review when no take passes and at least one was unclear.
   - **Automated Retry**: If all takes fail, it resubmits with QA's corrected prompt (up to `max_regeneration_attempts`).

---

## 3. CLI Commands

### Run Automated Pipeline Bridge
```powershell
python pipeline/muse_bridge.py --episode ep001
```

### Check Current Episode & Chaining Status
```powershell
python pipeline/muse_bridge.py status --episode ep001
```

### Manual Approval / Escalation Resolution
When a shot halts for manual review, inspect the takes in `pipeline/downloads/`, then approve the chosen take:
```powershell
python pipeline/muse_bridge.py approve ep001_beat_02 --take 2
```
Or reject the shot to trigger regeneration:
```powershell
python pipeline/muse_bridge.py reject ep001_beat_02
```
Then re-run the bridge to resume:
```powershell
python pipeline/muse_bridge.py --episode ep001
```

### Idempotency & Safe Restarts
If the process is interrupted or restarted, it safely resumes in-flight jobs without submitting duplicate jobs to `inbox/`.

---

## 4. Compile Gate Protection
The compiler in `pipeline/run_pipeline.py` strictly prevents building an episode if any shot has not passed QA:
```powershell
python pipeline/run_pipeline.py --episode ep001 --compile
```
If any shot is not `"qa_passed"`, compilation halts with an error:
`Refusing to compile: X shots not qa_passed`.

---

## 5. Action Items Required from You

1. **Generate Character Sheet**:
   - Generate `branding/character_sheet.png` using the prompt in [`docs/CHARACTER_SHEET_PROMPT.md`](docs/CHARACTER_SHEET_PROMPT.md).
   - The bridge validates this file before submitting jobs.
2. **One-Time Claude Code Setup on Laptop (Zero Extra Charge)**:
   - Install Claude Code: `npm install -g @anthropic-ai/claude-code` (or installer from claude.com/claude-code).
   - Run `claude` once and sign in with your Pro account, then type `/exit`.
   - **No API key is used or billed**: `config.json` sets `"llm": {"backend": "claude_code"}`, stripping `ANTHROPIC_API_KEY` so usage is drawn from your Pro limits with zero extra charges.
   - If Pro limits are reached, the bridge safely halts with "quality check could not run". Takes remain downloaded and will be automatically re-checked on next run once limits reset.
3. **Confirm Sync & Contract with Muse (Ready-to-Paste Reply)**:

```text
Yes, turn on the watcher. A few things my pipeline needs confirmed:
1. How should inbox/ and outbox/ sync to my laptop: rsync, git, or something else? Please set it up.
2. I send image paths relative to the bridge folder (e.g. assets/ep007/character_sheet.png). Does the worker resolve them that way?
3. When a clip has both images and resume_from_snapshot_id, are both used? I need the character sheet applied even when resuming.
4. Can clips be longer than ~10 seconds (up to 20)?
5. Please confirm the result.json shape: {"status": ..., "clips": [{"name", "file", "snapshot_id", "error"}]}.
```
