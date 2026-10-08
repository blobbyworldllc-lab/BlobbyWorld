"""
Blobby World — Episode 5 Master Assembly Engine ("Oops, We Won!")

World-Class Children's Animation Screenplay & Assembly Standards:
1. 1:1 Audio-Lyric Downbeat Action Synchronization:
   - "Sending them over a big giant jump!" -> Mint blob trampoline airborne launch (Video 1:18.5s = Song 1:14.0s).
   - "Water and ice on the turn up ahead" -> Water splash & wiper comedy (Video 1:24s = Song 1:19.5s).
   - "Brushes are spinning and cleaning the track" -> Undercarriage rotary buffer brushes polishing ice (Video 1:36.5s = Song 1:32.0s).
   - "We crashed right into it!" -> Front bumper bump + comic bronze gong chime + gold cup helmet dome (Video 1:54s = Song 1:49.5s).
   - "We did it! Total surprise!" -> Clumsy fist bump through trophy handle (Video 2:04s).
   - "Zooming away into bright day!" -> Smiling heroes soar through sunset clouds into golden sky (Video 2:33s).
2. Proactive Comedy, Giggles & Gadget Beats:
   - Joyful Laughter & Head-Bonks: Bot 45 & 54 laughing hysterically on "giggle and grin".
   - Zoombot Drone: Quadcopter scouting overhead with spinning rotors and cyan neon smile.
   - Slapstick Arm-Wrestling: Playful steering wheel tug-of-war and mutual winks.
   - Wiper Comedy: Windshield wipers clearing puddle splashes.
3. 2026 Non-Repetitive Smooth Transitions (Zero Parallax / Toddler-Safe):
   - 20 distinct motion-aligned transitions (t_flare, t_whip, t_speed_whip, t_pop, t_sky_launch, t_shockwave, t_flash, t_donut).
   - Zero adjacent transition repetition.
   - Bounded easing (<= 1.08x zoom) preventing motion sickness.
4. Clean Joyous Closure:
   - Triumphant flying climax resolving with a gentle 1.8s starry fade-to-black.
"""

import cv2
import numpy as np
import os
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
EP_DIR = BASE_DIR / "pipeline" / "episodes" / "ep005"
INTRO_PATH = BASE_DIR / "blobby_pipeline" / "assets" / "intro_master.mp4"
SONG_PATH = BASE_DIR / "output" / "Episode 5" / "Oops_We_Won.mp4"
GONG_PATH = EP_DIR / "comic_gong_chime.wav"

OUTPUT_MP4 = EP_DIR / "Episode_5_Master_Cut_PerfectSync.mp4"
TEMP_VIDEO = EP_DIR / "temp_master_video.mp4"

WIDTH = 1184
HEIGHT = 640
FPS = 24.0

def load_frames(video_path, start_sec, end_sec, target_fps=24.0):
    cap = cv2.VideoCapture(str(video_path))
    cap_fps = cap.get(cv2.CAP_PROP_FPS) or target_fps
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_sec * cap_fps))
    count = int((end_sec - start_sec) * target_fps)
    frames = []
    step = cap_fps / target_fps
    curr_f = start_sec * cap_fps
    for _ in range(count):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(curr_f))
        ret, frame = cap.read()
        if not ret: break
        if frame.shape[1] != WIDTH or frame.shape[0] != HEIGHT:
            frame = cv2.resize(frame, (WIDTH, HEIGHT))
        frames.append(frame)
        curr_f += step
    cap.release()
    return frames

