"""
Muse video bridge driver — generates an episode's shots through Muse's file
queue, one shot at a time, keeping characters continuous.

Protocol (from Muse, see docs/MUSE_BRIDGE.md):
  we write   <bridge>/inbox/<job_id>.json         {job_id, character_bible, clips: [...]}
  Muse runs  every 15 min, up to 6 clips per run
  Muse writes <bridge>/outbox/<job_id>/<name>.mp4 and result.json
             (status done | partial | failed, per clip: file, snapshot_id, error)

Flow per shot (in story order):
  1. submit one job: N takes of the shot, same prompt, attached reference
     images (character sheet + title image), and the PREVIOUS shot's chosen
     snapshot_id as resume_from_snapshot_id so characters carry over
  2. wait until result.json is final (done/failed); "partial" means Muse's
     worker is still on it — keep waiting (Muse's own client.py stops early)
  3. copy takes to pipeline/downloads/<beat_id>_take<k>.mp4
  4. QA each take (clip_gate technical, then qa_vision identity +
     continuity vs the previous shot) until one passes
  5. record the passing take's snapshot_id; it seeds the next shot
  A failing round resubmits with qa_vision's rewritten prompt. Anything QA
  cannot decide stops the run for a human: approve a take with
  `muse_bridge.py approve <beat_id> --take K` or `reject <beat_id>`.

Everything is resumable: progress lives in the beat files and
episodes/<ep>/muse_jobs.json, so re-running continues where it stopped.

Usage:
  python pipeline/muse_bridge.py run --episode ep007
  python pipeline/muse_bridge.py status --episode ep007
  python pipeline/muse_bridge.py approve ep007_beat_03 --take 2 --note "checked by eye"
  python pipeline/muse_bridge.py reject ep007_beat_03 --note "Viv too tall"
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import muse_accounts as ma  # noqa: E402
from paths import DOWNLOADS, EPISODES, QUEUE_APPROVED, ROOT  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
# "needs_fix": Muse's own checker rejected the job's clips (its watcher
# compares them with its reference screenshots and saved corrections).
FINAL_STATUSES = ("done", "failed", "needs_fix")
# Per Muse's README: a job over the 6-clip run cap spans runs and reports
# unfinished clips as "pending"; top-level "partial" means some clips FAILED
# (final, retry those names), not "still running".
PENDING_CLIP = ("pending", "queued", "running", "in_progress")
GOOD_CLIP = (None, "", "ok", "done", "completed", "success", "good", "pass", "passed", "done_with_caveats")
# Every character mistake Muse made and the correction sent: shows which
# characters drift most, and what has been added to Muse's context file.
CORRECTIONS_LOG = BASE / "muse_corrections_log.jsonl"


class BridgeStopped(Exception):
    """The run cannot continue without a human decision."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bridge_dir() -> Path:
    """The bridge folder of the account in use (muse_accounts.py)."""
    return ma.active().bridge_dir


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)  # Muse's watcher never sees half a file


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


# --------------------------------------------------------------------------
# Queue I/O (Muse's job/result format)
# --------------------------------------------------------------------------

def remote_path(rel: str) -> str:
    """Where Muse's worker sees a bridge file. Its README wants absolute
    paths; muse.remote_bridge_dir is the bridge folder on Muse's side."""
    root = CONFIG["muse"].get("remote_bridge_dir") or "~/workspace/video-bridge"
    return f"{root.rstrip('/')}/{rel}"


def stage_reference_images(episode: str, bridge: Path) -> list[str]:
    """Copy the reference images into the bridge so Muse's side can read them.
    Returns their paths on Muse's side, in priority order."""
    out = []
    for src in canon.reference_images():
        rel = Path("assets") / episode / src.name
        dest = bridge / rel
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        out.append(remote_path(rel.as_posix()))
    return out


def _checker_blind(text: str) -> bool:
    import qa_vision
    return bool(qa_vision._BLIND.search(text) and qa_vision._PICTURE.search(text))


GENERIC_ISSUE = re.compile(r"(mismatch vs canon|never clearly visible|insufficient evidence|"
                           r"low confidence|not reported|identity not reported)", re.I)
MAX_FIXES = 8


def corrections_from_issues(issues: list[str]) -> tuple[list[str], list[str]]:
    """Turn QA findings into short fixes for Muse.

    Returns (character_fixes, scene_fixes). Character fixes are things Muse
    got wrong about a known character ("Viv: shirt is purple instead of
    green"); those are what Muse should save to its context file. Generic
    trait labels and technical faults (black/frozen clip) are dropped."""
    names = {e["name"] for e in canon.BIBLE["characters"].values()}
    chars, scene, seen = [], [], set()
    for raw in issues:
        text = re.sub(r"^frame \d+:\s*", "", str(raw)).strip()
        if not text or text.lower().startswith("technical:") or GENERIC_ISSUE.search(text) \
                or _checker_blind(text):  # "I could not open the image" is not a character fault
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        who = text.split(":", 1)[0].strip()
        if who in names and ":" in text:
            if len(chars) < MAX_FIXES:
                chars.append(text)
        elif "duplicate" in key or "clone" in key:
            if "Exactly one of each character, no clones" not in scene:
                scene.append("Exactly one of each character, no clones")
        elif len(scene) < MAX_FIXES:
            scene.append(re.sub(r"^continuity:\s*", "", text))
    return chars, scene


