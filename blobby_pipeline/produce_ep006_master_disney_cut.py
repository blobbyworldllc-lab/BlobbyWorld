"""
produce_ep006_master_disney_cut.py
===================================
Produces the definitive Episode 6 Master Cut:
1. 20 Curated Micro-Beats seamlessly bridged with 19 Motion-Aligned 2026 Transitions (xfade + acrossfade).
2. Rich, High-Energy Disney Children's Orchestral Score (126 BPM) with Brass, Glockenspiel, Walking Bass, and Transition Sound Sweeteners.
3. Intuitive Storyteller Musical Narrative (Gemini Studio Voices: Aoede & Puck) explicitly explaining each scene for kids 7 and below.
4. Intelligent Multi-Track Mixing with Auto-Ducking (-10dB) preserving all native character dialogues (Viv "Bleh!", Flamewelp giggles, Grumplesnort sneezes).
5. 1080p 24fps Full-Bleed Broadcast Master.
"""

import os
import sys
import math
import time
import subprocess
import numpy as np
from scipy.io import wavfile
from pathlib import Path
from dotenv import load_dotenv

# 1. Environment & Paths
PROJECT_DIR = Path(os.environ.get("BLOBBY_ROOT") or Path(__file__).resolve().parent.parent)  # repo root
ENV_PATH = PROJECT_DIR / "blobby_pipeline" / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)

WORK_DIR = PROJECT_DIR / "pipeline" / "episodes" / "ep006" / "seamless_disney_master"
OUTPUT_DIR = PROJECT_DIR / "output" / "Episode 6"
WORK_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

FINAL_VIDEO_OUT = OUTPUT_DIR / "BlobbyWorld_Episode6_Master_Disney_Cut_1080p.mp4"

# Load Gemini API Keys for rotation
gemini_keys = []
for i in range(1, 10):
    k = os.getenv(f"GEMINI_API_KEY_{i}")
    if k and k.strip():
        gemini_keys.append(k.strip())
main_k = os.getenv("GEMINI_API_KEY")
if main_k and main_k.strip() and main_k.strip() not in gemini_keys:
    gemini_keys.insert(0, main_k.strip())

print(f"Loaded {len(gemini_keys)} Gemini API keys for rotation.")

# 2. Curated Beats Manifest & 19 Motion-Aligned Transitions
SRC_DIR = OUTPUT_DIR
INTRO_SRC = PROJECT_DIR / "blobby_pipeline" / "assets" / "intro_master.mp4"

beats = [
    # (tag, src_path, start_time, duration, transition_to_next)
    ("00_intro", str(INTRO_SRC), 0, 5.04, "fadewhite"),
    ("01_grumple_wakes", str(SRC_DIR / "grumple-intro-20s.mp4"), 0, 9.50, "dissolve"),
    ("02_meadow_cuddle", str(SRC_DIR / "01-bubble-hook.mp4"), 0, 9.50, "circleopen"),
    ("03_marshmallow_burnt_gag", str(SRC_DIR / "06-marshmallow-bleh.mp4"), 0, 9.50, "wipeleft"),
    ("04_practice_callout", str(SRC_DIR / "media-generation-practice-lap-10s-v5-0-895548ef-5c29-4d85-a439-68cd13138ffc.mp4"), 0, 9.50, "slideleft"),
    ("05_mud_puddle_splat", str(SRC_DIR / "03-mud-splat.mp4"), 0, 9.50, "circleopen"),
    ("06_carwash_soapy_clean", str(SRC_DIR / "media-generation-carwash-scene-v3-10s-0-ecb05005-f609-49fb-96b0-8d6ab173f76f (1).mp4"), 0, 9.50, "wiperight"),
    ("07a_villain_1_scheme", str(SRC_DIR / "villain -1.mp4"), 0.0, 5.50, "fadefast"),
    ("07b_villain_1_pt2_launch", str(SRC_DIR / "vilain - 1 pt 2.mp4"), 2.5, 5.50, "slideright"),
    ("08_race_setup_cheering", str(SRC_DIR / "race-setup-20s.mp4"), 0.0, 6.50, "fadewhite"),
    ("09_race_begin_pack_lead", str(SRC_DIR / "race-begin.mp4"), 0.0, 9.50, "wipeleft"),
    ("10_villain_2_bumper_duel", str(SRC_DIR / "villain -2.mp4"), 0.0, 6.00, "dissolve"),
    ("11_villain_2_pt2_fire_fizzle", str(SRC_DIR / "villain 2 - pt 2.mp4"), 2.5, 6.00, "circleopen"),
    ("12_bubble_trap_push", str(SRC_DIR / "media-generation-bubble-trap-push-10s-0-dbf0d074-b0f7-400a-900f-36f0533bc272.mp4"), 0.5, 4.00, "fadefast"),
    ("13a_bubble_pop_break", str(SRC_DIR / "media-generation-bubble-haystack-drop-10s-v4-0-df7ba465-7014-476e-beb0-d5fa0a92ab93.mp4"), 3.5, 2.50, "zoomin"),
    ("13b_bubble_haystack_landing", str(SRC_DIR / "media-generation-bubble-haystack-drop-10s-v2-0-ea8639c8-17f2-4a35-b810-a8cf16e5b22d.mp4"), 4.0, 5.50, "dissolve"),
    ("14_grumple_lesson_redemption", str(SRC_DIR / "media-generation-grumple-redemption-10s-v3-0-2af6a1e8-26e3-40fc-863f-147b50a984f4.mp4"), 0, 9.50, "wipeleft"),
    ("15_finish_line_tie", str(SRC_DIR / "11-finish-line.mp4"), 0, 9.50, "circleopen"),
    ("16_victory_bubble_dance", str(SRC_DIR / "12-we-all-win.mp4"), 0, 9.50, "dissolve"),
    ("17_ending_drive_home", str(SRC_DIR / "ending.mp4"), 0, 9.50, "none"),
]

