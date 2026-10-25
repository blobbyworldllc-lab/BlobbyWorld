"""
The episode song, made in the Gemini app (free) from a brief this writes.

  python pipeline/song.py --episode ep007 --brief
      writes output/Episode 7/song_request.txt: what to paste into Gemini
      (what the song is about, the exact lyrics, style, the length it must be)
  python pipeline/song.py --episode ep007 --fetch <public link or file>
      downloads the song to pipeline/episodes/ep007/song.<ext> (the assembler
      picks it up from there) and checks its length against the episode

run_pipeline.py writes the brief automatically once the screenplay passes.
The song runs under the whole episode after the intro (assemble_episode.py),
so its length is the episode's length.
"""

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import episode_paths  # noqa: E402

EPISODES = BASE / "episodes"
AUDIO_EXT = (".mp3", ".m4a", ".wav", ".aac")
LENGTH_TOLERANCE = 10  # seconds the song may differ from the episode


class SongProblem(Exception):
    pass


def _seconds(t: str) -> float:
    m, s = t.split(":")
    return int(m) * 60 + float(s)


def _mmss(secs: int) -> str:
    return f"{secs // 60}:{secs % 60:02d}"


def episode_seconds(script: dict) -> int:
    return round(max(_seconds(sc["end"]) for sc in script["scenes"]))


def brief(episode: str, episodes_dir: Path | None = None, out_root: Path | None = None) -> Path:
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    song = script.get("song") or {}
    if not song.get("lyrics"):
        raise SongProblem(f"{episode}: the screenplay has no song lyrics yet")
    secs = episode_seconds(script)
    sung = [sc for sc in script["scenes"] if sc.get("lyrics")]
    if not sung:
        raise SongProblem(f"{episode}: no scene carries the lyrics")
    start, end = round(_seconds(sung[0]["start"])), round(_seconds(sung[-1]["end"]))
    story = script.get("story") or {}
    text = (
        f"Make an original children's song called \"{song.get('title', script['title'])}\" for a "
        f"YouTube episode for kids aged 2-6.\n\n"
        f"WHAT IT'S ABOUT: {script.get('logline', '')} Lesson: {story.get('lesson', '')}\n\n"
        f"LENGTH: exactly {_mmss(secs)} ({secs} seconds), timed like this (the pictures are "
        f"cut to it):\n"
        f"- 0:00-{_mmss(start)}: soft, bouncy instrumental only (characters talk over it)\n"
        f"- {_mmss(start)}-{_mmss(end)}: the sung lyrics below, about {round((end - start) / len(song['lyrics']), 1)} "
        "seconds per line\n"
        f"- {_mmss(end)}-{_mmss(secs)}: soft instrumental again, ending with a happy 3-second finish\n\n"
        "STYLE: bright, warm, simple and very catchy; easy for a 3-year-old to sing along; "
        "steady beat about 100-115 BPM; ukulele, xylophone, soft drums, hand claps; one "
        "cheerful sung voice. 100% original melody: do not imitate any existing song.\n\n"
        "LYRICS (sing these exactly, in this order):\n"
        + "\n".join(song["lyrics"]) + "\n")
    out = episode_paths.output_dir(episode, root=out_root) / "song_request.txt"
    out.write_text(text, encoding="utf-8")
    return out


def _direct_url(url: str) -> str:
    """Google Drive share links -> direct download."""
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=)([\w-]+)", url)
    return f"https://drive.google.com/uc?export=download&id={m.group(1)}" if m else url


def _download(url: str, dest_dir: Path) -> Path:
    req = urllib.request.Request(_direct_url(url), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        ctype = r.headers.get("Content-Type", "")
        data = r.read()
    if "html" in ctype:
        # A share page: look for the audio file it points to.
        page = html.unescape(data.decode("utf-8", "replace"))
        m = re.search(r"https?://[^\"'\s<>]+?\.(?:mp3|m4a|wav|aac)(?:\?[^\"'\s<>]*)?", page) or \
            re.search(r'property="og:audio"\s+content="([^"]+)"', page)
        if not m:
            raise SongProblem("that link is a web page with no audio file in it; share the "
                              "song's download link (or a Google Drive link) instead")
        return _download(m.group(1) if m.groups() else m.group(0), dest_dir)
    ext = next((e for e in AUDIO_EXT if e[1:] in ctype or url.lower().split("?")[0].endswith(e)), ".mp3")
    tmp = dest_dir / f"song_download{ext}"
    tmp.write_bytes(data)
    return tmp


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SongProblem(f"{path.name} is not a playable audio file")


def fetch(episode: str, source: str, episodes_dir: Path | None = None, download=_download) -> dict:
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    src = Path(source).expanduser()
    got = src if src.is_file() else download(source, ep_dir)
    for old in ep_dir.glob("song.*"):
        old.unlink()
    dest = ep_dir / f"song{got.suffix.lower() if got.suffix.lower() in AUDIO_EXT else '.mp3'}"
    if got != dest:
        (shutil.copy2 if src.is_file() else shutil.move)(str(got), str(dest))
    secs, want = duration(dest), episode_seconds(script)
    report = {"file": str(dest), "seconds": round(secs, 1), "episode_seconds": want,
              "length_ok": abs(secs - want) <= LENGTH_TOLERANCE}
    if not report["length_ok"]:
        report["note"] = (f"song is {secs:.0f}s, the episode is {want}s; ask Gemini for exactly "
                          + _mmss(want))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--brief", action="store_true")
    g.add_argument("--fetch", metavar="LINK_OR_FILE")
    args = ap.parse_args()
    try:
        if args.brief:
            print(f"Song request for Gemini: {brief(args.episode)}")
        else:
            r = fetch(args.episode, args.fetch)
            print(f"Song saved: {r['file']} ({r['seconds']}s)" + (f"\nWARNING: {r['note']}" if r.get("note") else ""))
    except SongProblem as e:
        print(f"STOPPED: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