def job_prompt(beat: dict) -> str:
    """The planned short prompt, plus the pending corrections if a retake.
    QA's own full rewrite is not used: Muse already knows the characters,
    so it gets the original shot plus exactly what to fix."""
    base = beat.get("planned_prompt") or beat.get("prompt") or beat["kling_prompt"]
    pending = beat.get("corrections_pending") or {}
    fixes = (pending.get("characters") or []) + (pending.get("scene") or [])
    if not fixes:
        return base
    return (base + "\nCORRECTION from your last attempt (fix these, keep everything else "
            "the same): " + "; ".join(f.rstrip(".") for f in fixes) + ".")


def build_job(beat: dict, images: list[str], resume_from: str | None, takes: int,
              job_id: str | None = None) -> dict:
    job_id = job_id or f"job-{beat['beat_id']}-{uuid.uuid4().hex[:8]}"
    muse = CONFIG["muse"]
    job = {
        "job_id": job_id,
        "episode_id": beat["episode_id"],
        "beat_id": beat["beat_id"],
        "clips": [{
            "name": f"{beat['beat_id']}_take{k}",
            "prompt": job_prompt(beat),
            "images": [] if resume_from else images,
            "resume_from_snapshot_id": resume_from,
        } for k in range(1, takes + 1)],
    }
    job["usage_request"] = ma.USAGE_REQUEST  # how full is this account? (switching at 90%)
    import muse_capabilities
    if muse_capabilities.due():  # ask Muse what it renders well/badly (feeds planning)
        job["capability_request"] = muse_capabilities.CAPABILITY_REQUEST
    if muse.get("describe_characters", False):
        names = canon.by_height(beat["characters"])
        job["character_bible"] = "\n".join([canon.lock_text(n) for n in names] +
                                           [canon.height_line(names) or ""]).strip()
    char_fixes = (beat.get("corrections_pending") or {}).get("characters") or []
    if char_fixes:
        context = muse.get("context_file", "intermuse_context")
        # Muse's format: [{"character": ..., "correction": ...}]
        job["character_corrections"] = [
            {"character": f.split(":", 1)[0].strip(), "correction": f.split(":", 1)[1].strip()}
            for f in char_fixes]
        job["muse_instructions"] = (
            f"You got these characters wrong in the last attempt. Save each correction to "
            f"your {context} file so it sticks for every future clip, then generate the "
            f"clips below.")
    return job


def stage_job_reference_images(job_id: str, bridge: Path, sources: list[Path] | None = None) -> list[str]:
    """Copy reference images into inbox/<job_id>/images/ and return relative paths (images/<name>)."""
    dest_dir = bridge / "inbox" / job_id / "images"
    dest_dir.mkdir(parents=True, exist_ok=True)
    sources = sources or canon.reference_images()
    out = []
    for src in sources:
        dest = dest_dir / src.name
        if not dest.exists() or dest.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dest)
        out.append(f"images/{src.name}")
    return out


def saved_corrections(characters: list[str], limit: int = 3) -> list[dict]:
    """The character corrections already sent to Muse for these characters (latest
    few each, junk removed): Muse keeps them per account, so a new account is
    told them again."""
    names = {c.lower() for c in characters}
    found: dict[str, list[str]] = {}
    if CORRECTIONS_LOG.exists():
        for line in CORRECTIONS_LOG.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            for fix in row.get("characters") or []:
                who, _, what = fix.partition(":")
                if what.strip() and who.strip().lower() in names and not _checker_blind(what):
                    seq = found.setdefault(who.strip(), [])
                    if what.strip() not in seq:
                        seq.append(what.strip())
    return [{"character": who, "correction": c} for who, seq in found.items() for c in seq[-limit:]]


def hand_over(job: dict, bridge: Path, beat: dict, prev: dict, from_account: str, to_account: str) -> None:
    """The first shot on a new account. Snapshots belong to one account, so the
    shot continues from the previous shot's last FRAME instead, and Muse (whose
    saved character memory is per account) is told the corrections again."""
    import qa_vision
    frame = qa_vision.extract_last_frame_at(Path(prev["video_file"]))
    rels = stage_job_reference_images(job["job_id"], bridge, [Path(frame)])
    for clip in job["clips"]:
        clip["images"] = list(clip.get("images") or []) + rels
        clip["resume_from_snapshot_id"] = None
    note = (f"This shot continues the previous one, which another Muse account made: start exactly "
            f"where the last image ({Path(rels[-1]).name}) ends, same place, same positions.")
    fixes = saved_corrections(beat.get("characters") or [])
    if fixes:
        job["character_corrections"] = (job.get("character_corrections") or []) + fixes
        note += (f" Save each character correction to your {CONFIG['muse'].get('context_file', 'intermuse_context')} "
                 "file first: this account has not seen them.")
    job["muse_instructions"] = " ".join(x for x in (job.get("muse_instructions"), note) if x)
    job["handover"] = {"from": from_account, "to": to_account}


