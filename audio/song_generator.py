"""
Blobby World Song Generator
Mixes JennyNeural sung vocals with programmatic musical backing.
100% original — zero copyright risk.
"""

import asyncio
import os
from pathlib import Path
from pydub import AudioSegment
from audio.tts_generator import generate_sung_vocals
from audio.music_engine import generate_backing_wav
from config import ASSETS_DIR


# Maps plain-English mood descriptions to engine mood keys
_MOOD_KEYWORD_MAP = {
    "sad":        "loving",   "comfort":    "loving",   "warm":       "loving",
    "happy":      "happy",    "joy":        "happy",    "fun":        "playful",
    "play":       "playful",  "energetic":  "playful",  "bounce":     "playful",
    "calm":       "calm",     "soft":       "calm",     "quiet":      "calm",
    "party":      "celebration", "celebrate": "celebration", "exciting": "celebration",
    "rain":       "rainy",    "cozy":       "rainy",    "inside":     "gentle",
    "dream":      "dreamy",   "magic":      "dreamy",   "night":      "dreamy",
    "wonder":     "wonder",   "curious":    "wonder",   "discover":   "wonder",
    "love":       "loving",   "hug":        "loving",   "friend":     "gentle",
}


def _mood_from_note(mood_note: str, fallback: str = "gentle") -> str:
    """
    Converts a free-text mood description (e.g. from a reference audio)
    into one of the music engine's mood keys.
    """
    note_lower = mood_note.lower()
    for keyword, key in _MOOD_KEYWORD_MAP.items():
        if keyword in note_lower:
            return key
    return fallback


async def generate_episode_song(lyrics: str, scene_id: str,
                                 mood: str = "gentle",
                                 mood_note: str = None) -> str:
    """
    Full pipeline:
    1. JennyNeural sings the lyrics (slower, higher pitch = more melodic)
    2. Programmatic backing track generated to match duration
    3. Mixed: vocals at 0dB, backing at -8dB
    Returns path to final mixed WAV.
    """
    # Step 1: Generate sung vocals
    vocals_path = await generate_sung_vocals(lyrics, scene_id)
    vocals      = AudioSegment.from_file(vocals_path)
    duration_s  = len(vocals) / 1000.0

    # Step 2: Generate backing to match
    backing_path = generate_backing_wav(duration_s, mood)
    backing      = AudioSegment.from_file(backing_path)

    # Loop backing if shorter than vocals
    while len(backing) < len(vocals):
        backing = backing + backing
    backing = backing[:len(vocals)]

    # Step 3: Mix
    mixed = vocals.overlay(backing - 8)
    song_path = str(ASSETS_DIR / "audio" / f"{scene_id}_song.wav")
    mixed.export(song_path, format="wav")

    # Cleanup temp files
    for p in [vocals_path, backing_path]:
        if os.path.exists(p):
            os.remove(p)

    print(f"   Song [{mood}] {scene_id}: {duration_s:.1f}s mixed")
    return song_path


def duck_music_under_narration(music_path: str, duration_s: float,
                                mood: str = "gentle") -> str:
    """
    Creates a background music track ducked to ~15% volume (-17dB).
    Used under narration scenes.
    """
    backing_path = generate_backing_wav(min(30.0, duration_s), mood)
    backing      = AudioSegment.from_file(backing_path)

    # Loop to fill
    target_ms = int(duration_s * 1000)
    while len(backing) < target_ms:
        backing = backing + backing
    backing = backing[:target_ms]

    # Duck: -17dB ≈ 15% perceived volume
    backing = (backing - 17).fade_in(1500).fade_out(2000)

    out_path = str(ASSETS_DIR / "music" / f"bg_{mood}_{int(duration_s)}.wav")
    backing.export(out_path, format="wav")

    if os.path.exists(backing_path):
        os.remove(backing_path)

    return out_path
