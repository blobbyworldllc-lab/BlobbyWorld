"""
assemble_ep005_best_of_both_worlds.py — Episode 5 Ultimate Master Assembly
==========================================================================
"Best of Both Worlds" Master Cut:
Seamlessly integrates:
  1. Channel Official Brand Intro (intro_master.mp4)
  2. Stunt 04: Carwash Bubble Bath & Wiper Wink (stunt4-carwash-locked.mp4) [Carwash FIRST]
  3. Starting Grid Rev-Up & Dizzy Cockpit Bonk (scene01-v3.mp4)
  4. Speedway Launch & 360 Spin onto Track (scene01-v3.mp4)
  5. Stunt 01: Monster Truck Hydraulic Backflip (stunt1_master_composite.mp4)
  6. Stunt 02: Lowrider Hydraulic Tilt & Pogo Cone Jump (stunt2_master_trimmed.mp4)
  7. Zoombot Acrobatic Aerial Drone Loop Stunt (06_drone_stunt.mp4)
  8. Stunt 03: Marshmallow Barrier Squish & Spring Bounce (fast-track-15s-stunt3-marshmallow-locked.mp4)
  9. Stunt 05: Water Puddle Splash & Rubber Ducky Shower (stunt5-puddle-locked.mp4)
 10. Mint Pastel Blob Trampoline Launch Airborne (scene04-v2.mp4) [1:1 Lyric Lock on "Big giant jump!"]
 11. Stunt 06: Ice Turn Drift, Vacuum Grip & Track Rush (stunt6-icespin-locked.mp4)
 12. Stunt 07: Finish Line Crossing & Giant Gold Trophy Dome Crash (fast-track-15s-stunt7-trophydome-locked.mp4)
 13. Victory Parade & Comical Trophy Fist-Bump (scene07-v4.mp4)
 14. Victory Donut Burnout Spin with Billowing Smoke (scene08.mp4)
 15. Stunt 08: Rocket Wings Flight into Golden Sunset (fast-track-15s-stunt8-sunset-locked.mp4)
 16. Grand Flying Sunset Resolution with Rainbow Confetti Trail (scene08-v3.mp4)

Total video duration: 157.417s (3,778 frames @ 24fps)
Perfect downbeat alignment, comic bronze gong chime on trophy dome impact,
and varied 2026 motion-aligned transitions.
"""

import sys
from pathlib import Path
import subprocess
import cv2
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
EP_DIR = BASE_DIR / "pipeline" / "episodes" / "ep005"
INTRO_PATH = BASE_DIR / "blobby_pipeline" / "assets" / "intro_master.mp4"
SONG_PATH = BASE_DIR / "output" / "Episode 5" / "Oops_We_Won.mp4"
GONG_PATH = EP_DIR / "comic_gong_chime.wav"
DRONE_PATH = BASE_DIR / "pipeline" / "episodes" / "ep004" / "assembly_v3" / "06_drone_stunt.mp4"

OUT_VIDEO = EP_DIR / "Episode_5_Master_Cut_Best_Of_Both_Worlds.mp4"
TEMP_VIDEO = EP_DIR / "temp_master_video_both_worlds.mp4"

FPS = 24.0
WIDTH = 1184
HEIGHT = 640

def load_frames(video_path, start_sec=0.0, end_sec=None, exact_count=None, target_fps=24.0):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    cap_fps = cap.get(cv2.CAP_PROP_FPS) or target_fps
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_sec * cap_fps))
    total_in_file = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if exact_count is not None:
        count = exact_count
    elif end_sec is None:
        count = int(total_in_file - (start_sec * cap_fps))
    else:
        count = int((end_sec - start_sec) * target_fps)
        
    frames = []
    step = cap_fps / target_fps
    curr_f = start_sec * cap_fps
    for _ in range(count):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(curr_f))
        ret, frame = cap.read()
        if not ret or frame is None: break
        if frame.shape[1] != WIDTH or frame.shape[0] != HEIGHT:
            frame = cv2.resize(frame, (WIDTH, HEIGHT))
        frames.append(frame)
        curr_f += step
    cap.release()
    return frames