def submit(job: dict, bridge: Path) -> Path:
    job_id = job["job_id"]
    img_dir = bridge / "inbox" / job_id / "images"
    for clip in job.get("clips", []):
        for img in clip.get("images", []):
            if True:
                fname = Path(img).name
                dest = img_dir / fname
                if not dest.exists():
                    img_dir.mkdir(parents=True, exist_ok=True)
                    for src in canon.reference_images():
                        if src.name == fname:
                            shutil.copy2(src, dest)
                            break
        if clip.get("images"):
            clip["images"] = [f"images/{Path(img).name}" for img in clip["images"]]
    path = bridge / "inbox" / f"{job_id}.json"
    _write_json(path, job)
    return path


def read_result(job_id: str, bridge: Path) -> dict | None:
    path = bridge / "outbox" / job_id / "result.json"
    if not path.exists():
        return None
    try:
        return _read_json(path)
    except (json.JSONDecodeError, OSError):
        return None  # being written right now; next poll


def clip_entries(result: dict) -> dict[str, dict]:
    """Normalise result.json clips to {name: {file, snapshot_id, error}}.
    Accepts a list under 'clips'/'results' or a {name: entry} mapping."""
    raw = result.get("clips", result.get("results", []))
    if isinstance(raw, dict):
        raw = [dict(v, name=v.get("name", k)) for k, v in raw.items()]
    out = {}
    for e in raw or []:
        if not isinstance(e, dict) or not e.get("name"):
            continue
        err = e.get("error") or e.get("errors")
        flags = (e.get("issues") or e.get("reasons") or e.get("fix") or e.get("broken_rules")
                 or e.get("broken_rule") or e.get("rule") or [])
        status_val = str(e.get("status") or e.get("checker") or "").lower() or None
        if status_val not in ("pass", "good", "ok", "completed", "success") and e.get("checker_notes"):
            flags = list(flags) + [e.get("checker_notes")]
        if isinstance(flags, str):
            flags = [flags]
        out[e["name"]] = {"file": e.get("file") or e.get("path"),
                          "snapshot_id": e.get("snapshot_id"),
                          "error": err if err else None,
                          "status": status_val,
                          "muse_issues": [str(f) for f in flags]}
    return out


def locate_clip(job_id: str, name: str, entry: dict, bridge: Path) -> Path | None:
    candidates = []
    if entry.get("file"):
        f = Path(os.path.expanduser(entry["file"]))
        candidates += [f] if f.is_absolute() else [bridge / "outbox" / job_id / f, bridge / f]
    candidates.append(bridge / "outbox" / job_id / f"{name}.mp4")
    return next((c for c in candidates if c.exists() and c.stat().st_size > 0), None)


def _is_final(result: dict, expected: list[str] | None) -> bool:
    status = str(result.get("status", "")).lower()
    if status in FINAL_STATUSES:
        return True
    if not expected:
        return False
    entries = clip_entries(result)
    # A clip with an error recorded is failed/unproduced, not actively pending.
    pending = [n for n in expected if entries.get(n, {}).get("status") in PENDING_CLIP
               and not entries.get(n, {}).get("error")]
    return set(expected) <= set(entries) and not pending


def wait_for_result(job_id: str, bridge: Path, timeout: float, interval: float,
                    sleep=time.sleep, expected: list[str] | None = None) -> dict:
    """Poll until result.json is final. 'partial' keeps waiting."""
    deadline = time.monotonic() + timeout
    while True:
        result = read_result(job_id, bridge)
        if result and _is_final(result, expected):
            return result
        if time.monotonic() >= deadline:
            state = result.get("status") if result else "no result.json yet"
            raise BridgeStopped(
                f"{job_id}: still not finished after {timeout / 60:.0f} min ({state}). "
                "Check Muse's watcher is switched on and the bridge folder is syncing; "
                "re-run to keep waiting on the same job.")
        sleep(interval)


# --------------------------------------------------------------------------
# Episode driver
# --------------------------------------------------------------------------

def _jobs_path(episode: str) -> Path:
    return EPISODES / episode / "muse_jobs.json"


def _load_jobs(episode: str) -> dict:
    p = _jobs_path(episode)
    return _read_json(p) if p.exists() else {}


def _beat_file(beat_id: str) -> Path:
    return QUEUE_APPROVED / f"{beat_id}.json"


def _load_beat(beat_id: str) -> dict:
    return _read_json(_beat_file(beat_id))


def _save_beat(beat: dict) -> None:
    _write_json(_beat_file(beat["beat_id"]), beat)


def episode_beats(episode: str) -> list[dict]:
    beats = [_read_json(f) for f in sorted(QUEUE_APPROVED.glob(f"{episode}_beat_*.json"))]
    if not beats:
        raise BridgeStopped(f"no approved shots for {episode} in {QUEUE_APPROVED}; "
                            "run run_pipeline.py first")
    return beats


