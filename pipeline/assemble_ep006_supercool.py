import os
import shutil
import subprocess

from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = str(REPO_ROOT / "pipeline" / "episodes" / "ep006" / "master_render_v8")
SRC_DIR = str(REPO_ROOT / "output" / "Episode 6")
INTRO_SRC = str(REPO_ROOT / "blobby_pipeline" / "assets" / "intro_master.mp4")
FINAL_OUT = os.path.join(SRC_DIR, "BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4")

os.makedirs(WORK_DIR, exist_ok=True)

# Master Curated Micro-Beats Manifest (21 Canonical Beats):
# (Tag, FilePath, StartTime, Duration)
beats = [
    # ================= ACT 1: MORNING PICNIC & PRE-RACE PRACTICE =================
    ("00_intro", INTRO_SRC, 0, 5.04),
    ("01_grumple_wakes", os.path.join(SRC_DIR, "grumple-intro-20s.mp4"), 0, 9.50),
    ("02_meadow_cuddle", os.path.join(SRC_DIR, "01-bubble-hook.mp4"), 0, 9.50),
    
    # 03: BREAKFAST PRECURSOR (USER REQUESTED: Flamewhelp blows fire, accidentally chars marshmallow black, bashful giggle)
    ("03_marshmallow_burn_precursor", os.path.join(SRC_DIR, "scene_flamewelp_burns_marshmallow_5s.mp4"), 0.0, 5.00),
    # 04: Viv tastes the charred marshmallow and says "bleh!"
    ("04_marshmallow_bleh", os.path.join(SRC_DIR, "06-marshmallow-bleh.mp4"), 0.0, 9.50),
    
    # EXPLICIT PRACTICE SESSION WITH WHITE CONVERTIBLE ESCORT CAR
    ("05_practice_callout", os.path.join(SRC_DIR, "media-generation-practice-lap-10s-v5-0-895548ef-5c29-4d85-a439-68cd13138ffc.mp4"), 0, 9.50),
    # Mom, Viv, Astrid & Flamewhelp waving from white convertible alongside practicing roombas (5.0s)
    ("06_convertible_car_wave", os.path.join(SRC_DIR, "media-generation-car-role-transport-10s-v2-0-3ea844ec-1fef-4726-bfa4-a9356cbefc92.mp4"), 1.0, 5.00),
    ("07_mud_puddle_splat", os.path.join(SRC_DIR, "03-mud-splat.mp4"), 0, 9.50),
    ("08_carwash_soapy_clean", os.path.join(SRC_DIR, "media-generation-carwash-scene-v3-10s-0-ecb05005-f609-49fb-96b0-8d6ab173f76f (1).mp4"), 0, 9.50),

    # ================= PRE-RACE VILLAIN SCHEME (SINGLE NATURAL LAUGH) =================
    ("09_villain_scheme_launch", os.path.join(SRC_DIR, "villain -1.mp4"), 0.0, 9.50),

    # ================= ACT 2: THE GRAND SPEEDWAY RACE (CLEAN SINGLE START) =================
    # Clean single race start: DOZENS OF BACKGROUND COMPETITOR ROOMBAS on the starting grid, all launch together, 54 & 45 pull ahead with 12! (8.5s)
    ("10_race_begin_pack_lead", os.path.join(SRC_DIR, "race-begin.mp4"), 0.0, 8.50),
    # 3-Way Speedway Battle: Now out in front, Purple 12 attempts to veer Roombas into hay bales, 54 & 45 skillfully dodge (5.0s)
    ("11_speedway_battle_dodge", os.path.join(SRC_DIR, "scene_battle_dodge_10s.mp4"), 0.0, 5.00),

    # ================= RACE SABOTAGE & ASTRID BUBBLE TRAP BRIDGE =================
    # Grumplesnort attempts fire sabotage on track, but only gets air and comically fizzles (4.5s)
    ("12_villain_sabotage_fizzle", os.path.join(SRC_DIR, "villain -2.mp4"), 0.0, 4.50),
    # Astrid swoops in and blows a giant bubble, trapping Grumplesnort floating upward over the speedway! (5.0s)
    ("13_astrid_bubble_trap", os.path.join(SRC_DIR, "scene_astrid_blows_bubble_trap_10s.mp4"), 4.0, 5.00),

    # ================= BUBBLE TRAP & CLEAN HAYSTACK DROP =================
    # Astrid and Flamewhelp push trapped Grumplesnort bubble toward haystack (4.0s)
    ("14_bubble_trap_push", os.path.join(SRC_DIR, "media-generation-bubble-trap-push-10s-0-dbf0d074-b0f7-400a-900f-36f0533bc272.mp4"), 0.5, 4.00),
    # Bubble directly over haystack with Grumple inside; Flamewhelp pops bubble with flame (2.5s)
    ("15_bubble_pop_break", os.path.join(SRC_DIR, "media-generation-bubble-haystack-drop-10s-v4-0-df7ba465-7014-476e-beb0-d5fa0a92ab93.mp4"), 3.5, 2.50),
    # Grumple immediately drops into haystack, sneezes bubbles/straw (5.5s)
    ("16_bubble_haystack_landing", os.path.join(SRC_DIR, "media-generation-bubble-haystack-drop-10s-v2-0-ea8639c8-17f2-4a35-b810-a8cf16e5b22d.mp4"), 4.0, 5.50),

    # ================= ACT 3: LESSON LEARNED & VICTORY RESOLUTION =================
    # Grumple stuck in hay calling for help, Astrid & Flamewhelp rescue him, teach fair play lesson, Grumple reforms warmly! (10.0s)
    ("17_grumple_lesson_redemption", os.path.join(SRC_DIR, "scene_haystack_redemption_lesson_10s.mp4"), 0.0, 10.00),
    # Grand Speedway Finish Line Victory: 54 & 45 tie, full competitor pack right behind, confetti cannons & cheers! (10.0s)
    ("18_finish_line_pack_victory", os.path.join(SRC_DIR, "scene_finish_line_pack_victory_10s.mp4"), 0.0, 10.00),
    ("19_victory_bubble_dance", os.path.join(SRC_DIR, "12-we-all-win.mp4"), 0.0, 9.50),
    ("20_ending_drive_home", os.path.join(SRC_DIR, "ending.mp4"), 0.0, 9.50),
]

print(f"Total curated micro-beats: {len(beats)}")

# Step 1: Normalize each beat to 1920x1080 24fps stereo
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
print(f"File size: {os.path.getsize(FINAL_OUT) / (1024*1024):.2f} MB")
print("=======================================================")
