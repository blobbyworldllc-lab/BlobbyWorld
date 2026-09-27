"""
Blobby World — Signature Jingle (Enthusiasm Edition)
"DA-DA-DA-DA  BLOB-BY WORLD!"

Architecture:
  - Tempo: 126 BPM (upbeat, energetic — not frantic)
  - Key: C Major (bright, open, universally happy)
  - Structure: 4-bar call (ascending arpeggio) + 2-bar response (triumphant landing)
  - Layers: Lead melody + harmony thirds + bass pulse + staccato brass hits + shimmer bells
  - Envelope: Bright attack pluck on melody, warm pad underneath
  - Total duration: ~4.5 seconds (logo reveal window)

The melody spells out:   C4 E4 G4 C5  |  E5 G5 C6  (big triumphant finish)
Harmony (thirds below):  A3 C4 E4 A4  |  C5 E5 G5
Bass:                    C3 . . C3    |  G3 . C4

Enthusiastic markers:
  - Fast ascending run (C→E→G→C5) creates excitement and anticipation
  - High register landing on C6 = joy peak
  - Staccato brass-hit texture = energy and confidence
  - Shimmer bell layer = magical sparkle (BlobbyWorld signature)
  - Reverb tail = warmth and space
"""

import numpy as np
import scipy.io.wavfile as wavfile
from pathlib import Path
from config import SAMPLE_RATE, ASSETS_DIR


# ── Note frequencies ──────────────────────────────────────────────────────

def freq(note: str) -> float:
    """Convert note name (e.g. 'C4', 'E5', 'G3') to frequency in Hz."""
    notes = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
    name, octave = note[:-1], int(note[-1])
    semitone = notes.index(name.upper())
    # A4 = 440 Hz as reference
    midi = (octave + 1) * 12 + semitone
    return 440.0 * (2 ** ((midi - 69) / 12))


# ── Voice synthesizers ────────────────────────────────────────────────────

def _pluck(f: float, dur: float, sr: int, volume: float = 1.0,
           brightness: float = 1.0) -> np.ndarray:
    """
    Bright acoustic pluck voice — fast attack, exponential decay.
    brightness > 1 = more harmonics = more enthusiasm.
    """
    n  = int(sr * dur)
    t  = np.linspace(0, dur, n, endpoint=False)
    # Harmonic series
    sig = (
        0.50 * np.sin(2 * np.pi * f * t) +
        0.22 * np.sin(2 * np.pi * f * 2 * t) +
        0.10 * np.sin(2 * np.pi * f * 3 * t) * brightness +
        0.05 * np.sin(2 * np.pi * f * 4 * t) * brightness +
        0.02 * np.sin(2 * np.pi * f * 5 * t)
    )
    # Sharp attack envelope (2ms) + exponential decay
    atk_len = min(int(sr * 0.003), n)
    env = np.exp(-t * (3.5 / dur))
    env[:atk_len] *= np.linspace(0, 1, atk_len)
    return sig * env * volume


def _pad_note(f: float, dur: float, sr: int, volume: float = 0.4) -> np.ndarray:
    """Warm pad tone — slow attack, sustained body."""
    n   = int(sr * dur)
    t   = np.linspace(0, dur, n, endpoint=False)
    sig = (
        0.60 * np.sin(2 * np.pi * f * t) +
        0.18 * np.sin(2 * np.pi * f * 2 * t) +
        0.06 * np.sin(2 * np.pi * f * 3 * t)
    )
    fade_in = min(int(sr * 0.08), n)
    fade_out = min(int(sr * 0.12), n)
    env = np.ones(n)
    env[:fade_in]   *= np.linspace(0, 1, fade_in)
    env[-fade_out:] *= np.linspace(1, 0, fade_out)
    return sig * env * volume


def _shimmer_bell(f: float, dur: float, sr: int, volume: float = 0.18) -> np.ndarray:
    """Magical bell shimmer — high harmonics, very fast decay."""
    n  = int(sr * dur)
    t  = np.linspace(0, dur, n, endpoint=False)
    # Bell inharmonic series
    sig = (
        0.40 * np.sin(2 * np.pi * f * t) +
        0.30 * np.sin(2 * np.pi * f * 2.756 * t) +   # inharmonic
        0.15 * np.sin(2 * np.pi * f * 5.404 * t) +   # bell overtone
        0.08 * np.sin(2 * np.pi * f * 8.933 * t)
    )
    env = np.exp(-t * 8.0)
    atk = min(int(sr * 0.001), n)
    env[:atk] *= np.linspace(0, 1, atk)
    return sig * env * volume


