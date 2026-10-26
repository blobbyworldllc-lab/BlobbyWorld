"""
Per-episode state file: pipeline/episodes/<episode>/state.json

Records every pipeline stage as pending | running | done | failed with
timestamps and the last error, so a crash or a closed laptop resumes where it
stopped instead of restarting (and re-spending Muse tokens).

A stage left "running" means the process died mid-stage; it is treated as
not done and is re-run on resume.

Usage:
  state = EpisodeState("ep007")
  with state.stage("script"):
      ...                      # done on success, failed + error on exception
  state.next_stage()           # first stage that is not done
  python pipeline/episode_state.py ep007   # print status
"""

import json
import os
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from paths import EPISODES  # noqa: E402

STAGES = [
    "outline",       # outline.py -> outline.json, rated before any screenplay
    "script",        # creative_director.py -> master_script.json (from the outline)
    "script_review",  # retention / story-quality review pass
    "parse_gate",    # timeline_parser.py + prompt_qa.py + token_qa_gate.py -> queue/approved
    "generate",      # Muse clips land in pipeline/downloads/
    "clip_qa",       # clip_gate.technical_qa + qa_vision.py per beat
    "assemble",      # QA-passed clips -> master video
    "package",       # SEO, thumbnail, Shorts
    "review",        # human approve on Telegram
    "publish",       # YouTube upload
]
STATUSES = ("pending", "running", "done", "failed")
# Wall-clock a stage should not exceed (seconds). Muse stages (generate, clip_qa) depend on Muse's own
# queue and are not budgeted; everything the code controls is. A stage over its budget is marked SLOW.
STAGE_BUDGET_SECONDS = {"parse_gate": 300, "assemble": 900, "package": 600, "script_review": 900}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EpisodeState:
    def __init__(self, episode: str, episodes_dir: Path | None = None):
        self.episode = episode
        self.path = Path(episodes_dir or EPISODES) / episode / "state.json"
        self.data = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
        else:
            data = {"episode": self.episode, "created": _now(), "stages": {}}
        for name in STAGES:
            data["stages"].setdefault(name, {"status": "pending"})
        return data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic: a crash never leaves half a file

    def status(self, name: str) -> str:
        return self.data["stages"][name]["status"]

    def is_done(self, name: str) -> bool:
        return self.status(name) == "done"

    def mark(self, name: str, status: str, note: str | None = None, **extra) -> None:
        if name not in STAGES:
            raise KeyError(f"unknown stage {name!r}")
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        entry = self.data["stages"][name]
        entry["status"] = status
        entry["updated"] = _now()
        if status == "running":
            entry["started"] = entry["updated"]
        if status in ("done", "failed") and entry.get("started"):
            entry["seconds"] = max(0, int((datetime.fromisoformat(entry["updated"])
                                           - datetime.fromisoformat(entry["started"])).total_seconds()))
        if status == "done":
            entry.pop("error", None)
        if note is not None:
            entry["note"] = note
        entry.update(extra)
        self.save()

    def reset(self, name: str) -> None:
        """Mark a stage and every later stage pending (e.g. after a script rewrite)."""
        for later in STAGES[STAGES.index(name):]:
            self.data["stages"][later] = {"status": "pending", "updated": _now()}
        self.save()

    def next_stage(self) -> str | None:
        return next((s for s in STAGES if not self.is_done(s)), None)

    @contextmanager
    def stage(self, name: str, note: str | None = None):
        self.mark(name, "running", note=note)
        try:
            yield
        except BaseException as e:
            self.mark(name, "failed", error=f"{type(e).__name__}: {e}",
                      traceback=traceback.format_exc(limit=5))
            raise
        self.mark(name, "done")

    def summary(self) -> str:
        lines = [f"{self.episode}  ({self.path})"]
        for name in STAGES:
            e = self.data["stages"][name]
            line = f"  {e['status']:8s} {name}"
            if e.get("seconds") is not None:
                line += f" [{_clock(e['seconds'])}" + (" SLOW" if e["seconds"] > STAGE_BUDGET_SECONDS.get(name, 10 ** 9) else "") + "]"
            if e.get("error"):
                line += f"   <- {e['error']}"
            elif e.get("note"):
                line += f"   ({e['note']})"
            lines.append(line)
        total = sum(e.get("seconds") or 0 for e in self.data["stages"].values())
        if total:
            lines.append(f"  total timed: {_clock(total)}")
        return "\n".join(lines)

    def slow_stages(self) -> list[str]:
        return [n for n, e in self.data["stages"].items()
                if (e.get("seconds") or 0) > STAGE_BUDGET_SECONDS.get(n, 10 ** 9)]


def _clock(seconds: int) -> str:
    return f"{seconds // 60}m{seconds % 60:02d}s" if seconds >= 60 else f"{seconds}s"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python pipeline/episode_state.py <episode>")
        sys.exit(2)
    print(EpisodeState(sys.argv[1]).summary())
