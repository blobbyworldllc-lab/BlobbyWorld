"""Blobby World — EDL Repetition Gate (fails closed if any clip repeats > MAX_USES times).

Enforces the owner's hard rule (2027-01-01):
  - Repeating a chorus callback once (total uses <= 2) is OK.
  - Repeating the same scene 3+ times in one video is BLOCKED.
  - For a 2:00-2:15 (120-135s) song with ~8s clips, plan 12-16 UNIQUE clips so every
    verse/bridge/routine step has fresh visuals (no filler loops).

Usage:
  python pipeline/edl_repetition_check.py path/to/edl.json [--max-uses 2]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

DEFAULT_MAX_USES = 2


def check_edl(edl_path: Path, max_uses: int = DEFAULT_MAX_USES) -> tuple[bool, dict]:
    data = json.loads(edl_path.read_text(encoding="utf-8"))
    segs = data.get("segments", [])
    counts = Counter()
    for seg in segs:
        clip_id = seg[0] if isinstance(seg, (list, tuple)) else seg.get("clip")
        counts[clip_id] += 1
    offenders = {str(k): v for k, v in counts.items() if v > max_uses}
    report = {
        "total_segments": len(segs),
        "unique_clips": len(counts),
        "max_uses_allowed": max_uses,
        "uses_per_clip": {str(k): v for k, v in sorted(counts.items())},
        "offenders": offenders,
        "pass": len(offenders) == 0,
    }
    return report["pass"], report


def main() -> int:
    ap = argparse.ArgumentParser(description="Fail-closed EDL clip repetition check")
    ap.add_argument("edl", type=Path)
    ap.add_argument("--max-uses", type=int, default=DEFAULT_MAX_USES)
    args = ap.parse_args()
    ok, report = check_edl(args.edl, max_uses=args.max_uses)
    print(json.dumps(report, indent=2))
    if not ok:
        print(f"BLOCKED: clips repeated > {args.max_uses} times: {report['offenders']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
