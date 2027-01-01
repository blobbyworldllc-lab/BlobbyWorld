#!/usr/bin/env python3
"""
Pre-Upload Multimodal Video-QA Gate (9/10+ threshold).
Uploads the rendered .mp4 to Gemini (video + audio) and scores:
  1. logic_score (script & factual consistency)
  2. av_sync_score (visuals/animations match spoken dialogue)
  3. typography_score (captions/pill-box legible, typo-free, unclipped)
  4. animation_score (no flickering, frozen frames, or visual glitches)
  5. audio_score (clear voiceover, no clipping/overlap)
Exits 0 only if all scores >= 9 and pass == true; otherwise exits 1 to trigger regeneration.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from google import genai

MIN_SCORE = 9
RUBRIC_PROMPT = """You are a strict YouTube Shorts QA Director. Watch the entire video and listen to the audio.
Score each dimension from 1 to 10 (integer):
1. logic_score: Are facts, numbers, and narrative logically consistent?
2. av_sync_score: Do the visuals/animations match the spoken dialogue at every moment?
3. typography_score: Are all captions/pill-boxes typo-free, legible, and unclipped?
4. animation_score: Is motion smooth with zero flickering, frozen frames, or glitches?
5. audio_score: Is the voiceover/sound clear with no clipping or awkward overlap?
6. kid_safety_score: Is EVERY frame 100% wholesome and appropriate for young kids (ages 2-6)? Score <= 4 if ANY gross scene (spitting/drool/slime/boogers/poop), scary face, violence, or inappropriate/non-kid-safe visual appears.

Return ONLY valid JSON:
{
  "logic_score": <1-10>,
  "av_sync_score": <1-10>,
  "typography_score": <1-10>,
  "animation_score": <1-10>,
  "audio_score": <1-10>,
  "kid_safety_score": <1-10>,
  "pass": <true if ALL 6 scores >= 9 else false>,
  "critique": "<specific timestamped fixes if any score < 9, else 'OK'>"
}"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Multimodal Video-QA Gate (9/10+)")
    parser.add_argument("video", type=Path, help="Path to rendered .mp4")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEYS", "").split(",")[0].strip()
    if not api_key:
        print("GEMINI_API_KEYS not set", file=sys.stderr)
        return 1

    client = genai.Client(api_key=api_key)
    uploaded = client.files.upload(file=str(args.video))
    while uploaded.state.name == "PROCESSING":
        time.sleep(3)
        uploaded = client.files.get(name=uploaded.name)

    resp = None
    last_err = None
    for model_name in ("gemini-3.5-flash-lite", "gemini-helium", "gemini-3.1-flash-lite"):
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=[uploaded, RUBRIC_PROMPT],
                    config={"response_mime_type": "application/json"},
                )
                break
            except Exception as exc:
                last_err = exc
                time.sleep(3)
        if resp is not None:
            break
    if resp is None:
        raise last_err
    result = json.loads(resp.text)
    print(json.dumps(result, indent=2))

    scores = [
        result.get("logic_score", 0),
        result.get("av_sync_score", 0),
        result.get("typography_score", 0),
        result.get("animation_score", 0),
        result.get("audio_score", 0),
        result.get("kid_safety_score", 0),
    ]
    passed = bool(result.get("pass")) and all(s >= MIN_SCORE for s in scores)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