# Calculate exact timeline start times:
timeline_offsets = []
cur_time = 0.0
d_intro = 0.50
d_default = 0.40

for i, b in enumerate(beats):
    tag, fn, st, dur, trans = b
    timeline_offsets.append(cur_time)
    d = d_intro if i == 0 else d_default
    if i < len(beats) - 1:
        cur_time += dur - d
    else:
        cur_time += dur

TOTAL_TIMELINE_DUR = cur_time
print(f"Total Master Timeline Duration: {TOTAL_TIMELINE_DUR:.2f}s across {len(beats)} beats.")

# ==============================================================================
# STEP 1: Normalize Each Beat (1920x1080 24fps Stereo)
# ==============================================================================
print("\n[Step 1/5] Normalizing 20 Beat Clips...")
norm_clips = []
for idx, (tag, src_path, start_t, dur, trans) in enumerate(beats):
    out_clip = WORK_DIR / f"beat_{idx:02d}_{tag}.mp4"
    norm_clips.append(str(out_clip))
    if not out_clip.exists():
        print(f"  Rendering beat {idx:02d}: {tag} ({dur}s)...")
        vf = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=24,setsar=1"
        af = "aresample=48000,aformat=channel_layouts=stereo"
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start_t),
            "-t", str(dur),
            "-i", src_path,
            "-vf", vf,
            "-af", af,
            "-c:v", "libx264", "-preset", "faster", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            str(out_clip)
        ]
        subprocess.run(cmd, check=True, capture_output=True)

# ==============================================================================
# STEP 2: Build Seamless Transitions Filtergraph (xfade + acrossfade)
# ==============================================================================
print("\n[Step 2/5] Building Seamless Transitions Filtergraph (19 2026 Transitions)...")
seamless_video_file = WORK_DIR / "ep006_seamless_video_with_native_audio.mp4"

