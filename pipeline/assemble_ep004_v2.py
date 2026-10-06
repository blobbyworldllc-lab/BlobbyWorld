"""
Episode 4 ("Rescue Team Go! / Yellow Helmet On") Master Assembly Engine v2.

Master Multi-Cut Pixar-Grade Pacing:
- Zero boring walls or static 5s pauses.
- 1:1 Lyric Synchronization (steering left/right, bubble hose, drone scout, freeze).
- ZERO character duplication: cleanly cuts Shot D before the 16s duplicate glitch.
- Calming, toddler-safe 0.35s soft cross-dissolves between distinct scenes.
- 100% Character & Vehicle Continuity (mint ambulance, red fire truck, yellow siren helmet).

Timeline Map (Song starts at 5.04s after trademark channel intro):
  01. 0:00 - 0:05.04   channel_intro.mp4 (+ intro_audio.wav)
  02. 0:05 - 0:15      Scene 1.mp4 (Viv & Zoombot roll call)
  03. 0:15 - 0:25      Shot A.mp4 (0s-10s) Steer left & steer right
  04. 0:25 - 0:35      Shot A.mp4 (10s-20s) Water hose bubble helmet gag
  05. 0:35 - 0:55      Scene 9.mp4 (0s-20s) Siren spin chorus dance
  06. 0:55 - 1:05      Shot B.mp4 (0s-10s) Flying drone Zoombot & teddy boing
  07. 1:05 - 1:15      Shot B.mp4 (10s-20s) Holographic star scanner portal
  08. 1:15 - 1:20      insert_bandage_closeup.mp4 (0s-4s) Bandage sticker
  09. 1:20 - 1:35      Shot C.mp4 (0s-15s) Tandem rescue convoy & trampoline hop
  10. 1:35 - 1:47      Shot D.mp4 (0s-12s) Goofy Freeze Challenge (statues)
  11. 1:47 - 1:52      Shot D.mp4 (12s-15.5s) Explosive unfreeze dance (before glitch)
  12. 1:52 - 2:00      Shot E.mp4 (0s-7.5s) Holographic gold star badge ceremony
  13. 2:00 - 2:20      Shot E.mp4 (11s-20s) Grand family marshmallow hug & wave
  14. 2:20 - 2:25.8    Gentle outro fade to black
"""

import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
ROOT = BASE.parent
EP = BASE / "episodes" / "ep004"
CLIPS = EP / "reference_assets" / "video_clips"
WORK = EP / "assembly_v2"
FINAL = EP / "BlobbyWorld_Episode4_v2.mp4"

INTRO_VIDEO = ROOT / "branding" / "channel_intro.mp4"
INTRO_AUDIO = ROOT / "blobby_pipeline" / "assets" / "intro_audio.wav"
SONG = ROOT / "output" / "Epsidoe 4" / "Yellow_Helmet_On.mp3"

W, H, FPS = 1920, 1080, 30
XFADE = 0.35         # Subtle, calm toddler-safe cross-dissolve
INTRO_XFADE = 0.5    # Trademark intro dissolve
END_FADE = 2.0       # Gentle final fade to black

PLAN = [
    # (name, source, start_sec, duration_sec, join_type)
    ("01_rollcall",          "Scene 1.mp4",                 0.0,  10.0, "fade"),
    ("02_steer_left_right",  "Shot A.mp4",                  0.0,  10.0, "fade"),
    ("03_bubble_helmet_gag", "Shot A.mp4",                  10.0, 10.0, "cut"),
    ("04_chorus_dance",      "Scene 9.mp4",                 0.0,  20.0, "fade"),
    ("05_drone_stunt",       "Shot B.mp4",                  0.0,  10.0, "fade"),
    ("06_portal_scan",       "Shot B.mp4",                  10.0, 10.0, "cut"),
    ("07_bandage_sticker",   "insert_bandage_closeup.mp4",  0.0,  4.0,  "fade"),
    ("08_tandem_convoy",     "Shot C.mp4",                  0.0,  15.0, "fade"),
    ("09_freeze_statue",     "Shot D.mp4",                  0.0,  12.0, "fade"),
    ("10_unfreeze_victory",  "Shot D.mp4",                  12.0, 3.5,  "cut"),
    ("11_badge_award",       "Shot E.mp4",                  0.0,  7.5,  "fade"),
    ("12_family_hug_wave",   "Shot E.mp4",                  11.5, 8.5,  "fade"),
]


