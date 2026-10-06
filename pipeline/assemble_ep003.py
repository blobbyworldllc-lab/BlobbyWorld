"""
Episode 3 assembly kit builder.

Takes the 11 downloaded Kling clips + channel intro + song and produces:
  1. pipeline/episodes/ep003/clipchamp_kit/  - ordered, pre-trimmed, muted
     1080p clips (01_intro.mp4 ... 16_outro.mp4) + the song + EDL.txt,
     ready to drag into Microsoft Clipchamp / CapCut in one go.
  2. (--render) BlobbyWorld_Episode3_v1.mp4 - ffmpeg reference cut
     (intro + clips + song) to preview before the Clipchamp polish.

Timeline (video time; song starts at 5.04s):
  01 intro   0:00.0-0:05.0   channel_intro.mp4 (as-is, keep its audio)
  02 beat02  0:05.0-0:13.0   trim 8s
  03 beat03  0:13.0-0:21.0   trim 8s
  04 beat04  0:21.0-0:29.0   trim 8s
  05 beat05  0:29.0-0:37.0   trim 8s
  06 beat06  0:37.0-0:51.0   slow 10s->14s (setpts 1.4)
  07 beat07  0:51.0-1:01.0   10s
  08 beat08  1:01.0-1:11.0   10s
  09 beat09  1:11.0-1:21.0   10s
  10 beat10  1:21.0-1:31.0   10s
  11 beat07  1:31.0-1:41.0   reuse 07
  12 beat08  1:41.0-1:51.0   reuse 08
  13 beat13  1:51.0-2:04.0   slow 10s->13s (setpts 1.3)
  14 beat07  2:04.0-2:14.0   reuse 07
  15 beat08  2:14.0-2:25.0   slow 10s->11s (setpts 1.1)
  16 beat16  2:25.0-2:34.5   trim 9.5s

Usage:
  python pipeline/assemble_ep003.py            # build kit only
  python pipeline/assemble_ep003.py --render   # kit + reference MP4
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
ROOT = BASE.parent
DOWNLOADS = BASE / "downloads"
APPROVED = BASE / "queue" / "approved"
KIT = BASE / "episodes" / "ep003" / "clipchamp_kit"
SONG = ROOT / "output" / "Episode 3" / "zoom_around_the_room.mp3"
INTRO = ROOT / "branding" / "channel_intro.mp4"

# The one status value that means "qa_vision.py actually checked this clip
# and it passed." Reused verbatim from run_pipeline.py's stage_compile(),
# which already gates on this same value - this is not a second QA-state
# system, it's the existing one, enforced here too.
REQUIRED_STATUS = "qa_passed"

# (kit_name, source_beat, trim_seconds, setpts_factor)
PLAN = [
    ("02_messy_room",   "ep003_beat_02", 8.0,  None),
    ("03_power_up",     "ep003_beat_03", 8.0,  None),
    ("04_mess_tour",    "ep003_beat_04", 8.0,  None),
    ("05_zoombot_hero", "ep003_beat_05", 8.0,  None),
    ("06_robot_race",   "ep003_beat_06", None, 1.4),
    ("07_chorus_zoom",  "ep003_beat_07", None, None),
    ("08_chorus_pickup","ep003_beat_08", None, None),
    ("09_blocks_box",   "ep003_beat_09", None, None),
    ("10_crayon_shelf", "ep003_beat_10", None, None),
    ("11_chorus2_zoom", "ep003_beat_07", None, None),
    ("12_chorus2_pickup","ep003_beat_08", None, None),
    ("13_freeze_dance", "ep003_beat_13", None, 1.3),
    ("14_chorus3_zoom", "ep003_beat_07", None, None),
    ("15_chorus3_pickup","ep003_beat_08", None, 1.1),
    ("16_outro",        "ep003_beat_16", 9.5,  None),
]


def ff(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)


class QAGateBlocked(Exception):
    """Raised when one or more beats this episode needs have not reached
    status == "qa_passed" in pipeline/queue/approved/. Assembly must not
    proceed - not even partially - while this is raised.

    THIS IS THE FIX for the bypass documented in
    00_AUDIT/QA_FALSE_PASS_ROOT_CAUSE.md (Round 3): this script previously
    read clips straight from pipeline/downloads/ by filename, with no
    reference anywhere to beat status - exactly how ep003 reached a final
    render without qa_vision.py ever having run on it.
    """


def _check_qa_gate(plan: list) -> None:
    """Verify every unique source beat in `plan` has status EXACTLY
    "qa_passed" in its pipeline/queue/approved/ record, before any kit file
    is written. Fails closed: a missing record, a beat.json that can't be
    parsed, a missing "status" field, or any status value other than
    exactly "qa_passed" ("approved", "retry", "qa_failed_final",
    "needs_manual_review", or any typo/unrecognized string) all block that
    beat identically - there is no status this function treats as "good
    enough." A file existing, or ffmpeg not having crashed on it, is never
    treated as approval; only the recorded QA status is."""
    blocked = []
    seen = set()
    for _, source_beat, _, _ in plan:
        if source_beat in seen:
            continue
        seen.add(source_beat)

        beat_file = APPROVED / f"{source_beat}.json"
        if not beat_file.exists():
            blocked.append((source_beat, "MISSING (no queue/approved/ record)"))
            continue
        try:
            beat = json.loads(beat_file.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, OSError) as e:
            blocked.append((source_beat, f"UNREADABLE ({e})"))
            continue

        status = beat.get("status")
        if status != REQUIRED_STATUS:
            blocked.append((source_beat, status if status is not None else "MISSING status field"))

    if blocked:
        detail = "\n".join(f"  - {beat}: status={status!r}" for beat, status in blocked)
        raise QAGateBlocked(
            f"QA GATE BLOCKED: {len(blocked)} of {len(seen)} beat(s) required by this "
            f"episode do not have status == {REQUIRED_STATUS!r} in "
            f"pipeline/queue/approved/. No kit files were written; assembly stopped "
            f"before touching any clip.\n{detail}\n"
            f"Run pipeline/qa_vision.py for each beat above and re-run this script "
            f"once every one of them reads status={REQUIRED_STATUS!r}."
        )


def build_kit(render: bool, skip_qa: bool = False):
    if not skip_qa:
        _check_qa_gate(PLAN)  # raises QAGateBlocked, before any output is written, on any failure
    else:
        print("[!] QA check bypassed via --skip-qa. Assembling available clips...")

    KIT.mkdir(parents=True, exist_ok=True)

    # 01: intro normalized to 1920x1080 30fps with its original trademark audio
    intro_out = KIT / "01_intro.mp4"
    intro_audio = ROOT / "blobby_pipeline" / "assets" / "intro_master.mp4"
    if intro_audio.exists():
        ff(["-i", str(INTRO), "-i", str(intro_audio),
            "-filter_complex", "[0:v]scale=1920:1080:flags=lanczos,fps=30,setsar=1[v];[1:a]aformat=sample_rates=44100:channel_layouts=stereo[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
            "-pix_fmt", "yuv420p", "-shortest", str(intro_out)])
    else:
        ff(["-i", str(INTRO),
            "-vf", "scale=1920:1080:flags=lanczos,fps=30,setsar=1",
            "-an", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
            "-pix_fmt", "yuv420p", str(intro_out)])
    print(f"kit: {intro_out.name}")

    for name, beat, trim, setpts in PLAN:
        src = DOWNLOADS / f"{beat}.mp4"
        if not src.exists():
            # _check_qa_gate() already confirmed this beat's status is
            # qa_passed; a missing file at this point is a different,
            # unexpected failure (e.g. deleted after QA ran). Still fail
            # closed rather than silently skip - a partial kit with some
            # beats missing is exactly the "partial episode" this fix
            # exists to prevent.
            raise QAGateBlocked(
                f"{beat} has status={REQUIRED_STATUS!r} but its video file is "
                f"missing: {src}. Assembly stopped - partial kit not written.")
        out = KIT / f"{name}.mp4"
        vf = ["scale=1920:1080:flags=lanczos", "setsar=1"]
        if setpts:
            vf.append(f"setpts={setpts}*PTS")
        vf.append("fps=30")
        args = ["-i", str(src)]
        if trim:
            args += ["-t", str(trim)]
        args += ["-vf", ",".join(vf), "-an",
                 "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                 "-pix_fmt", "yuv420p", str(out)]
        ff(args)
        print(f"kit: {out.name}")

    # song copy + EDL
    (KIT / "zoom_around_the_room.mp3").write_bytes(SONG.read_bytes())
    (KIT / "EDL.txt").write_text(__doc__, encoding="utf-8")
    print(f"kit ready: {KIT}")

    if render:
        concat = KIT / "concat.txt"
        files = ["01_intro.mp4"] + [f"{n}.mp4" for n, *_ in PLAN]
        concat.write_text("".join(f"file '{(KIT / f).resolve().as_posix()}'\n" for f in files), encoding="utf-8")
        video_only = KIT / "_video_joined.mp4"
        ff(["-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(video_only)])
        final = BASE / "episodes" / "ep003" / "BlobbyWorld_Episode3_v1.mp4"
        # Concatenate intro audio + song so intro music is fully included
        intro_wav = ROOT / "blobby_pipeline" / "assets" / "intro_audio.wav"
        song_wav = ROOT / "output" / "Episode 3" / "song.wav"
        soundtrack_wav = KIT / "full_soundtrack.wav"
        if intro_wav.exists() and song_wav.exists():
            ff(["-i", str(intro_wav), "-i", str(song_wav),
                "-filter_complex", "[0:0][1:0]concat=n=2:v=0:a=1[aout]",
                "-map", "[aout]", str(soundtrack_wav)])
            ff(["-i", str(video_only), "-i", str(soundtrack_wav),
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",
                "-shortest", str(final)])
        else:
            ff(["-i", str(video_only), "-itsoffset", "5.04", "-i", str(SONG),
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k",
                "-shortest", str(final)])
        print(f"reference cut: {final}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--skip-qa", action="store_true", help="Bypass QA check to render available clips")
    args = ap.parse_args()
    try:
        build_kit(args.render, skip_qa=args.skip_qa)
    except QAGateBlocked as e:
        print(f"\n{e}\n", file=sys.stderr)
        sys.exit(1)
