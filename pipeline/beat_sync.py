"""
Cuts that land on the music.

Hit kids' songs cut on the beat: every change of shot falls on a beat of the
song, ideally the first beat of a bar. Muse clips end wherever they end, so
the assembler trims each shot's tail a little (at most `max_trim_seconds`,
into the end hold the prompt asks for) so the cut to the next shot lands on
the nearest beat at or before it. Shots are never stretched, and a shot is
never trimmed below the Muse minimum length.

Beat tracking is plain numpy (spectral-flux onsets, tempo by
autocorrelation, constant-tempo beat grid): kids' songs keep a steady tempo,
so a fixed grid is more reliable than per-beat tracking.

Usage (normally called by assemble_episode.py):
  from beat_sync import detect_beats, snap_cuts
"""

import subprocess
from pathlib import Path

import numpy as np

SR = 11025
HOP = 256
N_FFT = 1024
BPM_RANGE = (70.0, 180.0)
BPM_PREFERRED = 115.0  # bias toward a typical kids'-song tempo when two tempi fit


class BeatSyncFailed(Exception):
    pass


def _decode(path: Path) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=False)
    if out.returncode != 0:
        raise BeatSyncFailed(f"could not read {path}: {out.stderr.decode(errors='ignore')[:200]}")
    return np.frombuffer(out.stdout, dtype=np.float32)


def onset_envelope(samples: np.ndarray) -> np.ndarray:
    """Spectral flux per hop: how much new sound starts in each ~23 ms."""
    if len(samples) < N_FFT * 4:
        raise BeatSyncFailed("song is too short to find a beat")
    frames = np.lib.stride_tricks.sliding_window_view(samples, N_FFT)[::HOP]
    spec = np.log1p(np.abs(np.fft.rfft(frames * np.hanning(N_FFT), axis=1)) * 10)
    flux = np.maximum(np.diff(spec, axis=0), 0).sum(axis=1)
    flux = np.concatenate([[0.0], flux])
    # Subtract a moving average so loud sections don't swamp quiet ones.
    win = int(SR / HOP)  # ~1 s
    local = np.convolve(flux, np.ones(win) / win, mode="same")
    env = np.maximum(flux - local, 0)
    return env / (env.max() or 1.0)


def detect_beats(song: Path) -> dict:
    """{"tempo": bpm, "beats": [s...], "downbeats": [s...], "duration": s}."""
    samples = _decode(Path(song))
    env = onset_envelope(samples)
    fps = SR / HOP
    lo, hi = int(fps * 60 / BPM_RANGE[1]), int(fps * 60 / BPM_RANGE[0]) + 1
    centred = env - env.mean()
    ac = np.correlate(centred, centred, mode="full")[len(centred) - 1:]
    lags = np.arange(lo, hi)
    bpms = 60 * fps / lags
    weight = np.exp(-0.5 * (np.log2(bpms / BPM_PREFERRED) / 0.9) ** 2)
    score = ac[lags] * weight
    lag = int(lags[np.argmax(score)])

    # Refine period and phase together: the grid that sits on the most onset
    # energy (the autocorrelation lag is a whole frame; a 0.3% period error drifts a
    # beat off by the end of a song).
    n = len(env)
    best, period, phase = -1.0, float(lag), 0.0
    for p in np.linspace(lag - 1, lag + 1, 81):
        for off in np.arange(0, p, 0.5):
            idx = np.round(np.arange(off, n, p)).astype(int)
            s = env[idx[idx < n]].mean()
            if s > best:
                best, period, phase = s, float(p), float(off)
    grid = np.arange(phase, n, period)
    if len(grid) < 4:
        raise BeatSyncFailed("no steady beat found in the song")

    # Bars of 4: the beat position that carries the strongest accents.
    strength = [env[np.round(grid[k::4]).astype(int).clip(0, n - 1)].sum() for k in range(4)]
    first = int(np.argmax(strength))

    # Frame k holds sound from k*HOP to k*HOP + N_FFT: a hit shows up about
    # one window early, so move the grid to the real hit time.
    beats = (grid + N_FFT / HOP) / fps
    duration = len(samples) / SR
    return {"tempo": round(60 * fps / period, 2),
            "beats": [round(float(t), 3) for t in beats if t <= duration],
            "downbeats": [round(float(t), 3) for t in beats[first::4] if t <= duration],
            "duration": round(duration, 3)}


def snap_cuts(durations: list[float], offset: float, beats: list[float], downbeats: list[float],
              max_trim: float = 0.6, min_len: float = 8.0) -> tuple[list[float], list[dict]]:
    """Trim each shot so its cut lands on a beat (song time + offset).

    Prefers a downbeat inside the trim window, else the nearest beat at or
    before the natural cut. Returns (new durations, per-cut report)."""
    beats_t = [b + offset for b in beats]
    downs_t = [b + offset for b in downbeats]
    out, report, t = [], [], offset
    for i, d in enumerate(durations):
        natural = t + d
        window = [b for b in beats_t if natural - max_trim - 1e-6 <= b <= natural + 1e-6]
        downs = [b for b in downs_t if natural - max_trim - 1e-6 <= b <= natural + 1e-6]
        target = max(downs) if downs else (max(window) if window else None)
        new = d
        if target is not None and target - t >= min_len:
            new = target - t
        out.append(round(new, 3))
        report.append({"shot": i + 1, "trimmed": round(d - new, 3),
                       "on": "downbeat" if downs and new != d else "beat" if new != d else None})
        t += new
    return out, report
