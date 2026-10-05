"""
music_engine.py — Blobby World 100% Synthetic Music Engine
Generates original, mathematically computed background music using pure Python and NumPy.
Zero external samples, zero licensed loops. 100% copyright-free and immune to YouTube Content ID.
"""

import sys
from pathlib import Path
import numpy as np
import scipy.io.wavfile as wavfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SAMPLE_RATE = 44100

PROGRESSIONS = {
    "gentle":      [261.63, 311.13, 392.00, 466.16],   # Cm gentle
    "happy":       [261.63, 329.63, 392.00, 523.25],   # C major
    "bouncy":      [261.63, 392.00, 440.00, 349.23],   # C - G - Am - F (upbeat pop loop)
    "playful":     [261.63, 329.63, 415.30, 523.25],   # C major + aug
    "calm":        [261.63, 293.66, 349.23, 392.00],   # Csus2
    "dreamy":      [293.66, 349.23, 440.00, 523.25],   # D pentatonic
    "wonder":      [261.63, 392.00, 523.25, 659.25],   # Open fifth sparkle
    "loving":      [261.63, 311.13, 349.23, 415.30],   # Cm7 soft
}

MELODY_PATTERNS = {
    "gentle":      [1.0, 1.125, 1.25, 1.5, 1.25, 1.0],
    "happy":       [1.0, 1.25, 1.5, 2.0, 1.5, 1.25, 1.0, 0.75],
    "bouncy":      [1.0, 1.25, 1.5, 2.0, 1.5, 1.25, 1.0, 1.5],
    "playful":     [1.0, 1.5, 2.0, 1.5, 1.25, 1.0, 1.5, 2.0],
    "calm":        [1.0, 1.125, 1.25, 1.125, 1.0],
    "dreamy":      [1.0, 1.25, 1.5, 1.875, 1.5, 1.25],
    "wonder":      [1.0, 1.5, 2.0, 1.5, 1.0, 0.75, 1.0],
    "loving":      [1.0, 1.125, 1.25, 1.0, 0.875],
}

def _pluck_envelope(length: int, sr: int) -> np.ndarray:
    t = np.arange(length) / sr
    env = np.exp(-t * 4.5)
    atk = min(int(sr * 0.002), length)
    env[:atk] *= np.linspace(0, 1, atk)
    return env

def _pad_envelope(length: int) -> np.ndarray:
    env = np.ones(length, dtype=np.float32)
    fade_in = min(int(length * 0.15), length)
    fade_out = min(int(length * 0.20), length)
    env[:fade_in] *= np.linspace(0, 1, fade_in)
    env[-fade_out:] *= np.linspace(1, 0, fade_out)
    return env

def generate_background_music(duration_s: float, mood: str = "dreamy", out_path: str = None) -> str:
    """
    Synthesizes a 100% original, copyright-free instrumental music track.
    Outputs 44.1kHz stereo WAV.
    """
    chord = PROGRESSIONS.get(mood, PROGRESSIONS["dreamy"])
    root = chord[0]
    sr = SAMPLE_RATE
    n = int(sr * duration_s)
    t = np.linspace(0, duration_s, n, endpoint=False)
    mono_audio = np.zeros(n, dtype=np.float32)

    # 1. Warm harmonic pad
    pad_env = _pad_envelope(n)
    for freq in chord:
        mono_audio += pad_env * (
            0.08 * np.sin(2 * np.pi * freq * t) +
            0.03 * np.sin(2 * np.pi * freq * 2 * t) +
            0.01 * np.sin(2 * np.pi * freq * 3 * t) +
            0.005 * np.sin(2 * np.pi * freq * 4 * t)
        )

    # 2. Pentatonic pluck melody
    pattern = MELODY_PATTERNS.get(mood, MELODY_PATTERNS["dreamy"])
    bpm = 112 if mood == "bouncy" else 84
    note_dur_s = 0.35 if mood == "bouncy" else 0.55
    note_dur = int(sr * note_dur_s)
    beat_gap = int(sr * (0.02 if mood == "bouncy" else 0.05))
    note_start = int(sr * 0.2)

    loops = int(duration_s / (note_dur_s * len(pattern))) + 2
    for i, ratio in enumerate(pattern * loops):
        ns = note_start + i * (note_dur + beat_gap)
        if ns + note_dur > n:
            break
        freq = root * ratio
        lt = np.linspace(0, note_dur_s, note_dur, endpoint=False)
        env = _pluck_envelope(note_dur, sr)
        note = env * (
            0.14 * np.sin(2 * np.pi * freq * lt) +
            0.05 * np.sin(2 * np.pi * freq * 2 * lt) +
            0.02 * np.sin(2 * np.pi * freq * 3 * lt)
        )
        mono_audio[ns:ns + note_dur] += note

    # 3. Soft gentle heartbeat/bouncy rhythm
    beat_interval = int(sr * 60 / bpm)
    beat_len = min(1000, n)
    kick_gain = 0.12 if mood == "bouncy" else 0.08
    for bs in range(0, max(0, n - beat_len), beat_interval):
        env = np.exp(-np.linspace(0, 8, beat_len)) * kick_gain
        sweep = np.sin(2 * np.pi * np.linspace(80, 38, beat_len) * np.linspace(0, beat_len / sr, beat_len))
        mono_audio[bs:bs + beat_len] += env * sweep

    # 4. Soft shaker / clap on off-beats
    shaker_interval = beat_interval * (1 if mood == "bouncy" else 2)
    shaker_len = min(300, n)
    rng_state = np.random.default_rng(42)
    shaker_gain = 0.025 if mood == "bouncy" else 0.015
    for ss in range(beat_interval // 2, max(0, n - shaker_len), shaker_interval):
        env = np.exp(-np.linspace(0, 25, shaker_len)) * shaker_gain
        noise = rng_state.uniform(-1, 1, shaker_len).astype(np.float32)
        mono_audio[ss:ss + shaker_len] += env * noise

    # 5. Echo / Reverb tail
    echo_delay = int(sr * 0.20)
    if n > echo_delay:
        mono_audio[echo_delay:] += mono_audio[:-echo_delay] * 0.20

    # 6. Smooth Fade in/out
    fade = min(int(sr * 0.6), n // 4)
    if fade > 0:
        mono_audio[:fade] *= np.linspace(0, 1, fade)
        mono_audio[-fade:] *= np.linspace(1, 0, fade)

    # 7. Normalize
    mx = np.max(np.abs(mono_audio))
    if mx > 0:
        mono_audio = mono_audio / mx * 0.55

    # 8. Create stereo width (left and right channels slightly phase-shifted)
    left_channel = mono_audio
    right_channel = np.roll(mono_audio, int(sr * 0.005)) # 5ms Haas effect stereo width
    stereo = np.column_stack((left_channel, right_channel))
    stereo_int = (stereo * 32767).astype(np.int16)

    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_file), sr, stereo_int)
    print(f"🎵 Generated 100% Original Synthetic Music ({mood}, {duration_s:.1f}s) -> {out_file.name}")
    return str(out_file)
