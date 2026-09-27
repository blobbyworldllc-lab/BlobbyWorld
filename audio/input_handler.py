"""
Blobby World Audio Input Handler
Processes user-provided audio/video files.
Runs a basic copyright check before accepting user audio.
"""

import os
from pathlib import Path
from pydub import AudioSegment


KNOWN_ROYALTY_FREE_INDICATORS = [
    "cc0", "creative commons", "public domain", "royalty free",
    "original", "my recording", "i made", "i recorded",
]

KNOWN_COMMERCIAL_INDICATORS = [
    "spotify", "apple music", "youtube music", "soundcloud",
    "billboard", "radio", "popular song", "cover",
]


def _basic_copyright_check(file_path: str, confirm_copyright: bool = False) -> dict:
    """
    Lightweight heuristic check.
    Production systems would use audio fingerprinting (AcoustID/AudD).
    """
    fname = Path(file_path).name.lower()

    if confirm_copyright:
        return {"pass": True, "reason": "User confirmed copyright ownership"}

    for ind in KNOWN_COMMERCIAL_INDICATORS:
        if ind in fname:
            return {"pass": False, "reason": f"Filename suggests commercial music: '{ind}'"}

    # File size guard: very large files (>50MB) unlikely to be originals
    size_mb = os.path.getsize(file_path) / (1024 * 1024)
    if size_mb > 50:
        return {
            "pass": False,
            "reason": f"File too large ({size_mb:.1f}MB). "
                      "Large files may be commercial recordings. "
                      "Use --confirm_copyright if you own the rights.",
        }

    return {"pass": True, "reason": "Basic check passed — assumed original"}


def process_user_audio_input(file_path: str,
                              confirm_copyright: bool = False) -> dict:
    """
    Validates, checks copyright, and extracts best 30-second segment.
    Returns a result dict with success flag and processed audio path.
    """
    if not os.path.exists(file_path):
        return {"success": False, "reason": f"File not found: {file_path}"}

    ext = Path(file_path).suffix.lower()
    if ext not in (".mp3", ".wav", ".m4a", ".mp4", ".mov", ".aac", ".ogg"):
        return {"success": False, "reason": f"Unsupported file type: {ext}"}

    check = _basic_copyright_check(file_path, confirm_copyright)
    if not check["pass"]:
        return {"success": False, "reason": check["reason"]}

    # Load audio (handles video files too via pydub/ffmpeg)
    try:
        audio = AudioSegment.from_file(file_path)
    except Exception as e:
        return {"success": False, "reason": f"Could not read audio: {e}"}

    # Find the loudest 30-second segment (most energetic part)
    segment_ms   = 30_000
    best_start   = 0
    best_energy  = -1

    for start in range(0, max(1, len(audio) - segment_ms), 5000):
        chunk  = audio[start:start + segment_ms]
        energy = chunk.rms
        if energy > best_energy:
            best_energy = energy
            best_start  = start

    best_segment = audio[best_start:best_start + segment_ms]
    # Fade in/out
    best_segment = best_segment.fade_in(500).fade_out(1000)

    from config import ASSETS_DIR
    out_path = str(ASSETS_DIR / "audio" / "user_provided_song.wav")
    best_segment.export(out_path, format="wav")

    return {
        "success":    True,
        "reason":     check["reason"],
        "audio_path": out_path,
        "duration_s": len(best_segment) / 1000.0,
        "segment_start_ms": best_start,
    }
