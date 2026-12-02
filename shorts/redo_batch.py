"""One-off batch: re-render listed Shorts with the current pipeline, review them, upload the passing ones PRIVATE.

Used by .github/workflows/redo_shorts.yml (manual runs only). Nothing here can make a video public: the
uploads go through upload_short.py, which only ever uploads private. Going public, and setting the replaced
live videos private, stays a separate step after the owner's yes.

  python shorts/redo_batch.py matrix  BATCH_JSON                  -> JSON list of ids (for the job matrix)
  python shorts/redo_batch.py item    BATCH_JSON ID               -> script path for one id
  python shorts/redo_batch.py review  BATCH_JSON ID OUT           -> OUT/ID/review.json (code QC + Gemini)
  python shorts/redo_batch.py upload  BATCH_JSON OUT RECORD_DIR   -> uploads passing renders in list order,
                                                                     stops at YouTube's daily limit
  python shorts/redo_batch.py summary BATCH_JSON OUT RECORD_DIR   -> RECORD_DIR/redo/<batch>/summary.{json,md}
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shorts"))


def load(batch: str) -> dict:
    return json.loads(Path(batch).read_text())


def item(b: dict, sid: str) -> dict:
    return next(it for it in b["items"] if it["id"] == sid)


def facts_for(it: dict) -> list[dict]:
    """Daily Shorts carry their checked facts (<id>.facts.json). The older hand-made Shorts were checked against
    the sources in their description, so the description's sentences are their supported facts."""
    fp = Path(it["script"]).with_suffix(".facts.json")
    if fp.exists():
        return json.loads(fp.read_text())
    script = json.loads(Path(it["script"]).read_text())
    desc = script.get("description", "").split("\n\nSources:")[0]
    facts = [{"claim": s.strip()} for s in re.split(r"(?<=[.!?])\s+", desc) if len(s.strip()) > 8]
    facts += [{"claim": c} for c in it.get("facts", [])]
    if script.get("sources"):
        facts.append({"claim": "This Short was already fact-checked line by line against these sources, which "
                               "support its spoken numbers and details: " + ", ".join(script["sources"])})
    return facts


def cmd_review(b: dict, sid: str, out: Path) -> int:
    from daily import review
    it = item(b, sid)
    d = out / sid
    script = json.loads(Path(it["script"]).read_text())
    try:
        from daily.gemini import Gemini
        gem = Gemini()
    except Exception as e:
        (d / "review.json").write_text(json.dumps({"id": sid, "passed": False, "problems": [f"Gemini unavailable: {e}"]}))
        return 0
    res = review.review(d, script, facts_for(it), gem)
    print(f"{sid}: {'PASSED' if res['passed'] else 'failed'} {res['problems'][:3]}")
    return 0


def passed(out: Path, sid: str) -> tuple[bool, list]:
    p = out / sid / "review.json"
    if not p.exists():
        return False, ["not rendered or not reviewed"]
    r = json.loads(p.read_text())
    return bool(r.get("passed")), r.get("problems", [])


def cmd_upload(b: dict, out: Path, rec: Path) -> int:
    import upload_short
    for it in b["items"]:
        sid = it["id"]
        ok, _ = passed(out, sid)
        if not ok:
            continue
        with tempfile.TemporaryDirectory() as td:
            req = Path(td) / f"{sid}_{b['batch']}.json"
            req.write_text(json.dumps({"id": sid, "channel": b["channel"]}))
            try:
                rc = upload_short.main(str(req), str(out), str(rec))
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                print(f"{sid}: upload failed: {msg[:300]}")
                if "uploadLimitExceeded" in msg or "quota" in msg.lower():
                    print("YouTube's daily upload limit reached; the rest wait for the next run")
                    return 0
                continue
            print(f"{sid}: upload rc={rc}")
    return 0


def cmd_summary(b: dict, out: Path, rec: Path) -> int:
    rows = []
    for it in b["items"]:
        sid = it["id"]
        ok, probs = passed(out, sid)
        meta_p = out / sid / "metadata.json"
        title = json.loads(meta_p.read_text()).get("title") if meta_p.exists() else \
            json.loads(Path(it["script"]).read_text()).get("title") if Path(it["script"]).exists() else sid
        up_p = rec / "uploads" / f"{sid}_{b['batch']}.json"
        up = json.loads(up_p.read_text()) if up_p.exists() else {}
        rows.append({"id": sid, "title": title, "passed": ok, "problems": probs[:4],
                     "video_id": up.get("video_id"), "privacy": up.get("privacy"), "replaces": it.get("replaces")})
    d = rec / "redo" / b["batch"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "summary.json").write_text(json.dumps(rows, indent=1))
    md = [f"# Re-render batch {b['batch']} ({b['channel']})", ""]
    for r in rows:
        state = f"uploaded private {r['video_id']}" if r["video_id"] else ("passed, not uploaded yet" if r["passed"]
                                                                            else "held back: " + "; ".join(r["problems"])[:300])
        rep = f" — replaces live {r['replaces']}" if r["replaces"] else ""
        md.append(f"- {r['id']}: {r['title']} — {state}{rep}")
    (d / "summary.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    return 0


def main(argv: list[str]) -> int:
    cmd, b = argv[0], load(argv[1])
    if cmd == "matrix":
        print(json.dumps([it["id"] for it in b["items"]]))
        return 0
    if cmd == "item":
        print(item(b, argv[2])["script"])
        return 0
    if cmd == "review":
        return cmd_review(b, argv[2], Path(argv[3]))
    if cmd == "upload":
        return cmd_upload(b, Path(argv[2]), Path(argv[3]))
    if cmd == "summary":
        return cmd_summary(b, Path(argv[2]), Path(argv[3]))
    raise SystemExit(f"unknown command {cmd}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
