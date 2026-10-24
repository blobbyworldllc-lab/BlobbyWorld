"""
Episode assembler — QA-passed Muse shots -> finished episode master.

Replaces the one-off assemble_ep00X scripts. Driven by the episode's
master_script.json and the beats in queue/approved/:

  1. Guard: every beat must be qa_passed (clip_gate.require_qa_passed).
  2. Normalise the intro + every shot to the same size/fps/audio format.
  3. Join them in story order.
  4. Audio: the intro jingle at full volume; Muse's own clip sound turned
     down under the episode song (episodes/<ep>/song.wav|mp3|m4a) when there
     is one; gentle fade-out; loudness normalised for YouTube (-14 LUFS).
  5. Captions from the script's dialogue, timed to each shot's real length,
     burned in the lower third (playbook style: yellow, black outline).
  6. Cut review on the result: dead air, black frames, length, resolution.
     A failing cut review fails the stage; the report lists every problem.

Usage:
  python pipeline/assemble_episode.py --episode ep007
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from clip_gate import require_qa_passed  # noqa: E402
from paths import EPISODES, QUEUE_APPROVED, ROOT  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))

DEFAULTS = {
    "intro": "blobby_pipeline/assets/intro_master.mp4",
    "work_width": 1920, "work_height": 1080, "fps": 30,
    "clip_audio_volume_under_song": 0.35,
    "song_volume": 1.0,
    "fade_out_seconds": 0.6,
    "loudness_lufs": -14,
    "captions": True,
    "caption_style": ("FontName=Arial,FontSize=20,Bold=1,PrimaryColour=&H003CFFFF,"
                      "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
                      "Alignment=2,MarginV=28"),
    "max_silence_seconds": 1.0,
    "silence_db": -45,
    "black_min_seconds": 0.5,
}
SONG_NAMES = ("song.wav", "song.mp3", "song.m4a", "song.aac")


class CutReviewFailed(Exception):
    pass


def settings() -> dict:
    return {**DEFAULTS, **(CONFIG.get("assembly") or {})}


def _ff(args: list, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], cwd=cwd,
                          capture_output=True, text=True, check=True)


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,width,height,avg_frame_rate:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    data = json.loads(out.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    num, _, den = (video.get("avg_frame_rate") or "0/1").partition("/")
    return {"duration": float(data["format"]["duration"]),
            "width": int(video.get("width") or 0), "height": int(video.get("height") or 0),
            "fps": float(num) / float(den or 1) if float(den or 1) else 0.0,
            "has_audio": any(s["codec_type"] == "audio" for s in data["streams"])}


def normalise(src: Path, dest: Path, s: dict) -> float:
    """Re-encode one segment to the common format. Returns its duration."""
    w, h, fps = s["work_width"], s["work_height"], s["fps"]
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")
    args = ["-i", str(src)]
    if not probe(src)["has_audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a",
                 "-shortest"]
    args += ["-vf", vf, "-af", "aresample=48000,aformat=channel_layouts=stereo",
             "-c:v", "libx264", "-crf", "18", "-preset", "medium",
             "-c:a", "aac", "-b:a", "192k", str(dest)]
    _ff(args)
    return probe(dest)["duration"]


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_captions(scenes: list[dict], spans: list[tuple[float, float]]) -> str:
    """SRT from each scene's dialogue, spread evenly over that shot's span."""
    cues, n = [], 0
    for scene, (start, end) in zip(scenes, spans):
        lines = [d["line"].strip() for d in scene.get("dialogue") or [] if d.get("line", "").strip()]
        if not lines:
            continue
        step = (end - start) / len(lines)
        for i, line in enumerate(lines):
            a, b = start + i * step + 0.15, start + (i + 1) * step - 0.15
            text = "\n".join(textwrap.wrap(line, 38)[:2])
            n += 1
            cues.append(f"{n}\n{_ts(a)} --> {_ts(b)}\n{text}\n")
    return "\n".join(cues)


def find_song(ep_dir: Path) -> Path | None:
    return next((ep_dir / n for n in SONG_NAMES if (ep_dir / n).exists()), None)


def cut_review(video: Path, expected_duration: float, s: dict, out_w: int, out_h: int) -> dict:
    """Checks on the finished cut. Problems inside the final fade are ignored."""
    info = probe(video)
    problems = []
    if abs(info["duration"] - expected_duration) > 0.6:
        problems.append(f"length {info['duration']:.1f}s, expected {expected_duration:.1f}s")
    if (info["width"], info["height"]) != (out_w, out_h):
        problems.append(f"resolution {info['width']}x{info['height']}, expected {out_w}x{out_h}")
    tail = info["duration"] - s["fade_out_seconds"] - 0.5

    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af",
                          f"silencedetect=noise={s['silence_db']}dB:d={s['max_silence_seconds']}",
                          "-vf", f"blackdetect=d={s['black_min_seconds']}:pix_th=0.10",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    for m in re.finditer(r"silence_start: ([\d.]+)", log):
        t = float(m.group(1))
        if t < tail:
            problems.append(f"dead air: more than {s['max_silence_seconds']:.0f}s of silence at {t:.1f}s")
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        a, b = float(m.group(1)), float(m.group(2))
        if a < tail:
            problems.append(f"black screen {a:.1f}s-{b:.1f}s")
    return {"verdict": "fail" if problems else "pass", "problems": problems,
            "duration": info["duration"], "width": info["width"], "height": info["height"]}


def assemble(episode: str, approved_dir: Path | None = None, episodes_dir: Path | None = None) -> Path:
    s = settings()
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    beat_ids = [f"{episode}_beat_{int(sc['id']):02d}" for sc in script["scenes"]]
    clips = require_qa_passed(beat_ids, approved_dir)  # raises before any work

    work = ep_dir / "assembly"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    intro = Path(s["intro"]) if Path(s["intro"]).is_absolute() else ROOT / s["intro"]
    segments, durations = [], []
    if intro.exists():
        d = normalise(intro, work / "seg_000_intro.mp4", s)
        segments.append("seg_000_intro.mp4")
        intro_dur = d
    else:
        print(f"  no intro at {intro}; starting on shot 1")
        intro_dur = 0.0
    for i, clip in enumerate(clips, 1):
        name = f"seg_{i:03d}.mp4"
        durations.append(normalise(clip, work / name, s))
        segments.append(name)

    (work / "concat.txt").write_text("".join(f"file '{n}'\n" for n in segments), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "joined.mp4"], cwd=work)
    total = probe(work / "joined.mp4")["duration"]

    spans, t = [], intro_dur
    for d in durations:
        spans.append((t, t + d))
        t += d

    vf = []
    if s["captions"]:
        srt = build_captions(script["scenes"], spans)
        if srt.strip():
            (work / "captions.srt").write_text(srt, encoding="utf-8")
            vf.append(f"subtitles=captions.srt:force_style='{s['caption_style']}'")
    fade = s["fade_out_seconds"]
    vf.append(f"fade=t=out:st={max(total - fade, 0):.3f}:d={fade}")
    v = CONFIG["video"]
    out_w, out_h = v["width"], v["height"]
    vf.append(f"scale={out_w}:{out_h}:flags=lanczos")

    song = find_song(ep_dir)
    tail = f"afade=t=out:st={max(total - fade, 0):.3f}:d={fade},loudnorm=I={s['loudness_lufs']}:TP=-1.5:LRA=11"
    args = ["-i", "joined.mp4"]
    if song:
        args += ["-i", str(song.resolve())]
        delay = int(intro_dur * 1000)
        clip_vol = s["clip_audio_volume_under_song"]
        fc = (f"[0:a]volume='if(lt(t,{intro_dur:.3f}),1,{clip_vol})':eval=frame[clipa];"
              f"[1:a]aresample=48000,aformat=channel_layouts=stereo,adelay={delay}|{delay},"
              f"volume={s['song_volume']},apad[songa];"
              f"[clipa][songa]amix=inputs=2:duration=first:normalize=0,{tail}[a];"
              f"[0:v]{','.join(vf)}[v]")
    else:
        fc = f"[0:a]{tail}[a];[0:v]{','.join(vf)}[v]"
    out = ep_dir / f"{episode}_final.mp4"
    args += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]",
             "-c:v", v["codec"], "-crf", str(v["crf"]), "-preset", "medium", "-pix_fmt", "yuv420p",
             "-r", str(s["fps"]), "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
             "-movflags", "+faststart", str(out.resolve())]
    _ff(args, cwd=work)

    review = cut_review(out, total, s, out_w, out_h)
    review.update(song=str(song) if song else None, shots=len(clips), intro_seconds=intro_dur,
                  video=str(out), spans=[[round(a, 3), round(b, 3)] for a, b in spans],
                  scene_ids=[int(sc["id"]) for sc in script["scenes"]],
                  captions=str(work / "captions.srt") if (work / "captions.srt").exists() else None)
    (ep_dir / "cut_review.json").write_text(json.dumps(review, indent=2), encoding="utf-8")
    if review["verdict"] != "pass":
        raise CutReviewFailed(f"Cut review FAILED for {out.name}:\n  - " + "\n  - ".join(review["problems"]))
    print(f"Episode master: {out} ({review['duration']:.1f}s, {len(clips)} shots, "
          f"{'with song' if song else 'no song file'})")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    try:
        assemble(args.episode)
    except CutReviewFailed as e:
        print(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
