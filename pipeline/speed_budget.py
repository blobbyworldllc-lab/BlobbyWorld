"""
Speed budget: nothing may quietly burn time on model calls.

ep007 spent 945 s in one screenplay run: 40 calls drafting junk "common-sense
cards" (269 s) and 10 full re-reads of the screenplay (368 s), and nobody saw it
until the owner asked. Now every model call is classified and counted, and:

  * a kind of call that happens more often than its cap in one run stops the
    run with a message naming the kind, the count and the seconds (fail loud,
    not slow);
  * total model time over the cap stops the run too;
  * a summary line is printed when the process ends if it spent over a minute
    on model calls, so a lag is visible the moment it happens;
  * `python pipeline/speed_budget.py` prints the same table for the whole
    llm_timings.jsonl log (--since 2026-10-25T23:00).

Caps live in config.json "speed" (calls_per_run, total_seconds_per_run) and
the kinds are matched on the start of the prompt, so a new loop that calls the
model per item shows up as its own kind and hits the default cap.
"""

import argparse
import atexit
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).parent
TIMINGS = BASE / "llm_timings.jsonl"

KINDS = [  # (kind, prompt starts with / contains)
    ("read_screenplay", "Read this children's cartoon screenplay"),
    ("draft_card", "describe the everyday activity"),
    ("rewrite_script", "Revise the master script"),
    ("story_review", "You are the story editor"),
    ("prompt_qa", "shot supervisor"),
    ("episode_review", "continuity supervisor"),
]
DEFAULTS = {
    "calls_per_run": {"draft_card": 3, "read_screenplay": 12, "rewrite_script": 8, "default": 60},
    "total_seconds_per_run": 1800,
    "report_over_seconds": 60,
}


class SpeedBudgetExceeded(Exception):  # not a RuntimeError: callers that fall back on those must not swallow it
    pass


_calls: dict[str, int] = defaultdict(int)
_seconds: dict[str, float] = defaultdict(float)
_registered = False


def kind_of(prompt: str) -> str:
    head = prompt[:300]
    for kind, needle in KINDS:
        if needle.lower() in head.lower():
            return kind
    return "other"


def limits() -> dict:
    try:
        cfg = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig")).get("speed") or {}
    except (OSError, ValueError):
        cfg = {}
    return {**DEFAULTS, **cfg, "calls_per_run": {**DEFAULTS["calls_per_run"], **(cfg.get("calls_per_run") or {})}}


def reset() -> None:
    _calls.clear()
    _seconds.clear()


def note(prompt: str, seconds: float) -> None:
    """Count one finished model call; raise when a cap is broken."""
    global _registered
    if not _registered:
        atexit.register(report_at_exit)
        _registered = True
    kind = kind_of(prompt)
    _calls[kind] += 1
    _seconds[kind] += seconds
    lim = limits()
    cap = lim["calls_per_run"].get(kind, lim["calls_per_run"]["default"])
    if _calls[kind] > cap:
        raise SpeedBudgetExceeded(
            f"SPEED BUDGET: {_calls[kind]} '{kind}' model calls in one run (cap {cap}, {_seconds[kind]:.0f}s so far). "
            "Something is calling the model in a loop; fix the loop (cache, batch or cap it) instead of raising the cap.")
    total = sum(_seconds.values())
    if total > lim["total_seconds_per_run"]:
        raise SpeedBudgetExceeded(
            f"SPEED BUDGET: {total:.0f}s of model time in one run (cap {lim['total_seconds_per_run']}s). "
            + summary())


def summary() -> str:
    parts = [f"{k} {n}x {_seconds[k]:.0f}s" for k, n in sorted(_calls.items(), key=lambda kv: -_seconds[kv[0]])]
    return f"Model time {sum(_seconds.values()):.0f}s in {sum(_calls.values())} calls: " + ", ".join(parts)


def report_at_exit() -> None:
    if sum(_seconds.values()) >= limits()["report_over_seconds"]:
        print(summary(), file=sys.stderr)


def table(since: str = "") -> str:
    rows = [json.loads(line) for line in TIMINGS.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if TIMINGS.exists() else []
    agg: dict[str, list] = defaultdict(lambda: [0, 0.0])
    for r in rows:
        if r["at"] >= since:
            a = agg[kind_of(r["task"])]
            a[0] += 1
            a[1] += r["seconds"]
    out = [f"{'kind':18s}{'calls':>7s}{'seconds':>9s}{'avg':>7s}"]
    for k, (n, s) in sorted(agg.items(), key=lambda kv: -kv[1][1]):
        out.append(f"{k:18s}{n:7d}{s:9.0f}{s / n:7.1f}")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="")
    print(table(ap.parse_args().since))