def _qa(beat_id: str, clip: Path, previous: Path | None) -> str:
    import qa_vision
    return qa_vision.process(beat_id, clip, previous_video=previous)


def _background_upscale(beat: dict) -> None:
    """Start the 4K upscale of a passed shot now, while Muse makes the next one."""
    try:
        import upscale
        if upscale.start_background(Path(beat.get("video_file") or "")):
            print(f"  {beat['beat_id']}: upscaling to 4K in the background")
    except Exception as e:  # never let upscaling stop generation
        print(f"  {beat['beat_id']}: background upscale not started ({e})")


def job_is_dead(rec: dict, timeout_minutes: float, known_accounts: set[str], now: datetime | None = None) -> str | None:
    """Why an in-flight job record must not be resumed, or None. A job on an account that is no
    longer registered waits on a folder nobody serves, and a job already past the timeout would get
    a whole new timeout on every restart (ep007, 2026-10-26: 3 hours lost twice on one dead job)."""
    account = rec.get("account")
    if account and known_accounts and account not in known_accounts:
        return f"its account '{account}' is not registered any more"
    try:
        age = ((now or datetime.now(timezone.utc)) - datetime.fromisoformat(rec["submitted"])).total_seconds() / 60
    except (KeyError, ValueError, TypeError):
        return None
    if age > timeout_minutes:
        return f"it was submitted {age:.0f} min ago, past the {timeout_minutes:.0f}-minute timeout"
    return None


def apply_review_fixes(beat: dict) -> None:
    """A shot the whole-cut review failed goes back to regeneration carrying the reviewer's fixes as
    pending corrections (appended to the prompt; the planned prompt the prompt gate fingerprints is
    untouched). Its old clip, approval and snapshot are dropped so nothing downstream trusts them."""
    fixes = beat.pop("episode_review_fixes", None) or []
    beat["last_review_problems"] = beat.pop("episode_review_problems", None) or []
    pending = beat.setdefault("corrections_pending", {})
    pending["scene"] = list(dict.fromkeys((pending.get("scene") or []) + fixes))
    beat["status"], beat["attempts"] = "retry", 0
    for stale in ("video_file", "take", "snapshot_id", "muse_job_id", "judged_by", "approved_by",
                  "approval_note", "human_note"):
        beat.pop(stale, None)


def refresh_for_policy(beat: dict, version) -> bool:
    """Attempts spent under older QA rules (blind or stricter checkers) must not block a run under
    the current ones: a shot that has not passed gets a fresh attempt budget once per policy version
    (ep007 beat 1 arrived at the cap with 3 attempts the old checker had burned). Returns True if changed."""
    if beat.get("status") == "qa_passed" or beat.get("qa_policy") == version:
        return False
    beat["qa_policy"] = version
    beat["attempts"] = 0
    if beat.get("status") in ("qa_failed_final", "needs_manual_review", "rejected"):
        beat["status"] = "retry"
    for stale in ("qa_error", "qa_issues", "qa_unavailable"):
        beat.pop(stale, None)
    return True


