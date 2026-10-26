"""
Punch-ins inside the opening window — code only, after every gate.

Every measured viewer drop sits in the first ~25 s of an episode
(pipeline/analytics/: 0:05-0:23 on three episodes, once 0:53), so inside the
opening window the assembler keeps the time between visual changes (shot
cuts and punch-ins) under a cap. Where a gap is longer, a punch-in — a 1.15x
zoom ramp landing on a beat of the song — breaks it. Shots are never
re-ordered, trimmed or stretched; audio is untouched; the gated script and
the Muse prompts are not read or written. Zero model calls.

Direction (in/out) and anchor (centre/upper third) alternate so no two
episodes carry an identical mechanical pattern (YouTube's July 2025
inauthentic-content rule), and events are hard-capped per shot and per
episode.

Design and evidence: pipeline/punch_in_design.md. Settings come from
config.json "punch_in" over DEFAULTS. assemble_episode.py plans with
plan_events(), renders with apply_events(), writes punchin_report.json and
fails the cut on gap_problems().
"""

import json
import subprocess
from pathlib import Path

BASE = Path(__file__).parent

DEFAULTS = {
    "enabled": True,
    # Latest consistent drop is 0:23 (pipeline/analytics/, 2026-10-26) + margin.
    "window_seconds": 30.0,
    # ~2 bars at the 115 BPM kids'-song tempo beat_sync biases toward.
    "max_gap_seconds": 4.2,
    "max_events": 6,
    "max_events_per_shot": 2,
    "edge_margin_seconds": 0.5,
    "zoom": 1.15,
    "ramp_seconds": 0.3,
    # Gate slack: a residual gap may exceed the cap by this much before the
    # cut fails (beat snapping moves events off the exact split points).
    "gate_slack_seconds": 1.0,
}


def settings(config: dict | None = None) -> dict:
    if config is None:
        config = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    return {**DEFAULTS, **(config.get("punch_in") or {})}


# --------------------------------------------------------------------------
# Planning (pure functions, covered by tests)
# --------------------------------------------------------------------------

def _pick_beat(lo: float, hi: float, target: float, beats: list[float]) -> float:
    """The beat in [lo, hi] nearest `target`, else `target` itself."""
    inside = [b for b in beats if lo <= b <= hi]
    return min(inside, key=lambda b: abs(b - target)) if inside else target


def plan_events(spans: list[tuple[float, float]], beats: list[float], s: dict) -> list[dict]:
    """Punch-in events for the opening window.

    spans: each shot's (start, end) in episode time (the intro is before
    spans[0][0] and is never punched). beats: beat times in episode time.
    Returns events sorted by time: {"time", "shot" (1-based), "shot_time",
    "direction", "anchor"}.
    """
    window, cap = s["window_seconds"], s["max_gap_seconds"]
    margin, ramp = s["edge_margin_seconds"], s["ramp_seconds"]
    events: list[dict] = []
    for i, (start, end) in enumerate(spans, 1):
        if start >= window or len(events) >= s["max_events"]:
            break
        gap_end = min(end, window)
        gap = gap_end - start
        if gap <= cap:
            continue
        # Enough events to leave no residual gap over the cap, within limits.
        wanted = min(int(gap / cap),  # ceil(gap/cap) - 1 for gap not multiple of cap
                     s["max_events_per_shot"], s["max_events"] - len(events))
        anchor = "center" if i % 2 else "upper"
        for k in range(1, wanted + 1):
            target = start + gap * k / (wanted + 1)
            lo = start + margin
            if events and events[-1]["shot"] == i:
                lo = max(lo, events[-1]["time"] + ramp + margin)
            hi = gap_end - margin - ramp
            if hi <= lo:
                continue
            t = min(max(_pick_beat(lo, hi, target, beats), lo), hi)
            events.append({"time": round(t, 3), "shot": i,
                           "shot_time": round(t - start, 3),
                           "direction": "in" if len(events) % 2 == 0 else "out",
                           "anchor": anchor})
    return sorted(events, key=lambda e: e["time"])


def visual_changes(spans: list[tuple[float, float]], events: list[dict]) -> list[float]:
    """Every visual change in episode time: episode start, the intro-to-shot-1
    cut, every shot cut, every punch-in."""
    changes = {0.0, spans[0][0]} | {end for _, end in spans} | {e["time"] for e in events}
    return sorted(changes)


def gap_problems(spans: list[tuple[float, float]], events: list[dict], s: dict) -> list[str]:
    """Fail-loud check: inside the window no gap between visual changes may
    exceed the cap plus slack. Costs nothing: pure arithmetic on the
    assembler's own cut list, per the fix-it-in-code rule."""
    if not s["enabled"] or not spans:
        return []
    limit = s["max_gap_seconds"] + s["gate_slack_seconds"]
    window = min(s["window_seconds"], spans[-1][1])
    marks = [t for t in visual_changes(spans, events) if t < window] + [window]
    return [f"no visual change for {b - a:.1f}s at {a:.1f}s-{b:.1f}s "
            f"(cap {limit:.1f}s in the first {window:.0f}s)"
            for a, b in zip(marks, marks[1:]) if b - a > limit]


# --------------------------------------------------------------------------
# Rendering (ffmpeg zoompan on one already-normalised segment)
# --------------------------------------------------------------------------

def _zoom_expr(shot_events: list[dict], fps: float, zoom: float, ramp: float) -> str:
    """Piecewise zoom level over frame number `in`: flat, then a ramp at each
    event. 'in' ramps 1 -> zoom, 'out' ramps zoom -> 1 (the shot starts
    already punched)."""
    level = zoom if shot_events[0]["direction"] == "out" else 1.0
    expr = f"{level:.4f}"
    for e in sorted(shot_events, key=lambda x: x["shot_time"]):
        f0, f1 = e["shot_time"] * fps, (e["shot_time"] + ramp) * fps
        after = 1.0 if e["direction"] == "out" else zoom
        slope = f"({level:.4f}+({after:.4f}-{level:.4f})*(in-{f0:.2f})/{f1 - f0:.2f})"
        expr = f"if(lt(in,{f0:.2f}),{expr},if(lt(in,{f1:.2f}),{slope},{after:.4f}))"
        level = after
    return expr


def apply_events(src: Path, dest: Path, shot_events: list[dict], s: dict,
                 width: int, height: int, fps: float) -> None:
    """Re-encode one segment with its punch-ins; audio is stream-copied."""
    import encoding
    z = _zoom_expr(shot_events, fps, s["zoom"], s["ramp_seconds"])
    y = ("(ih-ih/zoom)/2" if shot_events[0]["anchor"] == "center"
         else "max((ih-ih/zoom)/3,0)")
    vf = (f"zoompan=z='{z}':x='(iw-iw/zoom)/2':y='{y}'"
          f":d=1:s={width}x{height}:fps={fps}")
    subprocess.run(["ffmpeg", "-hide_banner", "-y", "-i", str(src), "-vf", vf,
                    *encoding.video_args(16, final=False), "-c:a", "copy", str(dest)],
                   capture_output=True, text=True, check=True)
