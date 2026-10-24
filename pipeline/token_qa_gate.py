"""
Stage 3 — The Token QA Gate (local, zero API tokens)

Validates parsed Kling prompts before any generation is spent:
  1. Budget: projected spend must fit within the monthly Kling token limit.
  2. Complexity: prompts that are too long or crowd too many characters
     are flagged for manual review (complex prompts waste generations).
  3. Originality: prompts containing any third-party IP term are flagged
     (HARD RULE: YouTube must never reject or demonetize).

Approved beats land in pipeline/queue/approved/ for the UI Automator.
Flagged beats land in pipeline/queue/flagged/ with reasons.

The ledger (token_ledger.json) is only debited when a generation is
actually committed: `python token_qa_gate.py --commit <beat_id>`.

Usage:
  python pipeline/token_qa_gate.py --episode ep001
  python pipeline/token_qa_gate.py --commit ep001_beat_01
  python pipeline/token_qa_gate.py --status
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
APPROVED = BASE / "queue" / "approved"
FLAGGED = BASE / "queue" / "flagged"
LEDGER = BASE / "token_ledger.json"


def load_ledger() -> dict:
    month = date.today().strftime("%Y-%m")
    if LEDGER.exists():
        ledger = json.loads(LEDGER.read_text(encoding="utf-8-sig"))
        if ledger.get("month") == month:
            return ledger
    return {"month": month, "spent": 0, "committed": []}


def save_ledger(ledger: dict):
    LEDGER.write_text(json.dumps(ledger, indent=2), encoding="utf-8")


def check_beat(beat: dict, remaining: int) -> list[str]:
    """Return a list of problems; empty list means approved."""
    problems = []
    rules = CONFIG["prompt_rules"]
    prompt = beat.get("prompt") or beat["kling_prompt"]
    is_muse = beat.get("provider") == "muse"

    if is_muse:
        # Muse has a generous weekly allowance; the hard requirement is the
        # full-body character sheet every shot is conditioned on.
        req = beat.get("requires_reference")
        if req and not (BASE.parent / req).exists():
            problems.append(f"reference: {req} is missing; generate it once with "
                            "docs/CHARACTER_SHEET_PROMPT.md before any shot")
        max_words = CONFIG["muse"]["max_prompt_words"]
    else:
        cost = CONFIG["kling"]["tokens_per_generation"]
        if cost > remaining:
            problems.append(f"budget: needs {cost} tokens, only {remaining} left this month")
        max_words = rules["max_words"]

    words = len(prompt.split())
    if words > max_words:
        problems.append(f"complexity: {words} words > {max_words} max (trim for reliable generation)")

    if len(beat["characters"]) > rules["max_characters_per_scene"]:
        problems.append(f"complexity: {len(beat['characters'])} characters > {rules['max_characters_per_scene']} max")

    lowered = prompt.lower()
    for term in rules["banned_terms"]:
        if term in lowered:
            problems.append(f"originality: banned term '{term}' (100% original rule)")

    return problems


def run_gate(episode_id: str):
    APPROVED.mkdir(parents=True, exist_ok=True)
    FLAGGED.mkdir(parents=True, exist_ok=True)

    beats_file = BASE / "episodes" / episode_id / "beats.json"
    beats = json.loads(beats_file.read_text(encoding="utf-8-sig"))

    ledger = load_ledger()
    limit = CONFIG["kling"]["monthly_token_limit"]
    cost = CONFIG["kling"]["tokens_per_generation"]
    remaining = limit - ledger["spent"]

    approved, flagged, free = 0, 0, 0
    projected = remaining
    for beat in beats:
        if beat["status"] in ("asset", "reuse"):
            free += 1
            continue
        problems = check_beat(beat, projected)
        if problems:
            beat["status"] = "flagged"
            beat["flag_reasons"] = problems
            (FLAGGED / f"{beat['beat_id']}.json").write_text(
                json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")
            flagged += 1
        else:
            beat["status"] = "approved"
            approved += 1
            if beat.get("provider") != "muse":
                beat["token_cost"] = cost
                projected -= cost
            (APPROVED / f"{beat['beat_id']}.json").write_text(
                json.dumps(beat, indent=2, ensure_ascii=False), encoding="utf-8")

    beats_file.write_text(json.dumps(beats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Token QA Gate: {approved} approved, {flagged} flagged, {free} free (asset/reuse)")
    if any(b.get("provider") != "muse" for b in beats if b["status"] not in ("asset", "reuse")):
        print(f"Kling budget: {ledger['spent']}/{limit} spent this month; leaving {projected}")
    for b in beats:
        if b["status"] == "flagged":
            print(f"  FLAGGED {b['beat_id']}: {'; '.join(b['flag_reasons'])}")


def commit(beat_id: str):
    ledger = load_ledger()
    cost = CONFIG["kling"]["tokens_per_generation"]
    ledger["spent"] += cost
    ledger["committed"].append({"beat_id": beat_id, "cost": cost, "date": date.today().isoformat()})
    save_ledger(ledger)
    print(f"Committed {cost} tokens for {beat_id}. "
          f"Month total: {ledger['spent']}/{CONFIG['kling']['monthly_token_limit']}")


def status():
    ledger = load_ledger()
    limit = CONFIG["kling"]["monthly_token_limit"]
    print(f"Month {ledger['month']}: {ledger['spent']}/{limit} tokens spent, "
          f"{limit - ledger['spent']} remaining, {len(ledger['committed'])} generations")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode")
    ap.add_argument("--commit", metavar="BEAT_ID")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    if args.commit:
        commit(args.commit)
    elif args.status:
        status()
    elif args.episode:
        run_gate(args.episode)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