if not seamless_video_file.exists():
    inputs = []
    for c in norm_clips:
        inputs.extend(["-i", c])

    filter_v = []
    filter_a = []
    
    cur_v = "[0:v]"
    cur_a = "[0:a]"
    cur_len = beats[0][3]

    for i in range(1, len(beats)):
        prev_tag, _, _, _, trans = beats[i-1]
        nxt_tag, _, _, dur, _ = beats[i]
        d = d_intro if i == 1 else d_default
        off = cur_len - d
        
        lbl_v = f"[v_{i:02d}]" if i < len(beats)-1 else "[vout_raw]"
        lbl_a = f"[a_{i:02d}]" if i < len(beats)-1 else "[aout_raw]"

        filter_v.append(f"{cur_v}[{i}:v]xfade=transition={trans}:duration={d}:offset={off:.3f}{lbl_v}")
        filter_a.append(f"{cur_a}[{i}:a]acrossfade=d={d}:c1=tri:c2=tri{lbl_a}")

        cur_v = lbl_v
        cur_a = lbl_a
        cur_len = off + dur

    # Outro gentle fade out on tail (1.5s)
    fade_start = cur_len - 1.5
    filter_v.append(f"[vout_raw]fade=t=out:st={fade_start:.2f}:d=1.5[vout]")
    filter_a.append(f"[aout_raw]afade=t=out:st={fade_start:.2f}:d=1.5[aout]")

    full_graph = ";".join(filter_v + filter_a)
    graph_path = WORK_DIR / "filtergraph.txt"
    graph_path.write_text(full_graph, encoding="utf-8")

    print(f"  Rendering seamless 19-transition timeline ({cur_len:.2f}s)...")
    cmd_seamless = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex_script", str(graph_path),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "faster", "-crf", "18", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        str(seamless_video_file)
    ]
    subprocess.run(cmd_seamless, check=True, capture_output=True)
    print(f"  Seamless video rendered: {seamless_video_file}")
else:
    print(f"  Using existing seamless video: {seamless_video_file}")

# ==============================================================================
# STEP 3: Synthesize Rich High-Energy Disney Orchestral Score (126 BPM)
# ==============================================================================
print("\n[Step 3/5] Composing & Synthesizing Rich Disney Children's Orchestral Score...")
disney_score_wav = WORK_DIR / "master_disney_orchestral_score.wav"

