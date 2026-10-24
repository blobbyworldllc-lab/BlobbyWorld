import os
import sys
import time
import subprocess
import numpy as np
import scipy.io.wavfile as wavfile
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv("blobby_pipeline/.env")

# Audio Config
SAMPLE_RATE = 48000
TOTAL_DURATION = 155.62
ROOT = Path(os.environ.get("BLOBBY_ROOT") or Path(__file__).resolve().parent.parent)  # repo root
OUT_DIR = ROOT / "output" / "Episode 6"
TEMP_DIR = ROOT / "scratch" / "ep006_musical"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# Collect all 7 Gemini API keys for auto-rotation
KEYS = [os.environ.get(f"GEMINI_API_KEY_{i}") for i in range(1, 8) if os.environ.get(f"GEMINI_API_KEY_{i}")]
print(f"Loaded {len(KEYS)} Gemini API keys for rotation.")

# The Complete Musical Script with Exact Timestamp Placements
# Each tuple: (start_time_s, voice_name, text)
MUSICAL_CUES = [
    # Act 1: Hook, Morning & Breakfast
    (0.5, "Aoede", "Welcome to Blobby World! Get ready for the grand speedway race!"),
    (5.5, "Aoede", "The morning sun is shining bright! Old Grumplesnort stretches with all his might!"),
    (14.5, "Aoede", "Little baby dragons wake up with a cheer! A brand new sunny day is here!"),
    (24.5, "Aoede", "Time for breakfast, yummy in the tummy! Toast the marshmallow sweet and gummy! But Flamewhelp sneezes fire with a whoosh! Oh no, it is burnt to a crispy mush!"),
    (34.0, "Aoede", "Do not worry, friend Viv, here are fresh ones to share!"),
    
    # Act 2: Race Preparation, Escort & Carwash
    (38.5, "Puck", "Now it is race preparation time! Rev up your engines, test out your wheels! Forty-five and fifty-four weaving through the cones, spinning and zooming with happy squeals!"),
    (48.5, "Aoede", "Mom leads the way in the white convertible car! Escorting our racers so they can go far!"),
    (53.5, "Puck", "Watch out for the puddle! Splish! Splash! Dirt on their bumpers, mud in a flash! But keep on rolling, do not slow down!"),
    (62.5, "Aoede", "Into the carwash, soapy bubbles rise! Giant spinning brushes right before your eyes! Scrub-a-dub clean, shiny and bright, ready for the big race under the light!"),
    
    # Act 3: The Grand Speedway Race & Stunts
    (71.5, "Aoede", "Wait... who is hiding behind the tree? Sneaky Grumplesnort with a naughty scheme to see!"),
    (80.5, "Puck", "The stadium is cheering! The racers line up! Green, orange, yellow, all racing for the cup! Three, two, one... Green lights flash! The grand race begins with a mighty vroom and dash!"),
    (89.5, "Puck", "Forty-five and fifty-four take the lead! Dodging the bumps with teamwork and speed!"),
    (94.5, "Aoede", "Here comes the dragon, puffing for fire... but pfft! Only tiny little sparks transpire!"),
    (98.5, "Aoede", "Astrid swoops in from the bright blue sky! Blows a magic bubble so wide and high! Gloop! Trapped inside the bubble so neat! No more cheating on our racing street!"),
    (104.5, "Puck", "Floating over banners, floating in the breeze... Pop! Into the haystack with a giant sneeze!"),
    
    # Act 4: Fair Play Lesson & Victory Climax
    (115.5, "Aoede", "When you play fair and share with a friend, you are a champion right to the end!"),
    (125.0, "Puck", "Look at the speedway! Look at the track! Forty-five and fifty-four leading the pack! Crossing the checkered line side by side... It is a tie! We won with joy and pride!"),
    (135.5, "Aoede", "We all win! Yes, we all win today! Dancing in the bubbles along the speedway! When you race with kindness and a happy grin, everybody is a champion, everybody wins!"),
    (146.5, "Aoede", "The sun is going down on the happiest race! Big bright smiles on every sweet little face!")
]

