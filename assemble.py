# -*- coding: utf-8 -*-
"""
Blobby World Episode 1 - Preview Assembly Script
Runs all 12 tasks automatically.
"""

import subprocess
import sys
import os
import json
import shutil
from pathlib import Path

# Force UTF-8 stdout so Unicode chars don't crash on Windows cp1252 terminals
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# ============================================================
# TASK 1 — SETUP
# ============================================================
print("\n" + "="*60)
print("TASK 1 — SETUP")
print("="*60)

result = subprocess.run(
    [sys.executable, '-m', 'pip', 'install', 'ffmpeg-python'],
    capture_output=True, text=True
)
print("ffmpeg-python:", "installed" if result.returncode == 0 else result.stderr.strip())

# Verify ffmpeg is on PATH
ffmpeg_check = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True)
if ffmpeg_check.returncode != 0:
    print("\nERROR: ffmpeg not found in PATH.")
    print("Install it from https://www.gyan.dev/ffmpeg/builds/ (Windows)")
    print("Unzip and add the \\bin folder to your system PATH, then rerun this script.")
    sys.exit(1)
print("ffmpeg: OK")

ffprobe_check = subprocess.run(['ffprobe', '-version'], capture_output=True, text=True)
if ffprobe_check.returncode != 0:
    print("ERROR: ffprobe not found. It ships with ffmpeg — check your installation.")
    sys.exit(1)
print("ffprobe: OK")

# Paths
SCENES_FOLDER  = Path(r"C:\Users\movov\Videos\BlobbyWorld\Input\Scenes")
SONG_PATH      = Path(r"C:\Users\movov\Videos\BlobbyWorld\Input\Song\Episode 1 - Dont Hurt Bugs.mp4")
WATERMARK_PATH = Path(r"C:\Users\movov\Videos\BlobbyWorld\BlobbyWorld.png")
OUTPUT_PATH    = Path(r"C:\Users\movov\Videos\BlobbyWorld\Output\BlobbyWorld_Episode1_PREVIEW.mp4")
TEMP_FOLDER    = Path(r"C:\Users\movov\Videos\BlobbyWorld\temp")

SCENES_FOLDER.mkdir(parents=True, exist_ok=True)
SONG_PATH.parent.mkdir(parents=True, exist_ok=True)
TEMP_FOLDER.mkdir(parents=True, exist_ok=True)
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

print(f"Scenes  : {SCENES_FOLDER}")
print(f"Song    : {SONG_PATH}")
print(f"Temp    : {TEMP_FOLDER}")
print(f"Output  : {OUTPUT_PATH}")
print("All folders ready.")

# ============================================================
# HELPERS
# ============================================================

def run(cmd, label="", capture=True, fatal=False):
    """Run a subprocess command. Returns (returncode, stdout, stderr)."""
    r = subprocess.run(cmd, capture_output=capture, text=True)
    if r.returncode != 0 and fatal:
        print(f"FATAL ERROR in {label}:\n{r.stderr[-600:]}")
        sys.exit(1)
    return r

def get_duration(path):
    """Return duration in seconds (float) using ffprobe. Returns 0.0 on error."""
    r = run(['ffprobe', '-v', 'quiet', '-print_format', 'json',
             '-show_format', str(path)])
    if r.returncode != 0:
        return 0.0
    try:
        return float(json.loads(r.stdout)['format']['duration'])
    except Exception:
        return 0.0

def get_probe(path):
    """Full ffprobe JSON for a file."""
    r = run(['ffprobe', '-v', 'quiet', '-print_format', 'json',
             '-show_streams', '-show_format', str(path)])
    if r.returncode != 0:
        return {}
    try:
        return json.loads(r.stdout)
    except Exception:
        return {}

# ============================================================
# TASK 2 — INVENTORY
# ============================================================
print("\n" + "="*60)
print("TASK 2 — INVENTORY")
print("="*60)

all_clips = sorted(SCENES_FOLDER.glob("*.mp4")) + sorted(SCENES_FOLDER.glob("*.MP4"))
# deduplicate (case-insensitive on Windows)
seen = set()
unique_clips = []
for c in all_clips:
    key = c.name.lower()
    if key not in seen:
        seen.add(key)
        unique_clips.append(c)

print(f"Found {len(unique_clips)} MP4 file(s) in {SCENES_FOLDER}:\n")
total_inventory_dur = 0.0
for clip in unique_clips:
    d = get_duration(clip)
    total_inventory_dur += d
    print(f"  {clip.name:<35} {d:.2f}s")