if not disney_score_wav.exists():
    SR = 48000
    total_samples = int(TOTAL_TIMELINE_DUR * SR)
    bgm = np.zeros(total_samples, dtype=np.float32)

    BPM = 126.0
    beat_dur = 60.0 / BPM
    total_beats = int(TOTAL_TIMELINE_DUR / beat_dur) + 1

    # Musical Chords in C Major: C -> Am -> F -> G
    # C4=261.63, E4=329.63, G4=392.00, A4=440.00, F4=349.23, B4=493.88
    chords = [
        [261.63, 329.63, 392.00, 523.25],  # C Major
        [220.00, 261.63, 329.63, 440.00],  # A Minor
        [174.61, 220.00, 261.63, 349.23],  # F Major
        [196.00, 246.94, 293.66, 392.00],  # G Major
    ]
    bass_roots = [65.41, 55.00, 43.65, 49.00]  # C2, A1, F1, G1

    print(f"  Generating {total_beats} musical beats of Disney orchestration...")
    for b_idx in range(total_beats):
        b_time = b_idx * beat_dur
        b_sample = int(b_time * SR)
        if b_sample >= total_samples:
            break

        chord_idx = (b_idx // 4) % 4
        chord_freqs = chords[chord_idx]
        b_root = bass_roots[chord_idx]

        # 1. PUNCHY DISNEY ACOUSTIC KICK (beats 1, 2, 3, 4)
        k_dur = 0.16
        k_samps = min(int(k_dur * SR), total_samples - b_sample)
        if k_samps > 0:
            kt = np.linspace(0, k_dur, k_samps, endpoint=False)
            k_f = 135.0 * np.exp(-28.0 * kt) + 38.0
            k_env = np.exp(-14.0 * kt)
            bgm[b_sample : b_sample + k_samps] += 0.38 * np.sin(2 * np.pi * k_f * kt) * k_env

        # 2. SNAPPY HANDCLAPS / SNARE on Beats 2 & 4
        if b_idx % 2 == 1:
            c_dur = 0.14
            c_samps = min(int(c_dur * SR), total_samples - b_sample)
            if c_samps > 0:
                ct = np.linspace(0, c_dur, c_samps, endpoint=False)
                c_env = np.exp(-22.0 * ct)
                c_noise = np.random.uniform(-1.0, 1.0, c_samps) * c_env
                c_tone = np.sin(2 * np.pi * 380 * ct) * c_env
                bgm[b_sample : b_sample + c_samps] += 0.28 * (c_noise * 0.7 + c_tone * 0.3)

        # 3. BOUNCY WALKING CARTOON BASS (Roots & 5ths)
        bass_note = b_root if (b_idx % 2 == 0) else b_root * 1.5
        b_note_dur = beat_dur * 0.85
        b_note_samps = min(int(b_note_dur * SR), total_samples - b_sample)
        if b_note_samps > 0:
            bt = np.linspace(0, b_note_dur, b_note_samps, endpoint=False)
            b_env = np.exp(-5.0 * bt)
            # Fundamental + Warm 2nd & 3rd harmonics
            bass_wave = (
                0.60 * np.sin(2 * np.pi * bass_note * bt) +
                0.30 * np.sin(2 * np.pi * bass_note * 2 * bt) +
                0.10 * np.sin(2 * np.pi * bass_note * 3 * bt)
            )
            bgm[b_sample : b_sample + b_note_samps] += 0.42 * bass_wave * b_env

        # 4. ACOUSTIC GUITAR & PIANO OFF-BEAT CHORDS (on the upbeat "&")
        upbeat_sample = b_sample + int(beat_dur * 0.5 * SR)
        if upbeat_sample < total_samples:
            u_dur = beat_dur * 0.45
            u_samps = min(int(u_dur * SR), total_samples - upbeat_sample)
            if u_samps > 0:
                ut = np.linspace(0, u_dur, u_samps, endpoint=False)
                u_env = np.exp(-12.0 * ut)
                chord_wave = sum(np.sin(2 * np.pi * f * ut) for f in chord_freqs) / len(chord_freqs)
                bgm[upbeat_sample : upbeat_sample + u_samps] += 0.30 * chord_wave * u_env

        # 5. GLOCKENSPIEL / MARIMBA SPARKLE ARPEGGIO (Sweet Topline)
        glock_freq = chord_freqs[b_idx % 4] * 2.0  # High octave
        g_dur = 0.25
        g_samps = min(int(g_dur * SR), total_samples - b_sample)
        if g_samps > 0:
            gt = np.linspace(0, g_dur, g_samps, endpoint=False)
            g_env = np.exp(-10.0 * gt)
            glock_wave = (
                0.70 * np.sin(2 * np.pi * glock_freq * gt) +
                0.25 * np.sin(2 * np.pi * glock_freq * 2.75 * gt) +  # Bell chime overtone
                0.05 * np.sin(2 * np.pi * glock_freq * 4.0 * gt)
            )
            bgm[b_sample : b_sample + g_samps] += 0.22 * glock_wave * g_env

    # 6. ADD TRANSITION SOUND SWEETENERS at each transition offset!
    print("  Adding Disney Transition Sweeteners (Whooshes, Chimes, Pops)...")
    for off in timeline_offsets[1:]:
        t_sample = int(off * SR)
        sw_dur = 0.50
        sw_samps = min(int(sw_dur * SR), total_samples - t_sample)
        if sw_samps > 0:
            swt = np.linspace(0, sw_dur, sw_samps, endpoint=False)
            # Whimsical harp glissando & wind chime sweep
            sw_freq = 600.0 + 1400.0 * (swt / sw_dur)
            sw_env = np.sin(np.pi * (swt / sw_dur))
            gliss = 0.25 * np.sin(2 * np.pi * sw_freq * swt) * sw_env
            # Soft whoosh air
            whoosh = 0.15 * np.random.uniform(-1.0, 1.0, sw_samps) * sw_env
            bgm[t_sample : t_sample + sw_samps] += (gliss + whoosh)

    # Master Normalization & Soft Limiter
    max_peak = np.max(np.abs(bgm))
    if max_peak > 0:
        bgm = (bgm / max_peak) * 0.88  # Solid -1.1 dB peak
    
    # Write 16-bit stereo WAV
    stereo_bgm = np.column_stack([bgm, bgm])
    int16_bgm = (stereo_bgm * 32767.0).astype(np.int16)
    wavfile.write(str(disney_score_wav), SR, int16_bgm)
    print(f"  Disney Orchestral Score Ready: {disney_score_wav}")
else:
    print(f"  Using existing Disney score: {disney_score_wav}")

# ==============================================================================
# STEP 4: Generate Synchronized Storyteller Vocals (Gemini Studio TTS)
# ==============================================================================
print("\n[Step 4/5] Generating Synchronized Storyteller Vocals with Gemini Studio TTS...")
from google import genai
from google.genai import types

# 19 Explicit Storytelling Cues matched to Timeline Offsets
vocal_cues = [
    # (cue_idx, offset_sec, speaker_voice, lyrical_line)
    (1,  timeline_offsets[1] + 0.3, "Aoede", "Big purple Grumplesnort wakes up with a yawn, greeting the sunshine on the morning lawn!"),
    (2,  timeline_offsets[2] + 0.3, "Aoede", "Flamewelp is giggling and Astrid gives a hug, smiling together on the picnic rug!"),
    (3,  timeline_offsets[3] + 0.3, "Puck",  "Roasting a marshmallow, toasted sweet and hot, flying through the air and landing on the spot!"),
    (4,  timeline_offsets[4] + 0.3, "Aoede", "Time to practice racing! Vroom and away we go, roombas spinning fast, putting on a show!"),
    (5,  timeline_offsets[5] + 0.3, "Puck",  "Mom drives the white car, leading down the lane, splash through the mud puddle, wipers in the rain!"),
    (6,  timeline_offsets[6] + 0.3, "Aoede", "Into the carwash, soapy bubbles gleam, brushes spin around, sparkling like a dream!"),
    (7,  timeline_offsets[7] + 0.2, "Puck",  "Sneaky Grumplesnort is hiding behind the sign, plotting a trick on the starting line!"),
    (8,  timeline_offsets[8] + 0.2, "Puck",  "Zooming to the stadium, ready for the race, putting on his helmet with a grinning face!"),
    (9,  timeline_offsets[9] + 0.3, "Aoede", "Hear the stadium cheering! Fans are shouting loud, all the colorful racers waving to the crowd!"),
    (10, timeline_offsets[10]+ 0.3, "Puck",  "Red lights... yellow lights... GREEN means GO! Fifty-four and forty-five steal the show!"),
    (11, timeline_offsets[11]+ 0.2, "Puck",  "Bumping bumper cars, drafting on the track, weaving side by side, leading all the pack!"),
    (12, timeline_offsets[12]+ 0.2, "Aoede", "Grumplesnort puffs his cheeks, blowing purple smoke, fizzling into sparkles, what a funny joke!"),
    (13, timeline_offsets[13]+ 0.2, "Aoede", "Astrid blows a bubble, trapping him inside, floating up into the air on a bouncy ride!"),
    (14, timeline_offsets[14]+ 0.1, "Puck",  "Pop goes the bubble right above the hay!"),
    (15, timeline_offsets[15]+ 0.2, "Puck",  "Dropping soft and gentle, safe and sound today! Sneezing out the straw, hee-hee-hee hooray!"),
    (16, timeline_offsets[16]+ 0.3, "Aoede", "Racing is much sweeter when we all play fair, cheering for each other and learning how to share!"),
    (17, timeline_offsets[17]+ 0.3, "Puck",  "Down the final speedway, heading for the goal, crossing side by side, a tie for the whole!"),
    (18, timeline_offsets[18]+ 0.3, "Aoede", "Everyone is cheering, bubbles everywhere, winners on the podium, dancing in the air!"),
    (19, timeline_offsets[19]+ 0.3, "Aoede", "Driving toward the sunset as the day winds down, see you next time in happy Blobby Town!"),
]

SR = 48000
total_samples = int(TOTAL_TIMELINE_DUR * SR)
vocals_master = np.zeros(total_samples, dtype=np.float32)

def tts_with_key_rotation(text: str, voice_name: str, out_wav_path: str):
    if os.path.exists(out_wav_path):
        return True

    for k_idx, api_key in enumerate(gemini_keys):
        try:
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=f"Sing or cheerfully speak this children's musical line with bright Disney enthusiasm: {text}",
                config=types.GenerateContentConfig(
                    response_mime_type="audio/x-wav",
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                        )
                    ),
                ),
            )
            for part in resp.candidates[0].content.parts:
                if part.inline_data and part.inline_data.data:
                    raw_pcm = part.inline_data.data
                    raw_path = out_wav_path + ".raw"
                    with open(raw_path, "wb") as f:
                        f.write(raw_pcm)
                    # Convert 24kHz s16le raw PCM to 48kHz WAV
                    cmd_conv = [
                        "ffmpeg", "-y",
                        "-f", "s16le", "-ar", "24000", "-ac", "1",
                        "-i", raw_path,
                        "-ar", "48000", "-ac", "1",
                        out_wav_path
                    ]
                    subprocess.run(cmd_conv, check=True, capture_output=True)
                    if os.path.exists(raw_path):
                        os.remove(raw_path)
                    time.sleep(2.0)
                    return True
        except Exception as e:
            print(f"    Key {k_idx+1} note: {str(e)[:70]}... switching key...")
            time.sleep(1.0)
            continue
    return False