def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)


def probe(path, entry):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", entry, "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return out


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def fit_filter(src):
    """Normalize resolution to 1920x1080 without stretching."""
    w, h = (int(v) for v in probe(src, "stream=width,height").split(",")[:2])
    if abs((w / h) - (W / H)) < 0.03:
        return (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={W}:{H},setsar=1,fps={FPS},settb=AVTB")
    return (f"split[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
            f"boxblur=30:2,eq=brightness=-0.03[bgb];"
            f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={FPS},settb=AVTB")


def render_segments():
    WORK.mkdir(parents=True, exist_ok=True)
    segs = []

    # 00: Intro normalized
    intro = WORK / "00_intro.mp4"
    ff(["-i", str(INTRO_VIDEO), "-vf", fit_filter(INTRO_VIDEO), "-an",
        "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", str(intro)])
    segs.append((intro, "start"))
    print(f"seg: {intro.name} {duration(intro):.2f}s")

    for name, src_name, start, dur, join in PLAN:
        src = CLIPS / src_name
        if not src.exists():
            sys.exit(f"Missing clip: {src}")
        out = WORK / f"{name}.mp4"
        args = ["-ss", str(start), "-i", str(src)]
        if dur:
            args += ["-t", str(dur)]
        args += ["-filter_complex", f"[0:v]{fit_filter(src)}[v]", "-map", "[v]", "-an",
                 "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", str(out)]
        ff(args)
        segs.append((out, join))
        print(f"seg: {out.name} {duration(out):.2f}s ({join})")
    return segs


def build_soundtrack():
    out = WORK / "full_soundtrack.wav"
    ff(["-i", str(INTRO_AUDIO), "-i", str(SONG),
        "-filter_complex",
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a0];"
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo[a1];"
        f"[a0][a1]acrossfade=d={INTRO_XFADE}:c1=tri:c2=tri[a]",
        "-map", "[a]", str(out)])
    return out, duration(out)


def assemble(segs, audio_len):
    inputs, chains = [], []
    for p, _ in segs:
        inputs += ["-i", str(p)]
    durs = [duration(p) for p, _ in segs]

    for i in range(len(segs)):
        chains.append(f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS[v{i}]")

    cur, cur_len = "[v0]", durs[0]
    for i in range(1, len(segs)):
        join = segs[i][1]
        label = f"[j{i}]"
        nxt = f"[v{i}]"
        if join == "cut":
            chains.append(f"{cur}{nxt}concat=n=2:v=1:a=0{label}")
            cur_len += durs[i]
        else:
            d = INTRO_XFADE if i == 1 else XFADE
            off = cur_len - d
            chains.append(f"{cur}{nxt}xfade=transition=fade:duration={d}:offset={off:.3f}{label}")
            cur_len = off + durs[i]
        cur = label

    hold = max(0.0, audio_len - cur_len) + 0.1
    total = cur_len + hold
    chains.append(f"{cur}tpad=stop_mode=clone:stop_duration={hold:.3f},"
                  f"fade=t=out:st={total - END_FADE:.3f}:d={END_FADE},format=yuv420p[vout]")
    print(f"video: {cur_len:.2f}s + hold {hold:.2f}s = total {total:.2f}s | audio: {audio_len:.2f}s")
    return inputs, ";".join(chains), total


def main():
    for p in (INTRO_VIDEO, INTRO_AUDIO, SONG):
        if not p.exists():
            sys.exit(f"Missing asset: {p}")
    segs = render_segments()
    soundtrack, audio_len = build_soundtrack()
    inputs, graph, total = assemble(segs, audio_len)
    (WORK / "filter_graph.txt").write_text(graph, encoding="utf-8")
    ff(inputs + ["-i", str(soundtrack),
                 "-filter_complex", graph + f";[{len(segs)}:a]afade=t=out:st={audio_len - 2.5:.3f}:d=2.5[aout]",
                 "-map", "[vout]", "-map", "[aout]",
                 "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", str(FPS),
                 "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart",
                 "-t", f"{audio_len:.3f}", str(FINAL)])
    print(f"🎉 MASTER v2 COMPILED: {FINAL} ({duration(FINAL):.2f}s)")


if __name__ == "__main__":
    main()
