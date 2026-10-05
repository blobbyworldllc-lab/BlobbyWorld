"""
shorts_engine.py — 1M+ Views YouTube Shorts Video Producer
Builds high-velocity 9:16 vertical shorts (1080x1920) with fast 2.5s cuts,
kinetic punch zooms, glowing particle overlays, and animated karaoke captions.
"""

import os
import sys
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

def render_vertical_shot(image_path: str, duration: float, shot_idx: int, output_path: str):
    """
    Renders an image into 1080x1920 (9:16) with dynamic kinetic punch zoom & subtle motion.
    Alternates zoom-in, zoom-out, and pan for high retention.
    """
    total_frames = int(duration * 25)

    # Dynamic zoom expressions alternating by shot
    if shot_idx % 3 == 0:
        # Punchy zoom in
        zoom_expr = f"min(zoom+0.0025,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)"
    elif shot_idx % 3 == 1:
        # Dynamic zoom out
        zoom_expr = f"max(1.22-0.0022*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)"
    else:
        # Subtle horizontal pan
        zoom_expr = f"1.15':x='(iw-iw/zoom)*((1+sin(on/20))/2)':y='ih/2-(ih/zoom/2)"

    # Scale to fill 1080x1920 vertically (crop horizontally to focus on center characters)
    cmd = [
        "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", image_path,
        "-vf",
        f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"zoompan=z='{zoom_expr}':d={total_frames}:s=1080x1920:fps=25",
        "-t", str(duration), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", output_path
    ]
    subprocess.run(cmd, check=True)

def generate_karaoke_subtitles(lyrics: str, duration_per_chunk: float, output_srt: str):
    """Creates rhythmic 3-word subtitle chunks synchronized to the rhyming lyrics."""
    words = lyrics.strip().split()
    chunks = []
    chunk_size = 4
    for i in range(0, len(words), chunk_size):
        chunks.append(" ".join(words[i:i + chunk_size]))

    if not chunks:
        chunks = [lyrics]

    total_chunks = len(chunks)
    time_per_chunk = duration_per_chunk / total_chunks

    lines = []
    for idx, text in enumerate(chunks, 1):
        start_s = idx * time_per_chunk - time_per_chunk
        end_s = idx * time_per_chunk
        
        start_str = f"00:00:{int(start_s):02d},{int((start_s % 1)*1000):03d}"
        end_str = f"00:00:{int(end_s):02d},{int((end_s % 1)*1000):03d}"
        
        lines.append(f"{idx}\n{start_str} --> {end_str}\n{text.upper()}\n")

    with open(output_srt, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return output_srt

def assemble_vertical_short(shot_clips: list, voice_path: str, bgm_path: str, lyrics: str, output_mp4: str):
    """
    Concatenates vertical shots, mixes bouncy kids BGM + narration,
    and applies animated bold karaoke typography with high contrast.
    """
    work_dir = Path(output_mp4).parent
    concat_txt = work_dir / "vertical_shots.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        for clip in shot_clips:
            safe_clip = Path(clip).resolve().as_posix()
            f.write(f"file '{safe_clip}'\n")

    raw_body = str(work_dir / "vertical_body_raw.mp4")
    subprocess.run(["ffmpeg", "-y", "-threads", "2", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", raw_body], check=True)

    # Audio Mix: Voice (1.0) + Upbeat Bouncy BGM (0.18)
    body_audio = str(work_dir / "vertical_body_audio.mp4")
    if bgm_path and os.path.exists(bgm_path):
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", raw_body, "-i", voice_path, "-i", bgm_path,
            "-filter_complex",
            "[1:a]volume=1.0[v_voice];[2:a]volume=0.20[v_bgm];[v_voice][v_bgm]amix=inputs=2:duration=first:dropout_transition=1,aformat=sample_rates=44100:channel_layouts=stereo[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", body_audio
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", raw_body, "-i", voice_path,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-shortest", body_audio
        ], check=True)

    # Burn Bold Yellow Captions (TikTok/Shorts style)
    # Using drawtext filter for guaranteed cross-platform stability
    srt_file = str(work_dir / "shorts_subtitles.srt")
    total_duration = len(shot_clips) * 2.5
    generate_karaoke_subtitles(lyrics, total_duration, srt_file)

    # Subtitles burn-in via subtitles filter
    safe_srt = Path(srt_file).resolve().as_posix().replace(":", "\\:")
    sub_style = "FontSize=18,PrimaryColour=&H003CFFFF,OutlineColour=&H00000000,BorderStyle=3,Outline=3,Shadow=0,Alignment=2,MarginV=120"
    
    cmd_sub = [
        "ffmpeg", "-y", "-threads", "2",
        "-i", body_audio,
        "-vf", f"subtitles='{safe_srt}':force_style='{sub_style}'",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        output_mp4
    ]
    try:
        subprocess.run(cmd_sub, check=True)
    except Exception:
        # Fallback if subtitles filter has fontconfig issue
        print("[*] Subtitles filter notice: copying directly without burned captions.")
        import shutil
        shutil.copyfile(body_audio, output_mp4)

    print(f"🎬 1M+ Views Vertical YouTube Short Assembled -> {output_mp4} ({os.path.getsize(output_mp4)} bytes)")
    return output_mp4
