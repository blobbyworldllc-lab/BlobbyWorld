"""Blobby World — Multi-Candidate Song Audition & Winner Selector ($0.00).

Enforces the Earworm Song Quality Benchmark for Ep 8+:
  - NEVER settle for the first generated song!
  - Audition 2-3 Gemini-generated MP3 candidates side by side.
  - Hard rejects any track with male vocals or non-female lead (Mom vocal canon).
  - Scores each track against Blobby World's gold-standard earworms:
      * 'Don't Kill Bugs, Herpet!' (7bB7O49AiN4)
      * 'Zoom Around the Room!'    (U3MRXiURp74)
    Weighted rubric:
      hook_earworm (2x) + energy_drop (1x) + story_fun (1x) + singalong (1x) / 5
  - Picks the #1 winner only if weighted_score >= 8.8/10; otherwise requests a fresh batch.

Usage:
  python pipeline/song_selector.py cand1.mp3 cand2.mp3 cand3.mp3
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from google import genai

MIN_WINNER_SCORE = 8.8
PROMPT = """You are a Billboard Kids-Music Producer auditing a candidate song for Blobby World.
Benchmark against catchy, high-energy, chanted earworm kids songs (memorable character chant hook,
playful storytelling, punchy verse-to-chorus energy drop, super fun to sing in the car).

Listen to the entire track and return ONLY valid JSON:
{
  "lead_vocal_gender": "female" | "male" | "mixed" | "instrumental",
  "has_male_vocal": true | false,
  "hook_earworm_score": <1-10>,
  "energy_drop_score": <1-10>,
  "story_fun_score": <1-10>,
  "singalong_score": <1-10>,
  "catchy_hook_quote": "<exact repeated chorus hook line>",
  "verdict_note": "<1 concise sentence: why it's a hit or why it feels flat>"
}"""


def score_song(client: genai.Client, path: Path) -> dict:
    up = client.files.upload(file=str(path))
    while up.state.name == "PROCESSING":
        time.sleep(2)
        up = client.files.get(name=up.name)
    resp = None
    last_err = None
    for m in ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite"):
        try:
            resp = client.models.generate_content(
                model=m,
                contents=[up, PROMPT],
                config={"response_mime_type": "application/json"},
            )
            break
        except Exception as exc:
            last_err = exc
            time.sleep(2)
    if resp is None:
        raise last_err
    d = json.loads(resp.text)
    weighted = (
        2 * float(d.get("hook_earworm_score", 0))
        + float(d.get("energy_drop_score", 0))
        + float(d.get("story_fun_score", 0))
        + float(d.get("singalong_score", 0))
    ) / 5.0
    rejected = bool(d.get("has_male_vocal")) or d.get("lead_vocal_gender") != "female"
    d["file"] = str(path)
    d["weighted_score"] = round(weighted, 2)
    d["voice_canon_ok"] = not rejected
    d["eligible"] = (not rejected) and (weighted >= MIN_WINNER_SCORE)
    return d


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python pipeline/song_selector.py cand1.mp3 [cand2.mp3 cand3.mp3]", file=sys.stderr)
        return 2
    key = (os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")).split(",")[0].strip()
    if not key:
        print("GEMINI_API_KEYS not set", file=sys.stderr)
        return 1
    client = genai.Client(api_key=key)
    results = [score_song(client, Path(p)) for p in sys.argv[1:]]
    results.sort(key=lambda r: (r["voice_canon_ok"], r["weighted_score"]), reverse=True)
    winner = results[0] if results and results[0]["eligible"] else None
    print(json.dumps({"min_score": MIN_WINNER_SCORE, "winner": winner, "candidates": results}, indent=2))
    return 0 if winner else 1


if __name__ == "__main__":
    raise SystemExit(main())