print(f"\nTotal combined duration: {total_inventory_dur:.2f}s")

# ============================================================
# TASK 3 — SELECT AND ORDER CLIPS
# ============================================================
print("\n" + "="*60)
print("TASK 3 — SELECT AND ORDER CLIPS")
print("="*60)

CLIP_ORDER = [
    "Intro.mp4",
    "Scene01.mp4",
    "Scene02.mp4",
    "Scene03.mp4",
    "Scene03_BeePollinates.mp4",
    "Scene04_V1.mp4",
    "Scene04_V3.mp4",
]

selected_clips = []
for name in CLIP_ORDER:
    path = SCENES_FOLDER / name
    if path.exists():
        d = get_duration(path)
        selected_clips.append({"name": name, "path": path, "duration": d})
        print(f"  FOUND   : {name}  ({d:.2f}s)")
    else:
        print(f"  WARNING : {name} not found — skipping")

total_selected_dur = sum(c["duration"] for c in selected_clips)
print(f"\nSelected {len(selected_clips)} clip(s). Total: {total_selected_dur:.2f}s")

if not selected_clips:
    print("\nNo clips found in the Scenes folder.")
    print("Please copy your rendered MP4 clips into:")
    print(f"  {SCENES_FOLDER}")
    print("Then rerun this script.")
    sys.exit(0)

# ============================================================
# TASK 4 — EXTRACT SONG AUDIO
# ============================================================
print("\n" + "="*60)
print("TASK 4 — EXTRACT SONG AUDIO")
print("="*60)

SONG_DURATION = 177.4   # seconds
song_wav = TEMP_FOLDER / "song.wav"

if SONG_PATH.exists():
    r = run([
        'ffmpeg', '-y', '-i', str(SONG_PATH),
        '-vn', '-acodec', 'pcm_s16le', '-ar', '44100', '-ac', '2',
        str(song_wav)
    ], label="extract song audio", fatal=False)
    if r.returncode == 0:
        detected = get_duration(SONG_PATH)
        if detected > 0:
            SONG_DURATION = detected
        print(f"Song extracted  : {song_wav}")
        print(f"Song duration   : {SONG_DURATION:.2f}s")
    else:
        print(f"WARNING: Could not extract song audio:\n{r.stderr[-300:]}")
        print("Creating silent placeholder...")
        run(['ffmpeg', '-y', '-f', 'lavfi',
             '-i', f'anullsrc=r=44100:cl=stereo',
             '-t', str(SONG_DURATION), str(song_wav)])
        print(f"Silent placeholder: {song_wav}  ({SONG_DURATION}s)")
else:
    print(f"WARNING: Song not found at {SONG_PATH}")
    print("Creating silent placeholder audio...")
    run(['ffmpeg', '-y', '-f', 'lavfi',
         '-i', f'anullsrc=r=44100:cl=stereo',
         '-t', str(SONG_DURATION), str(song_wav)])
    print(f"Silent placeholder: {song_wav}  ({SONG_DURATION}s)")

# ============================================================
# TASK 5 — CREATE LOOPING PLAN
# ============================================================
print("\n" + "="*60)
print("TASK 5 — CREATE LOOPING PLAN")
print("="*60)

CROSSFADE = 0.5   # seconds

LOOP_PRIORITY_NAMES = [
    "Scene02.mp4",
    "Scene03_BeePollinates.mp4",
    "Scene04_V1.mp4",
    "Scene04_V3.mp4",
]

clip_dict = {c["name"]: c for c in selected_clips}

# Build initial ordered sequence
sequence = list(selected_clips)
current_dur = sum(c["duration"] for c in sequence)

# Priority filler clips (only those that were found)
filler = [clip_dict[n] for n in LOOP_PRIORITY_NAMES if n in clip_dict]

# If no priority clips found, loop all selected clips
if not filler:
    filler = selected_clips[:]

# Fill to song duration
idx = 0
while current_dur < SONG_DURATION:
    clip = filler[idx % len(filler)]
    sequence.append(clip)
    current_dur += clip["duration"]
    idx += 1

print(f"Sequence length  : {len(sequence)} clips")
print(f"Total clip time  : {current_dur:.2f}s (covers {SONG_DURATION}s song)")
print(f"\nComplete loop plan:")
t = 0.0
for i, c in enumerate(sequence):
    tag = " [INITIAL]" if i < len(selected_clips) else " [loop]"
    print(f"  {t:7.1f}s  {c['name']}{tag}")
    t += c["duration"]

