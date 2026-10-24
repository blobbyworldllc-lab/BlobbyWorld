import os
import sys
import numpy as np
import scipy.io.wavfile as wavfile
from pathlib import Path
import subprocess

SAMPLE_RATE = 44100
BPM = 126.0
BEAT_DUR = 60.0 / BPM  # ~0.47619s
TOTAL_DURATION = 155.62  # Matches exact Episode 6 master video length

def generate_ep006_disney_musical_soundtrack(out_wav: str):
    sr = SAMPLE_RATE
    n_samples = int(sr * TOTAL_DURATION)
    t = np.linspace(0, TOTAL_DURATION, n_samples, endpoint=False)
    audio = np.zeros(n_samples, dtype=np.float32)

    # Chord progressions in C Major (Disney / Pixar uplifting progression)
    # C (261.63), G (392.00), Am (220.00), F (349.23)
    # Verse/Funky: C - Am - F - G
    # Chorus/Victory: C - G - Am - F
    # Sneaky/Villain: Dm - G#dim - Am
    # Gentle/Heartwarming: F - G - C
    
    # 1. Dynamic Ducking & Energy Automation Curve
    # 1.0 = Full High-Energy Chorus
    # 0.20 = Ducked for dialogue (-14dB)
    # 0.05 = Quiet pause (sneeze/bubble pop)
    gain_curve = np.ones(n_samples, dtype=np.float32) * 0.85

    # Define dialogue intervals where music ducks down
    duck_windows = [
        (0.8, 4.5, 0.22),      # Brand hook greeting
        (24.5, 36.5, 0.18),    # Marshmallow burn & "Bleh!" gag
        (48.5, 52.5, 0.25),    # Convertible cheering
        (72.0, 75.0, 0.25),    # Mud splash giggle
        (111.0, 119.5, 0.18),  # Grumplesnort secret scheme
        (134.5, 140.0, 0.20),  # Bubble trap surprise
        (148.5, 151.0, 0.08),  # Bubble pop & silence for haystack thump
        (151.5, 155.5, 0.15),  # Haystack sneeze ACHOO!
        (156.0, 204.0, 0.22),  # Haystack rescue & Fair Play lesson
        (226.0, 234.0, 0.20),  # Outro wave goodbye
        (234.0, 235.62, 0.0),  # Gentle fade out
    ]

    for start_t, end_t, target_gain in duck_windows:
        idx_s = int(start_t * sr)
        idx_e = min(int(end_t * sr), n_samples)
        fade_len = int(0.35 * sr) # 350ms smooth cross-duck
        
        # Ramp down
        ramp_down_end = min(idx_s + fade_len, idx_e)
        if ramp_down_end > idx_s:
            gain_curve[idx_s:ramp_down_end] = np.linspace(gain_curve[idx_s], target_gain, ramp_down_end - idx_s)
        # Sustained duck
        if idx_e > ramp_down_end:
            gain_curve[ramp_down_end:idx_e] = target_gain

    # 2. Four-on-the-Floor Clean Thumping Kick Drum (Zoombot Style)
    kick_len = int(sr * 0.16)
    total_beats = int(TOTAL_DURATION / BEAT_DUR)
    for b in range(total_beats):
        b_time = b * BEAT_DUR
        # Skip kick during quiet moments (morning yawn 5-14s, villain scheme 111-120s, haystack lesson 155-204s)
        if (5.0 <= b_time < 14.0) or (111.0 <= b_time < 120.0) or (148.0 <= b_time < 204.0) or (b_time >= 226.0):
            continue
        idx = int(b_time * sr)
        if idx + kick_len < n_samples:
            env = np.exp(-np.linspace(0, 10, kick_len)) * 0.42
            sweep = np.sin(2 * np.pi * np.linspace(150, 44, kick_len) * np.linspace(0, kick_len / sr, kick_len))
            audio[idx:idx + kick_len] += env * sweep

    # 3. Crisp Handclaps / Snare on Beats 2 & 4
    clap_len = int(sr * 0.11)
    rng = np.random.default_rng(2026)
    for b in range(total_beats):
        b_time = b * BEAT_DUR
        if (5.0 <= b_time < 14.0) or (111.0 <= b_time < 120.0) or (148.0 <= b_time < 204.0) or (b_time >= 226.0):
            continue
        if b % 2 == 1:  # Beats 2 and 4
            idx = int(b_time * sr)
            if idx + clap_len < n_samples:
                env = np.exp(-np.linspace(0, 20, clap_len)) * 0.22
                noise = rng.uniform(-1, 1, clap_len).astype(np.float32)
                # Filtered crisp clap
                audio[idx:idx + clap_len] += env * noise

    # 4. Bouncy Disney / Pixar Synth Slap Bass (Rolling 8th notes)
    eighth_dur = BEAT_DUR / 2.0
    total_eighths = int(TOTAL_DURATION / eighth_dur)
    bass_notes = [130.81, 196.00, 220.00, 174.61] # C3, G3, A3, F3
    
    for e in range(total_eighths):
        e_time = e * eighth_dur
        if 148.0 <= e_time <= 156.0 or e_time >= 234.0:
            continue
        chord_idx = (int(e_time / (BEAT_DUR * 4))) % len(bass_notes)
        freq = bass_notes[chord_idx] / 2.0 # Sub-bass punch
        
        idx = int(e_time * sr)
        note_len = int(sr * (eighth_dur * 0.82))
        if idx + note_len < n_samples:
            env = np.exp(-np.linspace(0, 6, note_len)) * 0.32
            lt = np.linspace(0, note_len / sr, note_len)
            synth = np.sin(2 * np.pi * freq * lt) + 0.35 * np.sin(2 * np.pi * freq * 2 * lt)
            audio[idx:idx + note_len] += env * synth

    # 5. Playful Disney Glockenspiel & Synth Brass Fanfare Melody
    # Uplifting, catchy pentatonic motifs for high-energy moments (Race start, Finish line, Bubble dance)
    melody_notes = [523.25, 659.25, 783.99, 1046.50, 880.00, 783.99] # C5, E5, G5, C6, A5, G5
    # High energy bursts:
    # 38s-48s (Practice)
    # 80s-111s (Carwash & Ready)
    # 120s-134s (Grand Speedway blastoff!)
    # 204s-226s (Grand Victory Tie & Bubble Dance)
    active_melody_spans = [
        (38.0, 48.0),
        (80.0, 110.0),
        (120.0, 134.0),
        (204.0, 226.0),
    ]
    for m_start, m_end in active_melody_spans:
        span_dur = m_end - m_start
        notes_in_span = int(span_dur / (BEAT_DUR / 2))
        for k in range(notes_in_span):
            k_time = m_start + k * (BEAT_DUR / 2)
            note_freq = melody_notes[k % len(melody_notes)]
            idx = int(k_time * sr)
            k_len = int(sr * 0.18)
            if idx + k_len < n_samples:
                kt = np.linspace(0, 0.18, k_len)
                env = np.exp(-kt * 12) * 0.16
                # Glockenspiel bell chime
                bell = np.sin(2 * np.pi * note_freq * kt) + 0.5 * np.sin(2 * np.pi * note_freq * 2.76 * kt)
                audio[idx:idx + k_len] += env * bell

    # 6. Whimsical Cartoon Harp Glissando at Astrid Bubble Trap (1:38 - 1:44)
    harp_start = int(138.0 * sr)
    harp_len = int(sr * 4.0)
    if harp_start + harp_len < n_samples:
        ht = np.linspace(0, 4.0, harp_len)
        harp_env = np.sin(np.pi * ht / 4.0) * 0.18
        # Rising bubble glissando
        h_freq = 400 + 600 * (ht / 4.0) + 50 * np.sin(2 * np.pi * 4 * ht)
        h_wave = np.sin(2 * np.pi * h_freq * ht)
        audio[harp_start:harp_start + harp_len] += harp_env * h_wave

    # 7. Warm Heartwarming Acoustic Chords during Fair Play Lesson (1:56 - 2:04)
    warm_start = int(156.0 * sr)
    warm_len = int(sr * 8.0)
    if warm_start + warm_len < n_samples:
        wt = np.linspace(0, 8.0, warm_len)
        w_env = np.sin(np.pi * wt / 8.0) * 0.22
        chord_freqs = [261.63, 329.63, 392.00, 523.25] # C Major warm pad
        for cf in chord_freqs:
            audio[warm_start:warm_start + warm_len] += (w_env / 4.0) * np.sin(2 * np.pi * cf * wt)

    # 8. Apply Master Ducking Curve
    audio = audio * gain_curve

    # 9. Master Outro Fade to Black (2:33 - 2:35.62)
    fade_s = int(233.0 * sr)
    if fade_s < n_samples:
        fade_len = n_samples - fade_s
        audio[fade_s:] *= np.linspace(1.0, 0.0, fade_len)

    # 10. Stereo Haas Width & Normalization
    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = (audio / mx) * 0.75

    left = audio
    right = np.roll(audio, int(sr * 0.004)) # 4ms stereo separation
    stereo = np.column_stack((left, right))
    stereo_int = (stereo * 32767).astype(np.int16)

    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(str(out_p), sr, stereo_int)
    print(f"Generated 126 BPM Disney Musical Background Soundtrack: {out_p} ({TOTAL_DURATION}s)")
    return str(out_p)

if __name__ == "__main__":
    root = Path(os.environ.get("BLOBBY_ROOT") or Path(__file__).resolve().parent.parent)  # repo root
    out_wav_path = str(root / "output" / "Episode 6" / "ep006_disney_musical_soundtrack_126bpm.wav")
    generate_ep006_disney_musical_soundtrack(out_wav_path)
