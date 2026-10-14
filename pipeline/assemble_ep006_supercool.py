import os
import subprocess

WORK_DIR = r"c:\Users\movov\Videos\BlobbyWorld\pipeline\episodes\ep006\master_render_v6"
SRC_DIR = r"c:\Users\movov\Videos\BlobbyWorld\output\Episode 6"
INTRO_SRC = r"c:\Users\movov\Videos\BlobbyWorld\blobby_pipeline\assets\intro_master.mp4"
FINAL_OUT = os.path.join(SRC_DIR, "BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4")

os.makedirs(WORK_DIR, exist_ok=True)

# Master Curated Micro-Beats Manifest (Zero Duplicate Laughs, Continuous Pack Roombas, Tight Downbeats):
# (Tag, FilePath, StartTime, Duration)
beats = [
    # ================= ACT 1: MORNING PICNIC & PRE-RACE PRACTICE =================
    ("00_intro", INTRO_SRC, 0, 5.04),
    ("01_grumple_wakes", os.path.join(SRC_DIR, "grumple-intro-20s.mp4"), 0, 9.50),
    ("02_meadow_cuddle", os.path.join(SRC_DIR, "01-bubble-hook.mp4"), 0, 9.50),
    ("03_marshmallow_burnt_gag", os.path.join(SRC_DIR, "06-marshmallow-bleh.mp4"), 0, 9.50),
    
    # EXPLICIT PRACTICE SESSION & PRE-RACE CLEANUP
    ("04_practice_callout", os.path.join(SRC_DIR, "media-generation-practice-lap-10s-v5-0-895548ef-5c29-4d85-a439-68cd13138ffc.mp4"), 0, 9.50),
    ("05_mud_puddle_splat", os.path.join(SRC_DIR, "03-mud-splat.mp4"), 0, 9.50),
    ("06_carwash_soapy_clean", os.path.join(SRC_DIR, "media-generation-carwash-scene-v3-10s-0-ecb05005-f609-49fb-96b0-8d6ab173f76f (1).mp4"), 0, 9.50),

    # ================= PRE-RACE VILLAIN SCHEME (SINGLE NATURAL LAUGH + LAUNCH) =================
    # Grumple whispers secret plan with competitor roombas warming up in background, single chuckle, Purple 12 revs & launches to track (9.5s)
    ("07_villain_scheme_launch", os.path.join(SRC_DIR, "villain -1.mp4"), 0.0, 9.50),

    # ================= ACT 2: THE GRAND SPEEDWAY RACE =================
    # 1. Mom & Viv cheering on starting grid before race start (5.5s, cuts before flag drop to prevent double flag-off)
    ("08_race_setup_cheering", os.path.join(SRC_DIR, "race-setup-20s.mp4"), 0.0, 5.50),
    # 2. Starting Lights Countdown & Burnout: Red 1 -> Red 2 -> Green flash + cyan spark tire burnout launch (7.0s)
    ("09_starting_lights_burnout", os.path.join(SRC_DIR, "scene_starting_lights_10s.mp4"), 0.0, 7.00),
    # 3. Direct cut to race begin & pack lead with DOZENS OF BACKGROUND COMPETITOR ROOMBAS surging (8.0s)
    ("10_race_begin_pack_lead", os.path.join(SRC_DIR, "race-begin.mp4"), 0.0, 8.00),
    # 4. 3-Way Speedway Battle: Purple 12 attempts to veer Roombas into hay bales, 54 & 45 skillfully dodge (5.0s)
    ("11_speedway_battle_dodge", os.path.join(SRC_DIR, "scene_battle_dodge_10s.mp4"), 0.0, 5.00),

    # ================= RACE SABOTAGE & FIZZLE (WITH CONTINUOUS BACKGROUND ROOMBAS) =================
    # 5. Background competitor roombas rounding curve; Grumplesnort leaps down, balloon cheeks puff, fire fizzles into sparkles (5.0s)
    ("12_villain_fire_fizzle", os.path.join(SRC_DIR, "villain 2 - pt 2.mp4"), 2.5, 5.00),

    # ================= BUBBLE TRAP & CLEAN HAYSTACK DROP (ZERO DUPLICATES, INSIDE BUBBLE UNTIL POP) =================
    # 6. Astrid traps Grumplesnort in iridescent bubble, dragons push bubble toward hay (4.0s)
    ("13_bubble_trap_push", os.path.join(SRC_DIR, "media-generation-bubble-trap-push-10s-0-dbf0d074-b0f7-400a-900f-36f0533bc272.mp4"), 0.5, 4.00),
    # 7a. Bubble directly over haystack with Grumple inside; Flamewhelp pops bubble with flame, bubble breaks (2.5s)
    ("14a_bubble_pop_break", os.path.join(SRC_DIR, "media-generation-bubble-haystack-drop-10s-v4-0-df7ba465-7014-476e-beb0-d5fa0a92ab93.mp4"), 3.5, 2.50),
    # 7b. Grumple immediately drops into haystack, sneezes bubbles/straw, dragons laugh - ZERO DUPLICATES (5.5s)
    ("14b_bubble_haystack_landing", os.path.join(SRC_DIR, "media-generation-bubble-haystack-drop-10s-v2-0-ea8639c8-17f2-4a35-b810-a8cf16e5b22d.mp4"), 4.0, 5.50),

    # ================= ACT 3: LESSON LEARNED & VICTORY RESOLUTION =================
    ("15_grumple_lesson_redemption", os.path.join(SRC_DIR, "media-generation-grumple-redemption-10s-v3-0-2af6a1e8-26e3-40fc-863f-147b50a984f4.mp4"), 0, 9.50),
    ("16_finish_line_tie", os.path.join(SRC_DIR, "11-finish-line.mp4"), 0, 9.50),
    ("17_victory_bubble_dance", os.path.join(SRC_DIR, "12-we-all-win.mp4"), 0, 9.50),
    ("18_ending_drive_home", os.path.join(SRC_DIR, "ending.mp4"), 0, 9.50),
]

