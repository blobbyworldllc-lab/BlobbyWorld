"""
Blobby World TTS Generator
Warm, natural voices via Microsoft Edge TTS.
Zero cost. Zero copyright. Works after: pip install edge-tts
"""

import asyncio
import edge_tts
from pathlib import Path
from config import VOICES, TTS_RATE, TTS_PITCH, SONG_RATE, SONG_PITCH, ASSETS_DIR


async def generate_narration(text: str, scene_id: str,
                              voice_type: str = "narrator") -> tuple:
    """
    Returns (wav_path, word_timing_list).
    word_timing_list: [{"word": str, "start_ms": int, "duration_ms": int}]
    """
    voice       = VOICES.get(voice_type, VOICES["narrator"])
    output_path = str(ASSETS_DIR / "audio" / f"{scene_id}_narration.wav")
    timing_data = []
    audio_chunks = []

    communicate = edge_tts.Communicate(text, voice, rate=TTS_RATE, pitch=TTS_PITCH,
                                       boundary="WordBoundary")

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_chunks.append(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            timing_data.append({
                "word":        chunk["text"],
                "start_ms":    chunk["audio_offset"] // 10000,
                "duration_ms": chunk["duration"]      // 10000,
            })

    with open(output_path, "wb") as f:
        for chunk in audio_chunks:
            f.write(chunk)

    print(f"   TTS [{voice_type}] {scene_id}: {len(timing_data)} words")
    return output_path, timing_data


async def generate_sung_vocals(lyrics: str, scene_id: str) -> str:
    """
    Generates sung vocals with JennyNeural at song rate/pitch.
    Returns wav_path.
    """
    voice       = VOICES["singing"]
    output_path = str(ASSETS_DIR / "temp" / f"{scene_id}_vocals_raw.wav")

    communicate = edge_tts.Communicate(lyrics, voice, rate=SONG_RATE, pitch=SONG_PITCH)
    await communicate.save(output_path)

    print(f"   TTS [singing] {scene_id}: vocals generated")
    return output_path
