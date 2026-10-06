"""
Episode 4 ("Rescue Team Go! / Yellow Helmet On") long-form assembler.

Source clips: chained Muse AI / Kling clips in
  pipeline/episodes/ep004/reference_assets/video_clips/
Each chained scene starts from the exact last frame of the previous one, so
those joins are hard cuts that look continuous. Joins that are NOT chained
(an insert or a reused shot) get a short, soft cross-dissolve (0.4s "fade"),
which is calm enough for toddlers. No flashy wipes or zooms.

Timeline (song time, song starts right after the 5.04s trademark intro):
  intro        channel_intro.mp4 (+ intro_audio.wav)   -> 0.5s dissolve
  0.0-30.0     Scene 3.mp4 (contains Scenes 1+2+3)     roll call, truck, hose
  30.0-40.0    scene 4.mp4                             Siren Spin chorus (cut)
  40.0-50.0    Scene 5.mp4                             Blobs celebrate (cut)
  50.0-60.0    Scene 6.mp4                             Mom's ambulance (cut)
  60.0-70.0    Scene 7.mp4                             Zoombot scanner (cut)
  70.0-74.0    Scene old.mp4 0-4s                      bandage close-up (dissolve)
  74.0-92.5    Scene 8.mp4 1.5s-end                    Blob hug + march (dissolve)
  92.5-112.5   Scene 9.mp4                             Chorus 2 Siren Spin (cut)
  112.5-122.5  scene old 9.mp4 0-10s                   dance reprise (dissolve)
  122.5-128.5  scene 4.mp4 0-6s                        Siren Spin reprise (dissolve)
  128.5-138.5  scene old 9.mp4 10-20s                  finale with the Blobs (dissolve)
  138.5-end    last frame held, gentle fade to black   (song is silent from 138.49s)

Clips that are not 16:9 (Scene 9 is 1152x768) are fitted on a soft blurred
copy of themselves instead of being stretched or cropped.

Usage:
  python pipeline/assemble_ep004.py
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
WORK = EP / "assembly"
FINAL = EP / "BlobbyWorld_Episode4_v1.mp4"

INTRO_VIDEO = ROOT / "branding" / "channel_intro.mp4"
INTRO_AUDIO = ROOT / "blobby_pipeline" / "assets" / "intro_audio.wav"
SONG = ROOT / "output" / "Epsidoe 4" / "Yellow_Helmet_On.mp3"

W, H, FPS = 1920, 1080, 30
XFADE = 0.4          # soft dissolve between non-chained shots
INTRO_XFADE = 0.5    # intro -> episode dissolve (audio crossfades the same amount)
END_FADE = 1.5       # fade to black at the very end

# (output name, source file, start seconds, duration or None for "to end", join)
# join = "cut" for chained scenes, "fade" for a soft dissolve into this shot.
PLAN = [
    ("01_scene03_rollcall_truck_hose", "Scene 3.mp4",     0.0, 30.0, "fade"),
    ("02_scene04_siren_spin",          "scene 4.mp4",     0.0, 10.0, "cut"),
    ("03_scene05_blobs_celebrate",     "Scene 5.mp4",     0.0, 10.0, "cut"),
    ("04_scene06_mom_ambulance",       "Scene 6.mp4",     0.0, 10.0, "cut"),
    ("05_scene07_zoombot_scan",        "Scene 7.mp4",     0.0, 10.0, "cut"),
    ("06_insert_bandage_closeup",      "Scene old.mp4",   0.0, 4.0,  "fade"),
    ("07_scene08_hug_march",           "Scene 8.mp4",     1.5, None, "fade"),
    ("08_scene09_chorus2",             "Scene 9.mp4",     0.0, 20.0, "cut"),
    ("09_old9_dance_reprise",          "scene old 9.mp4", 0.0, 10.0, "fade"),
    ("10_scene04_spin_reprise",        "scene 4.mp4",     0.0, 6.0,  "fade"),
    ("11_old9_finale_blobs",           "scene old 9.mp4", 10.0, None, "fade"),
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
    """Scale to 1920x1080. Near-16:9 clips are scaled+cropped; other aspect
    ratios are placed on a blurred copy of themselves (no stretching)."""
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
    """Trademark intro audio crossfaded into the song (same length as the
    intro->episode video dissolve, so the song stays in sync)."""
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

    # Normalize timebases for all inputs explicitly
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
    print(f"video {cur_len:.2f}s + hold {hold:.2f}s ; audio {audio_len:.2f}s")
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
                 "-filter_complex", graph + f";[{len(segs)}:a]afade=t=out:st={audio_len - 2:.3f}:d=2[aout]",
                 "-map", "[vout]", "-map", "[aout]",
                 "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-r", str(FPS),
                 "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart",
                 "-t", f"{audio_len:.3f}", str(FINAL)])
    print(f"final: {FINAL} ({duration(FINAL):.2f}s)")


if __name__ == "__main__":
    main()
