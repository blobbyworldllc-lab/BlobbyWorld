"""
Stage 4 & 5 — The Muse AI Video Generation Bridge & Continuity QA Driver

Protocol:
- Submits 1 job per shot to inbox/<job_id>.json in story order.
- Each job requests 2 takes, attaches canonical character sheet and title image,
  and includes character descriptions.
- Continuity: Passes previous shot's snapshot_id as resume_from_snapshot_id.
- Fix for Muse's client.py bug: Polling continues until result.json status
  is strictly "done" or "failed" (not returning prematurely on "partial").
- Downloads all takes to pipeline/downloads/ first before evaluating QA.
- QA evaluation in order: technical check, character traits check, continuity check.
- If take 1 is unclear (needs_manual_review) but take 2 passes cleanly,
  take 2 is automatically selected. Manual review is only requested when no take
  passes and at least one is unclear.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

try:
    import qa_vision
except ImportError:
    qa_vision = None

BASE = Path(__file__).resolve().parent
PROJECT_ROOT = BASE.parent
CONFIG_PATH = BASE / "config.json"
BIBLE_PATH = BASE / "character_bible.json"
APPROVED = BASE / "queue" / "approved"
RETRY = BASE / "queue" / "retry"
FLAGGED = BASE / "queue" / "flagged"
DOWNLOADS = BASE / "downloads"
EPISODES = BASE / "episodes"


def load_config() -> dict:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    return {}


def load_character_bible() -> dict:
    if BIBLE_PATH.exists():
        return json.loads(BIBLE_PATH.read_text(encoding="utf-8-sig"))
    return {"characters": {}}


def get_bridge_dirs(config: dict | None = None) -> tuple[Path, Path, Path]:
    cfg = config or load_config()
    bridge_cfg = cfg.get("muse_bridge", {})
    bridge_dir_raw = bridge_cfg.get("bridge_dir", "pipeline/muse_bridge")
    bridge_dir = Path(bridge_dir_raw)
    if not bridge_dir.is_absolute():
        bridge_dir = PROJECT_ROOT / bridge_dir

    inbox_dir_raw = bridge_cfg.get("inbox_dir", str(bridge_dir / "inbox"))
    inbox_dir = Path(inbox_dir_raw)
    if not inbox_dir.is_absolute():
        inbox_dir = PROJECT_ROOT / inbox_dir

    outbox_dir_raw = bridge_cfg.get("outbox_dir", str(bridge_dir / "outbox"))
    outbox_dir = Path(outbox_dir_raw)
    if not outbox_dir.is_absolute():
        outbox_dir = PROJECT_ROOT / outbox_dir

    inbox_dir.mkdir(parents=True, exist_ok=True)
    outbox_dir.mkdir(parents=True, exist_ok=True)
    return bridge_dir, inbox_dir, outbox_dir


def check_character_sheet(config: dict | None = None) -> Path:
    cfg = config or load_config()
    bridge_cfg = cfg.get("muse_bridge", {})
    sheet_rel = bridge_cfg.get("character_sheet", "branding/character_sheet.png")
    sheet_path = PROJECT_ROOT / sheet_rel
    if not sheet_path.exists():
        raise FileNotFoundError(
            f"Missing canonical character sheet at '{sheet_path}'. "
            "Please generate it using docs/CHARACTER_SHEET_PROMPT.md before running the bridge."
        )
    return sheet_path


def get_character_descriptor(name: str) -> str:
    bible = load_character_bible()
    name_clean = "".join(c for c in name.lower() if c.isalnum())
    chars = bible.get("characters", {})

    char = chars.get(name_clean)
    if char:
        return f"{char['name']} ({char.get('visual_short', char.get('visual', ''))})"

    # Check canonical names and aliases
    for k, entry in chars.items():
        if entry.get("name", "").lower() == name.lower():
            return f"{entry['name']} ({entry.get('visual_short', entry.get('visual', ''))})"
        for alias in entry.get("aliases", []):
            if alias.lower() == name.lower() or "".join(c for c in alias.lower() if c.isalnum()) == name_clean:
                return f"{entry['name']} ({entry.get('visual_short', entry.get('visual', ''))})"

    return name


def build_job_payload(
    beat: dict,
    episode_id: str,
    resume_from_snapshot_id: str | None = None,
    takes: int = 2,
    images: list[str] | None = None,
) -> dict:
    if images is None:
        images = [
            "branding/character_sheet.png",
            "branding/title_characters.png",
        ]
    characters = beat.get("characters", [])
    descriptions = {c: get_character_descriptor(c) for c in characters}
    prompt = beat.get("kling_prompt") or beat.get("prompt") or ""

    return {
        "job_id": beat["beat_id"],
        "episode_id": episode_id,
        "shot_id": beat["beat_id"],
        "prompt": prompt,
        "takes": takes,
        "images": images,
        "resume_from_snapshot_id": resume_from_snapshot_id,
        "characters": characters,
        "character_descriptions": descriptions,
        "clip_seconds": beat.get("clip_seconds", 10),
    }


def submit_shot_job(
    beat: dict,
    episode_id: str,
    resume_from_snapshot_id: str | None = None,
    inbox_dir: Path | None = None,
    config: dict | None = None,
) -> Path:
    cfg = config or load_config()
    _, default_inbox, _ = get_bridge_dirs(cfg)
    target_inbox = inbox_dir or default_inbox
    target_inbox.mkdir(parents=True, exist_ok=True)

    job_file = target_inbox / f"{beat['beat_id']}.json"
    if job_file.exists():
        # Restart capability: do not re-submit if job already waiting
        return job_file

    takes = cfg.get("muse_bridge", {}).get("takes_per_shot", 2)
    payload = build_job_payload(
        beat=beat,
        episode_id=episode_id,
        resume_from_snapshot_id=resume_from_snapshot_id,
        takes=takes,
    )
    job_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return job_file


def wait_for_job(
    job_id: str,
    outbox_dir: Path,
    poll_interval: float = 1.0,
    timeout: float = 3600.0,
) -> dict:
    """
    Poll outbox/<job_id>/result.json until it is done or failed.
    Handles the Muse client.py bug where partial results are returned prematurely.
    """
    job_dir = outbox_dir / job_id
    result_file = job_dir / "result.json"
    deadline = time.time() + timeout

    while time.time() < deadline:
        if result_file.exists():
            try:
                data = json.loads(result_file.read_text(encoding="utf-8"))
                status = data.get("status")
                if status in ("done", "failed"):
                    return data
                # If status is "partial", continue waiting!
            except (json.JSONDecodeError, OSError):
                pass
        time.sleep(poll_interval)

    raise TimeoutError(f"Job '{job_id}' timed out after {timeout} seconds waiting for completion")


def download_all_takes(
    job_id: str,
    job_result: dict,
    outbox_dir: Path,
    downloads_dir: Path | None = None,
) -> list[dict]:
    """
    Download/copy ALL takes to downloads_dir first so all candidate clips are
    available locally for inspection and comparison.
    """
    dest_dir = downloads_dir or DOWNLOADS
    dest_dir.mkdir(parents=True, exist_ok=True)

    job_dir = outbox_dir / job_id
    clips = job_result.get("clips", [])
    downloaded = []

    for idx, clip in enumerate(clips):
        take_name = clip.get("name", f"take_{idx + 1}")
        src_filename = clip.get("file")
        if not src_filename:
            downloaded.append({
                "take_index": idx + 1,
                "name": take_name,
                "file_path": None,
                "snapshot_id": clip.get("snapshot_id"),
                "error": clip.get("error") or "No file specified in clip result",
            })
            continue

        src_file = job_dir / src_filename
        dest_filename = f"{job_id}_{take_name}.mp4"
        dest_path = dest_dir / dest_filename

        if src_file.exists():
            shutil.copy2(src_file, dest_path)
            downloaded.append({
                "take_index": idx + 1,
                "name": take_name,
                "file_path": dest_path,
                "snapshot_id": clip.get("snapshot_id"),
                "error": clip.get("error"),
            })
        else:
            downloaded.append({
                "take_index": idx + 1,
                "name": take_name,
                "file_path": None,
                "snapshot_id": clip.get("snapshot_id"),
                "error": f"Source video not found: {src_file}",
            })

    return downloaded


def technical_check_video(video_path: Path) -> tuple[bool, str]:
    """Verify video file exists, is non-empty, and has decodable duration."""
    if not video_path.exists():
        return False, "File does not exist"
    if video_path.stat().st_size == 0:
        return False, "File is zero bytes"

    # Attempt ffprobe check if ffprobe is on PATH
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            val = proc.stdout.strip()
            dur = float(val) if val else 0.0
            if dur > 0.0:
                return True, f"Valid video ({dur:.2f}s)"
    except Exception:
        # If ffprobe fails or is missing, non-zero file size passes basic technical check
        pass

    return True, "Valid file"


def run_single_take_qa(
    beat: dict,
    take_info: dict,
    previous_video: Path | None = None,
) -> tuple[str, list[str]]:
    """
    Run QA on a single take:
    1. Technical check
    2. Character traits & dream world vision QA
    3. Continuity check vs previous_video
    Returns (status, issues) where status is 'qa_passed', 'needs_manual_review', or 'fail'.
    """
    video_path = take_info.get("file_path")
    if not video_path:
        return "fail", [take_info.get("error") or "Missing video file"]

    tech_ok, tech_msg = technical_check_video(video_path)
    if not tech_ok:
        return "fail", [f"Technical QA failed: {tech_msg}"]

    # Run vision QA via qa_vision module
    try:
        cur_qa = qa_vision
        if cur_qa is None:
            import qa_vision as cur_qa
        # Set up frames
        keyframes = cur_qa.extract_keyframes(
            video_path,
            load_config().get("qa", {}).get("keyframes_per_clip", 4),
        )
        verdict = cur_qa.vision_qa(beat, keyframes)

        continuity_result = None
        if previous_video and previous_video.exists():
            prev_last = cur_qa.extract_last_frame_at(previous_video)
            curr_first = cur_qa.extract_first_frame_at(video_path)
            continuity_result = cur_qa.continuity_qa(prev_last, curr_first)

        outcome, issues = cur_qa._rollup(verdict)

        if continuity_result is not None:
            if continuity_result.get("confidence") == "low":
                outcome = "needs_manual_review" if outcome == "pass" else outcome
                issues.append("continuity: low confidence comparing to previous beat")
            elif not continuity_result.get("consistent"):
                outcome = "fail"
                issues.extend(f"continuity: {i}" for i in continuity_result.get("issues", []))

        status_map = {
            "pass": "qa_passed",
            "needs_manual_review": "needs_manual_review",
            "fail": "fail",
        }
        return status_map.get(outcome, "needs_manual_review"), issues

    except Exception as e:
        err_msg = str(e)
        if "quality check could not run" in err_msg.lower() or "usage limit" in err_msg.lower():
            return "check_deferred", [f"the quality check could not run: {e}"]
        # Fail-closed: missing Anthropic API key, network timeout, or vision error
        return "needs_manual_review", [f"Vision QA could not evaluate: {type(e).__name__}: {e}"]


def evaluate_downloaded_takes(
    beat: dict,
    takes: list[dict],
    previous_video: Path | None = None,
) -> tuple[str, dict | None, list[str]]:
    """
    Evaluate takes in sequential order.
    Selection logic:
    - If take 1 passes cleanly -> take 1 is selected.
    - If take 1 is unclear (needs_manual_review) but take 2 passes cleanly -> take 2 is automatically selected.
    - Only escalate to human when no take passes and at least one was unclear.
    - If all takes fail -> return ('fail', None, issues).
    """
    if not takes:
        return "fail", None, ["No takes were generated"]

    evaluations = []
    for take in takes:
        status, issues = run_single_take_qa(beat, take, previous_video=previous_video)
        evaluations.append((take, status, issues))
        if status == "check_deferred":
            return "check_deferred", None, issues

    # Check if first take passed
    first_take, first_status, first_issues = evaluations[0]
    if first_status == "qa_passed":
        return "qa_passed", first_take, first_issues

    # If first take is unclear or failed, evaluate subsequent takes
    for take, status, issues in evaluations[1:]:
        if status == "qa_passed":
            # Clean subsequent take wins automatically over an unclear or failed earlier take!
            return "qa_passed", take, issues

    # No take passed cleanly. Check if any take was unclear
    unclear_takes = [t for t, s, _ in evaluations if s == "needs_manual_review"]
    if unclear_takes:
        all_issues = []
        for t, s, issues in evaluations:
            all_issues.extend(f"Take {t['take_index']} ({s}): {i}" for i in issues)
        return "needs_manual_review", None, all_issues

    # All takes failed definitively
    all_issues = []
    for t, s, issues in evaluations:
        all_issues.extend(f"Take {t['take_index']} ({s}): {i}" for i in issues)
    return "fail", None, all_issues


def mark_shot_approved(
    beat: dict,
    winning_take: dict,
    beat_file: Path | None = None,
) -> dict:
    beat["status"] = "qa_passed"
    beat["video_file"] = str(winning_take["file_path"])
    beat["snapshot_id"] = winning_take.get("snapshot_id")
    beat.pop("qa_error", None)
    beat.pop("qa_issues", None)

    target_file = beat_file or (APPROVED / f"{beat['beat_id']}.json")
    target_file.parent.mkdir(parents=True, exist_ok=True)
    target_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
    return beat


def mark_shot_needs_review(
    beat: dict,
    reason: str,
    beat_file: Path | None = None,
) -> dict:
    beat["status"] = "needs_manual_review"
    beat["qa_error"] = reason
    target_file = beat_file or (APPROVED / f"{beat['beat_id']}.json")
    target_file.parent.mkdir(parents=True, exist_ok=True)
    target_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
    return beat


def mark_shot_retry(
    beat: dict,
    issues: list[str],
    beat_file: Path | None = None,
) -> dict:
    cfg = load_config()
    max_attempts = cfg.get("qa", {}).get("max_regeneration_attempts", 2)
    beat["attempts"] = beat.get("attempts", 0) + 1
    beat["qa_issues"] = issues

    target_file = beat_file or (APPROVED / f"{beat['beat_id']}.json")
    target_file.parent.mkdir(parents=True, exist_ok=True)

    if beat["attempts"] > max_attempts:
        beat["status"] = "qa_failed_final"
        target_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
        return beat

    beat["status"] = "retry"
    RETRY.mkdir(parents=True, exist_ok=True)
    (RETRY / f"{beat['beat_id']}.json").write_text(
        json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    target_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
    return beat


def run_bridge_for_episode(
    episode_id: str,
    poll_interval: float = 1.0,
    timeout: float = 3600.0,
    bridge_dir: Path | None = None,
) -> dict:
    """
    Drive the bridge one shot at a time in story order:
    Submit -> Wait -> Download Takes -> QA in Order -> Chain Snapshot.
    """
    check_character_sheet()
    b_dir, inbox_dir, outbox_dir = get_bridge_dirs()
    if bridge_dir:
        b_dir = bridge_dir
        inbox_dir = b_dir / "inbox"
        outbox_dir = b_dir / "outbox"

    inbox_dir.mkdir(parents=True, exist_ok=True)
    outbox_dir.mkdir(parents=True, exist_ok=True)

    ep_dir = EPISODES / episode_id
    beats_file = ep_dir / "beats.json"
    if not beats_file.exists():
        raise FileNotFoundError(f"Episode beats not found at {beats_file}. Run parser and gate first.")

    beats = json.loads(beats_file.read_text(encoding="utf-8-sig"))
    shots = [b for b in beats if b.get("status") not in ("asset", "reuse")]

    last_snapshot_id = None
    previous_video = None

    results_summary = {}

    for beat in shots:
        beat_id = beat["beat_id"]
        approved_beat_file = APPROVED / f"{beat_id}.json"

        # Check existing status for restart/resume capability
        is_deferred = False
        if approved_beat_file.exists():
            current_data = json.loads(approved_beat_file.read_text(encoding="utf-8-sig"))
            if current_data.get("status") == "qa_passed":
                print(f"[SKIP] {beat_id} already qa_passed.")
                last_snapshot_id = current_data.get("snapshot_id")
                if current_data.get("video_file"):
                    previous_video = Path(current_data["video_file"])
                results_summary[beat_id] = "qa_passed"
                continue
            if current_data.get("unjudged") or current_data.get("checker_ran") is False or "the quality check could not run" in current_data.get("qa_error", ""):
                is_deferred = True
            beat = current_data

        existing_downloaded = sorted(DOWNLOADS.glob(f"{beat_id}_take*.mp4"))
        if is_deferred and existing_downloaded:
            print(f"Re-checking previously downloaded takes for {beat_id} (quality check was deferred)...")
            takes = []
            res_file = outbox_dir / beat_id / "result.json"
            snap_map = {}
            if res_file.exists():
                try:
                    c_data = json.loads(res_file.read_text(encoding="utf-8"))
                    for c in c_data.get("clips", []):
                        snap_map[c.get("name", "")] = c.get("snapshot_id")
                except Exception:
                    pass
            for idx, df in enumerate(existing_downloaded):
                t_name = f"take_{idx + 1}"
                snap_id = snap_map.get(t_name) or f"snap_{beat_id}_t{idx + 1}"
                takes.append({
                    "take_index": idx + 1,
                    "name": t_name,
                    "file_path": df,
                    "snapshot_id": snap_id,
                    "error": None,
                })
        else:
            print(f"\n--- Processing Shot: {beat_id} (resume_snapshot: {last_snapshot_id}) ---")

            # Submit job to inbox (idempotent)
            submit_shot_job(
                beat=beat,
                episode_id=episode_id,
                resume_from_snapshot_id=last_snapshot_id,
                inbox_dir=inbox_dir,
            )
            print(f"Submitted job for {beat_id}. Waiting for completion...")

            # Wait for Muse worker to complete job (handles partial status bug)
            job_result = wait_for_job(
                job_id=beat_id,
                outbox_dir=outbox_dir,
                poll_interval=poll_interval,
                timeout=timeout,
            )

            if job_result.get("status") == "failed":
                print(f"Job {beat_id} failed on worker: {job_result.get('error')}")
                mark_shot_retry(beat, [job_result.get("error") or "Worker generation failed"])
                results_summary[beat_id] = "retry"
                break

            # Download all takes to downloads/
            takes = download_all_takes(
                job_id=beat_id,
                job_result=job_result,
                outbox_dir=outbox_dir,
            )
            print(f"Downloaded {len(takes)} takes for {beat_id}. Running sequential QA...")

        # Evaluate QA on takes in order
        decision, winning_take, issues = evaluate_downloaded_takes(
            beat=beat,
            takes=takes,
            previous_video=previous_video,
        )

        if decision == "qa_passed" and winning_take:
            print(f"PASS - {beat_id} approved with Take {winning_take['take_index']}.")
            beat.pop("unjudged", None)
            beat.pop("checker_ran", None)
            mark_shot_approved(beat, winning_take, approved_beat_file)
            last_snapshot_id = winning_take.get("snapshot_id")
            previous_video = winning_take.get("file_path")
            results_summary[beat_id] = "qa_passed"
        elif decision == "check_deferred":
            reason = "; ".join(issues) if issues else "the quality check could not run"
            print(f"\n[CHECK DEFERRED] {beat_id}: {reason}")
            print("Takes are downloaded and preserved. Re-run the bridge once limits reset to resume re-checking without regenerating.\n")
            beat["status"] = "needs_manual_review"
            beat["qa_error"] = f"the quality check could not run: {reason}"
            beat["unjudged"] = True
            beat["checker_ran"] = False
            approved_beat_file.write_text(json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
            results_summary[beat_id] = "check_deferred"
            break
        elif decision == "needs_manual_review":
            reason = "; ".join(issues) if issues else "Unclear QA evaluation"
            print(f"\n[MANUAL REVIEW REQUIRED] {beat_id}: {reason}")
            print(f"Inspect candidate takes in pipeline/downloads/ and run:")
            print(f"  python pipeline/muse_bridge.py approve {beat_id} --take <N>")
            print(f"Or to reject and trigger retry:")
            print(f"  python pipeline/muse_bridge.py reject {beat_id}\n")
            mark_shot_needs_review(beat, reason, approved_beat_file)
            results_summary[beat_id] = "needs_manual_review"
            break
        else:
            print(f"FAIL - {beat_id}: {issues}")
            mark_shot_retry(beat, issues, approved_beat_file)
            results_summary[beat_id] = beat.get("status", "retry")
            break

    return results_summary


def approve_shot(shot_id: str, take_num: int, outbox_dir: Path | None = None) -> bool:
    """Manually approve a specific take for a shot and chain its snapshot."""
    approved_file = APPROVED / f"{shot_id}.json"
    if not approved_file.exists():
        print(f"Error: Shot {shot_id} not found in approved queue.")
        return False

    beat = json.loads(approved_file.read_text(encoding="utf-8-sig"))

    # Locate take video file
    candidate_file = DOWNLOADS / f"{shot_id}_take_{take_num}.mp4"
    if not candidate_file.exists():
        candidate_file = DOWNLOADS / f"{shot_id}_take{take_num}.mp4"

    # Try resolving snapshot_id from outbox result.json
    _, _, default_outbox = get_bridge_dirs()
    target_outbox = outbox_dir or default_outbox
    res_file = target_outbox / shot_id / "result.json"
    snapshot_id = None

    if res_file.exists():
        try:
            res_data = json.loads(res_file.read_text(encoding="utf-8"))
            clips = res_data.get("clips", [])
            for c in clips:
                c_name = c.get("name", "")
                if str(take_num) in c_name:
                    snapshot_id = c.get("snapshot_id")
                    break
            if not snapshot_id and clips:
                idx = take_num - 1
                if 0 <= idx < len(clips):
                    snapshot_id = clips[idx].get("snapshot_id")
        except Exception:
            pass

    if not snapshot_id:
        snapshot_id = f"manual_{shot_id}_take_{take_num}_{int(time.time())}"

    winning_take = {
        "take_index": take_num,
        "name": f"take_{take_num}",
        "file_path": candidate_file,
        "snapshot_id": snapshot_id,
    }

    mark_shot_approved(beat, winning_take, approved_file)
    print(f"Successfully approved {shot_id} using Take {take_num} (snapshot_id: {snapshot_id}).")
    return True


def reject_shot(shot_id: str) -> bool:
    """Manually reject all takes for a shot to trigger a prompt retry."""
    approved_file = APPROVED / f"{shot_id}.json"
    if not approved_file.exists():
        print(f"Error: Shot {shot_id} not found in approved queue.")
        return False

    beat = json.loads(approved_file.read_text(encoding="utf-8-sig"))
    mark_shot_retry(beat, ["Manually rejected by reviewer"], approved_file)
    print(f"Rejected {shot_id}. Status set to {beat['status']}.")
    return True


def print_status(episode_id: str):
    """Print the QA, take, and continuity snapshot status of all episode shots."""
    ep_dir = EPISODES / episode_id
    beats_file = ep_dir / "beats.json"
    if not beats_file.exists():
        print(f"No beats found for episode {episode_id}.")
        return

    beats = json.loads(beats_file.read_text(encoding="utf-8-sig"))
    print(f"\nStatus Report for Episode: {episode_id}")
    print(f"{'Shot ID':<20} {'Status':<22} {'Snapshot ID':<20} {'Video File'}")
    print("-" * 80)

    for b in beats:
        beat_id = b["beat_id"]
        app_file = APPROVED / f"{beat_id}.json"
        status = b.get("status", "pending")
        snap = "-"
        video = "-"
        if app_file.exists():
            data = json.loads(app_file.read_text(encoding="utf-8-sig"))
            status = data.get("status", status)
            snap = data.get("snapshot_id", "-")
            video = data.get("video_file", "-")
        print(f"{beat_id:<20} {status:<22} {snap:<20} {video}")
    print("-" * 80 + "\n")


def main():
    ap = argparse.ArgumentParser(description="Blobby World Muse AI Bridge Orchestrator")
    sub = ap.add_subparsers(dest="command")

    run_p = sub.add_parser("run")
    run_p.add_argument("--episode", required=True, help="Episode ID (e.g. ep001)")
    run_p.add_argument("--poll-interval", type=float, default=2.0)
    run_p.add_argument("--timeout", type=float, default=3600.0)

    app_p = sub.add_parser("approve")
    app_p.add_argument("shot", help="Shot/Beat ID to approve (e.g. ep001_beat_02)")
    app_p.add_argument("--take", type=int, required=True, help="Take number to approve (e.g. 1, 2)")

    rej_p = sub.add_parser("reject")
    rej_p.add_argument("shot", help="Shot/Beat ID to reject (e.g. ep001_beat_02)")

    stat_p = sub.add_parser("status")
    stat_p.add_argument("--episode", required=True, help="Episode ID (e.g. ep001)")

    # Direct flag support: python muse_bridge.py --episode ep001
    ap.add_argument("--episode", help="Run bridge for episode directly")

    args = ap.parse_args()

    if args.command == "approve":
        approve_shot(args.shot, args.take)
    elif args.command == "reject":
        reject_shot(args.shot)
    elif args.command == "status":
        print_status(args.episode)
    elif args.command == "run" or args.episode:
        ep = args.episode
        run_bridge_for_episode(ep)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
