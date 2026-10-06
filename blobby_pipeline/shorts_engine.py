"""
shorts_engine.py — 1M+ Views YouTube Shorts Video Producer
Builds high-velocity 9:16 vertical shorts (1080x1920) with fast 2.5s cuts,
kinetic punch zooms, glowing particle overlays, and animated karaoke captions.
"""

import os
import re
import sys
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

def render_vertical_shot(visual_path: str, duration: float, shot_idx: int, output_path: str):
    """
    Renders visual asset into 1080x1920 (9:16 vertical).
    If visual_path is a video (.mp4), extracts real 3D animated character motion cropped to 9:16.
    If visual_path is an image (.png/.jpg), applies dynamic kinetic punch zoom and motion.
    """
    total_frames = int(duration * 25)
    visual_str = str(visual_path).lower()

    if visual_str.endswith(".mp4"):
        # Real 3D Animated Video: Center-crop to 9:16, 25fps, ultrafast encoding
        cmd = [
            "ffmpeg", "-y", "-threads", "2",
            "-i", visual_path,
            "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=25",
            "-t", str(duration),
            "-an",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            output_path
        ]
        subprocess.run(cmd, check=True)
        return

    # Dynamic zoom expressions alternating by shot for static images
    if shot_idx % 3 == 0:
        zoom_expr = f"min(zoom+0.0025,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)"
    elif shot_idx % 3 == 1:
        zoom_expr = f"max(1.22-0.0022*on,1.0)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)"
    else:
        zoom_expr = f"1.15':x='(iw-iw/zoom)*((1+sin(on/20))/2)':y='ih/2-(ih/zoom/2)"

    cmd = [
        "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", visual_path,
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

def srt_to_vertical_ass(srt_path: str, ass_path: str, width: int = 1080, height: int = 1920) -> str:
    """Converts an SRT to ASS and pins PlayRes to the real frame size so style pixels are true pixels."""
    subprocess.run(["ffmpeg", "-y", "-i", srt_path, ass_path], check=True, capture_output=True)
    text = Path(ass_path).read_text(encoding="utf-8")
    text = re.sub(r"(?m)^PlayResX:.*$", f"PlayResX: {width}", text)
    text = re.sub(r"(?m)^PlayResY:.*$", f"PlayResY: {height}", text)
    Path(ass_path).write_text(text, encoding="utf-8")
    return ass_path

def ensure_snappy_hook(hook_path: str, master_path: str, duration: float = 1.2) -> bool:
    """
    Builds the short brand hook from the full vertical intro if it is missing.
    Re-encodes (no stream copy) so the cut lands on exactly `duration` seconds with clean start frames.
    Returns True when hook_path exists afterwards.
    """
    if os.path.exists(hook_path):
        return True
    if not os.path.exists(master_path):
        return False
    subprocess.run([
        "ffmpeg", "-y", "-i", master_path, "-t", f"{duration}",
        "-c:v", "libx264", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        hook_path
    ], check=True, capture_output=True)
    return os.path.exists(hook_path)

def assemble_vertical_short(shot_clips: list, voice_path: str, bgm_path: str, lyrics: str, output_mp4: str, intro_path: str = None):
    """
    Concatenates vertical shots, mixes bouncy kids BGM + narration,
    applies animated bold karaoke typography, and prepends the trademark intro.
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
    srt_file = str(work_dir / "shorts_subtitles.srt")
    total_duration = len(shot_clips) * 2.5
    generate_karaoke_subtitles(lyrics, total_duration, srt_file)

    body_subbed = str(work_dir / "vertical_body_subbed.mp4")
    # SRT is converted to ASS with an explicit 1080x1920 script resolution. Left as SRT, libass
    # lays styles out on a 384x288 canvas, so MarginV/FontSize would be scaled wildly off.
    ass_file = srt_to_vertical_ass(srt_file, str(work_dir / "shorts_subtitles.ass"))
    safe_ass = Path(ass_file).resolve().as_posix().replace(":", "\\:")
    # Lower-third karaoke text: bright yellow (&H003CFFFF), black stroke (BorderStyle=1),
    # MarginV=420px keeps it clear of the Shorts UI (bottom ~20%) and off the characters' faces.
    sub_style = "FontSize=64,Bold=1,PrimaryColour=&H003CFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=5,Shadow=3,Alignment=2,MarginV=420"

    cmd_sub = [
        "ffmpeg", "-y", "-threads", "2",
        "-i", body_audio,
        "-vf", f"subtitles='{safe_ass}':force_style='{sub_style}'",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        body_subbed
    ]
    try:
        subprocess.run(cmd_sub, check=True)
    except Exception:
        # Fallback if subtitles filter has fontconfig issue
        print("[*] Subtitles filter notice: continuing without burned captions.")
        import shutil
        shutil.copyfile(body_audio, body_subbed)

    # Prepend Trademark Snappy Intro Hook with Universal Anti-Abrupt Ingress & Acrossfade
    if intro_path and os.path.exists(intro_path):
        print(f"[*] Prepending trademark 3D intro hook with smooth audio ingress: {intro_path}")
        # Universal Anti-Abrupt Hook Formula:
        # 1. 0.25s audio acrossfade between snappy hook and body audio
        # 2. 0.25s afade=t=in micro fade-in on body audio to eliminate audio slams
        # 3. 0.6s gentle audio/video fade-out at the short tail for smooth looping
        # 4. Strict 1080x1920 (9:16) vertical scaling and setsar=1
        filter_complex = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30[v0];"
            "[1:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30,"
            f"fade=t=out:st={max(0.0, total_duration - 0.6):.2f}:d=0.6[v1];"
            "[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"afade=t=in:st=0:d=0.25,afade=t=out:st={max(0.0, total_duration - 0.6):.2f}:d=0.6[a1];"
            "[v0][v1]concat=n=2:v=1:a=0[v];"
            "[a0][a1]acrossfade=d=0.25:c1=tri:c2=tri[a]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", intro_path, "-i", body_subbed,
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "320k",
            "-movflags", "+faststart",
            output_mp4
        ], check=True)
    else:
        # Apply gentle tail fade out if standalone short
        filter_complex = (
            f"[0:v]fade=t=out:st={max(0.0, total_duration - 0.6):.2f}:d=0.6[v];"
            f"[0:a]afade=t=in:st=0:d=0.25,afade=t=out:st={max(0.0, total_duration - 0.6):.2f}:d=0.6[a]"
        )
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", body_subbed,
            "-filter_complex", filter_complex,
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "320k",
            "-movflags", "+faststart",
            output_mp4
        ], check=True)

    print(f"🎬 1M+ Views Vertical YouTube Short Assembled -> {output_mp4} ({os.path.getsize(output_mp4)} bytes)")
    return output_mp4