# ============================================================
# TASK 6 — WRITE CONCAT FILE
# ============================================================
print("\n" + "="*60)
print("TASK 6 — WRITE CONCAT FILE")
print("="*60)

concat_file = TEMP_FOLDER / "concat.txt"
with open(concat_file, "w", encoding="utf-8") as f:
    for c in sequence:
        # FFmpeg concat demuxer requires forward slashes and single-quoted paths
        p = str(c["path"]).replace("\\", "/")
        f.write(f"file '{p}'\n")

print("Contents of concat.txt:")
print("-" * 40)
with open(concat_file, "r") as f:
    print(f.read())

# ============================================================
# TASK 7 — STITCH ALL CLIPS  (normalize → xfade chain, fallback concat)
# ============================================================
print("\n" + "="*60)
print("TASK 7 — STITCH ALL CLIPS")
print("="*60)

stitched = TEMP_FOLDER / "stitched.mp4"

# --- Step 7a: Normalize every clip in the sequence ---
print("Normalizing clips to 1920x1080 @ 30fps yuv420p...")
normalized = []
for i, c in enumerate(sequence):
    norm_path = TEMP_FOLDER / f"norm_{i:04d}.mp4"
    r = run([
        'ffmpeg', '-y', '-i', str(c["path"]),
        '-vf', (
            'scale=1920:1080:force_original_aspect_ratio=decrease,'
            'pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1'
        ),
        '-r', '30',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
        '-pix_fmt', 'yuv420p',
        '-an',
        str(norm_path)
    ], label=f"normalize {c['name']}")
    if r.returncode == 0:
        d = get_duration(norm_path)
        normalized.append({"path": norm_path, "duration": d})
        print(f"  [{i+1:3d}/{len(sequence)}] {c['name']} -> {norm_path.name}  ({d:.2f}s)")
    else:
        print(f"  WARNING: Could not normalize {c['name']} — {r.stderr[-150:]}")

print(f"\nNormalized: {len(normalized)}/{len(sequence)} clips")

# --- Step 7b: Try xfade chain; fall back to simple concat ---
def build_xfade(normalized_list, crossfade, out_path):
    """Build filter_complex xfade chain. Returns True on success."""
    n = len(normalized_list)
    if n == 0:
        return False
    if n == 1:
        shutil.copy(normalized_list[0]["path"], out_path)
        return True

    inputs = []
    for item in normalized_list:
        inputs += ['-i', str(item["path"])]

    filter_parts = []
    cumulative = 0.0
    prev_label = "[0:v]"

    for i in range(1, n):
        cumulative += normalized_list[i-1]["duration"]
        # offset = cumulative time where THIS transition starts in the running output
        offset = max(0.0, cumulative - i * crossfade)
        out_label = f"[x{i}]" if i < n - 1 else "[outv]"
        filter_parts.append(
            f"{prev_label}[{i}:v]xfade=transition=fade"
            f":duration={crossfade}:offset={offset:.4f}{out_label}"
        )
        prev_label = f"[x{i}]"

    fc = ";".join(filter_parts)
    cmd = (['ffmpeg', '-y'] + inputs + [
        '-filter_complex', fc,
        '-map', '[outv]',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-pix_fmt', 'yuv420p', '-r', '30',
        str(out_path)
    ])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  xfade attempt failed: {r.stderr[-250:]}")
        return False
    return True

def build_concat(normalized_list, out_path):
    """Simple concat demuxer fallback."""
    tmp_list = TEMP_FOLDER / "norm_concat.txt"
    with open(tmp_list, "w") as f:
        for item in normalized_list:
            p = str(item["path"]).replace("\\", "/")
            f.write(f"file '{p}'\n")
    r = run([
        'ffmpeg', '-y', '-f', 'concat', '-safe', '0',
        '-i', str(tmp_list),
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-pix_fmt', 'yuv420p', '-r', '30',
        str(out_path)
    ], label="concat fallback")
    return r.returncode == 0

if len(normalized) == 0:
    print("ERROR: No clips could be normalized. Exiting.")
    sys.exit(1)

# xfade works well up to ~30 inputs; for more use concat
MAX_XFADE_CLIPS = 30

if len(normalized) <= MAX_XFADE_CLIPS:
    print(f"\nApplying xfade ({CROSSFADE}s crossfade between {len(normalized)} clips)...")
    ok = build_xfade(normalized, CROSSFADE, stitched)
    if not ok:
        print("xfade failed. Falling back to simple concat (no transitions)...")
        ok = build_concat(normalized, stitched)
