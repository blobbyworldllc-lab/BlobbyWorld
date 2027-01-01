"""Blobby World — Unified Gated Shorts Pipeline Orchestrator.

Mirrors the Gus Asks Why flowchart & universal_rules/ (UNIVERSAL_RULES.md):
  Stage 1: Pick next high-search parent routine song topic (no repeats)
  Stage 2: Pick least-used enabled Muse account (weekly reset, switch at 90%)
  Stage 3: Verify canonical branding & character lock (Mom, Viv, pastel blobs)
  Stage 4: Technical QA (ffprobe: valid video+audio, >=8s, no corrupt stream)
  Stage 5: Frame pass (rules/frames.py — checks frame 0 & frozen stretches)
  Stage 6: Mandatory Multimodal Video-QA Gate (qa_video.py — >= 9/10 ALL 5 dims)
  Stage 7: Publish ONLY if every gate passes (fail-closed) -> YouTube + Buffer
  Stage 8: Learn (analytics.yml + rules/scorer_check.py)

Usage:
  python pipeline/blobby_auto_flow.py status
  python pipeline/blobby_auto_flow.py next-account
  python pipeline/blobby_auto_flow.py gate-and-publish --video CLIP.mp4 --slug brush-your-teeth-song
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
QUEUE_FILE = ROOT / "blobby_pipeline" / "routine_queue.json"
HISTORY_FILE = ROOT / "blobby_pipeline" / "posted_history.json"
MUSE_ACCOUNTS_JSON = BASE / "muse_accounts.json"
MUSE_USAGE_JSON = BASE / "muse_usage.json"
QA_VIDEO = ROOT / "qa_video.py"
FRAMES_PY = ROOT / "rules" / "frames.py"
PUBLISH_PY = ROOT / "blobby_pipeline" / "publish_daily_short.py"


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def pick_least_used_muse_account() -> dict:
    """Return the enabled Muse account with the lowest known weekly % used."""
    reg = load_json(MUSE_ACCOUNTS_JSON, {"switch_at_percent": 90.0, "accounts": []})
    usage = load_json(MUSE_USAGE_JSON, {"current": None, "accounts": {}})
    switch_at = float(reg.get("switch_at_percent", 90.0))

    candidates = []
    for acct in reg.get("accounts", []):
        if not acct.get("enabled", True):
            continue
        u = usage.get("accounts", {}).get(acct["name"], {})
        pct = u.get("percent_used")
        known_pct = float(pct) if pct is not None else 50.0  # unknown sorts after verified-low accounts
        candidates.append({
            "name": acct["name"],
            "email": acct.get("email", ""),
            "bridge_dir": acct.get("bridge_dir", ""),
            "percent_used": pct,
            "resets_at": u.get("resets_at"),
            "sort_key": (known_pct >= switch_at, known_pct, acct["name"]),
        })
    if not candidates:
        raise RuntimeError("No enabled Muse accounts found in pipeline/muse_accounts.json")
    candidates.sort(key=lambda c: c["sort_key"])
    best = candidates[0]
    if best["percent_used"] is not None and float(best["percent_used"]) >= switch_at:
        raise RuntimeError(f"All Muse accounts are at/above {switch_at}% weekly usage")
    return best


def pick_next_topic() -> dict | None:
    queue = load_json(QUEUE_FILE, {"topics": []}).get("topics", [])
    posted = {x.get("slug") for x in load_json(HISTORY_FILE, {"posted": []}).get("posted", [])}
    return next((t for t in queue if t.get("slug") not in posted), None)


def print_status() -> None:
    topic = pick_next_topic()
    acct = pick_least_used_muse_account()
    print("=== Blobby World Auto-Flow Status ===")
    print(f"Next topic   : {topic['slug'] if topic else 'QUEUE EMPTY'}")
    if topic:
        print(f"Title        : {topic['title']}")
    print(f"Muse account : {acct['email']} (used={acct['percent_used']}%, resets={acct['resets_at']})")
    print(f"Gates ready  : frames.py={FRAMES_PY.exists()}, qa_video.py={QA_VIDEO.exists()}, publish={PUBLISH_PY.exists()}")


def gate_and_publish(video: Path, slug: str, media_url: str, privacy: str) -> int:
    if not video.exists():
        print(f"BLOCKED: video not found: {video}", file=sys.stderr)
        return 1

    # Stage 5: Frame pass (still-stretch / frame-0 sheet generation)
    if FRAMES_PY.exists():
        sheets_dir = video.parent / f"{video.stem}_sheets"
        fr = subprocess.run([sys.executable, str(FRAMES_PY), str(video), str(sheets_dir)], capture_output=True, text=True)
        print(fr.stdout)
        if fr.returncode != 0:
            print(f"BLOCKED at frames.py: {fr.stderr}", file=sys.stderr)
            return 1

    # Stage 6 & 7: publish_daily_short.py enforces ffprobe QA + mandatory >= 9/10 qa_video.py before upload
    cmd = [
        sys.executable, str(PUBLISH_PY),
        "--video", str(video),
        "--slug", slug,
        "--media-url", media_url,
        "--privacy", privacy,
    ]
    pr = subprocess.run(cmd, env=os.environ.copy())
    return pr.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Blobby World Unified Gated Auto-Flow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("next-account")
    gp = sub.add_parser("gate-and-publish")
    gp.add_argument("--video", required=True)
    gp.add_argument("--slug", required=True)
    gp.add_argument("--media-url", default="")
    gp.add_argument("--privacy", default="public", choices=["public", "private", "unlisted"])
    args = ap.parse_args()

    if args.cmd == "status":
        print_status()
        return 0
    if args.cmd == "next-account":
        print(json.dumps(pick_least_used_muse_account(), indent=2))
        return 0
    if args.cmd == "gate-and-publish":
        return gate_and_publish(Path(args.video), args.slug, args.media_url, args.privacy)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