def generate_musical_vocals():
    print("[1/5] Generating Disney Musical Vocals with Gemini TTS (Auto-Rotated Keys)...")
    vocal_canvas = np.zeros(int(SAMPLE_RATE * TOTAL_DURATION), dtype=np.float32)

    for idx, (start_t, voice, text) in enumerate(MUSICAL_CUES):
        raw_f = TEMP_DIR / f"cue_{idx:02d}_{voice}.raw"
        wav_f = TEMP_DIR / f"cue_{idx:02d}_{voice}.wav"

        # Check if already generated
        if wav_f.exists() and wav_f.stat().st_size > 1000:
            print(f"  Cue {idx+1}/{len(MUSICAL_CUES)} already exists, using cached WAV.")
        else:
            success = False
            for attempt in range(len(KEYS) * 2):
                key = KEYS[(idx + attempt) % len(KEYS)]
                client = genai.Client(api_key=key)
                try:
                    print(f"  Generating Cue {idx+1}/{len(MUSICAL_CUES)} @ {start_t}s [{voice}] (Key {((idx+attempt)%len(KEYS))+1}): {text[:30]}...")
                    resp = client.models.generate_content(
                        model="gemini-2.5-flash-preview-tts",
                        contents=text,
                        config=types.GenerateContentConfig(
                            response_modalities=["AUDIO"],
                            speech_config=types.SpeechConfig(
                                voice_config=types.VoiceConfig(
                                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                        voice_name=voice
                                    )
                                )
                            )
                        )
                    )
                    for part in resp.candidates[0].content.parts:
                        if part.inline_data:
                            with open(raw_f, "wb") as f:
                                f.write(part.inline_data.data)
                            subprocess.run(
                                ["ffmpeg", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw_f), "-ar", str(SAMPLE_RATE), str(wav_f)],
                                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                            )
                            success = True
                            break
                    if success:
                        time.sleep(3) # Safe pacing
                        break
                except Exception as e:
                    print(f"    Key {((idx+attempt)%len(KEYS))+1} note: {str(e)[:70]}... switching key...")
                    time.sleep(2)
        
        # Read converted WAV and place on canvas
        if wav_f.exists() and wav_f.stat().st_size > 1000:
            sr_in, data = wavfile.read(str(wav_f))
            float_data = (data.astype(np.float32) / 32768.0) * 0.95
            idx_start = int(start_t * SAMPLE_RATE)
            idx_end = min(idx_start + len(float_data), len(vocal_canvas))
            vocal_canvas[idx_start:idx_end] += float_data[:idx_end - idx_start]

    out_vocals = TEMP_DIR / "master_musical_vocals.wav"
    vocal_norm = vocal_canvas / max(1.0, np.max(np.abs(vocal_canvas)))
    wavfile.write(str(out_vocals), SAMPLE_RATE, (vocal_norm * 32767).astype(np.int16))
    print(f"  Vocals Master Ready: {out_vocals}")
    return str(out_vocals)

