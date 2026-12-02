"""Pick the narrator by ear before a batch: say one Gus line with each candidate male voice, have Gemini listen
to all of them and score how natural and fitting each sounds. Writes pub/voice_pick/{<name>.wav, pick.json}.

  python -m daily.voice_pick --out pub
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import wave
from pathlib import Path

import numpy as np

LINE = ("Why is every lighthouse on North Carolina's coast painted differently? Here's the thing: "
        "sailors had no GPS, so each tower wore its own pattern. Spirals, diamonds, checkers. "
        "One look, and you knew exactly where you were.")
CANDIDATES = [("kokoro", "af_heart"), ("kokoro", "am_michael"), ("kokoro", "am_fenrir"), ("kokoro", "am_puck"), ("kokoro", "am_eric"),
              ("edge", "en-US-AndrewNeural"), ("edge", "en-US-BrianNeural"), ("edge", "en-US-ChristopherNeural")]
SCHEMA = {"type": "object", "required": ["scores"], "properties": {"scores": {"type": "array", "items": {
    "type": "object", "required": ["name", "natural", "fit", "notes"],
    "properties": {"name": {"type": "string"}, "natural": {"type": "integer"}, "fit": {"type": "integer"},
                   "notes": {"type": "string"}}}}}}
PROMPT = """You are casting the narrator for "Gus Asks Why", YouTube Shorts where a curious, friendly cartoon MAN
asks a "why" question and answers it in under a minute. Listen to each labelled clip (same script, different
voices). Score each 1-10: "natural" = how much it sounds like a real person talking (rhythm, emphasis,
no robotic pitch or odd pauses); "fit" = how well it suits a warm, curious adult man that keeps viewers
watching (the af_heart clip is a woman's voice, our current narrator; score it too, for comparison).
Be strict and compare them against each other. Give "notes" in one short line."""


def wav_bytes(a: np.ndarray, sr: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="pub")
    a = ap.parse_args(argv)
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import tts
    from daily.gemini import Gemini
    d = Path(a.out) / "voice_pick"
    d.mkdir(parents=True, exist_ok=True)
    parts, made = [{"text": PROMPT}], []
    for engine, voice in CANDIDATES:
        name = f"{engine}:{voice}"
        try:
            audio = tts.say(LINE, voice=voice, speed=1.0, engine=engine)
        except Exception as e:
            print(f"{name}: failed {e}")
            continue
        b = wav_bytes(audio, tts.SR)
        (d / f"{voice}.wav").write_bytes(b)
        parts += [{"text": f"Clip {name}"}, {"inline_data": {"mime_type": "audio/wav",
                                                              "data": base64.b64encode(b).decode()}}]
        made.append(name)
    res = Gemini().generate_json(parts, SCHEMA, temperature=0.0)
    scores = sorted(res["scores"], key=lambda s: -(s["natural"] * 2 + s["fit"]))
    men = [s for s in scores if "af_heart" not in s["name"]]
    out = {"made": made, "scores": scores, "pick_male": men[0]["name"] if men else None}
    (d / "pick.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
