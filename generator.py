"""
Blobby World Asset Generator
Parses storyboard.json and generates all assets asynchronously.
Phase 1: All audio concurrently (fast).
Phase 2: Videos sequentially (memory-safe).
Zero Claude API calls. Zero copyright risk.
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from config import ASSETS_DIR, STORYBOARDS_DIR


# ── Directory setup ────────────────────────────────────────────────────────

def ensure_all_dirs():
    for sub in ("audio", "video", "music", "temp"):
        (ASSETS_DIR / sub).mkdir(parents=True, exist_ok=True)
    for d in ("output", "storyboards", "branding"):
        Path(d).mkdir(exist_ok=True)
    print("   All directories ready")


# ── Audio generation ───────────────────────────────────────────────────────

async def _gen_narration(scene: dict):
    from audio.tts_generator import generate_narration
    rate_override  = scene.get("tts_rate_override")
    voice_type     = scene.get("voice_type", "narrator")
    narration      = scene.get("narration", "")
    if not narration.strip():
        narration = "..."
    return await generate_narration(
        narration, scene["scene_id"], voice_type,
    )


async def _gen_song(scene: dict, song_meta: dict):
    from audio.song_generator import generate_episode_song
    lyrics = scene.get("song_lyrics") or scene.get("narration", "")
    mood   = song_meta.get("mood", "gentle")
    return await generate_episode_song(lyrics, scene["scene_id"], mood)


# ── Main async pipeline ────────────────────────────────────────────────────

async def generate_all_assets(storyboard: dict) -> dict:
    """
    Main pipeline:
    Phase 1 — all audio concurrently
    Phase 2 — all videos sequentially
    """
    print(f"\n Generating assets for {len(storyboard['scenes'])} scenes...")
    ensure_all_dirs()

    # Generate enthusiastic signature jingle first (shared by intro + outro)
    from audio.signature_jingle import generate_signature_jingle
    jingle_path = generate_signature_jingle()

    # ── Phase 1: Audio ────────────────────────────────────────────────
    print("\n Phase 1: Generating all audio...")
    tasks = []
    for scene in storyboard["scenes"]:
        stype = scene.get("scene_type", "story")
        if stype in ("signature_card", "outro_card"):
            tasks.append(_trivial(jingle_path, []))
        elif scene.get("voice_type") == "singing":
            tasks.append(_gen_song(scene, storyboard.get("song", {})))
        else:
            tasks.append(_gen_narration(scene))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Fail closed: a scene with no audio must stop the episode, not be skipped.
    # Skipping it used to export an apparently complete but broken video.
    failed = [(scene["scene_id"], r) for scene, r in zip(storyboard["scenes"], results)
              if isinstance(r, Exception)]
    if failed:
        detail = "; ".join(f"{sid}: {type(e).__name__}: {e}" for sid, e in failed)
        raise RuntimeError(f"Audio generation failed for {len(failed)} scene(s), "
                           f"episode stopped: {detail}")

    # ── Phase 2: Video ────────────────────────────────────────────────
    print("\n Phase 2: Rendering 4K scene videos...")
    for i, scene in enumerate(storyboard["scenes"]):
        stype = scene.get("scene_type", "story")

        # Unpack result
        if isinstance(results[i], tuple):
            audio_path, timing_data = results[i]
        else:
            audio_path  = results[i]
            timing_data = []

        if stype == "signature_card":
            video_path = _render_sig_card(scene, jingle_path, "intro")
        elif stype == "outro_card":
            video_path = _render_sig_card(scene, jingle_path, "outro")
        elif scene.get("voice_type") == "singing":
            video_path = _render_scene(scene, audio_path)
        else:
            from audio.song_generator import duck_music_under_narration
            music_path  = duck_music_under_narration(
                audio_path,
                scene.get("duration_seconds", 30),
                scene.get("music_mood", "gentle"),
            )
            scene["assets"]["music_path"] = music_path
            video_path = _render_scene(scene, audio_path)

        scene["assets"]["audio_path"]   = audio_path
        scene["assets"]["video_path"]   = video_path
        scene["assets"]["timing_data"]  = timing_data
        scene["assets"]["generated"]    = True

    print("\n All assets generated!")
    return storyboard


async def _trivial(path, timing):
    return path, timing


def _render_scene(scene: dict, audio_path: str) -> str:
    from renderer.scene_renderer import render_scene
    out = str(ASSETS_DIR / "video" / f"{scene['scene_id']}.mp4")
    render_scene(scene, audio_path, out)
    return out


def _render_sig_card(scene: dict, jingle_path: str, mode: str) -> str:
    from branding.signature_handler import build_signature_clip
    out = str(ASSETS_DIR / "video" / f"{scene['scene_id']}.mp4")
    clip = build_signature_clip(jingle_path, mode=mode)
    clip.write_videofile(
        out, fps=30, codec="libx264",
        audio_codec="aac", verbose=False, logger=None,
    )
    clip.close()
    return out


# ── Storyboard I/O ─────────────────────────────────────────────────────────

def load_storyboard(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_storyboard(storyboard: dict, path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(storyboard, f, indent=2, ensure_ascii=False)


# ── Dependency check ───────────────────────────────────────────────────────

def run_syntax_check() -> bool:
    deps = [
        ("edge_tts",  "pip install edge-tts"),
        ("numpy",     "pip install numpy"),
        ("scipy",     "pip install scipy"),
        ("pydub",     "pip install pydub"),
        ("PIL",       "pip install Pillow"),
        ("moviepy",   "pip install moviepy"),
        ("manim",     "pip install manim"),
        ("mutagen",   "pip install mutagen"),
    ]
    results = {}
    for lib, cmd in deps:
        try:
            __import__(lib)
            results[lib] = "OK"
        except ImportError:
            results[lib] = f"MISSING — {cmd}"

    print("\n Dependency Check:")
    all_ok = True
    for lib, status in results.items():
        icon = "" if status == "OK" else ""
        print(f"   {icon} {lib}: {status}")
        if status != "OK":
            all_ok = False

    print(f"\n{'All dependencies OK!' if all_ok else 'Install missing deps first'}")

    # Check signature image
    from config import SIGNATURE_IMAGE
    if SIGNATURE_IMAGE.exists():
        print(f" Signature image: {SIGNATURE_IMAGE}")
    else:
        print(f" WARNING: Signature image missing at {SIGNATURE_IMAGE}")
        print(f"   Place your blobby_world_signature.png (35493.png) there.")

    return all_ok


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--storyboard", help="Path to storyboard.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        run_syntax_check()
        sys.exit(0)

    if args.storyboard:
        print(" BLOBBY WORLD ASSET GENERATOR")
        ensure_all_dirs()
        sb      = load_storyboard(args.storyboard)
        updated = asyncio.run(generate_all_assets(sb))
        save_storyboard(updated, args.storyboard)