def build_high_energy_disney_backing():
    print("[2/5] Synthesizing High-Energy 126 BPM Disney Backing Track...")
    sr = SAMPLE_RATE
    n_samples = int(sr * TOTAL_DURATION)
    audio = np.zeros(n_samples, dtype=np.float32)

    bpm = 126.0
    beat_dur = 60.0 / bpm
    total_beats = int(TOTAL_DURATION / beat_dur)

    # 1. Four-on-the-Floor Clean Punchy Kick
    kick_len = int(sr * 0.15)
    for b in range(total_beats):
        b_time = b * beat_dur
        if (5.0 <= b_time < 14.0) or (110.0 <= b_time < 115.0) or (b_time >= 150.0):
            continue
        idx = int(b_time * sr)
        if idx + kick_len < n_samples:
            env = np.exp(-np.linspace(0, 11, kick_len)) * 0.38
            sweep = np.sin(2 * np.pi * np.linspace(155, 42, kick_len) * np.linspace(0, kick_len / sr, kick_len))
            audio[idx:idx + kick_len] += env * sweep

    # 2. Crisp Claps on Beats 2 & 4
    clap_len = int(sr * 0.10)
    rng = np.random.default_rng(2026)
    for b in range(total_beats):
        b_time = b * beat_dur
        if (5.0 <= b_time < 14.0) or (110.0 <= b_time < 115.0) or (b_time >= 150.0):
            continue
        if b % 2 == 1:
            idx = int(b_time * sr)
            if idx + clap_len < n_samples:
                env = np.exp(-np.linspace(0, 22, clap_len)) * 0.18
                noise = rng.uniform(-1, 1, clap_len).astype(np.float32)
                audio[idx:idx + clap_len] += env * noise

    # 3. Upbeat Disney Slap Bass (Rolling 8th notes)
    eighth_dur = beat_dur / 2.0
    total_eighths = int(TOTAL_DURATION / eighth_dur)
    bass_freqs = [130.81, 196.00, 220.00, 174.61]
    for e in range(total_eighths):
        e_time = e * eighth_dur
        if 110.0 <= e_time <= 115.0 or e_time >= 150.0:
            continue
        chord_idx = (int(e_time / (beat_dur * 4))) % len(bass_freqs)
        freq = bass_freqs[chord_idx] / 2.0
        idx = int(e_time * sr)
        note_len = int(sr * (eighth_dur * 0.80))
        if idx + note_len < n_samples:
            env = np.exp(-np.linspace(0, 7, note_len)) * 0.28
            lt = np.linspace(0, note_len / sr, note_len)
            synth = np.sin(2 * np.pi * freq * lt) + 0.3 * np.sin(2 * np.pi * freq * 2 * lt)
            audio[idx:idx + note_len] += env * synth

    # 4. Glockenspiel & Sparkle Chimes
    glock_notes = [523.25, 659.25, 783.99, 1046.50, 880.00]
    for b in range(total_beats):
        b_time = b * beat_dur
        if (38.0 <= b_time < 70.0) or (80.0 <= b_time < 110.0) or (125.0 <= b_time < 145.0):
            idx = int(b_time * sr)
            g_len = int(sr * 0.20)
            if idx + g_len < n_samples:
                gt = np.linspace(0, 0.20, g_len)
                env = np.exp(-gt * 14) * 0.14
                freq = glock_notes[b % len(glock_notes)]
                bell = np.sin(2 * np.pi * freq * gt) + 0.4 * np.sin(2 * np.pi * freq * 2.76 * gt)
                audio[idx:idx + g_len] += env * bell

    # Haas effect stereo spread
    mx = np.max(np.abs(audio))
    if mx > 0:
        audio = (audio / mx) * 0.55

    left = audio
    right = np.roll(audio, int(sr * 0.004))
    stereo = np.column_stack((left, right))
    stereo_int = (stereo * 32767).astype(np.int16)

    out_bgm = TEMP_DIR / "master_disney_backing.wav"
    wavfile.write(str(out_bgm), sr, stereo_int)
    print(f"  Backing Master Ready: {out_bgm}")
    return str(out_bgm)

def mix_and_render_final():
    print("[3/5] Extracting Native Video SFX & Dialogues...")
    raw_video = OUT_DIR / "BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4"
    native_audio = TEMP_DIR / "native_video_audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_video), "-vn", "-ar", str(SAMPLE_RATE), str(native_audio)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

    print("[4/5] Multi-Track Mixing: Vocals + Disney Backing + Native Dialogues...")
    final_audio = TEMP_DIR / "final_mixed_soundtrack.wav"
    vox_path = TEMP_DIR / "master_musical_vocals.wav"
    bgm_path = TEMP_DIR / "master_disney_backing.wav"

    cmd_mix = [
        "ffmpeg", "-y",
        "-i", str(native_audio),
        "-i", str(vox_path),
        "-i", str(bgm_path),
        "-filter_complex",
        "[0:a]volume=1.10[sfx];[1:a]volume=1.35[vox];[2:a]volume=0.55[bgm];[sfx][vox][bgm]amix=inputs=3:duration=first:dropout_transition=2[aout]",
        "-map", "[aout]",
        "-ar", str(SAMPLE_RATE),
        str(final_audio)
    ]
    subprocess.run(cmd_mix, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print("[5/5] Re-muxing Final Master Video...")
    final_output_mp4 = OUT_DIR / "BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p_DisneyMusical.mp4"
    cmd_mux = [
        "ffmpeg", "-y",
        "-i", str(raw_video),
        "-i", str(final_audio),
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "320k",
        str(final_output_mp4)
    ]
    subprocess.run(cmd_mux, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("\n=======================================================")
    print("FINAL DISNEY MUSICAL EPISODE RENDERED SUCCESSFULLY!")
    print(f"Path: {final_output_mp4}")
    print(f"Size: {final_output_mp4.stat().st_size / (1024*1024):.2f} MB")
    print("=======================================================\n")

if __name__ == "__main__":
    generate_musical_vocals()
    build_high_energy_disney_backing()
    mix_and_render_final()