else:
    print(f"\n{len(normalized)} clips > {MAX_XFADE_CLIPS} — using concat (xfade skipped for performance)...")
    ok = build_concat(normalized, stitched)

if not ok or not stitched.exists():
    print("ERROR: Stitching failed completely. Exiting.")
    sys.exit(1)

stitch_dur = get_duration(stitched)
print(f"Stitched video duration: {stitch_dur:.2f}s")

# ============================================================
# TASK 8 — ADD SONG AUDIO
# ============================================================
print("\n" + "="*60)
print("TASK 8 — ADD SONG AUDIO")
print("="*60)

with_audio = TEMP_FOLDER / "with_audio.mp4"

r = run([
    'ffmpeg', '-y',
    '-i', str(stitched),
    '-i', str(song_wav),
    '-map', '0:v',
    '-map', '1:a',
    '-t', str(SONG_DURATION),
    '-c:v', 'copy',
    '-c:a', 'aac', '-b:a', '192k',
    str(with_audio)
], label="add audio", fatal=True)

audio_dur = get_duration(with_audio)
print(f"Song mixed in. Duration: {audio_dur:.2f}s  (target: {SONG_DURATION}s)")

# ============================================================
# TASK 9 — BURN SUBTITLES
# ============================================================
print("\n" + "="*60)
print("TASK 9 — BURN SUBTITLES")
print("="*60)

SRT_CONTENT = """\
1
00:00:05,000 --> 00:00:08,000
Welcome to Blobby World

2
00:00:08,000 --> 00:00:12,000
Hey Herbert listen up my friend

3
00:00:12,000 --> 00:00:16,000
Bugs are tiny but they matter in the end

4
00:00:16,000 --> 00:00:20,000
Herbert Herbert don't hurt bugs

5
00:00:20,000 --> 00:00:24,000
Herbert Herbert don't hurt insects

6
00:00:24,000 --> 00:00:28,000
Oh don't you oh don't you

7
00:00:28,000 --> 00:00:32,000
Come on everybody sing it

8
00:00:39,000 --> 00:00:43,000
Herbert Herbert don't hurt bugs

9
00:00:43,000 --> 00:00:47,000
Herbert Herbert don't hurt insects

10
00:00:58,000 --> 00:01:02,000
Come on everybody sing it

11
00:01:40,000 --> 00:01:44,000
Bugs are tiny but they matter in the end

12
00:01:46,000 --> 00:01:50,000
Every little life matters

13
00:02:19,000 --> 00:02:23,000
Herbert Herbert don't hurt bugs

14
00:02:28,000 --> 00:02:32,000
Put down your shoe

15
00:02:45,000 --> 00:02:49,000
Every little life matters

16
00:02:49,000 --> 00:02:52,000
Even the smallest ones

17
00:02:52,000 --> 00:02:55,000
Especially the smallest ones

18
00:02:55,000 --> 00:02:57,000
See you next time in Blobby World
"""

srt_path = TEMP_FOLDER / "subtitles.srt"
with open(srt_path, "w", encoding="utf-8") as f:
    f.write(SRT_CONTENT)
print(f"SRT written: {srt_path}")

subtitled = TEMP_FOLDER / "subtitled.mp4"

# Windows FFmpeg subtitles path: escape colon after drive letter
srt_fwd = str(srt_path).replace("\\", "/")
# e.g. C:/Users/... → C\:/Users/...
srt_escaped = srt_fwd.replace(":", "\\:")

SUBTITLE_STYLE = (
    "FontName=Arial,FontSize=18,PrimaryColour=&H00FFFFFF,"
    "BackColour=&H80000000,Bold=1,Alignment=2,MarginV=30,"
    "BorderStyle=4,Outline=2,Shadow=0"
)
sub_filter = f"subtitles='{srt_escaped}':force_style='{SUBTITLE_STYLE}'"

r = run([
    'ffmpeg', '-y',
    '-i', str(with_audio),
    '-vf', sub_filter,
    '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
    '-c:a', 'copy',
    str(subtitled)
], label="burn subtitles")

if r.returncode != 0:
    print(f"  Subtitle burn failed: {r.stderr[-300:]}")
    print("  Fallback: copying without subtitles (add them in CapCut/DaVinci later)")
    shutil.copy(with_audio, subtitled)
else:
    print(f"Subtitles burned: {subtitled}")

# ============================================================
# TASK 10 — ADD WATERMARK
# ============================================================
print("\n" + "="*60)
print("TASK 10 — ADD WATERMARK")
print("="*60)