# Transitions (8 frames = 0.33s smooth blend)
def t_flare(c_a, c_b, n=8):
    res = []
    burst = np.full((HEIGHT, WIDTH, 3), [220, 245, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        peak = 1.0 - abs(t - 0.5) * 2.0
        res.append(cv2.addWeighted(b, 1.0 - peak * 0.40, burst, peak * 0.40, 0))
    return res

def t_whip(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = t * t * (3.0 - 2.0 * t)
        sx = int(a * WIDTH)
        f = np.zeros_like(c_a[0])
        if sx < WIDTH: f[:, :WIDTH-sx] = c_a[-(n-i)][:, sx:]
        if sx > 0: f[:, WIDTH-sx:] = c_b[i][:, :sx]
        k = max(3, int(15 * (1.0 - abs(a - 0.5) * 2))) | 1
        res.append(cv2.GaussianBlur(f, (k, 1), 0))
    return res

def t_pop(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        scale = 1.0 + 0.08 * np.sin(np.pi * t)
        base = cv2.addWeighted(c_a[-(n-i)], 1.0 - t, c_b[i], t, 0)
        M = cv2.getRotationMatrix2D((WIDTH // 2, HEIGHT // 2), 0, scale)
        res.append(cv2.warpAffine(base, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT))
    return res

def t_speed_whip(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        k = int(17 * np.sin(np.pi * t)) | 1
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        res.append(cv2.GaussianBlur(b, (k, 1), 0) if k > 1 else b)
    return res

def t_shockwave(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        scale = 1.0 + 0.05 * np.sin(np.pi * t)
        tint = np.full((HEIGHT, WIDTH, 3), [100, 200, 255], dtype=np.uint8)
        base = cv2.addWeighted(c_a[-(n-i)], 1.0 - t, c_b[i], t, 0)
        M = cv2.getRotationMatrix2D((WIDTH // 2, HEIGHT // 2), 0, scale)
        dist = cv2.warpAffine(base, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT)
        pk = 1.0 - abs(t - 0.5) * 2.0
        res.append(cv2.addWeighted(dist, 1.0 - pk * 0.35, tint, pk * 0.35, 0))
    return res

def t_flash(c_a, c_b, n=8):
    res = []
    white = np.full((HEIGHT, WIDTH, 3), 255, dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        pk = 1.0 - abs(t - 0.5) * 2.0
        base = cv2.addWeighted(c_a[-(n-i)], 1.0 - t, c_b[i], t, 0)
        res.append(cv2.addWeighted(base, 1.0 - pk * 0.5, white, pk * 0.5, 0))
    return res

def t_sky_launch(c_a, c_b, n=8):
    res = []
    burst = np.full((HEIGHT, WIDTH, 3), [180, 230, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        pk = 1.0 - abs(t - 0.5) * 2.0
        sy = int(pk * 20)
        M = np.float32([[1, 0, 0], [0, 1, -sy]])
        base = cv2.addWeighted(c_a[-(n-i)], 1.0 - t, c_b[i], t, 0)
        shifted = cv2.warpAffine(base, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT)
        res.append(cv2.addWeighted(shifted, 1.0 - pk * 0.35, burst, pk * 0.35, 0))
    return res

def t_donut(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        angle = np.sin(np.pi * t) * 3.5
        M = cv2.getRotationMatrix2D((WIDTH // 2, HEIGHT // 2), angle, 1.02)
        base = cv2.addWeighted(c_a[-(n-i)], 1.0 - t, c_b[i], t, 0)
        res.append(cv2.warpAffine(base, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT))
    return res

def append_with_transition(timeline, next_clip, trans_func, n=8):
    if not timeline:
        timeline.extend(next_clip)
        return
    trans_frames = trans_func(timeline, next_clip, n)
    timeline[-n:] = trans_frames
    timeline.extend(next_clip[n:])

def assemble():
    print("=========================================================================")
    print("Blobby World Ep 05: BEST OF BOTH WORLDS Master Assembly")
    print("=========================================================================")

    # 1. Official Channel Intro
    print("[01/16] Loading official channel intro (121 frames)...")
    c_intro = load_frames(INTRO_PATH, 0.0, 5.04, exact_count=121)

    # 2. Stunt 04: Carwash Bubble Bath (FIRST before race starts)
    print("[02/16] Loading Stunt 04: Carwash Bubble Bath & Wiper Wink (366 frames)...")
    c_stunt4 = load_frames(EP_DIR / "stunt4-carwash-locked.mp4", 0.0, exact_count=366)

    # 3. Starting Grid Rev-Up & Dizzy Cockpit Bonk
    print("[03/16] Loading Starting Grid Rev-Up & Dizzy Cockpit Bonk (156 frames)...")
    c_grid_bonk = load_frames(EP_DIR / "scene01-v3.mp4", 2.0, exact_count=156)

    # 4. Speedway Launch & 360 Spin onto Track
    print("[04/16] Loading Speedway Launch & 360 Spin (140 frames)...")
    c_launch = load_frames(EP_DIR / "scene01-v3.mp4", 14.5, exact_count=140)

    # 5. Stunt 01: Monster Truck Hydraulic Backflip
    print("[05/16] Loading Stunt 01: Monster Truck Hydraulic Backflip (360 frames)...")
    c_stunt1 = load_frames(EP_DIR / "stunt1_master_composite.mp4", 0.0, exact_count=360)

    # 6. Stunt 02: Lowrider Hydraulic Tilt & Pogo Cone Jump
    print("[06/16] Loading Stunt 02: Lowrider Hydraulic Tilt & Pogo Jump (252 frames)...")
    c_stunt2 = load_frames(EP_DIR / "stunt2_master_trimmed.mp4", 0.0, exact_count=252)

    # 7. Zoombot Acrobatic Aerial Drone Loop Stunt
    print("[07/16] Loading Zoombot Acrobatic Aerial Drone Loop Stunt (103 frames)...")
    c_drone = load_frames(DRONE_PATH, 1.2, exact_count=103)

    # 8. Stunt 03: Marshmallow Barrier Squish & Spring Bounce
    print("[08/16] Loading Stunt 03: Marshmallow Barrier Squish (322 frames)...")
    c_stunt3 = load_frames(EP_DIR / "fast-track-15s-stunt3-marshmallow-locked.mp4", 0.0, exact_count=322)

    # 9. Stunt 05: Water Puddle Splash & Rubber Ducky Shower
    print("[09/16] Loading Stunt 05: Water Puddle Splash & Ducky Bonk (228 frames)...")
    c_stunt5 = load_frames(EP_DIR / "stunt5-puddle-locked.mp4", 0.0, exact_count=228)

    # 10. Mint Pastel Blob Trampoline Launch Airborne!
    print("[10/16] Loading Mint Pastel Blob Trampoline Launch (140 frames)...")
    c_blob_jump = load_frames(EP_DIR / "scene04-v2.mp4", 14.5, exact_count=140)

    # 11. Stunt 06: Ice Turn Drift, Vacuum Grip & Track Rush
    print("[11/16] Loading Stunt 06: Ice Turn Drift & Vacuum Grip (324 frames)...")
    c_stunt6 = load_frames(EP_DIR / "stunt6-icespin-locked.mp4", 0.0, exact_count=324)

    # 12. Stunt 07: Finish Line Crossing & Giant Gold Trophy Dome Crash
    print("[12/16] Loading Stunt 07: Finish Line Trophy Dome Crash (238 frames)...")
    c_stunt7 = load_frames(EP_DIR / "fast-track-15s-stunt7-trophydome-locked.mp4", 0.0, exact_count=238)

    # 13. Victory Parade & Comical Trophy Fist-Bump
    print("[13/16] Loading Victory Parade & Comical Trophy Fist-Bump (396 frames)...")
    c_parade = load_frames(EP_DIR / "scene07-v4.mp4", 0.0, exact_count=396)

    # 14. Victory Donut Burnout Spin
    print("[14/16] Loading Victory Donut Burnout Spin (264 frames)...")
    c_donut = load_frames(EP_DIR / "scene08.mp4", 0.0, exact_count=264)

    # 15. Stunt 08: Pop-out Wings, Rocket Thrusters & Sunset Flight
    print("[15/16] Loading Stunt 08: Rocket Wings Flight into Sunset (366 frames)...")
    c_stunt8 = load_frames(EP_DIR / "fast-track-15s-stunt8-sunset-locked.mp4", 0.0, exact_count=366)

    # 16. Grand Flying Sunset Finale Resolution
    print("[16/16] Loading Grand Flying Sunset Finale Resolution (122 frames)...")
    c_climax = load_frames(EP_DIR / "scene08-v3.mp4", start_sec=15.25, exact_count=122)

    timeline = []
    print("\nStitching master timeline with varied 2026 motion-aligned transitions...")
    timeline.extend(c_intro)
    
    # 1 -> 2: Sunlight flare into carwash
    append_with_transition(timeline, c_stunt4, t_flare, 8)
    
    # 2 -> 3: Whip pan into starting grid rev-up & headbonk
    append_with_transition(timeline, c_grid_bonk, t_whip, 8)
    
    # 3 -> 4: Comic pop into speedway launch & 360 spin
    append_with_transition(timeline, c_launch, t_pop, 8)
    
    # 4 -> 5: Speed blur whip into Monster Truck chase & backflip
    append_with_transition(timeline, c_stunt1, t_speed_whip, 8)
    
    # 5 -> 6: Comic pop bounce into Lowrider pogo cone jump
    append_with_transition(timeline, c_stunt2, t_pop, 8)
    
    # 6 -> 7: Sky launch into Zoombot aerial drone stunt
    append_with_transition(timeline, c_drone, t_sky_launch, 8)
    
    # 7 -> 8: Donut swirl into Marshmallow barrier squish
    append_with_transition(timeline, c_stunt3, t_donut, 8)
    
    # 8 -> 9: Speed blur whip into puddle splash & ducky bonk
    append_with_transition(timeline, c_stunt5, t_speed_whip, 8)
    
    # 9 -> 10: Comic pop into mint blob trampoline jump
    append_with_transition(timeline, c_blob_jump, t_pop, 8)
    
    # 10 -> 11: Whip pan into ice turn drift & vacuum grip
    append_with_transition(timeline, c_stunt6, t_whip, 8)
    
    # 11 -> 12: Metallic shockwave into finish line trophy collision
    trophy_impact_start_frame = len(timeline)
    append_with_transition(timeline, c_stunt7, t_shockwave, 8)
    
    # In stunt 7, cup crashes at frame 216:
    cup_impact_master_frame = trophy_impact_start_frame + 216 - 8
    
    # 12 -> 13: Confetti victory flash into victory parade
    append_with_transition(timeline, c_parade, t_flash, 8)
    
    # 13 -> 14: Donut swirl into victory donut burnout spin
    append_with_transition(timeline, c_donut, t_donut, 8)
    
    # 14 -> 15: Sky boost launch into rocket wings sunset flight
    append_with_transition(timeline, c_stunt8, t_sky_launch, 8)
    
    # 15 -> 16: Warm sunlight flare into grand flying sunset resolution
    append_with_transition(timeline, c_climax, t_flare, 8)

    # Gentle 1.8s fade to black on the final fading musical note
    fade_len = int(1.8 * FPS) # 43 frames
    for i in range(fade_len):
        alpha = (fade_len - 1 - i) / float(fade_len)
        timeline[-(fade_len - i)] = (timeline[-(fade_len - i)] * alpha).astype(np.uint8)

    total_frames = len(timeline)
    total_sec = total_frames / FPS
    cup_impact_sec = cup_impact_master_frame / FPS
    print(f"\nMaster Timeline Assembled Successfully:")
    print(f"Total video frames: {total_frames} ({total_sec:.3f}s)")
    print(f"Cup impact timestamp: {cup_impact_sec:.3f}s")

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(str(TEMP_VIDEO), fourcc, FPS, (WIDTH, HEIGHT))
    for f in timeline:
        writer.write(f)
    writer.release()
    print("Temporary master video written.")

    print("\nCompositing master audio soundtrack with intro acrossfade and comic gong chime...")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(TEMP_VIDEO),
        "-i", str(INTRO_PATH),
        "-i", str(SONG_PATH),
        "-i", str(GONG_PATH),
        "-filter_complex",
        f"[3:a]adelay={int((cup_impact_sec - 4.54)*1000)}|{int((cup_impact_sec - 4.54)*1000)},volume=0.95[gong];"
        f"[2:a][gong]amix=inputs=2:duration=first:dropout_transition=2[song_with_gong];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a_intro];"
        f"[song_with_gong]aformat=sample_rates=48000:channel_layouts=stereo[a_song];"
        f"[a_intro][a_song]acrossfade=d=0.5:c1=tri:c2=tri,afade=t=out:st={total_sec - 1.8:.2f}:d=1.8[a_master]",
        "-map", "0:v",
        "-map", "[a_master]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast",
        "-c:a", "aac", "-b:a", "192k",
        "-t", f"{total_sec:.2f}",
        str(OUT_VIDEO)
    ]
    subprocess.run(cmd, check=True)
    if TEMP_VIDEO.exists():
        TEMP_VIDEO.unlink()
    print(f"\n=========================================================================")
    print(f"MASTER EPISODE 5 'BEST OF BOTH WORLDS' RENDERED SUCCESSFULLY!")
    print(f"Output File: {OUT_VIDEO}")
    print(f"=========================================================================")

if __name__ == "__main__":
    assemble()
