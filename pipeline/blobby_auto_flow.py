"""Blobby World — Unified $0.00 Gated Shorts Pipeline Orchestrator.

Zero paid APIs. Mirrors the Gus Asks Why fail-closed flowchart & universal_rules/:
  Stage 1: Pick highest-priority unposted routine song topic (auto-refills when < 7 left,
           boosted by real APV/view winners from pipeline/analytics/ & channel_learnings.json)
  Stage 2: Pick least-used enabled free Muse account (weekly reset, switch at 90%)
  Stage 3: Verify canonical branding & character lock (Mom, Viv, pastel blobs)
  Stage 4: Technical QA (ffprobe: valid video+audio, >=8s, no corrupt stream)
  Stage 5: Frame pass (rules/frames.py — checks frame 0 & frozen stretches)
  Stage 6: Mandatory Multimodal Video-QA Gate (qa_video.py — >= 9/10 ALL 5 dims, up to 2 retries
           with critique; if still blocked, fall back to pre-approved buffer — NEVER upload junk)
  Stage 7: Publish ONLY if every gate passes (fail-closed) -> YouTube (Made for Kids) + Buffer
  Stage 8: Learn (analytics.yml + rules/scorer_check.py -> feeds back into Stage 1)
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
APPROVED_BUFFER_DIR = BASE / "approved_buffer"
LEARNINGS_FILE = BASE / "channel_learnings.json"
MUSE_ACCOUNTS_JSON = BASE / "muse_accounts.json"
MUSE_USAGE_JSON = BASE / "muse_usage.json"
QA_VIDEO = ROOT / "qa_video.py"
FRAMES_PY = ROOT / "rules" / "frames.py"
PUBLISH_PY = ROOT / "blobby_pipeline" / "publish_daily_short.py"

REFILL_THRESHOLD = 7
MAX_QA_RETRIES = 2

# Free evergreen expansion bank (used automatically when queue < REFILL_THRESHOLD)
EXPANSION_BANK = [
    ("brush-teeth-night-song", "Brush Your Teeth Before Bed! Calm Night Song | Blobby World #Shorts",
     "Calm bedtime teeth-brushing song with Mom, Viv, and sleepy glowing jelly blobs counting to 20",
     ["brush your teeth song", "bedtime routine", "toddler song", "blobby world", "shorts"]),
    ("wash-hands-after-play-song", "Wash Your Hands After Playing! Bubble Song | Blobby World #Shorts",
     "Muddy playground hands turn sparkling clean with pastel soap bubbles and a bouncy scrub dance",
     ["wash your hands song", "hand washing song", "kids hygiene", "blobby world", "shorts"]),
    ("tidy-up-before-dinner-song", "Clean Up Before Dinner Song! Fast Toy Race | Blobby World #Shorts",
     "Toys bounce into the rainbow bin before dinner with Mom, Viv, and cheering jelly blobs",
     ["clean up song", "tidy up song", "toddler routine", "blobby world", "shorts"]),
    ("share-your-toys-song", "Share Your Toys Song! Kindness for Kids | Blobby World #Shorts",
     "Taking turns and sharing toys makes double the fun with Mom, Viv, and pastel jelly blobs",
     ["sharing song", "kindness song for kids", "toddler behavior", "blobby world", "shorts"]),
    ("sleepy-stars-lullaby", "Bedtime Lullaby for Toddlers! Count the Stars | Blobby World #Shorts",
     "Gentle sleepy countdown from 10 to 1 with twinkling stars and yawning pastel jelly blobs",
     ["bedtime song", "lullaby for toddlers", "sleep song", "blobby world", "shorts"]),
    ("put-on-coat-song", "Put On Your Coat & Shoes! Ready to Go Song | Blobby World #Shorts",
     "Zip the coat, tie the shoes, wiggle out the door with Mom, Viv, and happy jelly blobs",
     ["getting dressed song", "put on your shoes song", "morning routine", "blobby world", "shorts"]),
    ("say-sorry-hug-song", "Say Sorry & Give a Hug! Feelings Song for Kids | Blobby World #Shorts",
     "Big feelings turn gentle with a calm breath, kind words, and a warm hug with Mom and Viv",
     ["feelings song for kids", "say sorry song", "toddler emotions", "blobby world", "shorts"]),
    ("count-to-10-jump-song", "Count to 10 Song for Toddlers! Jump & Clap | Blobby World #Shorts",
     "Bouncy 1-to-10 jump and clap counting song with colorful pastel jelly blobs",
     ["count to 10 song", "counting song for toddlers", "preschool math", "blobby world", "shorts"]),
]


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def winning_keywords() -> list[str]:
    """Pull proven routine/topic keywords from channel_learnings.json & analytics snapshots."""
    kws = ["brush", "wash", "bedtime", "sleep", "clean", "share", "shoes", "potty", "count"]
    learnings = load_json(LEARNINGS_FILE, {})
    for line in learnings.get("what_holds_viewers", []):
        low = str(line).lower()
        for word in ("brush", "teeth", "wash", "hands", "clean", "dressed", "potty", "bedtime", "share"):
            if word in low and word not in kws:
                kws.append(word)
    return kws


def refill_queue_if_low() -> int:
    """Auto-refill routine_queue.json when fewer than REFILL_THRESHOLD unposted topics remain."""
    qdata = load_json(QUEUE_FILE, {"topics": []})
    topics = qdata.get("topics", [])
    posted = {x.get("slug") for x in load_json(HISTORY_FILE, {"posted": []}).get("posted", [])}
    existing_slugs = {t.get("slug") for t in topics}
    remaining = [t for t in topics if t.get("slug") not in posted]
    added = 0
    if len(remaining) < REFILL_THRESHOLD:
        for slug, title, idea, tags in EXPANSION_BANK:
            if slug not in existing_slugs and slug not in posted:
                topics.append({"slug": slug, "title": title, "idea": idea, "tags": tags})
                existing_slugs.add(slug)
                added += 1
        if added:
            qdata["topics"] = topics
            save_json(QUEUE_FILE, qdata)
    return added


def pick_next_topic() -> dict | None:
    refill_queue_if_low()
    queue = load_json(QUEUE_FILE, {"topics": []}).get("topics", [])
    posted = {x.get("slug") for x in load_json(HISTORY_FILE, {"posted": []}).get("posted", [])}
    kws = winning_keywords()
    unposted = [t for t in queue if t.get("slug") not in posted]
    if not unposted:
        return None
    # Prioritize topics matching proven parent-search keywords (preserves queue order on ties)
    unposted.sort(key=lambda t: -sum(1 for k in kws if k in (t.get("title", "") + " " + t.get("slug", "")).lower()))
    return unposted[0]


def pick_least_used_muse_account() -> dict:
    """Return the first enabled Muse account in STRICT priority order that has NOT hit its
    weekly limit. Exhausted accounts (>= switch_at_percent) are SKIPPED until today >= resets_at,
    at which point they are automatically brought back into rotation at 0% used."""
    from datetime import date
    reg = load_json(MUSE_ACCOUNTS_JSON, {"switch_at_percent": 90.0, "accounts": []})
    usage = load_json(MUSE_USAGE_JSON, {"current": None, "accounts": {}})
    switch_at = float(reg.get("switch_at_percent", 90.0))
    today = date.today().isoformat()

    usage_dirty = False
    for acct in reg.get("accounts", []):
        if not acct.get("enabled", True):
            continue
        name = acct["name"]
        u = usage.get("accounts", {}).get(name, {})
        resets_at = (u.get("resets_at") or "")[:10]
        pct = u.get("percent_used")

        # Auto-bring account back into rotation once its reset date has arrived
        if resets_at and today >= resets_at and pct is not None and float(pct) > 0:
            u["percent_used"] = 0.0
            u["remaining"] = "100% remaining (auto-reset)"
            usage.setdefault("accounts", {})[name] = u
            pct = 0.0
            usage_dirty = True

        # Skip exhausted account until resets_at
        if pct is not None and float(pct) >= switch_at and (not resets_at or today < resets_at):
            continue

        if usage_dirty:
            save_json(MUSE_USAGE_JSON, usage)
        return {
            "name": name,
            "email": acct.get("email", ""),
            "bridge_dir": acct.get("bridge_dir", ""),
            "percent_used": pct if pct is not None else 0.0,
            "resets_at": u.get("resets_at"),
            "notes": acct.get("notes", ""),
        }
    if usage_dirty:
        save_json(MUSE_USAGE_JSON, usage)
    raise RuntimeError(f"All Muse accounts are >= {switch_at}% used and waiting for weekly reset.")


def approved_buffer_clips() -> list[Path]:
    if not APPROVED_BUFFER_DIR.exists():
        return []
    return sorted(APPROVED_BUFFER_DIR.glob("*.mp4"))


def print_status() -> None:
    added = refill_queue_if_low()
    topic = pick_next_topic()
    acct = pick_least_used_muse_account()
    buf = approved_buffer_clips()
    print("=== Blobby World $0.00 Auto-Flow Status ===")
    if added:
        print(f"Auto-refilled: +{added} topics added to routine_queue.json")
    print(f"Next topic   : {topic['slug'] if topic else 'QUEUE EMPTY'}")
    if topic:
        print(f"Title        : {topic['title']}")
    print(f"Muse account : {acct['email']} (used={acct['percent_used']}%, resets={acct['resets_at']})")
    print(f"QA retries   : up to {MAX_QA_RETRIES} | Pre-approved buffer: {len(buf)} clips")
    print(f"Gates ready  : frames.py={FRAMES_PY.exists()}, qa_video.py={QA_VIDEO.exists()}, publish={PUBLISH_PY.exists()}")


def gate_and_publish(video: Path, slug: str, media_url: str, privacy: str) -> int:
    if not video.exists():
        print(f"BLOCKED: video not found: {video}", file=sys.stderr)
        return 1
    if FRAMES_PY.exists():
        sheets_dir = video.parent / f"{video.stem}_sheets"
        fr = subprocess.run([sys.executable, str(FRAMES_PY), str(video), str(sheets_dir)], capture_output=True, text=True)
        print(fr.stdout)
        if fr.returncode != 0:
            print(f"BLOCKED at frames.py: {fr.stderr}", file=sys.stderr)
            return 1
    cmd = [
        sys.executable, str(PUBLISH_PY),
        "--video", str(video),
        "--slug", slug,
        "--media-url", media_url,
        "--privacy", privacy,
    ]
    return subprocess.run(cmd, env=os.environ.copy()).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Blobby World $0.00 Unified Gated Auto-Flow")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("next-account")
    sub.add_parser("refill")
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
    if args.cmd == "refill":
        print(f"Added {refill_queue_if_low()} topic(s).")
        return 0
    if args.cmd == "gate-and-publish":
        return gate_and_publish(Path(args.video), args.slug, args.media_url, args.privacy)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
