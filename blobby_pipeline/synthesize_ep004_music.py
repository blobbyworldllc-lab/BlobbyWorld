import sys
import numpy as np
import scipy.io.wavfile as wavfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SAMPLE_RATE = 44100

def generate_rescue_thumping_soundtrack(out_path: str):
    sr = SAMPLE_RATE
    bpm = 128
    beat_dur = 60.0 / bpm  # ~0.46875s
    
    # Structure durations:
    # 0:00 - 0:10 (Hook): 10s
    # 0:10 - 0:35 (Verse 1): 25s
    # 0:35 - 0:55 (Chorus 1): 20s
    # 0:55 - 1:20 (Verse 2): 25s
    # 1:20 - 1:40 (Chorus 2): 20s
    # 1:40 - 2:00 (Bridge + Freeze): 20s (with 4s dead stop freeze at 1:52)
    # 2:00 - 2:15 (Outro): 15s
    total_duration_s = 135.0  # 2 minutes 15 seconds
    n_samples = int(sr * total_duration_s)
    t = np.linspace(0, total_duration_s, n_samples, endpoint=False)
    audio = np.zeros(n_samples, dtype=np.float32)

    # Key: F# Major (185.00 Hz base root)
    root = 185.00
    chords = {
        "F#": [185.00, 233.08, 277.18, 369.99],
        "B":  [246.94, 311.13, 369.99, 493.88],
        "C#": [277.18, 349.23, 415.30, 554.37],
        "D#m":[155.56, 185.00, 233.08, 311.13]
    }
    prog = ["F#", "B", "D#m", "C#"]

    # 1. Four-on-the-floor Punchy Kick Drum
    kick_len = int(sr * 0.18)
    for b in range(int(total_duration_s / beat_dur)):
        # Silent during freeze: 112s to 116s (1:52 to 1:56)
        beat_time = b * beat_dur
        if 112.0 <= beat_time <= 116.0:
            continue
        idx = int(beat_time * sr)
        if idx + kick_len < n_samples:
            env = np.exp(-np.linspace(0, 9, kick_len)) * 0.35
            sweep = np.sin(2 * np.pi * np.linspace(140, 42, kick_len) * np.linspace(0, kick_len / sr, kick_len))
            audio[idx:idx + kick_len] += env * sweep

    # 2. Crisp Claps on Beats 2 and 4
    clap_len = int(sr * 0.12)
    rng = np.random.default_rng(128)
    for b in range(int(total_duration_s / beat_dur)):
        beat_time = b * beat_dur
        if 112.0 <= beat_time <= 116.0:
            continue
        if b % 2 == 1:  # 2 & 4
            idx = int(beat_time * sr)
            if idx + clap_len < n_samples:
                env = np.exp(-np.linspace(0, 18, clap_len)) * 0.15
                noise = rng.uniform(-1, 1, clap_len).astype(np.float32)
                audio[idx:idx + clap_len] += env * noise

    # 3. Danny Go style Bouncy Synth Bass (Rolling 8th notes)
    eighth_dur = beat_dur / 2.0
    for e in range(int(total_duration_s / eighth_dur)):
        e_time = e * eighth_dur
        if 112.0 <= e_time <= 116.0:
            continue
        chord_idx = (int(e_time / (beat_dur * 4))) % len(prog)
        chord_name = prog[chord_idx]
        bass_freq = chords[chord_name][0] / 2.0  # Sub-octave

        idx = int(e_time * sr)
        note_len = int(sr * (eighth_dur * 0.85))
        if idx + note_len < n_samples:
            env = np.exp(-np.linspace(0, 5, note_len)) * 0.28
            lt = np.linspace(0, note_len / sr, note_len)
            synth = np.sin(2 * np.pi * bass_freq * lt) + 0.4 * np.sin(2 * np.pi * bass_freq * 2 * lt)
            audio[idx:idx + note_len] += env * synth

    # 4. Whimsical Siren Synthesizer Lead (Wooo-woo!)
    siren_len = int(sr * 2.0)
    for s_time in [2.0, 6.0, 35.0, 45.0, 75.0, 85.0, 120.0, 130.0]:
        idx = int(s_time * sr)
        if idx + siren_len < n_samples:
            st = np.linspace(0, 2.0, siren_len)
            s_freq = 600 + 200 * np.sin(2 * np.pi * 1.5 * st)
            s_env = np.sin(np.pi * st / 2.0) * 0.12
            s_wave = np.sin(2 * np.pi * s_freq * st)
            audio[idx:idx + siren_len] += s_env * s_wave

    # 5. Playful Chiptune Zoombot Scanner Arpeggio
    arp_notes = [587.33, 739.99, 880.00, 1108.73]
    for a_start in [15.0, 25.0, 58.0, 68.0, 100.0]:
        for k, note_f in enumerate(arp_notes * 2):
            k_time = a_start + k * 0.10
            idx = int(k_time * sr)
            k_len = int(sr * 0.08)
            if idx + k_len < n_samples:
                kt = np.linspace(0, 0.08, k_len)
                env = np.exp(-kt * 15) * 0.08
                audio[idx:idx + k_len] += env * np.sin(2 * np.pi * note_f * kt)

    # 6. Cartoon Brake SFX right before Freeze at 111.5s
    brake_idx = int(111.5 * sr)
    brake_len = int(sr * 0.5)
    if brake_idx + brake_len < n_samples:
        bt = np.linspace(0, 0.5, brake_len)
        brake_env = np.linspace(0.2, 0.0, brake_len)
        brake_sweep = np.sin(2 * np.pi * np.linspace(1200, 200, brake_len) * bt)
        audio[brake_idx:brake_idx + brake_len] += brake_env * brake_sweep

    # Complete Dead Freeze from 112s to 116s (stop and freeze!)
    freeze_start = int(112.0 * sr)
    freeze_end = int(116.0 * sr)
    audio[freeze_start:freeze_end] = 0.0

    # 7. Stereo Spread (Haas Effect) & Normalization
    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = audio / mx * 0.85

    left = audio
    right = np.roll(audio, int(sr * 0.004))
    stereo = np.column_stack((left, right))
    stereo_int = (stereo * 32767).astype(np.int16)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out), sr, stereo_int)
    print(f"🚒 High-Energy 128 BPM Rescue Soundtrack Generated: {out} ({total_duration_s}s)")
    return str(out)

if __name__ == "__main__":
    out_f = Path(__file__).resolve().parent.parent / "pipeline" / "episodes" / "ep004" / "rescue_soundtrack_128bpm.wav"
    generate_rescue_thumping_soundtrack(str(out_f))
