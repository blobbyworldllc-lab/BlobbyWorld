"""
Blobby World Music Engine — Dream World Edition
Programmatically generated music using pure Python math.
100% original — zero copyright. Every note owned by you.

Upgraded from simple sine waves to:
  - Multi-voice chord progressions
  - Melody layer (simple pentatonic)
  - Warm acoustic-style pluck envelope
  - Gentle string pad texture
  - Soft kick + shaker percussion
  - Reverb-like echo tail
  - Warm harmonic series for richness
"""

import numpy as np
import scipy.io.wavfile as wavfile
from pathlib import Path
from config import SAMPLE_RATE, ASSETS_DIR

# ── Chord progressions (root frequencies) ──────────────────────────────────
PROGRESSIONS = {
    "happy":       [261.63, 329.63, 392.00, 523.25],   # C major
    "gentle":      [261.63, 311.13, 392.00, 466.16],   # Cm gentle
    "playful":     [261.63, 329.63, 415.30, 523.25],   # C major + aug
    "calm":        [261.63, 293.66, 349.23, 392.00],   # Csus2
    "celebration": [523.25, 659.25, 783.99, 1046.50],  # C major high arpeggio
    "rainy":       [220.00, 261.63, 311.13, 349.23],   # Am/Cm
    "dreamy":      [293.66, 349.23, 440.00, 523.25],   # D pentatonic
    "wonder":      [261.63, 392.00, 523.25, 659.25],   # Open fifth sparkle
    "loving":      [261.63, 311.13, 349.23, 415.30],   # Cm7 soft
}

# ── Simple pentatonic melody sequences (relative to root) ──────────────────
MELODY_PATTERNS = {
    "happy":       [1.0, 1.25, 1.5, 2.0, 1.5, 1.25, 1.0, 0.75],
    "gentle":      [1.0, 1.125, 1.25, 1.5, 1.25, 1.0],
    "playful":     [1.0, 1.5, 2.0, 1.5, 1.25, 1.0, 1.5, 2.0],
    "calm":        [1.0, 1.125, 1.25, 1.125, 1.0],
    "celebration": [2.0, 2.5, 3.0, 2.5, 2.0, 1.5, 2.0, 3.0],
    "dreamy":      [1.0, 1.25, 1.5, 1.875, 1.5, 1.25],
    "wonder":      [1.0, 1.5, 2.0, 1.5, 1.0, 0.75, 1.0],
    "loving":      [1.0, 1.125, 1.25, 1.0, 0.875],
}


def _pluck_envelope(length: int, sr: int) -> np.ndarray:
    """Warm acoustic pluck: fast attack, exponential decay."""
    t   = np.arange(length) / sr
    env = np.exp(-t * 4.5)
    # Soft attack (2ms)
    atk = min(int(sr * 0.002), length)
    env[:atk] *= np.linspace(0, 1, atk)
    return env


def _pad_envelope(length: int) -> np.ndarray:
    """Slow attack pad for harmonic warmth."""
    env = np.ones(length, dtype=np.float32)
    fade_in  = min(int(length * 0.15), length)
    fade_out = min(int(length * 0.20), length)
    env[:fade_in]   *= np.linspace(0, 1, fade_in)
    env[-fade_out:] *= np.linspace(1, 0, fade_out)
    return env


