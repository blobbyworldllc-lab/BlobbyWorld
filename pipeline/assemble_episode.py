"""
Episode assembler — QA-passed Muse shots -> finished episode master.

Replaces the one-off assemble_ep00X scripts. Driven by the episode's
master_script.json and the beats in queue/approved/:

  1. Guard: every beat must be qa_passed (clip_gate.require_qa_passed).
  2. AI-upscale the intro + every shot to the output size (upscale.py,
     Real-ESRGAN; cached), then normalise them to the same size/fps/audio.
  3. Join them in story order.
  4. Audio: the intro jingle at full volume; Muse's own clip sound turned
     down under the episode song (episodes/<ep>/song.wav|mp3|m4a) when there
     is one; gentle fade-out; loudness normalised for YouTube (-14 LUFS).
  5. Cuts on the beat: with a song, each shot's tail is trimmed slightly
     (beat_sync.py) so every change of shot lands on a beat of the song.
     Then punch-ins (punch_in.py): inside the opening window — where every
     measured retention drop sits — gaps between visual changes longer than
     the cap get a beat-snapped 1.15x zoom ramp, and a code gate in the cut
     review fails the master if such a gap survives.
  6. Captions from the script's dialogue, timed to each shot's real length,
     burned in the lower third (playbook style: yellow, black outline).
  7. Cold open: a ~3.5 s teaser of the episode's funniest moment (the
     script's cold_open_scene_id; never the ending) plays before the intro
     jingle, with its voices and captions, then flashes into the intro.
  8. Cut review on the result: dead air, black frames, length, resolution.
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

import beat_sync  # noqa: E402
import episode_review  # noqa: E402
import punch_in  # noqa: E402
import encoding  # noqa: E402
import upscale  # noqa: E402
import voices  # noqa: E402
import clip_gate  # noqa: E402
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
    # Speak every scripted line in the character's fixed voice (voices.py);
    # Muse clips then carry sound effects and ambience only.
    "dialogue_voices": True,
    "voice_volume": 1.0,
    # Trim each shot's end hold (at most this much) so cuts land on the song's beat.
    "beat_sync": True,
    "beat_sync_max_trim_seconds": 0.6,
    # Teaser of the best moment before the intro jingle (hooks in the first seconds).
    "cold_open": False,  # off: its 3 s teaser read as a random clip before the intro (ep007 feedback)
    "cold_open_seconds": 3.5,
    # Redraw Muse's 1080p clips at 4K with Real-ESRGAN (falls back to a sharpened
    # lanczos resize when the engine is not installed).
    "ai_upscale": True,
    "upscaler_path": None,
    # Skip AI upscaling when this laptop's GPU would need longer than this.
    "upscale_max_minutes": 40,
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


def normalise(src: Path, dest: Path, s: dict, duration: float | None = None) -> float:
    """Re-encode one segment to the common format (cut to `duration` if
    given). Returns its duration."""
    w, h, fps = s["work_width"], s["work_height"], s["fps"]
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p")
    args = ["-i", str(src)]
    if not probe(src)["has_audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-map", "0:v", "-map", "1:a",
                 "-shortest"]
    if duration:
        args += ["-t", f"{duration:.3f}"]
    args += ["-vf", vf, "-af", "aresample=48000,aformat=channel_layouts=stereo",
             *encoding.video_args(16, final=False),  # re-encoded again in the master
             "-c:a", "aac", "-b:a", "192k", str(dest)]
    _ff(args)
    return probe(dest)["duration"]


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_captions(scenes: list[dict], spans: list[tuple[float, float]]) -> str:
    """SRT from each scene's dialogue, spread evenly over that shot's span
    (same timing as the spoken lines, see voices.dialogue_cues)."""
    return voices.captions_srt(voices.dialogue_cues(scenes, spans))


# Scenes a teaser may come from when the script names none: the funny trouble,
# never the solution or the ending.
COLD_OPEN_PURPOSES = ("setback", "attempt", "problem", "song")


def cold_open_window(script: dict, spans: list[tuple[float, float]], seconds: float) -> dict | None:
    """Where in the cut the teaser is taken from: `seconds` ending 1 s
    before the chosen shot's end hold. None when no shot fits."""
    scenes = script.get("scenes") or []
    by_id = {int(sc["id"]): (sc, sp) for sc, sp in zip(scenes, spans)}
    chosen = script.get("cold_open_scene_id")
    if chosen not in by_id or by_id[chosen][0].get("purpose") in ("solution", "celebration"):
        chosen = next((int(sc["id"]) for p in COLD_OPEN_PURPOSES for sc in scenes
                       if sc.get("purpose") == p and int(sc["id"]) in by_id), None)
    if chosen is None:
        return None
    a, b = by_id[chosen][1]
    if b - a < seconds + 0.5:
        return None
    end = max(a + seconds, b - 1.0)
    return {"scene_id": chosen, "from": round(end - seconds, 3), "seconds": seconds}