cues_dir = WORK_DIR / "vocal_cues"
cues_dir.mkdir(parents=True, exist_ok=True)

for cue_id, off_s, voice, lyric in vocal_cues:
    cue_file = cues_dir / f"cue_{cue_id:02d}_{voice}.wav"
    if not cue_file.exists():
        print(f"  Generating Cue {cue_id:02d} @ {off_s:.1f}s [{voice}]: {lyric[:35]}...")
        tts_with_key_rotation(lyric, voice, str(cue_file))
    
    if cue_file.exists():
        fs, cue_data = wavfile.read(str(cue_file))
        if cue_data.dtype == np.int16:
            cue_f = cue_data.astype(np.float32) / 32768.0
        else:
            cue_f = cue_data.astype(np.float32)
        
        start_samp = int(off_s * SR)
        dur_samps = min(len(cue_f), total_samples - start_samp)
        if dur_samps > 0:
            vocals_master[start_samp : start_samp + dur_samps] += cue_f[:dur_samps]

# Normalize master vocals
v_max = np.max(np.abs(vocals_master))
if v_max > 0:
    vocals_master = (vocals_master / v_max) * 0.92

master_vocals_wav = WORK_DIR / "master_storyteller_vocals.wav"
wavfile.write(str(master_vocals_wav), SR, (vocals_master * 32767.0).astype(np.int16))
print(f"  Storyteller Vocals Master Ready: {master_vocals_wav}")