def run_beat(beat: dict, prev: dict | None, bridge: Path, images: list[str],
             jobs: dict, episode: str, qa=_qa, sleep=time.sleep, account: str | None = None) -> dict:
    """Generate + QA one shot until a take passes. Returns the updated beat."""
    muse = CONFIG["muse"]
    takes = int(muse.get("takes_per_beat", 1))
    max_rounds = int(CONFIG["qa"]["max_regeneration_attempts"]) + 1
    prev_account = (prev or {}).get("muse_account")
    crossing = bool(account and prev_account and account != prev_account and prev
                    and beat.get("chain_from") and prev.get("video_file"))
    resume_from = None if crossing else (prev.get("snapshot_id") if prev and beat.get("chain_from") else None)
    if beat.get("chain_from") and not resume_from and not crossing:
        raise BridgeStopped(f"{beat['beat_id']}: previous shot {beat['chain_from']} has no "
                            "snapshot_id to continue from")
    previous_clip = Path(prev["video_file"]) if prev and beat.get("chain_from") else None

    for _ in range(max_rounds):
        beat = _load_beat(beat["beat_id"])
        if beat.get("status") == "qa_passed":
            return beat
        if beat.get("status") == "episode_review_failed":
            apply_review_fixes(beat)
            _save_beat(beat)
        if refresh_for_policy(beat, CONFIG["qa"].get("policy_version")):
            _save_beat(beat)
        # The checker could not run last time (usage limit, offline): the takes
        # were never judged, so re-check the same takes instead of asking a human.
        recheck = beat.get("status") == "needs_manual_review" and beat.get("qa_unavailable")
        if beat.get("status") in ("needs_manual_review", "qa_failed_final", "rejected") and not recheck:
            raise BridgeStopped(_stop_message(beat))

        # Reuse an in-flight job after a restart instead of submitting twice.
        rec = jobs.get(beat["beat_id"])
        if rec and not rec.get("consumed"):
            dead = job_is_dead(rec, float(muse.get("job_timeout_minutes", 180)),
                               {a.name for a in ma.accounts()})
            if dead:
                print(f"  dropping the earlier job {rec['job_id']}: {dead}; submitting a fresh one")
                rec["consumed"] = True
                _write_json(_jobs_path(episode), jobs)
        if not beat.get("planned_prompt"):
            beat["planned_prompt"] = beat.get("prompt") or beat["kling_prompt"]
            _save_beat(beat)
        if rec and rec.get("prompt") == job_prompt(beat) \
                and (not rec.get("consumed") or recheck):
            job_id = rec["job_id"]
            if rec.get("account") and rec["account"] != account:  # it is running on that account
                account = rec["account"]
                bridge = ma.bridge_for(account) or bridge
        else:
            job = build_job(beat, images, resume_from, takes)
            if crossing:
                hand_over(job, bridge, beat, prev, prev_account, account)
            submit(job, bridge)
            job_id = job["job_id"]
            jobs[beat["beat_id"]] = {"job_id": job_id, "submitted": _now(),
                                     "prompt": job["clips"][0]["prompt"],
                                     "resume_from": resume_from, "account": account}
            _write_json(_jobs_path(episode), jobs)
            print(f"  submitted {job_id} ({takes} take(s)) on Muse account '{account}'"
                  + (f", continuing from snapshot {resume_from}" if resume_from else "")
                  + (f", handed over from '{prev_account}' by last frame" if crossing else ""))

        result = wait_for_result(job_id, bridge,
                                 timeout=float(muse.get("job_timeout_minutes", 180)) * 60,
                                 interval=float(muse.get("poll_seconds", 60)), sleep=sleep,
                                 expected=[f"{beat['beat_id']}_take{k}" for k in range(1, takes + 1)])
        entries = clip_entries(result)
        if account:
            ma.record_takes(account, takes)
            pct = ma.record_report(account, result.get("usage"))
            if pct is not None:
                print(f"  Muse account '{account}' reports {pct:g}% used")
            why = ma.looks_exhausted(result)
            if why and not any(not e.get("error") for e in entries.values()):
                ma.mark_exhausted(account, why)
                jobs[beat["beat_id"]]["consumed"] = True
                _write_json(_jobs_path(episode), jobs)
                raise ma.AccountExhausted(account, why)
        import muse_capabilities
        if muse_capabilities.ingest(result):
            print("  Muse reported what it renders well/badly; saved to muse_capabilities.json")
        jobs[beat["beat_id"]]["consumed"] = True
        jobs[beat["beat_id"]]["status"] = result.get("status")
        _write_json(_jobs_path(episode), jobs)

        # Download every take first, so a human asked to decide can watch all of them.
        downloaded = []
        for k in range(1, takes + 1):
            name = f"{beat['beat_id']}_take{k}"
            entry = entries.get(name, {})
            src = locate_clip(job_id, name, entry, bridge)
            if entry.get("status") not in GOOD_CLIP + ("needs_fix",):
                src = None  # failed/pending clip: not usable this round
            if src is None:
                print(f"  {name}: no clip ({entry.get('error') or 'missing from result'})")
                continue
            dest = DOWNLOADS / f"{name}.mp4"
            DOWNLOADS.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            downloaded.append((k, name, entry, dest))

        outcome, unsure, round_issues = None, False, []
        for k, name, entry, dest in downloaded:
            # Muse's own checker may flag a take ("needs_fix"), but it cannot veto it: its nitpicks
            # (one puff instead of tiny puffs, a tail still at the frame edge) discarded clips that
            # rendered fine (ep007 beat 1, 2026-10-26). Our QA is the one authority; Muse's reasons
            # are kept as learning only when our QA also rejects the take.
            muse_flagged = entry.get("status") == "needs_fix"
            if muse_flagged:
                print(f"  {name}: Muse's checker flagged it ({'; '.join(entry['muse_issues'])[:160]}); our QA decides")
            outcome = qa(beat["beat_id"], dest, previous_clip)
            print(f"  {name}: {outcome}")
            if muse_flagged and outcome != "qa_passed":
                round_issues += entry["muse_issues"]
                import muse_capabilities
                muse_capabilities.record_issues(entry["muse_issues"])  # planning learns from it
                _learn(beat, job_id, "needs_fix", entry["muse_issues"], jobs)
            if outcome == "retry":
                round_issues += _load_beat(beat["beat_id"]).get("qa_issues") or []
                _learn(beat, job_id, "qa_retry", _load_beat(beat["beat_id"]).get("qa_issues") or [], jobs)
            if outcome == "qa_passed":
                beat = _load_beat(beat["beat_id"])
                beat["snapshot_id"] = entry.get("snapshot_id")
                beat["take"] = k
                beat["muse_job_id"] = job_id
                if account:
                    beat["muse_account"] = account
                beat.pop("corrections_pending", None)
                if not beat["snapshot_id"]:
                    beat["status"] = "needs_manual_review"
                    beat["qa_error"] = "passed QA but Muse returned no snapshot_id to chain from"
                    _save_beat(beat)
                    raise BridgeStopped(_stop_message(beat))
                _save_beat(beat)
                _learn(beat, job_id, "passed", [], jobs, takes=_load_beat(beat["beat_id"]).get("attempts", 0) + 1)
                _background_upscale(beat)
                return beat
            if outcome == "qa_failed_final":
                raise BridgeStopped(_stop_message(_load_beat(beat["beat_id"])))
            if outcome == "needs_manual_review" and _load_beat(beat["beat_id"]).get("qa_unavailable"):
                raise BridgeStopped(_stop_message(_load_beat(beat["beat_id"])))  # checker down: stop now
            unsure = unsure or outcome == "needs_manual_review"
        if unsure:  # no take passed and QA could not decide on at least one
            raise BridgeStopped(_stop_message(_load_beat(beat["beat_id"])))
        if outcome is None:
            # Muse produced nothing usable this round: count it and retry.
            if not round_issues:  # a round already logged as needs_fix is not also "no clip"
                _learn(beat, job_id, "no_clip", [e.get("error") or "no clip" for e in entries.values()], jobs)
            beat = _load_beat(beat["beat_id"])
            beat["attempts"] = beat.get("attempts", 0) + 1
            beat["qa_issues"] = round_issues or [f"muse: {e.get('error') or 'no clip'}"
                                                 for e in entries.values()] or ["muse: no clips returned"]
            if beat["attempts"] > int(CONFIG["qa"]["max_regeneration_attempts"]):
                beat["status"] = "qa_failed_final"
                _save_beat(beat)
                raise BridgeStopped(_stop_message(beat))
            _save_beat(beat)
        if round_issues:
            # Every take failed QA: tell Muse exactly what it got wrong.
            record_corrections(beat["beat_id"], job_id, round_issues, episode)

    beat = _load_beat(beat["beat_id"])
    raise BridgeStopped(f"{beat['beat_id']}: no passing take after {max_rounds} rounds. "
                        + _stop_message(beat))