def add_cold_open(main: Path, window: dict, out: Path, work: Path, s: dict) -> float:
    """Teaser cut from the finished mix, then the whole episode. Returns the
    teaser length."""
    v = CONFIG["video"]
    flash = 0.2
    d = window["seconds"]
    enc = [*encoding.video_args(v["crf"]), "-r", str(s["fps"]), "-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
    _ff(["-ss", f"{window['from']:.3f}", "-t", f"{d:.3f}", "-i", str(main.resolve()),
         "-vf", f"fade=t=out:st={d - flash:.3f}:d={flash}:color=white",
         "-af", f"afade=t=in:d=0.05,afade=t=out:st={d - 0.3:.3f}:d=0.3",
         *enc, "cold_open.mp4"], cwd=work)
    (work / "with_cold_open.txt").write_text(f"file 'cold_open.mp4'\nfile '{main.name}'\n",
                                             encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", "with_cold_open.txt", "-c", "copy",
         "-movflags", "+faststart", str(out.resolve())], cwd=work)
    return probe(work / "cold_open.mp4")["duration"]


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
    episode_review.require_passed(episode, clips, ep_dir.parent)  # the cut must make sense, shot after shot

    work = ep_dir / "assembly"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    intro = Path(s["intro"]) if Path(s["intro"]).is_absolute() else ROOT / s["intro"]
    v = CONFIG["video"]
    out_w, out_h = v["width"], v["height"]
    engine = upscale.find_engine(s.get("upscaler_path")) if s["ai_upscale"] else None
    upscale_report = {"engine": None, "fallback": []}
    if engine and out_h > s["work_height"]:
        problem = upscale.self_test(engine)
        if problem:  # e.g. no Vulkan GPU: every shot gets the sharpened resize
            upscale_report["skipped"] = f"{upscale.ENGINE} cannot run here: {problem}"
            engine = None
    if engine and out_h > s["work_height"]:
        todo = [w for w in (upscale.work_left(p, out_h) for p in [intro, *clips] if Path(p).exists()) if w]
        if todo:
            try:
                spf = upscale.seconds_per_frame(engine, todo[0]["width"], todo[0]["height"], todo[0]["scale"])
                minutes = spf * sum(w["frames"] for w in todo) / 60
            except upscale.UpscaleFailed as e:
                minutes, upscale_report["skipped"] = None, str(e)
                engine = None
            if minutes is not None:
                upscale_report["estimated_minutes"] = round(minutes, 1)
                if minutes > s["upscale_max_minutes"]:
                    upscale_report["skipped"] = (f"would take about {minutes:.0f} min on this GPU "
                                                 f"(limit {s['upscale_max_minutes']} min)")
                    engine = None
    if engine and out_h > s["work_height"]:
        # Work at the output size: shots arrive already redrawn at 4K.
        s = {**s, "work_width": out_w, "work_height": out_h}
        upscale_report["engine"] = f"{upscale.ENGINE} {upscale.MODEL}"

    def prepared(src: Path) -> Path:
        if not upscale_report["engine"]:
            return src
        try:
            return upscale.upscale_video(src, out_h, engine)
        except (upscale.UpscaleFailed, subprocess.CalledProcessError) as e:
            upscale_report["fallback"].append(f"{Path(src).name}: {e}")
            return src  # this shot gets the plain resize

    segments, durations = [], []
    if intro.exists():
        d = normalise(prepared(intro), work / "seg_000_intro.mp4", s)
        segments.append("seg_000_intro.mp4")
        intro_dur = d
    else:
        print(f"  no intro at {intro}; starting on shot 1")
        intro_dur = 0.0
    song = find_song(ep_dir)
    targets, beat_report, song_beats = [None] * len(clips), None, []
    if song and s["beat_sync"]:
        try:
            grid = beat_sync.detect_beats(song)
            song_beats = grid["beats"]
            raw = [probe(c)["duration"] for c in clips]
            cuts, per_cut = beat_sync.snap_cuts(
                raw, intro_dur, grid["beats"], grid["downbeats"],
                max_trim=s["beat_sync_max_trim_seconds"],
                min_len=(CONFIG.get("muse") or {}).get("clip_seconds_min", 8))
            targets = [c if c < r else None for c, r in zip(cuts, raw)]
            beat_report = {"tempo": grid["tempo"], "cuts": per_cut,
                           "on_beat": sum(1 for c in per_cut if c["on"])}
        except beat_sync.BeatSyncFailed as e:
            beat_report = {"skipped": str(e)}  # cuts stay where Muse ended them
    for i, clip in enumerate(clips, 1):
        name = f"seg_{i:03d}.mp4"
        durations.append(normalise(prepared(clip), work / name, s, targets[i - 1]))
        segments.append(name)

    spans, t = [], intro_dur
    for d in durations:
        spans.append((t, t + d))
        t += d

    # Punch-ins: break long gaps between visual changes in the opening window
    # (punch_in.py; every measured retention drop sits in the first ~25 s).
    pi = punch_in.settings(CONFIG)
    punch_events = []
    if pi["enabled"] and spans:
        punch_events = punch_in.plan_events(spans, [b + intro_dur for b in song_beats], pi)
        for shot in sorted({e["shot"] for e in punch_events}):
            evs = [e for e in punch_events if e["shot"] == shot]
            src, punched = work / f"seg_{shot:03d}.mp4", f"seg_{shot:03d}_punch.mp4"
            punch_in.apply_events(src, work / punched, evs, pi,
                                  s["work_width"], s["work_height"], s["fps"])
            segments[segments.index(f"seg_{shot:03d}.mp4")] = punched
    punch_report = {"enabled": pi["enabled"], "window_seconds": pi["window_seconds"],
                    "max_gap_seconds": pi["max_gap_seconds"], "events": punch_events}
    (ep_dir / "punchin_report.json").write_text(json.dumps(punch_report, indent=2),
                                                encoding="utf-8")

    (work / "concat.txt").write_text("".join(f"file '{n}'\n" for n in segments), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "joined.mp4"], cwd=work)
    total = probe(work / "joined.mp4")["duration"]

    # Scale first so captions are drawn sharp at the output size.
    vf = [f"scale={out_w}:{out_h}:flags=lanczos"]
    if s["work_height"] < out_h:
        vf.append("unsharp=5:5:0.5:5:5:0.0")  # no AI upscaler: a light sharpen after resizing
    if s["captions"]:
        srt = build_captions(script["scenes"], spans)
        if srt.strip():
            (work / "captions.srt").write_text(srt, encoding="utf-8")
            vf.append(f"subtitles=captions.srt:force_style='{s['caption_style']}'")
    fade = s["fade_out_seconds"]
    vf.append(f"fade=t=out:st={max(total - fade, 0):.3f}:d={fade}")

    voice_report = None
    dialogue = None
    if s["dialogue_voices"]:
        cues = voices.dialogue_cues(script["scenes"], spans)
        if cues:
            dialogue = work / "dialogue.wav"
            try:
                voice_report = voices.build_dialogue_track(cues, total, dialogue)
            except voices.VoiceFailed as e:
                raise CutReviewFailed(f"Dialogue voices could not be made: {e}")

    tail = f"afade=t=out:st={max(total - fade, 0):.3f}:d={fade},loudnorm=I={s['loudness_lufs']}:TP=-1.5:LRA=11"
    args, parts, mixed = ["-i", "joined.mp4"], [], []
    if song or dialogue:
        # Intro jingle at full volume; Muse's clip sound (effects) lower after it.
        clip_vol = s["clip_audio_volume_under_song"]
        parts.append(f"[0:a]volume='if(lt(t,{intro_dur:.3f}),1,{clip_vol})':eval=frame[clipa]")
    else:
        parts.append("[0:a]anull[clipa]")
    mixed.append("[clipa]")
    n = 1
    if dialogue:
        args += ["-i", dialogue.name]
        parts.append(f"[{n}:a]volume={s['voice_volume']},asplit[dkey][dmix]")
        d_in, n = n, n + 1
    if song:
        args += ["-i", str(song.resolve())]
        delay = int(intro_dur * 1000)
        parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={delay}|{delay},"
                     f"volume={s['song_volume']},apad[songa]")
        if dialogue:  # the song dips under every spoken line
            parts.append("[songa][dkey]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[songd]")
            mixed.append("[songd]")
        else:
            mixed.append("[songa]")
        n += 1
    elif dialogue:
        parts.append("[dkey]anullsink")
    if dialogue:
        mixed.append("[dmix]")
    if len(mixed) > 1:
        parts.append(f"{''.join(mixed)}amix=inputs={len(mixed)}:duration=first:normalize=0,{tail}[a]")
    else:
        parts.append(f"[clipa]{tail}[a]")
    parts.append(f"[0:v]{','.join(vf)}[v]")
    fc = ";".join(parts)
    out = ep_dir / f"{episode}_final.mp4"
    main_cut = work / "main.mp4"
    args += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]",
             *encoding.video_args(v["crf"]),
             "-r", str(s["fps"]), "-c:a", "aac", "-b:a", "320k", "-ar", "48000",
             "-movflags", "+faststart", str(main_cut.resolve())]
    _ff(args, cwd=work)

    # Gap gate on the main body (the cold open only adds changes at the front):
    # pure arithmetic on the assembler's own cut list, fails the cut loudly.
    gap_probs = punch_in.gap_problems(spans, punch_events, pi)

    window = cold_open_window(script, spans, s["cold_open_seconds"]) if s["cold_open"] else None
    cold = 0.0
    if window:
        cold = add_cold_open(main_cut, window, out, work, s)
        window["seconds"] = round(cold, 3)
        spans = [(a + cold, b + cold) for a, b in spans]  # everything after the teaser moves
    else:
        shutil.move(str(main_cut), str(out))

    review = cut_review(out, total + cold, s, out_w, out_h)
    review["problems"].extend(gap_probs)
    review["verdict"] = "fail" if review["problems"] else "pass"
    review.update(song=str(song) if song else None, shots=len(clips), intro_seconds=intro_dur,
                  punch_in=punch_report,
                  cold_open=window, voices=voice_report, beat_sync=beat_report,
                  upscale=upscale_report,
                  video=str(out), spans=[[round(a, 3), round(b, 3)] for a, b in spans],
                  scene_ids=[int(sc["id"]) for sc in script["scenes"]],
                  captions=str(work / "captions.srt") if (work / "captions.srt").exists() else None)
    (ep_dir / "cut_review.json").write_text(json.dumps(review, indent=2), encoding="utf-8")
    if review["verdict"] != "pass":
        raise CutReviewFailed(f"Cut review FAILED for {out.name}:\n  - " + "\n  - ".join(review["problems"]))
    print(f"Episode master: {out} ({review['duration']:.1f}s, {len(clips)} shots, "
          f"{'with song' if song else 'no song file'})")
    return out


