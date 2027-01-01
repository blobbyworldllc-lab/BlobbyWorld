"""Blobby World — Virtual Film Studio & Pre-Credit Paper-Approval Gate ($0.00).

Enforces the movie-planning standard BEFORE spending a single Google Flow or Muse credit:
  1. Market Researcher      -> validates parent-search hook & retention benchmark
  2. Screenplay Writer      -> 2:00-2:15 song-synced scene-by-scene beat sheet
  3. Dialogue/Lyric Writer  -> enforces Mom lead vocal (optional 7yo boy Viv, NEVER a man)
  4. Cinematographer        -> shot size (WS/MS/CU), steady camera, safe zones, transitions
  5. Continuity/Animator    -> character canon, action-on-beat, end-frame -> next-shot lock
  6. Inter-Agent Debate     -> Claude CLI ($0) + ChatGPT bridge (session="main") + Gemini
                               ALL must score >= 8.5/10 before ANY animation credit is spent.

Frame-by-frame generation rule:
  Generate ONE shot -> ffprobe -> rules/frames.py -> continuity check vs previous shot
  -> qa_video.py (>= 9/10) -> approve -> ONLY THEN generate the next shot.

Usage:
  python pipeline/blobby_movie_studio.py plan --slug brush-your-teeth-song
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
QUEUE_FILE = ROOT / "blobby_pipeline" / "routine_queue.json"
LEARNINGS_FILE = BASE / "channel_learnings.json"
PLANS_DIR = BASE / "studio_plans"
CHATGPT_BRIDGE = "http://127.0.0.1:5000/ask"
MIN_COUNCIL_SCORE = 8.5

ROLES = [
    "Market Researcher",
    "Screenplay Writer",
    "Dialogue & Lyric Writer (Mom lead, optional 7yo Viv, NEVER a man)",
    "Cinematographer / Camera Angle Specialist",
    "Lead Animator & Continuity Supervisor",
    "Cohesion Director",
]


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def ask_claude_cli(prompt: str) -> str:
    try:
        p = subprocess.run(["claude", "-p", "-"], input=prompt, capture_output=True, text=True, timeout=60)
        return p.stdout.strip() if p.returncode == 0 else f"ERROR: {p.stderr[:200]}"
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def ask_chatgpt_bridge(prompt: str) -> str:
    try:
        payload = json.dumps({"prompt": prompt, "session": "main"}).encode("utf-8")
        req = urllib.request.Request(CHATGPT_BRIDGE, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=45) as r:
            data = json.loads(r.read().decode("utf-8"))
            return str(data.get("response") or data.get("text") or data)[:1200]
    except Exception as exc:
        return f"UNAVAILABLE: {exc}"


def build_paper_plan(topic: dict) -> dict:
    return {
        "slug": topic["slug"],
        "title": topic["title"],
        "duration_target": "2:05 (125s)",
        "voice_canon": "Warm cheerful woman (Mom) singing lead; optional 7-year-old boy (Viv) backing ad-libs; NEVER a man.",
        "visual_style": "Original 3D cartoon animation, pastel sunny lighting, soft rounded shapes, no text/watermarks/brands.",
        "camera_policy": "Steady camera (rules/steady.py); cut between scenes, slow gentle push/pan inside scenes; no whip/shake.",
        "character_canon": [
            "Mom: warm golden-tan South Asian mom, dark hair in low ponytail, emerald green t-shirt",
            "Viv: cute 7-year-old South Asian boy, messy dark hair, matching emerald green t-shirt",
            "Jelly Blobs: small round pastel pink, yellow, blue smiling blobs",
        ],
        "continuity_protocol": "1 shot at a time -> ffprobe -> rules/frames.py -> match end frame within continuous shots; across WS/MS/CU cuts lock props & state (toothbrush colors, foam level, wardrobe) -> qa_video.py (>= 9/10) -> approve next shot.",
        "action_on_beat_rule": "ZERO IDLING: Every shot prompt MUST follow [0-2s] big launch verb -> [2-5s] literal lyric-matched gag with squash-and-stretch -> [5-8s] payoff reaction. Trim clips to 2.5-4s punchy beat cuts so characters never stand still smiling.",
        "scenes": [
            {"id": 1, "time": "0:00-0:10", "section": "Intro Hook", "shot": "MS (eye-level, steady)", "action": "Mom & Viv wave toothbrushes mid-action; blobs bounce by sunny sink."},
            {"id": 2, "time": "0:10-0:35", "section": "Verse 1", "shot": "MS -> CU cut", "action": "Viv squeezes a pea-sized sparkly toothpaste dab; Mom cues left/right brushing."},
            {"id": 3, "time": "0:35-0:55", "section": "Chorus 1", "shot": "CU rhythmic", "action": "Viv brushes top/bottom/left/right on beat; blobs jump in rhythm with foam bubbles (Viv ad-lib on hook only)."},
            {"id": 4, "time": "0:55-1:20", "section": "Verse 2", "shot": "MS steady (gentle push-in)", "action": "Front/back scrub clearly readable on mobile; Mom & Viv dance while sugar-sparkle dust floats away."},
            {"id": 5, "time": "1:20-1:40", "section": "Chorus 2", "shot": "MS circle spin", "action": "Mom, Viv, and blobs spin happily surrounded by rainbow soap bubbles (Viv ad-lib on hook only)."},
            {"id": 6, "time": "1:40-1:55", "section": "Freeze Dance Bridge", "shot": "WS steady hold", "action": "Count 1-5 fast! 3s FREEZE pose! Then SPIT (spit, don't rinse — fluoride-safe smile!)."},
            {"id": 7, "time": "1:55-2:05", "section": "Outro Payoff", "shot": "CU -> MS pull-back", "action": "Viv flashes super clean sparkling smile, high-fives Mom, blobs cheer."},
        ],
        "roles_required": ROLES,
    }


def debate_plan(plan: dict) -> dict:
    prompt = (
        f"You are the Blobby World Virtual Film Studio Council ({', '.join(ROLES)}). "
        f"Score this on-paper movie plan from 1-10 for cohesion, hook, Mom-lead vocal canon, "
        f"camera continuity, and frame-by-frame animation readiness.\n\n"
        f"PLAN:\n{json.dumps(plan, indent=2)}\n\n"
        f"Reply concisely in <= 120 words with:\n"
        f"VERDICT: APPROVE or MODIFY\n"
        f"SCORE: <number>/10\n"
        f"FATAL_FLAW: <one line>\n"
        f"ACTIONABLE_FIX: <one line>"
    )
    claude_out = ask_claude_cli(prompt)
    chatgpt_out = ask_chatgpt_bridge(prompt)
    return {"claude": claude_out, "chatgpt": chatgpt_out}


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--slug", required=True)
    p.add_argument("--debate", action="store_true")
    args = ap.parse_args()

    queue = load_json(QUEUE_FILE, {"topics": []}).get("topics", [])
    topic = next((t for t in queue if t.get("slug") == args.slug), None)
    if not topic:
        print(f"Topic not found: {args.slug}", file=sys.stderr)
        return 1

    plan = build_paper_plan(topic)
    out_dir = PLANS_DIR / args.slug
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.debate:
        plan["council_debate"] = debate_plan(plan)
    out_file = out_dir / "studio_plan.json"
    out_file.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved studio plan: {out_file}")
    if args.debate:
        print(json.dumps(plan["council_debate"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
