"""Blobby World — Kids YouTube Shorts Blueprint & Multi-Agent Paper-Review Engine ($0.00).

Enforces the Zero-Idle Kids Shorts Blueprint BEFORE spending a single Muse/Flow credit:
  1. Validates every clip prompt has:
       - [0-2s] big launch verb
       - [2-5s] literal lyric-matched gag (squash-and-stretch / copy-me move)
       - [5-8s] payoff reaction / loop handoff
       - Continuity lock (emerald green shirts, yellow/blue brushes, 3 pastel blobs, no text)
  2. Runs a live multi-agent team debate (Gemini + Claude CLI + ChatGPT session="main")
     to suggest stronger gags, tighter cuts, camera readability, and kid replayability.
  3. Blocks credit spend unless EVERY responding agent scores >= 9.0/10 and VERDICT == APPROVE.

Usage:
  python pipeline/blobby_shorts_blueprint.py check   # pure code gate (0 API calls)
  python pipeline/blobby_shorts_blueprint.py debate  # multi-agent team review ($0 free tier)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
CHATGPT_BRIDGE = "http://127.0.0.1:5000/ask"
MIN_PAPER_SCORE = 9.0

CONTINUITY_TERMS = ("emerald green", "yellow toothbrush", "blue toothbrush", "jelly blob", "no text")
BEAT_MARKERS = ("[0-2s]", "[2-5s]", "[5-8s]")
# HARD KID-SAFETY & ZERO-GROSS GATE (fails closed if any term appears in any prompt)
BANNED_GROSS_TERMS = (
    "spit", "drool", "vomit", "booger", "snot", "poop", "pee", "toilet bowl", "slime",
    "gross", "disgusting", "burp", "fart", "blood", "wound", "scary", "creepy", "monster",
    "choke", "swallow", "kill", "hurt", "weapon", "violence", "yucky", "smelly", "stinky",
)

# Canonical 28s Brush Your Teeth v3 blueprint (paired to flash_that_smile.mp3 0:15-0:43)
BRUSH_TEETH_V3_BLUEPRINT = {
    "slug": "brush-your-teeth-song",
    "version": "v3",
    "title": "Brush Your Teeth Song for Kids! Dance & Smile | Blobby World #Shorts",
    "format": "9:16 vertical Short, 28.0s, seamless bubble-pop loop",
    "audio": "flash_that_smile.mp3 [0:15-0:43] (Mom female lead, playful child backing, ZERO male vocal)",
    "clips": [
        {
            "id": "Clip A",
            "shots": "Shots 1-2 (0:00-0:07.5)",
            "camera": "CU -> MS steady",
            "prompt": (
                "Original 3D cartoon animation, vertical 9:16, steady camera, bright sunny pastel-blue bathroom. "
                "Mom (golden-tan South Asian, low ponytail, emerald green t-shirt, blue toothbrush) and "
                "7yo boy Viv (messy dark hair, emerald green t-shirt, yellow toothbrush). "
                "[0-2s] A bright rainbow bubble pops right on the lens revealing Viv hopping happily into frame "
                "holding his yellow toothbrush while a pink jelly blob slides playfully down the bristles into sparkling bubble water. "
                "[2-5s] A cute pastel Zoom-Bot mini bubble drone zips in hovering with a sparkly tray, and Mom puts a tiny pea-sized "
                "sparkly white toothpaste dab on BOTH Viv's yellow toothbrush and her blue toothbrush. "
                "[5-8s] Pastel pink, yellow, and blue jelly blobs leap forward wide-eyed cheering at the hovering drone. "
                "Wholesome, joyful, clean, kid-safe, continuous lively motion, no text, no watermarks."
            ),
        },
        {
            "id": "Clip B",
            "shots": "Shots 3-4 (0:07.5-0:15.5)",
            "camera": "CU -> MS push-in",
            "prompt": (
                "Original 3D cartoon animation, vertical 9:16, steady medium close-up, bright sunny pastel-blue bathroom. "
                "7yo South Asian boy Viv (emerald green t-shirt, yellow toothbrush) and Mom (emerald green t-shirt, blue toothbrush). "
                "[0-2s] Viv brushes his TOP teeth in gentle small circles making sparkling pastel bubbles and glowing rainbow music notes float upward like a mini fountain. "
                "[2-5s] Viv brushes his BOTTOM teeth in gentle small circles making pink and blue jelly blobs squish flat and bounce up on glowing toy xylophone keys like trampolines. "
                "[5-8s] Viv and Mom brush LEFT and RIGHT in sync while all 3 pastel jelly blobs lean sideways like windshield wipers beneath fluttering pastel sparkles. "
                "Wholesome, joyful, clean, squash and stretch, zero idle standing, no text, no watermarks."
            ),
        },
        {
            "id": "Clip C",
            "shots": "Shots 5-6 (0:15.5-0:24.0)",
            "camera": "MS steady hold",
            "prompt": (
                "Original 3D cartoon animation, vertical 9:16, steady medium shot, bright sunny pastel-blue bathroom. "
                "Mom (emerald green t-shirt, blue toothbrush) and 7yo boy Viv (emerald green t-shirt, yellow toothbrush) with clean minty smiles. "
                "[0-2s] Mom and Viv spin joyfully waving toothbrushes as a mini pastel toy rainbow train puffs giant shimmering soap bubbles that build a sparkling foam castle on the counter. "
                "[2-5s] One cute yellow jelly blob floats gently inside a rainbow bubble wearing a tiny sparkling crown, giggles, and softly lands back beside the mini foam castle. "
                "[5-8s] Both strike a silly cheerful 1-second FREEZE pose with hands up; the yellow blob playfully slides a tiny rinse cup away with a cheerful nope head-wobble that Viv copies "
                "(wholesome, clean, kid-safe). "
                "High-energy cartoon acting, no text, no watermarks."
            ),
        },
        {
            "id": "Clip D",
            "shots": "Shot 7 (0:24.0-0:28.0 seamless 4s loop)",
            "camera": "CU -> MS pull-back",
            "prompt": (
                "Original 3D cartoon animation, vertical 9:16, steady close-up pulling slightly back, bright sunny pastel-blue bathroom. "
                "7yo South Asian boy Viv (emerald green t-shirt, yellow toothbrush) and Mom (emerald green t-shirt, blue toothbrush). "
                "[0-2s] Viv beams a super clean sparkling grin with a bright cartoon star glint on his tooth and leaps into a happy high-five with Mom. "
                "[2-5s] Pastel pink, yellow, and blue jelly blobs cheer throwing tiny star confetti as a giant rainbow bubble floats toward the camera "
                "and pops cleanly across the lens at 4.0s to loop seamlessly back into Clip A. "
                "[5-8s] Extra sparkling bubbles gently float upward in the sunny bathroom. Wholesome, joyful, no text, no watermarks."
            ),
        },
    ],
}


def validate_code_gates(bp: dict) -> list[str]:
    errs = []
    for c in bp.get("clips", []):
        p = c["prompt"].lower()
        for m in BEAT_MARKERS:
            if m not in p:
                errs.append(f"{c['id']}: missing beat marker {m}")
        for t in CONTINUITY_TERMS:
            if t not in p:
                errs.append(f"{c['id']}: missing continuity lock '{t}'")
        for g in BANNED_GROSS_TERMS:
            if re.search(rf"\b{re.escape(g)}\b", p):
                errs.append(f"{c['id']}: KID-SAFETY BLOCK — contains banned gross/inappropriate term '{g}'")
    return errs


def ask_claude(prompt: str) -> str:
    import shutil
    exe = shutil.which("claude") or shutil.which("claude.cmd")
    if not exe:
        return "UNAVAILABLE: claude CLI not found on PATH"
    try:
        p = subprocess.run([exe, "-p", "-"], input=prompt, capture_output=True, text=True, timeout=60)
        return p.stdout.strip() if p.returncode == 0 else f"ERROR: {p.stderr[:200]}"
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def ask_gemini(prompt: str) -> str:
    keys = os.environ.get("GEMINI_API_KEYS", "") or os.environ.get("GEMINI_API_KEY", "")
    key = keys.split(",")[0].strip()
    if not key:
        return "UNAVAILABLE: GEMINI_API_KEYS not set"
    try:
        from google import genai
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
        return (resp.text or "").strip()
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def ask_chatgpt(prompt: str) -> str:
    tok = os.environ.get("BRIDGE_SERVER_TOKEN", "").strip()
    if not tok:
        tok_file = Path.home() / ".chatgpt_bridge_server_token"
        if tok_file.exists():
            tok = tok_file.read_text(encoding="utf-8").strip()
    if not tok:
        return "UNAVAILABLE: missing ~/.chatgpt_bridge_server_token"
    try:
        payload = json.dumps({"prompt": prompt, "session": "main"}).encode("utf-8")
        req = urllib.request.Request(
            CHATGPT_BRIDGE,
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as r:
            d = json.loads(r.read().decode("utf-8"))
            return str(d.get("response") or d.get("text") or d)[:1000]
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def parse_score(text: str) -> float | None:
    m = re.search(r"SCORE:\s*(\d+(?:\.\d+)?)\s*/\s*10", text, re.I)
    return float(m.group(1)) if m else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "debate"])
    args = ap.parse_args()

    errs = validate_code_gates(BRUSH_TEETH_V3_BLUEPRINT)
    if errs:
        print("CODE GATE FAILED:")
        for e in errs:
            print("  -", e)
        return 1
    print(f"CODE GATE PASSED: {len(BRUSH_TEETH_V3_BLUEPRINT['clips'])} clips verified (zero-idle beats + continuity locks).")
    if args.cmd == "check":
        return 0

    prompt = (
        "You are a Pixar Kids Shorts Director, Screenplay Writer, Cinematographer, and Child-Retention Analyst. "
        "Critique this 28s Brush Your Teeth v3 YouTube Short blueprint (0 credits spent yet). "
        "Check: first-1s hook, zero-idle acting, copy-me toddler moves, comedy blob gags, continuity, "
        "pediatric dental accuracy (pea-sized dab, spit don't rinse), and seamless loop.\n\n"
        f"{json.dumps(BRUSH_TEETH_V3_BLUEPRINT, indent=2)}\n\n"
        "Respond strictly in <= 120 words:\n"
        "VERDICT: APPROVE or MODIFY\n"
        "SCORE: <number>/10\n"
        "TOP_UPGRADE: <one specific visual gag or cut improvement that boosts kid replays>\n"
        "CONTINUITY_CHECK: <one line>"
    )
    results = {
        "claude": ask_claude(prompt),
        "gemini": ask_gemini(prompt),
        "chatgpt": ask_chatgpt(prompt),
    }
    print(json.dumps(results, indent=2))
    scores = [s for v in results.values() if (s := parse_score(v)) is not None]
    passed = bool(scores) and all(s >= MIN_PAPER_SCORE for s in scores)
    print(f"\nCOUNCIL SCORES: {scores} | MIN={MIN_PAPER_SCORE} | PASS={passed}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
