"""
The episode song, made in the Gemini app (free), in one fast loop.

  1. python pipeline/song.py ep007 --brief
       writes output/Episode 7/song_request.txt: what to paste into Gemini
       (story, exact lyrics, style, target BPM, exact length and where the
       singing goes). run_pipeline.py writes it once the screenplay passes.
  2. python pipeline/song.py ep007 <Gemini share link | Drive link | file>
       downloads the song (~10 s), measures it (tempo vs the target BPM,
       length, where the singing sits) and either says "Song OK" or writes
       output/Episode N/song_fix_request.txt: the follow-up to paste into
       the same Gemini chat, naming exactly what to change and what to keep.

A new version never replaces a song that already passed unless it passes
too (it is kept as song_candidate.* instead). Every attempt is logged in
pipeline/episodes/<ep>/songs.json. Targets live in config.json "song".
The song runs under the whole episode after the intro (assemble_episode.py),
so its length is the episode's length and its beat sets the cuts.
"""

import argparse
import concurrent.futures
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import episode_paths  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
EPISODES = BASE / "episodes"
AUDIO_EXT = (".mp3", ".m4a", ".wav", ".aac")
CLIP_SHARE = 0.0001  # 0.01% of samples at full scale = audible distortion
GEMINI_HOSTS = ("share.gemini.google", "gemini.google.com", "g.co/gemini")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0 Safari/537.36")
# Not needed to find the song; skipping them makes the page come up faster.
SKIP = re.compile(r"googletagmanager|doubleclick|google\.com/ccm|play\.google\.com/log|ogads-pa|"
                  r"\.(png|jpe?g|gif|svg|webp|woff2?)(\?|$)")


class SongProblem(Exception):
    pass


def settings(script: dict | None = None) -> dict:
    """config.json "song", then the episode's own pipeline/episodes/<ep>/song.json
    "settings" (e.g. a calmer target_bpm for a bedtime episode)."""
    return {"target_bpm": 110, "bpm_tolerance": 10, "length_tolerance": 10, "sung_tolerance": 5,
            **(CONFIG.get("song") or {}), **((script or {}).get("_song", {}).get("settings") or {})}


def _seconds(t: str) -> float:
    m, s = t.split(":")
    return int(m) * 60 + float(s)


def _mmss(secs: float) -> str:
    secs = int(round(secs))
    return f"{secs // 60}:{secs % 60:02d}"


def episode_seconds(script: dict) -> int:
    return round(max(_seconds(sc["end"]) for sc in script["scenes"]))


def _sung_scenes(script: dict) -> tuple[float, float]:
    sung = [sc for sc in script["scenes"] if sc.get("lyrics")]
    if not sung:
        raise SongProblem(f"{script.get('episode_id')}: no scene carries the lyrics")
    return _seconds(sung[0]["start"]), _seconds(sung[-1]["end"])


def _load(ep_dir: Path) -> dict:
    """The screenplay (read only), with the episode's song.json attached as "_song"."""
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    script["_song"] = _song_state(ep_dir)
    return script