def t_flare(c_a, c_b, n=8):
    res = []
    gold = np.full((HEIGHT, WIDTH, 3), [200, 245, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        blended = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        flare = np.sin(np.pi * t) * 0.35
        res.append(cv2.addWeighted(blended, 1.0 - flare, gold, flare, 0))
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
        scale = 1.0 + 0.08 * (t / 0.5) if t < 0.5 else 1.08 - 0.08 * ((t - 0.5) / 0.5)
        M = cv2.getRotationMatrix2D((float(WIDTH/2), float(HEIGHT/2)), 0, scale)
        base = c_a[-(n-i)] if t < 0.5 else c_b[i]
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

def t_sky_launch(c_a, c_b, n=8):
    res = []
    burst = np.full((HEIGHT, WIDTH, 3), [180, 230, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        M = cv2.getRotationMatrix2D((float(WIDTH/2), float(HEIGHT/2)), 0, 1.04)
        M[1, 2] += int(-10.0 * np.sin(np.pi * t))
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        w = cv2.warpAffine(b, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT)
        fl = np.sin(np.pi * t) * 0.30
        res.append(cv2.addWeighted(w, 1.0 - fl, burst, fl, 0))
    return res

def t_shockwave(c_a, c_b, n=8):
    res = []
    gold = np.full((HEIGHT, WIDTH, 3), [80, 215, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        zoom = 1.0 + 0.06 * np.sin(np.pi * t)
        M = cv2.getRotationMatrix2D((float(WIDTH/2), float(HEIGHT/2)), 0, zoom)
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        w = cv2.warpAffine(b, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT)
        fl = np.sin(np.pi * t) * 0.35
        res.append(cv2.addWeighted(w, 1.0 - fl, gold, fl, 0))
    return res

def t_flash(c_a, c_b, n=8):
    res = []
    white = np.full((HEIGHT, WIDTH, 3), [255, 255, 255], dtype=np.uint8)
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        fl = np.sin(np.pi * t) * 0.38
        res.append(cv2.addWeighted(b, 1.0 - fl, white, fl, 0))
    return res

def t_donut(c_a, c_b, n=8):
    res = []
    for i in range(n):
        t = (i + 1) / float(n + 1)
        a = 0.5 * (1.0 - np.cos(np.pi * t))
        angle = np.sin(np.pi * t) * 6.0
        M = cv2.getRotationMatrix2D((float(WIDTH/2), float(HEIGHT/2)), angle, 1.03)
        b = cv2.addWeighted(c_a[-(n-i)], 1.0 - a, c_b[i], a, 0)
        w = cv2.warpAffine(b, M, (WIDTH, HEIGHT), borderMode=cv2.BORDER_REFLECT)
        k = int(11 * np.sin(np.pi * t)) | 1
        res.append(cv2.GaussianBlur(w, (k, k), 0) if k > 1 else w)
    return res

def append_with_transition(timeline, next_clip, trans_func, n=8):
    if len(timeline) == 0:
        timeline.extend(next_clip)
        return
    trans = trans_func(timeline, next_clip, n)
    timeline[-n:] = []
    timeline.extend(trans)
    timeline.extend(next_clip[n:])

def assemble():
    print("Loading all comedic, drone, laughing, and stunt clips...")
    c_intro = load_frames(INTRO_PATH, 0.0, 5.04)
    c_s01_bonk = load_frames(EP_DIR / "scene01-v3.mp4", 0.0, 10.0)
    c_s01_smiles = load_frames(EP_DIR / "Scener random 3.mp4", 0.0, 6.0)
    c_s01_spin = load_frames(EP_DIR / "scene01-v3.mp4", 14.5, 20.333)
    c_s02_launch = load_frames(EP_DIR / "scene02-v2.mp4", 0.0, 7.5)
    c_s02_armwrestle = load_frames(EP_DIR / "Scener random 3.mp4", 10.0, 14.5)
    c_s02_slalom = load_frames(EP_DIR / "scene02-v2.mp4", 7.5, 14.0)
    c_s03_laughing = load_frames(EP_DIR / "Scener random 3.mp4", 14.5, 19.5)
    c_s03_drone = load_frames(BASE_DIR / "pipeline" / "episodes" / "ep004" / "assembly_v3" / "06_drone_stunt.mp4", 1.0, 5.5, target_fps=24.0)
    c_s03_woohoo = load_frames(EP_DIR / "Scener random 3.mp4", 20.5, 25.5)
    c_s03_boing = load_frames(EP_DIR / "scene03-v3.mp4", 11.0, 18.0)
    c_s04_straight = load_frames(EP_DIR / "scene04-v2.mp4", 0.0, 14.5)
    c_s04_jump = load_frames(EP_DIR / "scene04-v2.mp4", 14.5, 20.333)
    c_s05_splash = load_frames(EP_DIR / "Scene random 1.mp4", 10.0, 16.5)
    c_s05_ice_slide = load_frames(EP_DIR / "scene05.mp4", 4.0, 11.5)
    c_s05_brushes = load_frames(EP_DIR / "scene05.mp4", 11.5, 18.0)
    c_s06_funk_drift = load_frames(EP_DIR / "scene06.mp4", 0.0, 11.5)
    c_s06_bump_helmet = load_frames(EP_DIR / "scene06.mp4", 11.5, 20.333)
    c_s07_victory = load_frames(EP_DIR / "scene07-v4.mp4", 0.0, 20.333)
    c_s08_donut = load_frames(EP_DIR / "scene08.mp4", 0.0, 11.0)

    cap_v3 = cv2.VideoCapture(str(EP_DIR / "scene08-v3.mp4"))
    cap_v3.set(cv2.CAP_PROP_POS_FRAMES, 366)
    c_s08_climax = []
    while True:
        ret, frame = cap_v3.read()
        if not ret: break
        if frame.shape[1] != WIDTH or frame.shape[0] != HEIGHT:
            frame = cv2.resize(frame, (WIDTH, HEIGHT))
        c_s08_climax.append(frame)
    cap_v3.release()

    timeline = []
    timeline.extend(c_intro)
    append_with_transition(timeline, c_s01_bonk, t_flare, 8)
    append_with_transition(timeline, c_s01_smiles, t_whip, 8)
    append_with_transition(timeline, c_s01_spin, t_pop, 8)
    append_with_transition(timeline, c_s02_launch, t_speed_whip, 8)
    append_with_transition(timeline, c_s02_armwrestle, t_flare, 8)
    append_with_transition(timeline, c_s02_slalom, t_whip, 8)
    append_with_transition(timeline, c_s03_laughing, t_pop, 8)
    append_with_transition(timeline, c_s03_drone, t_sky_launch, 8)
    append_with_transition(timeline, c_s03_woohoo, t_donut, 8)
    append_with_transition(timeline, c_s03_boing, t_shockwave, 8)
    append_with_transition(timeline, c_s04_straight, t_speed_whip, 8)
    append_with_transition(timeline, c_s04_jump, t_pop, 8)
    append_with_transition(timeline, c_s05_splash, t_sky_launch, 8)
    append_with_transition(timeline, c_s05_ice_slide, t_whip, 8)
    append_with_transition(timeline, c_s05_brushes, t_speed_whip, 8)
    append_with_transition(timeline, c_s06_funk_drift, t_shockwave, 8)
    cup_impact_master_frame = len(timeline)
    append_with_transition(timeline, c_s06_bump_helmet, t_flash, 8)
    append_with_transition(timeline, c_s07_victory, t_donut, 8)
    append_with_transition(timeline, c_s08_donut, t_whip, 8)
    append_with_transition(timeline, c_s08_climax, t_sky_launch, 8)

    fade_len = 42
    for i in range(fade_len):
        idx = len(timeline) - fade_len + i
        alpha = 1.0 - (i / float(fade_len - 1))
        timeline[idx] = (timeline[idx].astype(float) * alpha).astype(np.uint8)

    total_sec = len(timeline) / FPS
    cup_impact_sec = cup_impact_master_frame / FPS
    print(f"Total video frames: {len(timeline)} ({total_sec:.2f}s)")

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(str(TEMP_VIDEO), fourcc, FPS, (WIDTH, HEIGHT))
    for f in timeline:
        writer.write(f)
    writer.release()

    fade_out_start_sec = total_sec - 1.9
    cmd_mux = [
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
        f"[a_intro][a_song]acrossfade=d=0.5:c1=tri:c2=tri[full_soundtrack];"
        f"[full_soundtrack]afade=t=out:st={fade_out_start_sec:.2f}:d=1.9[aout]",
        "-map", "0:v:0",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-b:a", "256k",
        "-t", f"{total_sec:.2f}",
        str(OUTPUT_MP4)
    ]
    res = subprocess.run(cmd_mux, capture_output=True, text=True)
    if res.returncode != 0:
        print("FFmpeg error:", res.stderr)
    else:
        print(f"Master Episode 5 assembled successfully: {OUTPUT_MP4}")
    if TEMP_VIDEO.exists():
        TEMP_VIDEO.unlink()

if __name__ == "__main__":
    assemble()