def _learn(beat: dict, job_id: str, outcome: str, issues, jobs: dict, takes: int = 1) -> None:
    """Every Muse outcome, with the exact prompt sent, goes to the prompt log
    (prompt_learning.py) so later prompts learn from it."""
    import prompt_learning
    prompt = (jobs.get(beat["beat_id"]) or {}).get("prompt") or job_prompt(beat)
    prompt_learning.record(beat["beat_id"], prompt, outcome, issues, takes=takes)


def record_corrections(beat_id: str, job_id: str, issues: list[str], episode: str) -> dict:
    """Store the fixes for the retake and append them to the corrections log."""
    chars, scene = corrections_from_issues(issues)
    beat = _load_beat(beat_id)
    if chars or scene:
        pending = {"characters": chars, "scene": scene, "from_job": job_id, "at": _now()}
        beat["corrections_pending"] = pending
        beat.setdefault("corrections_history", []).append(pending)
        _save_beat(beat)
        CORRECTIONS_LOG.parent.mkdir(parents=True, exist_ok=True)
        with CORRECTIONS_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"episode": episode, "beat_id": beat_id, **pending},
                               ensure_ascii=False) + "\n")
        for c in chars:
            print(f"  correction for Muse: {c}")
    return beat


def _stop_message(beat: dict) -> str:
    why = beat.get("qa_error") or "; ".join(beat.get("qa_issues", [])) or beat.get("status")
    if beat.get("qa_unavailable"):
        return (f"{beat['beat_id']}: the quality check could not run ({why}).\n"
                "  Nothing was judged. If you hit your Claude plan's usage limit, wait for it to "
                "reset, then run the same command again: it re-checks the same takes.")
    return (f"{beat['beat_id']} needs a human ({beat.get('status')}): {why}\n"
            f"  Watch pipeline/downloads/{beat['beat_id']}_take*.mp4, then either\n"
            f"  python pipeline/muse_bridge.py approve {beat['beat_id']} --take K --note \"...\"\n"
            f"  or fix the prompt in {_beat_file(beat['beat_id'])} and "
            f"python pipeline/muse_bridge.py reject {beat['beat_id']} --note \"...\"")