def generate_backing_wav(duration_s: float, mood: str,
                          out_path: str = None) -> str:
    chord = PROGRESSIONS.get(mood, PROGRESSIONS["gentle"])
    root  = chord[0]
    sr    = SAMPLE_RATE
    n     = int(sr * duration_s)
    t     = np.linspace(0, duration_s, n, endpoint=False)
    audio = np.zeros(n, dtype=np.float32)

    # ── Layer 1: Warm pad (all chord tones) ──────────────────────────
    pad_env = _pad_envelope(n)
    for freq in chord:
        # Fundamental + warm harmonics
        audio += pad_env * (
            0.08 * np.sin(2 * np.pi * freq * t) +
            0.03 * np.sin(2 * np.pi * freq * 2 * t) +
            0.01 * np.sin(2 * np.pi * freq * 3 * t) +
            0.005 * np.sin(2 * np.pi * freq * 4 * t)
        )

    # ── Layer 2: Pluck melody (pentatonic) ───────────────────────────
    pattern = MELODY_PATTERNS.get(mood, MELODY_PATTERNS["gentle"])
    note_dur_s  = 0.55   # note length
    note_dur    = int(sr * note_dur_s)
    beat_gap    = int(sr * 0.05)
    note_start  = int(sr * 0.3)  # wait a bit before melody starts

    for i, ratio in enumerate(pattern * (int(duration_s / (note_dur_s * len(pattern))) + 2)):
        ns = note_start + i * (note_dur + beat_gap)
        if ns + note_dur > n:
            break
        freq = root * ratio
        lt   = np.linspace(0, note_dur_s, note_dur, endpoint=False)
        env  = _pluck_envelope(note_dur, sr)
        note = env * (
            0.14 * np.sin(2 * np.pi * freq * lt) +
            0.05 * np.sin(2 * np.pi * freq * 2 * lt) +
            0.02 * np.sin(2 * np.pi * freq * 3 * lt)
        )
        audio[ns:ns + note_dur] += note

    # ── Layer 3: Soft kick at ~84 BPM ────────────────────────────────
    beat_interval = int(sr * 60 / 84)
    beat_len      = 1000
    for bs in range(0, n - beat_len, beat_interval):
        env   = np.exp(-np.linspace(0, 8, beat_len)) * 0.12
        sweep = np.sin(2 * np.pi * np.linspace(80, 38, beat_len)
                        * np.linspace(0, beat_len / sr, beat_len))
        audio[bs:bs + beat_len] += env * sweep

    # ── Layer 4: Soft shaker (every 2 beats) ─────────────────────────
    shaker_interval = beat_interval * 2
    shaker_len      = 300
    rng_state       = np.random.default_rng(42)
    for ss in range(beat_interval // 2, n - shaker_len, shaker_interval):
        env   = np.exp(-np.linspace(0, 25, shaker_len)) * 0.022
        noise = rng_state.uniform(-1, 1, shaker_len).astype(np.float32)
        audio[ss:ss + shaker_len] += env * noise

    # ── Layer 5: Simple reverb tail (echo at 200ms, 50% decay) ───────
    echo_delay = int(sr * 0.20)
    if n > echo_delay:
        audio[echo_delay:] += audio[:-echo_delay] * 0.22

    # ── Normalize ────────────────────────────────────────────────────
    # Smooth fade in/out
    fade = min(int(sr * 0.6), n // 4)
    audio[:fade]  *= np.linspace(0, 1, fade)
    audio[-fade:] *= np.linspace(1, 0, fade)

    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = audio / mx * 0.62

    audio_int = (audio * 32767).astype(np.int16)
    if out_path is None:
        out_path = str(ASSETS_DIR / "temp" / f"backing_{mood}_{int(duration_s)}.wav")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(out_path, sr, audio_int)
    return out_path


def generate_jingle() -> str:
    """
    Blobby World 4-note signature jingle — C5 E5 G5 C6 arpeggio.
    Warm pluck timbre with gentle reverb tail.
    """
    sr       = SAMPLE_RATE
    duration = 4.2
    n        = int(sr * duration)
    audio    = np.zeros(n, dtype=np.float32)
    notes    = [523.25, 659.25, 783.99, 1046.50]
    note_dur = int(sr * 0.85)

    for i, freq in enumerate(notes):
        start = i * int(sr * 0.78)
        if start >= n:
            break
        end    = min(start + note_dur, n)
        length = end - start
        lt     = np.linspace(0, length / sr, length, endpoint=False)
        env    = _pluck_envelope(length, sr)
        seg    = env * (
            0.40 * np.sin(2 * np.pi * freq * lt) +
            0.12 * np.sin(2 * np.pi * freq * 2 * lt) +
            0.04 * np.sin(2 * np.pi * freq * 3 * lt) +
            0.015 * np.sin(2 * np.pi * freq * 4 * lt)
        )
        audio[start:end] += seg

    # Reverb tail
    echo_delay = int(sr * 0.18)
    if n > echo_delay:
        audio[echo_delay:] += audio[:-echo_delay] * 0.30

    # Fade
    fade = int(sr * 0.6)
    audio[-fade:] *= np.linspace(1, 0, fade)

    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = audio / mx * 0.72

    audio_int = (audio * 32767).astype(np.int16)
    jingle_path = str(ASSETS_DIR / "audio" / "blobby_world_jingle.wav")
    Path(jingle_path).parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(jingle_path, sr, audio_int)
    print("   Jingle generated (C5-E5-G5-C6, warm pluck + reverb)")
    return jingle_path