def readiness(episode: str, approved_dir: Path | None = None, episodes_dir: Path | None = None) -> dict:
    """What stands between this episode and a master, without touching a clip:
    each shot's state, and whether the song, intro and ffmpeg are there."""
    s = settings()
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    shots, waiting = [], []
    for sc in script["scenes"]:
        beat_id = f"{episode}_beat_{int(sc['id']):02d}"
        f = approved_dir / f"{beat_id}.json"
        rec = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}
        video = rec.get("video_file")
        judge = clip_gate.judge_problem(rec) if rec.get("status") == "qa_passed" else None
        ready = rec.get("status") == "qa_passed" and not judge and bool(video) and Path(video).exists()
        if not ready:
            why = ("no record" if not rec else f"status {rec.get('status')!r}" if rec.get("status") != "qa_passed"
                   else judge or "clip file not on this machine")
            waiting.append(f"{beat_id}: {why}")
        shots.append({"beat": beat_id, "ready": ready})
    intro = Path(s["intro"]) if Path(s["intro"]).is_absolute() else ROOT / s["intro"]
    missing = list(waiting)
    if not find_song(ep_dir):
        missing.append("no song file (episodes/%s/song.m4a)" % episode)
    if not shutil.which("ffmpeg"):
        missing.append("ffmpeg is not installed")
    if not waiting:
        try:
            episode_review.require_passed(episode, [Path(json.loads((approved_dir / f"{x['beat']}.json")
                                                                   .read_text(encoding="utf-8-sig"))["video_file"])
                                                    for x in shots], ep_dir.parent)
        except episode_review.EpisodeReviewBlocked as e:
            missing.append(str(e))
    return {"shots": shots, "ready_count": sum(x["ready"] for x in shots), "total": len(shots),
            "intro": intro.exists(), "missing": missing, "ready": not missing}


