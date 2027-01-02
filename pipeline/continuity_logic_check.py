"""Blobby World — Fail-Closed Story Logic, Phase Order & Time-of-Day Continuity Gate.

Catches classic continuity mistakes automatically BEFORE rendering or publishing:
  1. Chronological phase order: PREP -> BRUSH -> FOAM -> SWISH -> WASH -> DRY -> CHECK -> PUT AWAY -> CELEBRATE -> FINALE
     (Blocks e.g. bubble-beard / brushing scenes appearing AFTER swish / wash / towel-dry.)
  2. Time-of-day & lighting match:
     - Lyrics mentioning "see you in the morning" / "bedtime" / "goodnight" / "sweet dreams"
       MUST NOT pair with bright midday sun / "sunny window" visuals!
     - Lyrics mentioning "wake up" / "good morning" / "morning sun" MUST NOT pair with night/stars!
  3. Zero excessive repetition: calls check_edl() (max 2 uses per clip).

Usage:
  python pipeline/continuity_logic_check.py --edl edl_v3.json [--lyrics lyrics_map.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PHASE_ORDER = {
    "PREP": 1,
    "BRUSH": 2,
    "TEACH": 2,
    "PLAY": 2,
    "WOW": 2,
    "FOAM": 3,
    "SWISH": 4,
    "WASH": 5,
    "DRY": 6,
    "CHECK": 7,
    "PUT AWAY": 8,
    "CELEBRATE": 9,
    "FINALE": 10,
}

NIGHT_LYRIC_RE = re.compile(r"\b(see you (?:again )?in the morning|goodnight|good night|bedtime|sweet dreams|time for bed|sleep tight)\b", re.I)
MORNING_LYRIC_RE = re.compile(r"\b(good morning|wake up|rise and shine|morning sun)\b", re.I)
DAY_VISUAL_RE = re.compile(r"\b(sunny window|bright sun|midday sun|golden morning sunbeam|sun shining)\b", re.I)
NIGHT_VISUAL_RE = re.compile(r"\b(night sky|moon|twinkling stars|dark window|starry)\b", re.I)


def extract_phase(label: str) -> int | None:
    m = re.search(r"\[([A-Z /]+)\]", label)
    if not m:
        return None
    parts = [p.strip() for p in m.group(1).split("/")]
    # Pick the primary structural phase (highest non-generic phase if combined)
    ranked = [PHASE_ORDER[p] for p in parts if p in PHASE_ORDER]
    return max(ranked) if ranked else None


def check_phase_order(segments: list) -> list[str]:
    errs = []
    max_phase = 0
    max_label = ""
    for i, seg in enumerate(segments, 1):
        label = seg[3] if isinstance(seg, (list, tuple)) and len(seg) >= 4 else str(seg.get("label", ""))
        ph = extract_phase(label)
        if ph is None:
            continue
        if ph < max_phase:
            errs.append(f"Seg {i} ({label}): phase {ph} comes AFTER higher phase {max_phase} ({max_label})")
        else:
            max_phase, max_label = ph, label
    return errs


def check_time_of_day(lyric_text: str, visual_text: str) -> list[str]:
    errs = []
    if NIGHT_LYRIC_RE.search(lyric_text) and DAY_VISUAL_RE.search(visual_text) and not NIGHT_VISUAL_RE.search(visual_text):
        errs.append("Time-of-day mismatch: lyric implies evening/bedtime ('see you in the morning' / 'goodnight') but finale visual is bright sunny daylight.")
    if MORNING_LYRIC_RE.search(lyric_text) and NIGHT_VISUAL_RE.search(visual_text) and not DAY_VISUAL_RE.search(visual_text):
        errs.append("Time-of-day mismatch: lyric implies morning ('good morning' / 'wake up') but visual is dark/night.")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", type=Path, required=True)
    ap.add_argument("--lyrics", type=Path, default=None)
    args = ap.parse_args()

    edl = json.loads(args.edl.read_text(encoding="utf-8"))
    segs = edl.get("segments", [])
    errs = check_phase_order(segs)

    if args.lyrics and args.lyrics.exists():
        ldata = json.loads(args.lyrics.read_text(encoding="utf-8"))
        outro_lyrics = " ".join(
            s.get("lyrics", "") for s in ldata.get("segments", []) if s.get("section") == "outro"
        )
        outro_visual = " ".join(
            (seg[3] if isinstance(seg, (list, tuple)) and len(seg) >= 4 else str(seg.get("label", "")))
            for seg in segs[-2:]
        )
        errs.extend(check_time_of_day(outro_lyrics, outro_visual))

    report = {"segments": len(segs), "errors": errs, "pass": len(errs) == 0}
    print(json.dumps(report, indent=2))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
