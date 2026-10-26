"""
Fixed character voices for every episode's dialogue.

Muse makes fresh sound for every clip, so a character's voice would change
from shot to shot. Instead, every scripted line is spoken here in that
character's fixed voice (character_bible.json -> "voice"), timed exactly like
its caption, and Muse is asked for sound effects and ambience only.

Engine: Microsoft Edge neural voices (edge-tts; free, no key). Each line is
cached by text + voice, so a re-run sounds identical and works offline.

Usage (normally called by assemble_episode.py):
  from voices import dialogue_cues, build_dialogue_track
"""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402

CACHE = BASE / "voice_cache"
NARRATOR_NAMES = {"narrator", "all", "everyone", "together"}
EFFECTS = {
    # metallic, slightly wobbly toy-robot sound
    "robot": "aecho=0.8:0.7:8|14:0.5|0.3,vibrato=f=7:d=0.15",
}
MAX_SPEEDUP = 1.25  # squeeze a long line into its slot, but never chipmunk it


class VoiceFailed(Exception):
    pass


def voice_for(speaker: str) -> dict:
    if speaker.strip().lower() in NARRATOR_NAMES:
        return canon.BIBLE.get("narrator_voice") or {"name": "en-US-AriaNeural"}
    try:
        _, entry = canon.resolve(speaker)
    except KeyError:
        raise VoiceFailed(f"no character called {speaker!r} in character_bible.json")
    voice = entry.get("voice")
    if not voice:
        raise VoiceFailed(f"{entry['name']} has no voice in character_bible.json")
    return voice


def dialogue_cues(scenes: list[dict], spans: list[tuple[float, float]]) -> list[dict]:
    """Each scene's lines spread evenly over its shot. Captions and voices both
    use this, so the words on screen match the words heard."""
    cues = []
    for scene, (start, end) in zip(scenes, spans):
        lines = [d for d in scene.get("dialogue") or [] if d.get("line", "").strip()]
        if not lines:
            continue
        step = (end - start) / len(lines)
        for i, d in enumerate(lines):
            cues.append({"start": start + i * step + 0.15, "end": start + (i + 1) * step - 0.15,
                         "speaker": d.get("speaker", "Narrator"), "line": d["line"].strip()})
    return cues


def _ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def captions_srt(cues: list[dict]) -> str:
    return "\n".join(f"{n}\n{_ts(c['start'])} --> {_ts(c['end'])}\n"
                     + "\n".join(textwrap.wrap(c["line"], 38)[:2]) + "\n"
                     for n, c in enumerate(cues, 1))


def _edge_tts(text: str, voice: dict, out_mp3: Path) -> None:
    try:
        import edge_tts
    except ImportError:
        raise VoiceFailed("edge-tts is not installed (pip install edge-tts)")

    async def go():
        kw = {k: voice[k] for k in ("rate", "pitch", "volume") if voice.get(k)}
        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        await edge_tts.Communicate(text, voice["name"], proxy=proxy, **kw).save(str(out_mp3))
    try:
        asyncio.run(go())
    except Exception as e:
        raise VoiceFailed(f"could not voice {text[:40]!r} with {voice['name']}: {e}")
    if not out_mp3.exists() or out_mp3.stat().st_size == 0:
        raise VoiceFailed(f"no audio returned for {text[:40]!r}")


def synth(text: str, voice: dict, cache: Path | None = None, tts=None) -> Path:
    """WAV (48 kHz stereo) of one line in one voice; cached by text + voice."""
    cache, tts = Path(cache or CACHE), tts or _edge_tts
    key = hashlib.sha1(json.dumps([text, voice], sort_keys=True).encode()).hexdigest()[:16]
    wav = cache / f"{key}.wav"
    if wav.exists() and wav.stat().st_size > 0:
        return wav
    cache.mkdir(parents=True, exist_ok=True)
    raw = cache / f"{key}.mp3"
    tts(text, voice, raw)
    af = "aresample=48000,aformat=channel_layouts=stereo"
    if voice.get("effect") in EFFECTS:
        af = EFFECTS[voice["effect"]] + "," + af
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", af, str(wav)], check=True)
    raw.unlink(missing_ok=True)
    return wav


def _duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def build_dialogue_track(cues: list[dict], total: float, out: Path, cache: Path | None = None,
                         tts=None) -> dict:
    """One WAV the length of the episode with every line at its cue time.
    A line longer than its slot is sped up (at most 1.25x); the report lists
    lines that still overrun, so the script can be trimmed."""
    inputs, filters, report = [], [], {"lines": len(cues), "overruns": []}
    for i, c in enumerate(cues):
        wav = synth(c["line"], voice_for(c["speaker"]), cache, tts)
        length, slot = _duration(wav), max(c["end"] - c["start"], 0.5)
        speed = min(max(length / slot, 1.0), MAX_SPEEDUP)
        if length / speed > slot + 0.3:
            report["overruns"].append(f"{c['speaker']}: '{c['line'][:40]}' is {length:.1f}s "
                                      f"for a {slot:.1f}s slot")
        delay = int(c["start"] * 1000)
        inputs += ["-i", str(wav)]
        tempo = f"atempo={speed:.3f}," if speed > 1.0 else ""
        filters.append(f"[{i + 1}:a]{tempo}adelay={delay}|{delay}[l{i}]")
    if not cues:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "anullsrc=r=48000:cl=stereo", "-t", f"{total:.3f}", str(out)], check=True)
        return report
    # A silent base track of the exact episode length anchors the mix; apad's
    # whole_dur is skipped on some ffmpeg builds, so the length must not depend on it.
    inputs = ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo", *inputs]
    mix = "[0:a]" + "".join(f"[l{i}]" for i in range(len(cues)))
    fc = ";".join(filters) + f";{mix}amix=inputs={len(cues) + 1}:normalize=0:duration=first," \
                             f"atrim=0:{total:.3f}[d]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", "[d]",
                    "-ar", "48000", "-ac", "2", str(out)], check=True)
    return report