def _song_state(ep_dir: Path) -> dict:
    f = Path(ep_dir) / "song.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lock(episode: str, bpm: float | None = None, note: str = "", episodes_dir: Path | None = None) -> dict:
    """The owner approves the current song.*: later takes are still checked
    and logged but never replace it, and no more fix requests are written.
    `bpm` sets this episode's target tempo (song.json "settings")."""
    ep_dir = Path(episodes_dir or EPISODES) / episode
    song_file = next(ep_dir.glob("song.*"), None)
    if song_file is None or song_file.suffix not in AUDIO_EXT:
        raise SongProblem(f"{episode}: no song to lock yet")
    state = _song_state(ep_dir)
    if bpm:
        state.setdefault("settings", {})["target_bpm"] = int(bpm) if float(bpm).is_integer() else bpm
    log = json.loads((ep_dir / "songs.json").read_text(encoding="utf-8")) if (ep_dir / "songs.json").exists() else []
    kept = [e for e in log if e.get("kept") == "song"]
    state["locked"] = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": "owner",
                       "file": song_file.name, "sha256": _sha(song_file),
                       "source": kept[-1].get("source") if kept else None, "note": note}
    (ep_dir / "song.json").write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def unlock(episode: str, episodes_dir: Path | None = None) -> None:
    ep_dir = Path(episodes_dir or EPISODES) / episode
    state = _song_state(ep_dir)
    state.pop("locked", None)
    (ep_dir / "song.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def locked(ep_dir: Path) -> dict | None:
    """The owner's lock, if the locked song file is still the one in place."""
    lk = _song_state(ep_dir).get("locked")
    f = Path(ep_dir) / (lk or {}).get("file", "")
    return lk if lk and f.is_file() and _sha(f) == lk.get("sha256") else None


# ---------------------------------------------------------------- what to ask Gemini

def brief_text(script: dict) -> str:
    song = script.get("song") or {}
    if not song.get("lyrics"):
        raise SongProblem(f"{script.get('episode_id')}: the screenplay has no song lyrics yet")
    s, secs = settings(script), episode_seconds(script)
    start, end = _sung_scenes(script)
    story = script.get("story") or {}
    return (
        f"Make an original children's song called \"{song.get('title', script['title'])}\" for a "
        f"YouTube episode for kids aged 2-6.\n\n"
        f"WHAT IT'S ABOUT: {script.get('logline', '')} Lesson: {story.get('lesson', '')}\n\n"
        f"TEMPO: exactly {s['target_bpm']:g} BPM, steady from start to finish (the video is cut "
        "on the beat).\n\n"
        f"LENGTH: exactly {_mmss(secs)} ({secs} seconds), timed like this (the pictures are "
        f"cut to it):\n"
        f"- 0:00-{_mmss(start)}: soft, bouncy instrumental only (characters talk over it)\n"
        f"- {_mmss(start)}-{_mmss(end)}: the sung lyrics below, about "
        f"{round((end - start) / len(song['lyrics']), 1)} seconds per line\n"
        f"- {_mmss(end)}-{_mmss(secs)}: soft instrumental again, ending with a happy 3-second finish\n\n"
        "STYLE: bright, warm, simple and very catchy; easy for a 3-year-old to sing along; "
        "ukulele, xylophone, soft drums, hand claps; one cheerful sung voice. 100% original "
        "melody: do not imitate any existing song.\n\n"
        "LYRICS (sing these exactly, in this order):\n" + "\n".join(song["lyrics"]) + "\n")


def brief(episode: str, episodes_dir: Path | None = None, out_root: Path | None = None) -> Path:
    text = brief_text(_load(Path(episodes_dir or EPISODES) / episode))
    out = episode_paths.output_dir(episode, root=out_root) / "song_request.txt"
    out.write_text(text, encoding="utf-8")
    return out


def fix_text(report: dict, script: dict) -> str:
    """The follow-up for the same Gemini chat: what to change, what to keep."""
    s = settings(script)
    start, end = _sung_scenes(script)
    secs = episode_seconds(script)
    change, keep = [], []
    if report["tempo_ok"]:
        keep.append(f"the tempo ({report['tempo']:.0f} BPM)")
    else:
        change.append(f"Tempo: it is {report['tempo']:.0f} BPM; make it exactly {s['target_bpm']:g} BPM, "
                      "steady all the way through.")
    if report["length_ok"]:
        keep.append(f"the length ({_mmss(report['seconds'])})")
    else:
        change.append(f"Length: it is {_mmss(report['seconds'])}; make it exactly {_mmss(secs)} "
                      f"({secs} seconds).")
    if report["sung_ok"]:
        keep.append(f"the singing at {_mmss(start)}-{_mmss(end)}")
    elif not report["sung"]:
        change.append(f"Singing: I can't hear the lyrics; sing them clearly from {_mmss(start)} to "
                      f"{_mmss(end)}, instrumental only before and after.")
    else:
        spans = [f"{_mmss(a)}-{_mmss(b)}" for a, b in report["sung"]]
        heard = spans[0] if len(spans) == 1 else ", ".join(spans[:-1]) + " and " + spans[-1]
        change.append(f"Singing: I hear singing at {heard}; sing the lyrics only from {_mmss(start)} "
                      f"to {_mmss(end)}, with no singing or humming before {_mmss(start)} or after "
                      f"{_mmss(end)} (instrumental only there, characters talk over it).")
    if report.get("clipping"):
        change.append("Mix: it distorts (clips) at its loudest; leave a little headroom.")
    sung = ", ".join(f"{_mmss(a)}-{_mmss(b)}" for a, b in report["sung"]) or "no clear singing"
    return (f"Make a new version of the song you made at {report['tempo']:.0f} BPM (sung {sung}): "
            "same lyrics, same style and melody idea, with these changes:\n- " + "\n- ".join(change)
            + ("\nKeep " + " and ".join(", ".join(keep).rsplit(", ", 1))
               + (" exactly as they are." if len(keep) > 1 else " exactly as it is.") if keep else "") + "\n")


# ---------------------------------------------------------------- fetching

def _direct_url(url: str) -> str:
    """Google Drive share links -> direct download."""
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=)([\w-]+)", url)
    return f"https://drive.google.com/uc?export=download&id={m.group(1)}" if m else url