def _bass_hit(f: float, dur: float, sr: int, volume: float = 0.55) -> np.ndarray:
    """Deep punchy bass — adds weight to the triumphant landing."""
    n  = int(sr * dur)
    t  = np.linspace(0, dur, n, endpoint=False)
    sig = (
        0.70 * np.sin(2 * np.pi * f * t) +
        0.20 * np.sin(2 * np.pi * f * 2 * t) +
        0.06 * np.sin(2 * np.pi * f * 3 * t)
    )
    # Punchy: fast attack, medium decay
    env = np.exp(-t * (5.0 / dur))
    atk = min(int(sr * 0.004), n)
    env[:atk] *= np.linspace(0, 1, atk)
    return sig * env * volume


def _staccato_brass(f: float, dur: float, sr: int, volume: float = 0.22) -> np.ndarray:
    """Short staccato brass-like hit for energy accents."""
    n   = int(sr * min(dur, 0.12))    # never longer than 120ms
    t   = np.linspace(0, 0.12, n, endpoint=False)
    sig = (
        0.55 * np.sin(2 * np.pi * f * t) +
        0.28 * np.sin(2 * np.pi * f * 2 * t) +
        0.12 * np.sin(2 * np.pi * f * 3 * t) +
        0.05 * np.sin(2 * np.pi * f * 4 * t)
    )
    env = np.exp(-t * 18.0)
    env[:3] *= np.linspace(0, 1, 3)
    out = np.zeros(int(sr * dur))
    out[:n] = sig * env * volume
    return out


def _reverb(audio: np.ndarray, sr: int,
            delays_ms=(60, 120, 200, 280),
            decays=(0.35, 0.22, 0.15, 0.08)) -> np.ndarray:
    """Simple multi-tap reverb — adds warmth and space."""
    out = audio.copy()
    for delay_ms, decay in zip(delays_ms, decays):
        delay_samples = int(sr * delay_ms / 1000)
        if delay_samples < len(audio):
            out[delay_samples:] += audio[:-delay_samples] * decay
    return out


# ── Jingle composer ───────────────────────────────────────────────────────

