"""
Blobby World Audio Assembler
Mixes narration + background music into the final scene audio track.
"""

import os
from pydub import AudioSegment
from config import ASSETS_DIR, AUDIO_CHANNELS, SAMPLE_RATE


def mix_scene_audio(narration_path: str, music_path: str = None,
                    narration_vol_db: float = 0.0,
                    music_vol_db: float = -17.0) -> str:
    """
    Mixes narration and background music for a single scene.
    Returns path to the mixed WAV file.
    """
    narration = AudioSegment.from_file(narration_path)
    narration = narration + narration_vol_db

    if music_path and os.path.exists(music_path):
        music = AudioSegment.from_file(music_path)
        music = music + music_vol_db
        # Loop music if shorter
        while len(music) < len(narration):
            music = music + music
        music = music[:len(narration)]
        mixed = narration.overlay(music)
    else:
        mixed = narration

    mixed = mixed.set_frame_rate(SAMPLE_RATE).set_channels(AUDIO_CHANNELS)

    out_name = os.path.basename(narration_path).replace("_narration.wav", "_mixed.wav")
    out_path = str(ASSETS_DIR / "audio" / out_name)
    mixed.export(out_path, format="wav")
    return out_path


def concat_scene_audios(audio_paths: list) -> str:
    """Concatenates all scene audio files into one master audio track."""
    combined = AudioSegment.empty()
    for p in audio_paths:
        if os.path.exists(p):
            combined += AudioSegment.from_file(p)
        else:
            print(f"   WARNING: audio not found: {p}")

    out_path = str(ASSETS_DIR / "audio" / "master_audio.wav")
    combined.set_frame_rate(SAMPLE_RATE).set_channels(AUDIO_CHANNELS)
    combined.export(out_path, format="wav")
    return out_path
