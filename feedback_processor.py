"""
Blobby World Feedback Processor
Applies user feedback to an existing storyboard — re-renders ONLY changed scenes.
Never re-renders the full episode. Saves as v+1.
"""

import re
import json
import asyncio
from pathlib import Path
from idea_to_screenplay import load_storyboard, save_storyboard
from generator import generate_all_assets
from renderer.assembler import assemble_final_video
from subtitles.generator import generate_srt, burn_subtitles
from branding.watermark import add_watermark
from config import STORYBOARDS_DIR, OUTPUT_DIR, SIGNATURE_IMAGE


# ── Feedback parsing rules ─────────────────────────────────────────────────
FEEDBACK_RULES = [
    # Song pacing
    (r"song.*slow|slow.*song",          "song_slower"),
    (r"song.*fast|fast.*song",          "song_faster"),
    # Song repeat
    (r"repeat.*song|song.*again|more.*song", "song_repeat"),
    # Scene content additions
    (r"more butter(flies?)",            "add_butterflies"),
    (r"more flower",                    "add_flowers"),
    (r"more star",                      "add_stars"),
    (r"longer.*goodbye|goodbye.*longer","extend_goodbye"),
    (r"slower.*narration|narration.*slower", "narration_slower"),
    (r"faster.*narration|narration.*faster", "narration_faster"),
    # Scene additions
    (r"add.*scene|more.*scene",         "add_scene"),
]


def _parse_feedback(feedback: str) -> list:
    """Returns list of matched action strings from feedback text."""
    actions = []
    fl      = feedback.lower()
    for pattern, action in FEEDBACK_RULES:
        if re.search(pattern, fl):
            actions.append(action)
    if not actions:
        actions.append("general_update")
    return actions


def _apply_action(storyboard: dict, action: str, feedback: str) -> list:
    """
    Applies a single action to the storyboard.
    Returns list of scene_ids that need re-rendering.
    """
    dirty = []

    if action == "song_slower":
        for scene in storyboard["scenes"]:
            if scene.get("voice_type") == "singing":
                scene["tts_rate_override"] = "-25%"
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "song_faster":
        for scene in storyboard["scenes"]:
            if scene.get("voice_type") == "singing":
                scene["tts_rate_override"] = "-5%"
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "song_repeat":
        # Find song scene and duplicate its lyrics
        for scene in storyboard["scenes"]:
            if scene.get("voice_type") == "singing":
                lyrics = scene.get("song_lyrics", "")
                scene["song_lyrics"] = lyrics + "\n" + lyrics
                scene["narration"]   = scene["song_lyrics"]
                scene["duration_seconds"] = int(scene.get("duration_seconds", 55) * 1.5)
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "add_butterflies":
        for scene in storyboard["scenes"]:
            if scene.get("background") in ("garden", "meadow", "forest"):
                scene.setdefault("extra_props", []).append("butterflies")
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "add_flowers":
        for scene in storyboard["scenes"]:
            if scene.get("background") in ("garden", "meadow"):
                scene.setdefault("extra_props", []).append("more_flowers")
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "extend_goodbye":
        for scene in storyboard["scenes"]:
            if scene.get("slot") == "goodbye":
                scene["duration_seconds"] = scene.get("duration_seconds", 20) + 10
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action == "narration_slower":
        for scene in storyboard["scenes"]:
            if scene.get("voice_type") in ("narrator", "child"):
                scene["tts_rate_override"] = "-20%"
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    elif action in ("general_update", "add_scene"):
        # Mark all story scenes as dirty for a general re-pass
        for scene in storyboard["scenes"]:
            if scene.get("scene_type") == "story":
                scene["assets"]["generated"] = False
                dirty.append(scene["scene_id"])

    return list(set(dirty))


async def process_feedback(feedback: str, sb_path: str) -> str:
    """
    Main entry point:
    1. Load existing storyboard
    2. Parse feedback → actions
    3. Apply actions → mark dirty scenes
    4. Re-generate only dirty scenes
    5. Re-assemble and export as v+1
    """
    print(f"\n FEEDBACK PROCESSOR")
    print(f"   Feedback: {feedback[:80]}")

    storyboard = load_storyboard(sb_path)
    old_version = storyboard.get("version", 1)
    new_version = old_version + 1

    actions = _parse_feedback(feedback)
    print(f"   Detected actions: {actions}")

    dirty_ids = []
    for action in actions:
        dirty_ids.extend(_apply_action(storyboard, action, feedback))

    print(f"   Scenes to re-render: {dirty_ids or 'none (general)'}}")
    storyboard["version"] = new_version

    # Re-generate only dirty scenes
    from generator import generate_all_assets as gen
    updated = await gen(storyboard)

    ep_id = storyboard["episode_id"]

    # Assemble
    raw_video  = assemble_final_video(updated)
    all_timing = []
    for scene in updated["scenes"]:
        all_timing.extend(scene["assets"].get("timing_data", []))

    output_path = str(OUTPUT_DIR / f"{ep_id}_v{new_version}_4K.mp4")
    srt_path    = str(OUTPUT_DIR / f"{ep_id}_v{new_version}.srt")

    generate_srt(all_timing, srt_path)
    with_subs  = burn_subtitles(raw_video, all_timing)
    final      = add_watermark(with_subs, str(SIGNATURE_IMAGE))

    final.write_videofile(
        output_path, fps=30, codec="libx264",
        audio_codec="aac", audio_bitrate="320k",
        threads=8, preset="slow",
        ffmpeg_params=["-crf", "18"],
    )

    # Save updated storyboard
    new_sb_path = sb_path.replace(f"_v{old_version}.json", f"_v{new_version}.json")
    save_storyboard(updated, new_sb_path)

    print(f"\n   Updated video: {output_path}")
    return output_path