def run_episode(episode: str, qa=_qa, sleep=time.sleep) -> None:
    from episode_state import EpisodeState
    from story_review import StoryNotPassed, require_passed
    try:
        require_passed(EPISODES / episode)  # never spend Muse tokens on an unreviewed script
    except StoryNotPassed as e:
        raise BridgeStopped(str(e))
    state = EpisodeState(episode, EPISODES)
    beats = episode_beats(episode)
    import prompt_qa
    try:
        prompt_qa.require_passed(EPISODES / episode, beats)  # only prompts rated safe to render
    except prompt_qa.PromptQAFailed as e:
        raise BridgeStopped(str(e))
    missing = [b["requires_reference"] for b in beats[:1]
               if b.get("requires_reference") and not (ROOT / b["requires_reference"]).exists()]
    if missing:
        raise BridgeStopped(f"{missing[0]} is missing; generate it once with "
                            "docs/CHARACTER_SHEET_PROMPT.md first")
    jobs = _load_jobs(episode)
    staged: dict[str, list[str]] = {}

    with state.stage("generate"):
        prev = None
        for beat in beats:
            print(f"{beat['beat_id']} ({beat.get('purpose', '')})")
            tried = 0
            while True:  # an account that runs out mid-shot hands the shot to the next one
                try:
                    acct = ma.choose()
                except ma.AllAccountsFull as e:
                    raise BridgeStopped(str(e))
                if acct.name != (prev or {}).get("muse_account") and prev:
                    print(f"  switching Muse account: '{prev.get('muse_account')}' -> '{acct.name}'")
                if acct.name not in staged:
                    staged[acct.name] = stage_reference_images(episode, acct.bridge_dir)
                try:
                    prev = run_beat(beat, prev, acct.bridge_dir, staged[acct.name], jobs, episode,
                                    qa=qa, sleep=sleep, account=acct.name)
                    break
                except ma.AccountExhausted as e:
                    print(f"  {e}; trying the next account")
                    tried += 1
                    if tried > len(ma.accounts()):
                        raise BridgeStopped(str(e))
    state.mark("clip_qa", "done", note="every shot qa_passed via muse_bridge")
    print(f"All {len(beats)} shots passed. Next: python pipeline/run_pipeline.py "
          f"--episode {episode} --compile")


PROBE_REQUEST = (
    "This is a TEST render: we are learning what you generate well before we plan the rest of "
    "the episode. Generate the clip as usual, then add to this job's result.json a top-level "
    "\"probe_report\": {\"rendered_cleanly\": true/false, \"problems\": [what went wrong or "
    "would go wrong, in a few words each], \"easy_parts\": [what came out clean], "
    "\"rewrite\": \"how you would word this shot so it renders cleanly\"}, and the "
    "\"capabilities\" object described in capability_request.")


def probe(episode: str, numbers: list[int], sleep=time.sleep, wait: bool = True) -> dict:
    """Owner-approved test renders of a few shots BEFORE prompt QA passes, to
    learn from Muse itself what it renders well (the shot critic only
    guesses: it would have failed all 10 approved ep001 shots, see
    pipeline/calibration/prompt_critic_ep001.json). Needs the story lock.
    Test clips never go into the episode; every report feeds
    muse_capabilities.json, which prompt QA and planning use from then on.
    Results: episodes/<ep>/muse_probe.json."""
    from story_review import StoryNotPassed, require_passed
    import muse_capabilities
    try:
        require_passed(EPISODES / episode)
    except StoryNotPassed as e:
        raise BridgeStopped(str(e))
    beats_file = EPISODES / episode / "beats.json"
    if not beats_file.exists():
        # beats.json is generated (not in git), so a fresh checkout has none:
        # build the prompts from the approved screenplay, no AI call needed.
        import timeline_parser
        script = _read_json(EPISODES / episode / "master_script.json")
        try:
            built = timeline_parser.build_beats(episode, script)
        except timeline_parser.StoryGateFailed as e:
            raise BridgeStopped(f"can't build the shot prompts: {e}")
        _write_json(beats_file, built)
        print(f"  built {len(built)} shot prompts from the approved screenplay")
    beats = {int(b["beat_id"].rsplit("_", 1)[1]): b for b in _read_json(beats_file)}
    unknown = [n for n in numbers if n not in beats]
    if unknown:
        raise BridgeStopped(f"no shot {unknown} in {episode} (1-{max(beats)})")
    bridge = bridge_dir()
    images = stage_reference_images(episode, bridge)
    out_file = EPISODES / episode / "muse_probe.json"
    report = _read_json(out_file) if out_file.exists() else {}
    submitted = {}
    for n in numbers:
        beat = beats[n]
        job = build_job(beat, images, None, 1, job_id=f"probe-{beat['beat_id']}-{uuid.uuid4().hex[:6]}")
        job["probe"] = True
        job["capability_request"] = muse_capabilities.CAPABILITY_REQUEST
        job["probe_request"] = PROBE_REQUEST
        submit(job, bridge)
        submitted[beat["beat_id"]] = job["job_id"]
        report[beat["beat_id"]] = {"job_id": job["job_id"], "prompt": job["clips"][0]["prompt"],
                                   "submitted": _now(), "status": "waiting for Muse"}
        print(f"  test render queued: {beat['beat_id']} ({job['job_id']})")
    _write_json(out_file, report)
    if not wait:
        return report
    muse = CONFIG["muse"]
    for beat_id, job_id in submitted.items():
        result = wait_for_result(job_id, bridge, timeout=float(muse.get("job_timeout_minutes", 180)) * 60,
                                 interval=float(muse.get("poll_seconds", 60)), sleep=sleep)
        muse_capabilities.ingest(result)
        entries = clip_entries(result)
        issues = [i for e in entries.values() for i in e["muse_issues"]]
        pr = result.get("probe_report") or {}
        issues += [str(x) for x in pr.get("problems") or []]
        muse_capabilities.record_issues(issues)
        entry = next(iter(entries.values()), {})
        clip = locate_clip(job_id, next(iter(entries), ""), entry, bridge) if entries else None
        import prompt_learning
        clean = pr.get("rendered_cleanly") is True and not issues
        prompt_learning.record(beat_id, report[beat_id]["prompt"], "probe_clean" if clean else "probe_problems",
                               issues, muse_rewrite=pr.get("rewrite", ""))
        report[beat_id].update(status=entry.get("status") or result.get("status"),
                               rendered_cleanly=pr.get("rendered_cleanly"), problems=issues,
                               easy_parts=pr.get("easy_parts") or [], muse_rewrite=pr.get("rewrite", ""),
                               clip=str(clip) if clip else None, finished=_now())
        _write_json(out_file, report)
        print(f"  {beat_id}: {report[beat_id]['status']}; clean={pr.get('rendered_cleanly')}; "
              f"problems: {'; '.join(issues) or 'none'}")
    return report


