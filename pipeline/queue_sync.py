"""
Keep the approved-clip queue honest when the screenplay changes.

A clip approved for the old scene text must not stand in for a rewritten scene
(ep007: the bedroom-brushing clips would have been assembled under the new
bathroom screenplay). After a screenplay passes, every approved record whose
scene text (location, action, end_state, characters) no longer matches the
script is marked `stale_script_changed`; clip_gate only accepts `qa_passed`, so
those shots must be generated again. Unchanged shots keep their clips.

Usage:
  python pipeline/queue_sync.py --episode ep007
"""

import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from paths import EPISODES, QUEUE_APPROVED  # noqa: E402

STALE = "stale_script_changed"
FIELDS = ("location", "action", "end_state", "characters")


def _norm(value) -> str:
    if isinstance(value, list):
        value = " ".join(sorted(str(v) for v in value))
    return re.sub(r"\W+", " ", str(value or "").lower()).strip()


def invalidate_changed(episode: str, approved_dir: Path | None = None, episodes_dir: Path | None = None) -> list[str]:
    """Mark approved records whose scene no longer matches the screenplay; returns the beat ids."""
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    script = json.loads((Path(episodes_dir or EPISODES) / episode / "master_script.json").read_text(encoding="utf-8-sig"))
    marked = []
    for sc in script["scenes"]:
        f = approved_dir / f"{episode}_beat_{int(sc['id']):02d}.json"
        if not f.exists():
            continue
        rec = json.loads(f.read_text(encoding="utf-8-sig"))
        if rec.get("status") == STALE:
            continue
        changed = [k for k in FIELDS if k in rec and _norm(rec[k]) != _norm(sc.get(k))]
        if changed:
            rec.update(status=STALE, stale_reason="screenplay changed: " + ", ".join(changed),
                       stale_previous_status=rec.get("status"))
            f.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
            marked.append(rec.get("beat_id", f.stem))
    return marked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    marked = invalidate_changed(args.episode)
    print(f"{len(marked)} shot(s) need new clips: {', '.join(marked) or 'none'}")


if __name__ == "__main__":
    main()