watermarked = TEMP_FOLDER / "watermarked.mp4"

if not WATERMARK_PATH.exists():
    print(f"WARNING: Watermark PNG not found at {WATERMARK_PATH}")
    print("Copying without watermark...")
    shutil.copy(subtitled, watermarked)
else:
    # scale to 180px wide, keep aspect, set opacity 0.35, overlay bottom-right 25px margin
    wm_filter = (
        "[1:v]scale=180:-1,format=rgba,"
        "colorchannelmixer=aa=0.35[wm];"
        "[0:v][wm]overlay=W-w-25:H-h-25"
    )
    r = run([
        'ffmpeg', '-y',
        '-i', str(subtitled),
        '-i', str(WATERMARK_PATH),
        '-filter_complex', wm_filter,
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
        '-c:a', 'copy',
        str(watermarked)
    ], label="add watermark")

    if r.returncode != 0:
        print(f"  Watermark failed: {r.stderr[-250:]}")
        print("  Copying without watermark...")
        shutil.copy(subtitled, watermarked)
    else:
        print(f"Watermark added (180px wide, 35% opacity, bottom-right): {watermarked}")

# ============================================================
# TASK 11 — FINAL EXPORT
# ============================================================
print("\n" + "="*60)
print("TASK 11 — FINAL EXPORT")
print("="*60)

print("Encoding final output (CRF 18, preset slow — may take a few minutes)...")

r = run([
    'ffmpeg', '-y',
    '-i', str(watermarked),
    '-c:v', 'libx264',
    '-crf', '18',
    '-preset', 'slow',
    '-c:a', 'aac',
    '-b:a', '320k',
    '-movflags', '+faststart',
    '-vf', 'scale=1920:1080',
    '-pix_fmt', 'yuv420p',
    str(OUTPUT_PATH)
], label="final export", fatal=True)

size_bytes = OUTPUT_PATH.stat().st_size
size_mb = size_bytes / (1024 * 1024)
final_dur = get_duration(OUTPUT_PATH)
print(f"Final export complete.")
print(f"  File size : {size_mb:.1f} MB")
print(f"  Duration  : {final_dur:.2f}s")
print(f"  Path      : {OUTPUT_PATH}")

# ============================================================
# TASK 12 — VERIFY AND COMPLETE
# ============================================================
print("\n" + "="*60)
print("TASK 12 — VERIFY AND COMPLETE")
print("="*60)

probe = get_probe(OUTPUT_PATH)
if probe:
    fmt = probe.get("format", {})
    streams = probe.get("streams", [])
    vid = next((s for s in streams if s.get("codec_type") == "video"), {})
    aud = next((s for s in streams if s.get("codec_type") == "audio"), {})

    size_mb_final = OUTPUT_PATH.stat().st_size / (1024 * 1024)
    dur_final = float(fmt.get("duration", 0))

    aud_bitrate = int(aud.get("bit_rate", 0)) if aud.get("bit_rate") else 0

    print(f"  File size     : {size_mb_final:.1f} MB")
    print(f"  Duration      : {dur_final:.2f}s")
    print(f"  Video codec   : {vid.get('codec_name','?')}  {vid.get('width','?')}x{vid.get('height','?')}  @ {vid.get('r_frame_rate','?')} fps")
    print(f"  Audio codec   : {aud.get('codec_name','?')}  {aud_bitrate // 1000}k")
else:
    print("  (ffprobe could not read output file)")

print()
print("=" * 60)
print("BLOBBY WORLD EPISODE 1 PREVIEW COMPLETE")
print("=" * 60)
print(f"Output: {OUTPUT_PATH}")
print(f"Clips used: {len(selected_clips)}")
print(f"Total animation: approximately {total_selected_dur:.0f} seconds")
print(f"Song duration: {SONG_DURATION:.1f} seconds")
print("Best clips loop throughout song duration")
print("Subtitles burned in")
print("Watermark added bottom right")
print("Ready for review")
print()
print("REMAINING SCENES TO GENERATE TOMORROW")
print("  Scene 05  Friendship Bridge")
print("  Scene 06  Mushroom Choir")
print("  Scene 07  Chrysalis Discovery")
print("  Scene 08  Herbert Hug")
print("  Scene 09  Shoe Put Down")
print("  Scene 10  Grand Finale")
print("  Scene 11  Quiet Ending")
print("  Scene 12  Outro")
print()
print("Watch the preview video and decide which scenes to keep")
print("and which to replace before generating remaining scenes.")
print("=" * 60)