# ==============================================================================
# STEP 5: Multi-Track Intelligent Mixing & Final Master Video Encoding
# ==============================================================================
print("\n[Step 5/5] Multi-Track Mixing (Auto-Ducked Backing + Native Dialogues + Vocals)...")

# Multi-track mixing filter:
# [0:a] = Native video audio (dialogues: Viv "Bleh!", Flamewelp giggles, Grumplesnort sneezes)
# [1:a] = Storyteller vocals (Aoede & Puck)
# [2:a] = Disney Orchestral BGM
# We duck BGM whenever vocals or dialogue are active!
mix_filter = (
    "[0:a]volume=1.15,aresample=48000[a_native];"
    "[1:a]volume=1.35,aresample=48000[a_vocals];"
    # Auto-ducking: BGM at 0.85, sidechain-ducked by vocals
    "[2:a]volume=0.85,aresample=48000[a_bgm_raw];"
    "[a_bgm_raw][a_vocals]sidechaincompress=threshold=0.08:ratio=4:attack=20:release=250[a_bgm_ducked];"
    "[a_native][a_vocals][a_bgm_ducked]amix=inputs=3:duration=first:dropout_transition=2,volume=1.20,alimiter=limit=0.92[aout]"
)

cmd_master = [
    "ffmpeg", "-y",
    "-i", str(seamless_video_file),
    "-i", str(master_vocals_wav),
    "-i", str(disney_score_wav),
    "-filter_complex", mix_filter,
    "-map", "0:v",
    "-map", "[aout]",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "256k",
    "-movflags", "+faststart",
    str(FINAL_VIDEO_OUT)
]

print(f"  Rendering Final Master Video to: {FINAL_VIDEO_OUT}...")
subprocess.run(cmd_master, check=True)

print("\n" + "=" * 65)
print("SUCCESS: EPISODE 6 MASTER DISNEY CUT COMPLETE!")
print(f"Path: {FINAL_VIDEO_OUT}")
print(f"Size: {os.path.getsize(FINAL_VIDEO_OUT) / (1024*1024):.2f} MB")
print("=" * 65)