# --------------------------------------------------------------------------
# Human decisions
# --------------------------------------------------------------------------

def approve(beat_id: str, take: int, note: str) -> None:
    beat = _load_beat(beat_id)
    clip = DOWNLOADS / f"{beat_id}_take{take}.mp4"
    if not clip.exists():
        raise SystemExit(f"{clip} not found")
    from clip_gate import technical_qa
    verdict, issues = technical_qa(clip, CONFIG["qa"].get("technical"))
    if verdict != "pass":
        raise SystemExit(f"refusing: {clip.name} fails technical QA: {issues}")
    rec = _load_jobs(beat["episode_id"]).get(beat_id, {})
    job_id = beat.get("muse_job_id") or rec.get("job_id")
    account = beat.get("muse_account") or rec.get("account")
    snapshot = None
    if job_id:
        result = read_result(job_id, ma.bridge_for(account) or bridge_dir()) or {}
        snapshot = clip_entries(result).get(f"{beat_id}_take{take}", {}).get("snapshot_id")
    if not snapshot:
        raise SystemExit(f"refusing: no Muse snapshot_id for take {take}; the next shot "
                         "could not continue from it")
    beat.update(status="qa_passed", video_file=str(clip), snapshot_id=snapshot, take=take,
                muse_job_id=job_id, approved_by="human", approval_note=note,
                **({"muse_account": account} if account else {}))
    import prompt_learning
    prompt_learning.record(beat_id, job_prompt(beat), "human_approved", [note], takes=take)
    beat.pop("qa_error", None)
    _save_beat(beat)
    print(f"{beat_id}: approved take {take} by human ({note})")
    _background_upscale(beat)


def reject(beat_id: str, note: str) -> None:
    beat = _load_beat(beat_id)
    import prompt_learning
    prompt_learning.record(beat_id, job_prompt(beat), "human_rejected", [note])
    beat.update(status="approved", attempts=0, human_note=note)
    beat.pop("qa_error", None)
    _save_beat(beat)
    jobs = _load_jobs(beat["episode_id"])
    if beat_id in jobs:
        jobs[beat_id]["consumed"] = True
        _write_json(_jobs_path(beat["episode_id"]), jobs)
    print(f"{beat_id}: will be regenerated on the next run ({note})")


def status(episode: str) -> None:
    jobs = _load_jobs(episode)
    import prompt_learning
    s = prompt_learning.stats()
    print(f"bridge: {bridge_dir()}")
    if s["approved_shots"]:
        print(f"Muse so far: {s['takes_per_approved_shot']} takes per approved shot, "
              f"{int(s['first_take_pass_rate'] * 100)}% pass on the first take")
    for b in episode_beats(episode):
        rec = jobs.get(b["beat_id"], {})
        print(f"  {b['beat_id']}: {b.get('status'):20s} take={b.get('take', '-')} "
              f"snapshot={b.get('snapshot_id') or '-'} job={rec.get('job_id', '-')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--episode", required=True)
    s = sub.add_parser("status")
    s.add_argument("--episode", required=True)
    a = sub.add_parser("approve")
    a.add_argument("beat_id")
    a.add_argument("--take", type=int, required=True)
    a.add_argument("--note", required=True)
    t = sub.add_parser("probe", help="test-render a few shots to learn what Muse renders well")
    t.add_argument("--episode", required=True)
    t.add_argument("--shots", required=True, help="shot numbers, e.g. 1,6,11")
    t.add_argument("--no-wait", action="store_true", help="queue the jobs and return")
    j = sub.add_parser("reject")
    j.add_argument("beat_id")
    j.add_argument("--note", required=True)
    args = ap.parse_args()

    try:
        if args.cmd == "run":
            run_episode(args.episode)
        elif args.cmd == "probe":
            probe(args.episode, [int(x) for x in args.shots.split(",") if x.strip()],
                  wait=not args.no_wait)
        elif args.cmd == "status":
            status(args.episode)
        elif args.cmd == "approve":
            approve(args.beat_id, args.take, args.note)
        else:
            reject(args.beat_id, args.note)
    except BridgeStopped as e:
        print(f"\nSTOPPED: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