def _get(url: str, dest: Path, parts: int = 16) -> Path:
    """Download in parallel byte ranges (Google's media servers throttle one
    stream: 11 MB took 68 s in one piece, 1.5 s in 16), else in one piece."""
    head = urllib.request.Request(url, headers={"User-Agent": UA, "Range": "bytes=0-0"})
    try:
        with urllib.request.urlopen(head, timeout=60) as r:
            final = r.geturl()
            total = int((r.headers.get("Content-Range") or "/0").split("/")[1] or 0)
    except (OSError, ValueError):
        final, total = url, 0
    if total > 1_000_000:
        size = -(-total // parts)

        def part(i):
            a, b = i * size, min(total - 1, (i + 1) * size - 1)
            req = urllib.request.Request(final, headers={"User-Agent": UA, "Range": f"bytes={a}-{b}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        try:
            with concurrent.futures.ThreadPoolExecutor(parts) as pool:
                dest.write_bytes(b"".join(pool.map(part, range(parts))))
            if dest.stat().st_size == total:
                return dest
        except OSError:
            pass
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
        dest.write_bytes(r.read())
    return dest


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


def _gemini_media_url(url: str) -> str:
    """A Gemini share page builds its player with scripts: open it in headless
    Chromium, serving Gemini's script host through urllib (the browser's own
    fetch of it is blocked), and read the player's media URL (~8 s)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise SongProblem("reading a Gemini link needs Playwright (pip install playwright); "
                          "or share a Google Drive link")

    def serve(route):
        try:
            req = urllib.request.Request(route.request.url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
            route.fulfill(status=200, body=body, content_type="text/css" if "/ss/" in route.request.url
                          else "text/javascript; charset=UTF-8")
        except OSError:
            route.abort()

    with sync_playwright() as pw:
        browser = _launch(pw)
        page = browser.new_context(user_agent=UA).new_page()
        page.route(SKIP, lambda r: r.abort())
        page.route(re.compile(r"gemini\.gstatic\.com"), serve)
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        src, deadline = None, time.monotonic() + 45
        while not src and time.monotonic() < deadline:
            src = page.evaluate("() => { const e = document.querySelector('audio,video'); "
                                "return e && (e.currentSrc || e.src) || null; }")
            if not src:
                page.wait_for_timeout(250)
        browser.close()
    if not src:
        raise SongProblem("the Gemini page showed no song (is the link public?)")
    return src


def _download(url: str, dest_dir: Path) -> Path:
    if any(h in url for h in GEMINI_HOSTS):
        media = _get(_gemini_media_url(url), dest_dir / "song_download.mp4")
        audio = dest_dir / "song_download.m4a"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(media), "-vn", "-c:a", "copy", str(audio)],
                       check=True)
        media.unlink()
        return audio
    url = _direct_url(url)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        ctype = r.headers.get("Content-Type", "")
        if "html" in ctype:
            page = html.unescape(r.read().decode("utf-8", "replace"))
            m = re.search(r"https?://[^\"'\s<>]+?\.(?:mp3|m4a|wav|aac)(?:\?[^\"'\s<>]*)?", page)
            if not m:
                raise SongProblem("that link is a web page with no audio file in it; share the "
                                  "song's download link, a Gemini share link or a Google Drive link")
            return _download(m.group(0), dest_dir)
    ext = next((e for e in AUDIO_EXT if e[1:] in ctype or url.lower().split("?")[0].endswith(e)), ".mp3")
    return _get(url, dest_dir / f"song_download{ext}")


# ---------------------------------------------------------------- checking

def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        raise SongProblem(f"{path.name} is not a playable audio file")


def _voice_shares(path: Path, step: float = 5.0):
    """Share of the sound in the 1-3 kHz voice band, per `step` seconds."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    sr, n = 16000, int(step * 16000)
    f = np.fft.rfftfreq(n, 1 / sr)
    band = (f >= 1000) & (f < 3000)
    out = []
    for i in range(0, len(x) - n + 1, n):
        p = np.abs(np.fft.rfft(x[i:i + n] * np.hanning(n))) ** 2
        out.append(p[band].sum() / max(p.sum(), 1e-9))
    return np.array(out)


def sung_stretches(path: Path, step: float = 5.0, min_len: float = 10.0,
                   max_gap: float = 10.0) -> list[tuple[float, float]]:
    """Every stretch with singing: where the 1-3 kHz voice band carries well
    over twice its share in the quietest (instrumental) quarter of the song.
    Gaps up to max_gap are bridged (a breath between lines); stretches shorter
    than min_len are ignored (a one-word shout at the end)."""
    import numpy as np
    shares = _voice_shares(path, step)
    if not len(shares):
        return []
    loud = np.where(shares > max(2 * np.percentile(shares, 25), 0.1))[0]
    runs = []
    for i in loud:
        t0, t1 = i * step, (i + 1) * step
        if runs and t0 - runs[-1][1] <= max_gap:
            runs[-1][1] = t1
        else:
            runs.append([t0, t1])
    return [(float(a), float(b)) for a, b in runs if b - a >= min_len]


def sung_window(path: Path) -> tuple[float, float] | None:
    """The longest sung stretch (None if no singing)."""
    runs = sung_stretches(path)
    return max(runs, key=lambda r: r[1] - r[0]) if runs else None


def check(path: Path, script: dict) -> dict:
    """Tempo vs the target BPM, length vs the episode, singing vs the song scenes."""
    import beat_sync
    s = settings(script)
    want = episode_seconds(script)
    start, end = _sung_scenes(script)
    grid = beat_sync.detect_beats(path)
    secs, tempo = float(grid["duration"]), float(grid["tempo"])
    # a beat tracker can lock onto half or double the real beat
    tempo = min((tempo, tempo * 2, tempo / 2), key=lambda t: abs(t - s["target_bpm"]))
    runs = sung_stretches(path)
    r = {"seconds": round(secs, 1), "episode_seconds": want, "tempo": round(tempo, 1),
         "target_bpm": s["target_bpm"], "sung": [[round(a, 1), round(b, 1)] for a, b in runs],
         "song_scenes": [round(start, 1), round(end, 1)],
         "tempo_ok": abs(tempo - s["target_bpm"]) <= s["bpm_tolerance"],
         "length_ok": abs(secs - want) <= s["length_tolerance"],
         "sung_ok": len(runs) == 1 and abs(runs[0][0] - start) <= s["sung_tolerance"]
         and abs(runs[0][1] - end) <= s["sung_tolerance"]}
    r.update(quality(path, grid, runs))
    r["ok"] = r["tempo_ok"] and r["length_ok"] and r["sung_ok"] and not r["clipping"]
    # which take to keep: lyrics over the song scenes matter most (the
    # pictures act them out), then tempo, length, no clipping; among equals
    # the clearer beat and the clearer voice win
    r["score"] = 2 * r["sung_ok"] + r["tempo_ok"] + r["length_ok"] + (not r["clipping"])
    return r


def quality(path: Path, grid: dict, runs) -> dict:
    """Measured quality, for ranking takes that pass the same checks:
    beat_clarity  onset strength on the beat / halfway between beats
                  (>1: a clear pulse to clap to and cut on; <1: the beat
                  grid sits on the off-beat, so cuts would land off it);
    vocal_clarity how far the voice stands out in the sung part over the
                  instrumental part (words a toddler can make out);
    peak_db       loudest sample (Gemini masters loud: 0 dB alone is normal);
    clipping      more than CLIP_SHARE of samples flat at full scale (audible
                  distortion), not just a 0 dB peak."""
    import beat_sync
    import numpy as np
    env = beat_sync.onset_envelope(beat_sync._decode(Path(path)))
    beats = np.array(grid.get("beats") or [])

    def strength(times):  # strongest onset within +-2 frames of each time
        idx = np.round(times * beat_sync.SR / beat_sync.HOP).astype(int)
        return np.mean([env[max(0, i - 2):i + 3].max() for i in idx if 0 <= i < len(env)] or [0.0])
    beat = float(strength(beats) / max(strength(beats[:-1] + np.diff(beats) / 2), 1e-9)) if len(beats) > 2 else 0.0
    shares = _voice_shares(path)
    sung = np.zeros(len(shares), bool)
    for a, b in runs:
        sung[int(a // 5):int(b // 5)] = True
    vocal = float(shares[sung].mean() / max(shares[~sung].mean(), 1e-9)) if sung.any() and (~sung).any() else 0.0
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    y = np.abs(np.frombuffer(raw, dtype=np.int16).astype(np.int32))
    clipped = float((y >= 32700).mean()) if len(y) else 0.0
    peak = round(20 * np.log10(max(y.max(), 1) / 32768), 1) if len(y) else -99.0
    return {"beat_clarity": round(beat, 2), "vocal_clarity": round(vocal, 2), "peak_db": float(peak),
            "clipped_share": round(clipped, 6), "clipping": clipped > CLIP_SHARE,
            "quality": round(beat + vocal, 2)}


# ---------------------------------------------------------------- one command

def _take(source: str, n: int, ep_dir: Path, script: dict, download) -> dict:
    """Download (if a link) and check one take; it lands in song_takes/."""
    src = Path(source).expanduser()
    work = ep_dir / "song_takes" / f"dl{n}"
    work.mkdir(parents=True, exist_ok=True)
    try:
        got = src if src.is_file() else download(source, work)
        duration(got)  # fails clearly if it isn't playable audio
        ext = got.suffix.lower() if got.suffix.lower() in AUDIO_EXT else ".mp3"
        dest = ep_dir / "song_takes" / f"take{n}{ext}"
        (shutil.copy2 if src.is_file() else shutil.move)(str(got), str(dest))
        return {"source": source, "file": str(dest), **check(dest, script)}
    except (SongProblem, OSError, subprocess.CalledProcessError) as e:
        return {"source": source, "error": str(e), "score": -1, "quality": 0, "ok": False}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _rank(r: dict) -> tuple:
    return (r["score"], r.get("quality", 0))


def fetch_many(episode: str, sources: list[str], episodes_dir: Path | None = None, download=_download,
               out_root: Path | None = None) -> dict:
    """Check every take (in parallel), rank them, keep the best as song.*
    unless the song already kept ranks higher, and write the Gemini follow-up
    from the best take when it isn't perfect. Every take is logged."""
    t0 = time.monotonic()
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = _load(ep_dir)
    log_file = ep_dir / "songs.json"
    log = json.loads(log_file.read_text(encoding="utf-8")) if log_file.exists() else []
    start = len(list((ep_dir / "song_takes").glob("take*"))) if (ep_dir / "song_takes").exists() else 0
    with concurrent.futures.ThreadPoolExecutor(min(4, len(sources))) as pool:
        takes = list(pool.map(lambda a: _take(a[1], start + a[0] + 1, ep_dir, script, download),
                              enumerate(sources)))
    ranked = sorted(takes, key=_rank, reverse=True)
    best = ranked[0]
    kept = [e for e in log if e.get("kept") == "song"]
    current = (kept[-1].get("score", 0), kept[-1].get("quality", 0)) \
        if kept and any(ep_dir.glob("song.*")) else (-2, 0)
    lk = locked(ep_dir)
    # never replace with a worse one, and never a song the owner locked
    installed = not lk and best["score"] >= 0 and _rank(best) >= current
    if installed:
        for old in ep_dir.glob("song.*"):
            old.unlink()
        shutil.copy2(best["file"], ep_dir / f"song{Path(best['file']).suffix}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for t in takes:
        t["kept"] = "song" if (installed and t is best) else ("take" if "file" in t else "failed")
        log.append({"at": now, **{k: t.get(k) for k in ("source", "seconds", "tempo", "sung", "beat_clarity",
                                                         "vocal_clarity", "peak_db", "ok", "score",
                                                         "quality", "kept", "error")}})
    log_file.write_text(json.dumps(log, indent=2), encoding="utf-8")
    result = {"takes": ranked, "best": best, "installed": installed,
              "song": str(next(ep_dir.glob("song.*"), "")) or None}
    if lk:
        result["locked"] = lk
        result["note"] = f"the owner locked the song on {lk['at'][:10]}; takes are only logged"
    elif not installed and kept:
        result["note"] = "the song already kept ranks higher than every new take"
    # the follow-up always starts from the best song so far: the new best
    # take, or the song already kept when that one still ranks higher
    target = best if "error" not in best and not lk else None
    if not installed and kept and not lk:
        song_file = next(ep_dir.glob("song.*"), None)
        if song_file:
            target = {**check(song_file, script), "source": kept[-1].get("source")}
    result["fix_from"] = target.get("source") if target else None
    if target and not target["ok"]:
        fix = episode_paths.output_dir(episode, root=out_root) / "song_fix_request.txt"
        fix.write_text(fix_text(target, script), encoding="utf-8")
        result["fix_file"] = str(fix)
    result["took_seconds"] = round(time.monotonic() - t0, 1)
    return result


def fetch(episode: str, source: str, episodes_dir: Path | None = None, download=_download,
          out_root: Path | None = None) -> dict:
    """One take: fetch_many with a single source; returns that take's report."""
    r = fetch_many(episode, [source], episodes_dir, download, out_root)
    take = r["best"]
    if "error" in take:
        raise SongProblem(take["error"])
    return {**take, "kept": "song" if r["installed"] else "candidate",
            **({"fix_file": r["fix_file"]} if "fix_file" in r else {}), "took_seconds": r["took_seconds"]}


def main():
    ap = argparse.ArgumentParser(description="Episode song: brief for Gemini, then fetch + check + rank.")
    ap.add_argument("episode", nargs="?", help="e.g. ep007")
    ap.add_argument("sources", nargs="*", help="one or more Gemini share links, Drive links or audio files")
    ap.add_argument("--episode", dest="episode_flag")
    ap.add_argument("--brief", action="store_true", help="write the song request for Gemini")
    ap.add_argument("--fetch", metavar="LINK_OR_FILE", action="append", default=[])
    ap.add_argument("--lock", action="store_true", help="owner approves the current song")
    ap.add_argument("--unlock", action="store_true")
    ap.add_argument("--bpm", type=float, help="with --lock: this episode's target tempo")
    ap.add_argument("--note", default="")
    args = ap.parse_args()
    episode, sources = args.episode_flag or args.episode, args.fetch + args.sources
    if not episode or not (args.brief or sources or args.lock or args.unlock):
        ap.error("usage: song.py ep007 --brief | song.py ep007 <link> [<link> ...] | song.py ep007 --lock [--bpm N]")
    try:
        if args.brief:
            print(f"Song request for Gemini: {brief(episode)}")
            return
        if args.unlock:
            unlock(episode)
            print(f"{episode}: song unlocked; new takes can replace it again")
            return
        if args.lock:
            st = lock(episode, args.bpm, args.note)
            r = check(EPISODES / episode / st["locked"]["file"], _load(EPISODES / episode))
            print(f"{episode}: song locked ({st['locked']['file']}, target {settings(_load(EPISODES / episode))['target_bpm']} "
                  f"BPM): tempo {r['tempo']:.0f}, sung {r['sung']}, " + ("all checks pass" if r["ok"] else "checks: "
                  + ", ".join(k for k in ("tempo_ok", "length_ok", "sung_ok") if not r[k])))
            return
        r = fetch_many(episode, sources)
    except SongProblem as e:
        print(f"STOPPED: {e}")
        sys.exit(1)
    ok = {True: "ok ", False: "FIX"}
    print(f"{'#':>2}  {'tempo':>9}  {'length':>6}  {'sung':<26}  beat  voice  peak   result")
    for i, t in enumerate(r["takes"], 1):
        if "error" in t:
            print(f"{i:>2}  could not read {t['source']}: {t['error']}")
            continue
        sung = ", ".join(f"{_mmss(a)}-{_mmss(b)}" for a, b in t["sung"]) or "none"
        print(f"{i:>2}  {t['tempo']:>4.0f} {ok[t['tempo_ok']]}  {_mmss(t['seconds']):>6}  {sung[:22]:<22} "
              f"{ok[t['sung_ok']]}  {t['beat_clarity']:>4}  {t['vocal_clarity']:>5}  {t['peak_db']:>5}  "
              + ("PASS" if t["ok"] else "fix") + ("   <- kept" if r["installed"] and t is r["best"] else ""))
    best = r["best"]
    print(f"\nTarget: {song_scenes_line(episode)}; {r['took_seconds']} s for {len(r['takes'])} take(s).")
    if r["installed"] and best["ok"]:
        print(f"Song OK: take kept as {r['song']}")
    elif r.get("note"):
        print(f"Kept the earlier song: {r['note']}")
    if "fix_file" in r:
        print(f"\nBest song so far ({r['fix_from']}) isn't perfect yet. Paste this into that Gemini "
              f"chat ({r['fix_file']}):\n")
        print(Path(r["fix_file"]).read_text(encoding="utf-8"))


def song_scenes_line(episode: str) -> str:
    script = _load(EPISODES / episode)
    a, b = _sung_scenes(script)
    return (f"{settings()['target_bpm']} BPM, length {_mmss(episode_seconds(script))}, "
            f"sung {_mmss(a)}-{_mmss(b)}")


if __name__ == "__main__":
    main()