print(f"Total curated micro-beats: {len(beats)}")

# Step 1: Normalize each beat to 1920x1080 24fps stereo (Edge-to-edge full bleed widescreen)
norm_files = []
for idx, (tag, src_path, start_t, dur) in enumerate(beats):
    out_clip = os.path.join(WORK_DIR, f"{idx:02d}_{tag}.mp4")
    norm_files.append(out_clip)
    if not os.path.exists(out_clip):
        print(f"Rendering beat {idx:02d}: {tag} ({dur}s)...")
        afade = f"aresample=48000,aformat=channel_layouts=stereo,afade=t=in:ss=0:d=0.04,afade=t=out:st={dur-0.04:.2f}:d=0.04"
        vf = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=24,setsar=1"
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start_t),
            "-t", str(dur),
            "-i", src_path,
            "-vf", vf,
            "-af", afade,
            "-c:v", "libx264", "-preset", "faster", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            out_clip
        ]
        subprocess.run(cmd, check=True, capture_output=True)

# Step 2: Manifest
manifest_path = os.path.join(WORK_DIR, "manifest.txt")
with open(manifest_path, "w", encoding="utf-8") as f:
    for nf in norm_files:
        f.write(f"file '{nf.replace('\\', '/')}'\n")

# Step 3: Concat
raw_out = os.path.join(WORK_DIR, "raw_cut.mp4")
print("Stitching beats into timeline...")
subprocess.run([
    "ffmpeg", "-y",
    "-f", "concat", "-safe", "0",
    "-i", manifest_path,
    "-c", "copy",
    raw_out
], check=True, capture_output=True)

# Step 4: Final outro gentle fade
cmd_probe = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", raw_out]
total_dur = float(subprocess.check_output(cmd_probe).decode().strip())
fade_start = total_dur - 1.5

print(f"Total Director Cut duration: {total_dur:.2f}s. Applying gentle outro fade from {fade_start:.2f}s...")
subprocess.run([
    "ffmpeg", "-y",
    "-i", raw_out,
    "-vf", f"fade=t=out:st={fade_start:.2f}:d=1.5",
    "-af", f"afade=t=out:st={fade_start:.2f}:d=1.5",
    "-c:v", "libx264", "-preset", "fast", "-crf", "18",
    "-c:a", "aac", "-b:a", "192k",
    "-movflags", "+faststart",
    FINAL_OUT
], check=True, capture_output=True)

print("\n=======================================================")
print(f"SUPER COOL DIRECTOR'S CUT (PERFECTED USER LOGIC) COMPLETE:")
print(FINAL_OUT)
print("=======================================================")
