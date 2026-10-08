"""
assemble_ep005_true_director_cut.py — Definitive Master Cut with Stunts 11 & 12
========================================================================================
1. STUNTS 11 & 12 INTEGRATED: Replaced old awkward donut clips (0:21-0:23 and 0:31-0:33)
   with Stunt 11 (Arena Entry, Cheering crowds, starting grid lineup, steering wheel comedy)
   and Stunt 12 (Traffic lights turn green, race launch, helmet blow-off gag & "WOOHOO!" celebration).
2. REMOVED the bad red tires driving shot completely.
3. RESTORED the smoking broken monster truck on the side with detached wheel (stunt1-backflip-v3).
4. RESTORED the toy duck on Bot 45's head with Bot 54 pointing and laughing (stunt5).
5. INCLUDED pastel blobs roadblock before the full mint blob airborne trampoline jump (scene04-v2).
6. SEAMLESS CLIMAX: Cup crashes @ exact 112.67s downbeat -> Roombas victory parade (stunt9) ->
   Puzzled judges, TV cameraman with spiral eyes & blobs cheering (stunt10) ->
   ONE AND ONLY TAKEOFF into the golden sunset with pop-out wings and winking Roomba (stunt8).
7. ZERO artificial duplicate takeoffs. Stunt 8 IS the final scene.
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

OUT_VIDEO = EP_DIR / "Episode_5_Master_Cut_True_Director_Cut.mp4"
TEMP_VIDEO = EP_DIR / "temp_master_video_director_cut.mp4"

FPS = 24.0
WIDTH = 1184
HEIGHT = 640

def load_frames(video_path, start_sec=0.0, end_sec=None, exact_count=None, target_fps=24.0):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    cap_fps = cap.get(cv2.CAP_PROP_FPS) or target_fps
    start_frame = int(round(start_sec * cap_fps))
    if start_frame > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    total_in_file = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if exact_count is not None:
        count = exact_count
    elif end_sec is None:
        count = int(total_in_file - start_frame)
    else:
        count = int(round((end_sec - start_sec) * target_fps))
        
    frames = []
    # If frame rate matches closely, sequential reading is 100x faster!
    if abs(cap_fps - target_fps) < 0.1:
        for _ in range(count):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            if frame.shape[1] != WIDTH or frame.shape[0] != HEIGHT:
                frame = cv2.resize(frame, (WIDTH, HEIGHT))
            frames.append(frame)
    else:
        step = cap_fps / target_fps
        curr_f = float(start_frame)
        last_idx = start_frame - 1
        for _ in range(count):
            idx = int(round(curr_f))
            if idx != last_idx + 1:
                cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            last_idx = idx
            if not ret or frame is None:
                break
            if frame.shape[1] != WIDTH or frame.shape[0] != HEIGHT:
                frame = cv2.resize(frame, (WIDTH, HEIGHT))
            frames.append(frame)
            curr_f += step

    # Pad with last frame if needed to meet exact count
    while len(frames) < count and frames:
        frames.append(frames[-1].copy())

    cap.release()
    return frames

# 2026 Transitions (8 frames = 0.33s smooth blend)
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
    print("Blobby World Ep 05: TRUE DIRECTOR'S CUT MASTER ASSEMBLY")
    print("=========================================================================")

    # 1. Official Channel Intro
    print("[01/14] Loading official channel intro (121 frames)...")
    c_intro = load_frames(INTRO_PATH, 0.0, 5.04, exact_count=121)

    # 2. Stunt 04: Carwash Bubble Bath (FIRST before race)
    print("[02/14] Loading Stunt 04: Carwash Bubble Bath & Wiper Wink (312 frames)...")
    c_stunt4 = load_frames(EP_DIR / "stunt4-carwash-locked.mp4", 0.0, exact_count=312)

    # 3. Stunt 11: Arena Entry, Waving to Cheering Crowd & Starting Grid Lineup
    print("[03/14] Loading Stunt 11: Arena Entry & Starting Grid Lineup (224 frames)...")
    c_stunt11 = load_frames(EP_DIR / "fast-track-10s-stunt11-arena-locked.mp4", 0.0, exact_count=224)

    # 4. Stunt 12: Race Launch, Green Lights, Helmet Blow-Off Gag & WOOHOO Acceleration!
    print("[04/14] Loading Stunt 12: Race Launch & Helmet Blow-Off Gag (224 frames)...")
    c_stunt12 = load_frames(EP_DIR / "fast-track-10s-stunt12-launch-locked.mp4", 0.0, exact_count=224)

    # 5. Stunt 01: Monster Truck Backflip WITH SMOKING BROKEN TRUCK ON SIDE (NO RED TIRES)
    print("[05/14] Loading Stunt 01: Monster Truck Backflip & Broken Smoking Truck (303 frames)...")
    c_stunt1_v3 = load_frames(EP_DIR / "stunt1-backflip-v3-locked.mp4", 0.0, exact_count=303)

    # 6. Stunt 02: Lowrider Hydraulic Tilt & Pogo Jump (START AT 1.0s: 1S PORSCHE MISMATCH REMOVED)
    print("[06/14] Loading Stunt 02: Lowrider Hydraulic Tilt & Pogo Jump (232 frames, start 1.0s)...")
    c_stunt2 = load_frames(EP_DIR / "stunt2-lowrider-locked.mp4", 1.0, exact_count=232)

    # 7. Stunt 03: Marshmallow Barrier Squish & Spring Bounce
    print("[07/14] Loading Stunt 03: Marshmallow Barrier Squish (200 frames)...")
    c_stunt3 = load_frames(EP_DIR / "fast-track-15s-stunt3-marshmallow-locked.mp4", 0.0, exact_count=200)

    # 8. Pastel Blobs Roadblock & Mint Blob Trampoline Launch Airborne! (FULL AIRBORNE SKY LAUNCH RESTORED)
    print("[08/14] Loading Pastel Blobs Roadblock & Full Mint Trampoline Launch (384 frames)...")
    c_blobs = load_frames(EP_DIR / "scene04-v2.mp4", 4.0, exact_count=384)

    # 9. Stunt 05: Water Puddle Splash, Rubber Duck on Head & Laughing Bot (PERFECT LYRICAL MATCH)
    print("[09/14] Loading Stunt 05: Water Puddle Splash & Ducky on Bot's Head (288 frames)...")
    c_stunt5 = load_frames(EP_DIR / "stunt5-puddle-locked.mp4", 0.0, exact_count=288)

    # 10. Stunt 06: Ice Turn Drift, Rotary Vacuum Brushes Cleaning Track (PERFECT LYRICAL MATCH)
    print("[10/14] Loading Stunt 06: Ice Turn Drift & Vacuum Brushes Cleaning Track (288 frames)...")
    c_stunt6 = load_frames(EP_DIR / "stunt6-icespin-locked.mp4", 0.0, exact_count=288)

    # 11. Stunt 07: Finish Line Crossing & Giant Gold Trophy Dome Crash (PERFECT LYRICAL MATCH: CRASH @ 112.67s)
    print("[11/14] Loading Stunt 07: Finish Line Crossing & Trophy Dome Crash (240 frames)...")
    c_stunt7 = load_frames(EP_DIR / "fast-track-15s-stunt7-trophydome-locked.mp4", 0.0, exact_count=240)

    # 12. Stunt 09: Trophy Dome Reveal, Laughing Celebration & Victory Lane Parade
    print("[12/14] Loading Stunt 09: Trophy Reveal & Victory Parade (366 frames)...")
    c_stunt9 = load_frames(EP_DIR / "fast-track-15s-stunt9-trophyreveal-locked.mp4", 0.0, exact_count=366)

    # 13. Stunt 10: Puzzled Judges, TV Cameraman with Spiral Eyes & Pastel Blobs Scratching Heads & Cheering
    print("[13/14] Loading Stunt 10: Puzzled Judges, Cameraman & Blobs Cheering (336 frames)...")
    c_stunt10 = load_frames(EP_DIR / "fast-track-20s-stunt10-winnerscircle-v2-locked.mp4", 0.0, exact_count=336)

    # 14. Stunt 08: THE ONE AND ONLY TAKEOFF — Pop-Out Wings & Rocket Sunset Flight
    print("[14/14] Loading Stunt 08: THE ONLY TAKEOFF Rocket Wings Sunset Flight (364 frames)...")
    c_stunt8 = load_frames(EP_DIR / "fast-track-15s-stunt8-sunset-locked.mp4", 0.0, exact_count=364)

    timeline = []
    print("\nStitching master timeline with seamless 2026 transitions...")
    timeline.extend(c_intro)
    
    # 1 -> 2: Sunlight flare into Carwash FIRST
    append_with_transition(timeline, c_stunt4, t_flare, 8)
    
    # 2 -> 3: Whip pan into Stunt 11: Arena Entry & Starting Grid Lineup
    append_with_transition(timeline, c_stunt11, t_whip, 8)
    
    # 3 -> 4: Comic pop into Stunt 12: Race Launch, Green Lights & Helmet Blow-Off Gag
    append_with_transition(timeline, c_stunt12, t_pop, 8)
    
    # 4 -> 5: Speed blur whip into Stunt 01 Backflip & Broken Smoking Monster Truck
    append_with_transition(timeline, c_stunt1_v3, t_speed_whip, 8)
    
    # 5 -> 6: Comic pop bounce into Lowrider Pogo Jump
    append_with_transition(timeline, c_stunt2, t_pop, 8)
    
    # 6 -> 7: Donut swirl into Marshmallow Barrier Squish
    append_with_transition(timeline, c_stunt3, t_donut, 8)
    
    # 7 -> 8: Comic pop into Blobs Roadblock & Full Mint Blob Trampoline Jump
    append_with_transition(timeline, c_blobs, t_pop, 8)
    
    # 8 -> 9: Speed blur whip into Full Water Puddle Splash & Ducky On Head Laugh
    append_with_transition(timeline, c_stunt5, t_speed_whip, 8)
    
    # 9 -> 10: Whip pan into Ice Turn Drift & Vacuum Brushes Cleaning Track
    append_with_transition(timeline, c_stunt6, t_whip, 8)
    
    # 10 -> 11: Metallic shockwave into Finish Line Trophy Collision
    trophy_impact_start_frame = len(timeline)
    append_with_transition(timeline, c_stunt7, t_shockwave, 8)
    
    # In stunt 7, cup crashes at frame 216:
    cup_impact_master_frame = trophy_impact_start_frame + 216 - 8
    
    # 11 -> 12: Confetti flash into Stunt 09 Trophy Reveal & Victory Parade
    append_with_transition(timeline, c_stunt9, t_flash, 8)
    
    # 12 -> 13: Comic pop into Stunt 10 Puzzled Judges, Cameraman & Blobs Cheering
    append_with_transition(timeline, c_stunt10, t_pop, 8)

    # 13 -> 14: Sky boost launch into THE ONE AND ONLY TAKEOFF: Rocket Wings Sunset Flight
    append_with_transition(timeline, c_stunt8, t_sky_launch, 8)

    # Gentle 1.8s fade to black on the final fading musical note
    fade_len = int(1.8 * FPS) # 43 frames
    for i in range(fade_len):
        alpha = (fade_len - 1 - i) / float(fade_len)
        timeline[-(fade_len - i)] = (timeline[-(fade_len - i)] * alpha).astype(np.uint8)

    total_frames = len(timeline)
    total_sec = total_frames / FPS
    cup_impact_sec = cup_impact_master_frame / FPS
    print(f"\nTimeline Assembled Successfully:")
    print(f"Total video frames: {total_frames} ({total_sec:.3f}s)")
    print(f"Cup impact timestamp: {cup_impact_sec:.3f}s")

    print("\nStreaming frames directly to FFmpeg with EBU R128 uniform audio normalization...")
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "bgr24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(INTRO_PATH),
        "-i", str(SONG_PATH),
        "-i", str(GONG_PATH),
        "-filter_complex",
        f"[3:a]adelay={int((cup_impact_sec - 4.54)*1000)}|{int((cup_impact_sec - 4.54)*1000)},volume=0.45[gong];"
        f"[2:a][gong]amix=inputs=2:normalize=0[song_with_gong];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a_intro];"
        f"[song_with_gong]aformat=sample_rates=48000:channel_layouts=stereo[a_song];"
        f"[a_intro][a_song]acrossfade=d=0.5:c1=tri:c2=tri[a_fused];"
        f"[a_fused]loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=out:st={total_sec - 1.8:.2f}:d=1.8[a_master]",
        "-map", "0:v",
        "-map", "[a_master]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k",
        "-t", f"{total_sec:.2f}",
        str(OUT_VIDEO)
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for f in timeline:
        proc.stdin.write(f.tobytes())
    proc.stdin.close()
    proc.wait()

    print(f"\n=========================================================================")
    print(f"TRUE DIRECTOR'S CUT MASTER EPISODE 5 RENDERED SUCCESSFULLY!")
    print(f"Output File: {OUT_VIDEO}")
    print(f"=========================================================================")

if __name__ == "__main__":
    assemble()