def generate_signature_jingle(out_path: str = None) -> str:
    """
    Composes and renders the BlobbyWorld signature jingle.

    Musical structure (126 BPM, C Major):
    Bar 1: C4  E4  G4  C5   (ascending arpeggio — anticipation builds)
    Bar 2: E5  G5  C6        (triumphant high landing — ENTHUSIASM PEAK)
    Bar 3: C5  G4  E4  C4   (gentle echo landing — warm resolution)

    Returns path to the generated WAV file.
    """
    sr      = SAMPLE_RATE
    bpm     = 126
    beat    = 60.0 / bpm         # seconds per beat = 0.476s
    eighth  = beat / 2           # 0.238s
    quarter = beat               # 0.476s
    half    = beat * 2           # 0.952s
    whole   = beat * 4           # 1.905s

    # Total duration: ~4.5 seconds
    total_s = beat * 9.5
    total_n = int(sr * total_s)
    audio   = np.zeros(total_n, dtype=np.float32)

    def place(sig: np.ndarray, t_start: float):
        s = int(sr * t_start)
        e = s + len(sig)
        if e > total_n:
            e = total_n
            sig = sig[:e - s]
        audio[s:e] += sig

    # ══ BAR 1: Rising arpeggio (C4 E4 G4 C5) ═══════════════════════
    # Each note: pluck (lead) + pad (harmony) + shimmer bell
    arp_notes  = ['C4', 'E4', 'G4', 'C5']
    arp_harm   = ['A3', 'C4', 'E4', 'A4']    # harmony third below
    arp_bass   = ['C3', 'C3', 'G3', 'C3']    # bass anchor

    for i, (n, h, b) in enumerate(zip(arp_notes, arp_harm, arp_bass)):
        t = i * eighth
        # Lead pluck — gets brighter as we ascend (enthusiasm builds)
        brightness = 1.0 + i * 0.22
        place(_pluck(freq(n), eighth * 1.2, sr, volume=0.55, brightness=brightness), t)
        # Harmony pad
        place(_pad_note(freq(h), eighth * 1.0, sr, volume=0.20), t)
        # Shimmer bell on every note
        place(_shimmer_bell(freq(n) * 2, eighth * 1.5, sr, volume=0.14 + i * 0.02), t)
        # Bass on beat 1 only
        if i == 0:
            place(_bass_hit(freq(b), quarter, sr, volume=0.38), t)

    # ══ BAR 2: TRIUMPH — High register landing (E5 G5 C6) ══════════
    # These are the "BLOBBY WORLD!" beats — maximum enthusiasm
    triumph_notes = ['E5', 'G5', 'C6']
    triumph_durs  = [eighth, eighth, quarter]   # last note held longer
    triumph_harm  = ['C5', 'E5', 'G5']
    triumph_bass  = ['G3', 'G3', 'C4']

    t_bar2 = 4 * eighth    # bar 2 starts here

    for i, (n, h, b, d) in enumerate(zip(triumph_notes, triumph_harm,
                                          triumph_bass, triumph_durs)):
        t = t_bar2 + i * eighth
        brightness = 1.8 + i * 0.3   # maximum brightness at peak
        # Lead — louder, brighter
        place(_pluck(freq(n), d * 1.3, sr, volume=0.70, brightness=brightness), t)
        # Staccato brass accent on each hit
        place(_staccato_brass(freq(n), d, sr, volume=0.28), t)
        # Harmony
        place(_pad_note(freq(h), d * 1.1, sr, volume=0.28), t)
        # High shimmer bells — double on the peak C6
        bells = 2 if n == 'C6' else 1
        for bi in range(bells):
            place(_shimmer_bell(freq(n) * (1 + bi), d * 2.0, sr,
                                 volume=0.20 + bi * 0.05), t)
        # Bass punch
        place(_bass_hit(freq(b), quarter, sr, volume=0.45), t)

    # ══ BAR 3: Warm resolution — echo arpeggio descends gently ══════
    resolve_notes = ['C5', 'G4', 'E4', 'C4']
    t_bar3 = t_bar2 + 3 * eighth

    for i, n in enumerate(resolve_notes):
        t = t_bar3 + i * eighth
        place(_pluck(freq(n), eighth * 1.4, sr, volume=0.32, brightness=0.8), t)
        place(_pad_note(freq(n), eighth * 2.0, sr, volume=0.16), t)

    # Final long pad sustain (C major chord)
    t_final = t_bar3 + 4 * eighth
    for fn in ['C4', 'E4', 'G4', 'C5']:
        place(_pad_note(freq(fn), beat * 2.5, sr, volume=0.18), t_final)

    # ══ Percussion backbone ══════════════════════════════════════════
    # Soft kick on beats 1 and 3
    for beat_n in [0, 2, 4, 6, 8]:
        t = beat_n * eighth
        if t + 0.08 * sr < total_n:
            kick_len = int(sr * 0.08)
            kick_env = np.exp(-np.linspace(0, 8, kick_len)) * 0.14
            kick_sweep = np.sin(2 * np.pi *
                np.linspace(90, 38, kick_len) * np.linspace(0, 0.08, kick_len))
            audio[int(t * sr):int(t * sr) + kick_len] += kick_env * kick_sweep

    # Hi-hat shimmer on every eighth
    for i in range(int(total_s / eighth)):
        t_s  = int(i * eighth * sr)
        hlen = int(sr * 0.025)
        rng  = np.random.default_rng(i)
        if t_s + hlen < total_n:
            henv  = np.exp(-np.linspace(0, 30, hlen)) * 0.018
            noise = rng.uniform(-1, 1, hlen).astype(np.float32)
            audio[t_s:t_s + hlen] += henv * noise

    # ══ Post-processing ══════════════════════════════════════════════
    # Multi-tap reverb for warmth and air
    audio = _reverb(audio, sr, delays_ms=(45, 90, 160, 240),
                    decays=(0.28, 0.18, 0.10, 0.05))

    # Master fade out (last 0.6s)
    fade_len = int(sr * 0.6)
    audio[-fade_len:] *= np.linspace(1.0, 0.0, fade_len)

    # Normalize to 0.75
    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = audio / mx * 0.75

    audio_int = (audio * 32767).astype(np.int16)

    if out_path is None:
        out_path = str(ASSETS_DIR / "audio" / "blobby_world_signature_jingle.wav")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(out_path, sr, audio_int)

    print(f"   Signature jingle: {total_s:.2f}s  |  126 BPM  |  C Major  |  "
          f"C4→E4→G4→C5→E5→G5→C6 (triumphant)")
    return out_path


if __name__ == "__main__":
    path = generate_signature_jingle()
    print(f"Saved: {path}")