def wait_until_ready(episode: str, poll_seconds: float = 30, timeout_minutes: float = 240,
                     sleep=None, **kw) -> dict:
    """Block until every shot is qa_passed (the laptop agent finishes the last
    clip), printing progress only when it changes."""
    import time
    sleep = sleep or time.sleep
    deadline, last = time.monotonic() + timeout_minutes * 60, None
    while True:
        r = readiness(episode, **kw)
        if r["ready"]:
            return r
        if r["ready_count"] != last:
            print(f"  {r['ready_count']}/{r['total']} shots ready; waiting for: {'; '.join(r['missing'][:3])}")
            last = r["ready_count"]
        if time.monotonic() > deadline:
            raise TimeoutError("still waiting: " + "; ".join(r["missing"]))
        sleep(poll_seconds)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--check", action="store_true", help="say what is missing and exit")
    ap.add_argument("--when-ready", action="store_true",
                    help="wait for the last clip, then assemble (leave it running)")
    args = ap.parse_args()
    if args.check:
        r = readiness(args.episode)
        print(f"{r['ready_count']}/{r['total']} shots ready; intro {'ok' if r['intro'] else 'MISSING'}")
        for m in r["missing"]:
            print(f"  - {m}")
        sys.exit(0 if r["ready"] else 1)
    if args.when_ready:
        wait_until_ready(args.episode)
    encoding.lower_priority()
    try:
        assemble(args.episode)
    except CutReviewFailed as e:
        print(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
