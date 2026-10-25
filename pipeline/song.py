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
import os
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
TEMPO_OK = (95, 125)   # BPM a toddler song can be cut to (the brief asks 100-115)
SUNG_TOLERANCE = 5     # seconds the singing may start/end off the song scenes
GEMINI_HOSTS = ("share.gemini.google", "gemini.google.com", "g.co")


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


def _launch(pw):
    """Playwright's own Chromium, else a browser already installed (Edge or
    Chrome on the laptop, CHROMIUM_PATH or /opt/pw-browsers in the cloud)."""
    tries = [{}, {"channel": "msedge"}, {"channel": "chrome"}]
    exe = os.environ.get("CHROMIUM_PATH") or shutil.which("chromium") or "/opt/pw-browsers/chromium"
    if Path(exe).exists():
        tries.append({"executable_path": exe})
    for kw in tries:
        try:
            return pw.chromium.launch(**kw)
        except Exception:
            continue
    raise SongProblem("no browser to open the Gemini link: run `playwright install chromium`")


def _gemini_download(url: str, dest_dir: Path) -> Path:
    """A Gemini share link: the page builds its player with scripts, so open it
    in headless Chromium (Playwright), serving Gemini's script host through
    urllib (the browser's own fetch of it gets blocked), take the media the
    player loads, and keep its audio track."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SongProblem("reading a Gemini link needs Playwright (pip install playwright; "
                          "playwright install chromium); or share a Google Drive link")
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

    def serve(route):
        req = urllib.request.Request(route.request.url, headers={"User-Agent": ua})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            ctype = "text/css" if "/ss/" in route.request.url else "text/javascript; charset=UTF-8"
            route.fulfill(status=200, body=body, content_type=ctype)
        except OSError:
            route.abort()

    with sync_playwright() as pw:
        browser = _launch(pw)
        page = browser.new_context(user_agent=ua).new_page()
        page.route(re.compile(r"gemini\.gstatic\.com"), serve)
        page.goto(url, wait_until="load", timeout=60000)
        src = None
        for _ in range(30):
            src = page.evaluate("() => { const e = document.querySelector('audio,video'); "
                                "return e && (e.currentSrc || e.src) || null; }")
            if src:
                break
            page.wait_for_timeout(1000)
        browser.close()
    if not src:
        raise SongProblem("the Gemini page showed no song (is the link public?)")
    media = dest_dir / "song_download.mp4"
    with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": ua}), timeout=120) as r:
        media.write_bytes(r.read())
    audio = dest_dir / "song_download.m4a"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media), "-vn", "-c:a", "copy", str(audio)],
                   check=True)
    media.unlink()
    return audio


def _download(url: str, dest_dir: Path) -> Path:
    if any(h in url for h in GEMINI_HOSTS):
        return _gemini_download(url, dest_dir)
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


def sung_window(path: Path, step: float = 5.0) -> tuple[float, float] | None:
    """Where the singing is: the stretch where the 1-3 kHz voice band carries
    far more of the sound than in the instrumental parts."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    sr, n = 16000, int(step * 16000)
    shares = []
    for i in range(0, len(x) - n + 1, n):
        seg = x[i:i + n] * np.hanning(n)
        p = np.abs(np.fft.rfft(seg)) ** 2
        f = np.fft.rfftfreq(n, 1 / sr)
        shares.append(p[(f >= 1000) & (f < 3000)].sum() / max(p.sum(), 1e-9))
    if not shares:
        return None
    shares = np.array(shares)
    sung = np.where(shares > max(2.5 * np.median(shares), 0.1))[0]
    if len(sung) == 0:
        return None
    return float(sung[0] * step), float((sung[-1] + 1) * step)


def check(path: Path, script: dict) -> dict:
    """Length, tempo and where the singing sits, against the episode."""
    import beat_sync
    want = episode_seconds(script)
    lyric_scenes = [sc for sc in script["scenes"] if sc.get("lyrics")]
    start, end = _seconds(lyric_scenes[0]["start"]), _seconds(lyric_scenes[-1]["end"])
    grid = beat_sync.detect_beats(path)
    secs, tempo = grid["duration"], grid["tempo"]
    sung = sung_window(path)
    notes = []
    if abs(secs - want) > LENGTH_TOLERANCE:
        notes.append(f"song is {secs:.0f}s, the episode is {want}s; ask Gemini for exactly " + _mmss(want))
    if not TEMPO_OK[0] <= tempo <= TEMPO_OK[1]:
        notes.append(f"tempo {tempo:.0f} BPM; ask for about 110 BPM")
    if sung is None:
        notes.append("no singing found; ask for the lyrics to be sung")
    elif abs(sung[0] - start) > SUNG_TOLERANCE or abs(sung[1] - end) > SUNG_TOLERANCE:
        notes.append(f"singing at {_mmss(round(sung[0]))}-{_mmss(round(sung[1]))}, the song scenes are "
                     f"{_mmss(round(start))}-{_mmss(round(end))}; ask for the lyrics exactly there")
    return {"seconds": round(secs, 1), "episode_seconds": want, "tempo": round(tempo, 1),
            "sung": [round(t, 1) for t in sung] if sung else None,
            "song_scenes": [round(start, 1), round(end, 1)], "ok": not notes, "notes": notes}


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
    duration(dest)  # fails clearly if it isn't playable audio
    return {"file": str(dest), **check(dest, script)}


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
            print(f"Song saved: {r['file']} ({r['seconds']}s, {r['tempo']} BPM, sung "
                  f"{r['sung']}, song scenes {r['song_scenes']})")
            for n in r["notes"]:
                print(f"WARNING: {n}")
            print("Song OK for this episode" if r["ok"] else "Ask Gemini for a new version (above)")
    except SongProblem as e:
        print(f"STOPPED: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
