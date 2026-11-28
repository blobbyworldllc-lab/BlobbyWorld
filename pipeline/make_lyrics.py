"""
Sing-along words for a finished song, made from the song itself.

The VM's weekly run calls this for every song in the media library that has no
lyrics file yet: it listens to the song with faster-whisper (free, runs on the
VM's CPU, no account), takes the time of every sung word and writes short
caption lines to media/song--<slug>.auto.srt. A hand-made song--<slug>.srt
(pushed with push_media.py) always wins over the automatic one.

Automatic words can be wrong on a sung line, so the weekly report says which
songs use them; the owner sees them in the private compilation before release.

  python pipeline/make_lyrics.py <song.mp4> [out.srt]      (laptop or VM)
"""

from __future__ import annotations  # the VM may run Python 3.9

import re
import sys
from pathlib import Path

MODEL = "small.en"       # good on clear sung vocals; ~0.5 GB, CPU int8
MAX_WORDS = 7            # words on one caption line
MAX_CHARS = 38
GAP = 0.7                # a pause this long (s) starts a new line
MIN_WORDS = 20           # fewer words heard than this: no sing-along for the song
MIN_PROB = 0.45          # mean word confidence below this: not trusted


class LyricsProblem(Exception):
    """The song gave no usable words; the message says why."""


def transcribe(path: Path, model_name: str = MODEL) -> list[dict]:
    """Every sung word with its start, end and confidence."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise LyricsProblem("faster-whisper is not installed")
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=2)
    segments, _ = model.transcribe(str(path), language="en", word_timestamps=True,
                                   vad_filter=False, beam_size=5,
                                   condition_on_previous_text=False)
    words = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append({"word": text, "start": float(w.start), "end": float(w.end),
                              "prob": float(getattr(w, "probability", 1.0))})
    return words


def lines(words: list[dict]) -> list[dict]:
    """Group words into caption lines: a new line after a pause, at the end of a
    sentence, or when the line is full."""
    out, cur = [], []
    for w in words:
        if cur:
            text = " ".join(x["word"] for x in cur + [w])
            if (w["start"] - cur[-1]["end"] > GAP or len(cur) >= MAX_WORDS or len(text) > MAX_CHARS
                    or re.search(r"[.!?]$", cur[-1]["word"])):
                out.append(cur)
                cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    result = []
    for i, ln in enumerate(out):
        start = ln[0]["start"]
        end = ln[-1]["end"] + 0.4
        if i + 1 < len(out):
            end = min(end, out[i + 1][0]["start"] - 0.05)
        result.append({"start": start, "end": max(end, start + 0.6),
                       "text": " ".join(x["word"] for x in ln)})
    return result


def _ts(sec: float) -> str:
    ms = int(round(max(sec, 0) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def to_srt(caps: list[dict]) -> str:
    return "".join(f"{i}\n{_ts(c['start'])} --> {_ts(c['end'])}\n{c['text']}\n\n"
                   for i, c in enumerate(caps, 1))


def check(words: list[dict]) -> None:
    if len(words) < MIN_WORDS:
        raise LyricsProblem(f"only {len(words)} words heard")
    mean = sum(w["prob"] for w in words) / len(words)
    if mean < MIN_PROB:
        raise LyricsProblem(f"words heard with low confidence ({mean:.2f})")


def make(song: Path, out: Path, transcriber=transcribe) -> Path:
    words = transcriber(song)
    check(words)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(to_srt(lines(words)), encoding="utf-8")
    tmp.replace(out)
    return out


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    song = Path(argv[0])
    out = Path(argv[1]) if len(argv) > 1 else song.with_suffix(".srt")
    try:
        print(f"wrote {make(song, out)}")
    except LyricsProblem as e:
        print(f"no lyrics file: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
