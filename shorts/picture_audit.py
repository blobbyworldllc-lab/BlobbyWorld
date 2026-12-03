"""Run the picture check (daily/picture_check.py) over Shorts already rendered on shorts-output.
  python shorts/picture_audit.py channel/picture_audit.json REC_DIR OUT_DIR -> OUT_DIR/<n>_<id>.json + report.md
Never uploads or changes a video; it only reports."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shorts"))


def main(argv) -> int:
    from daily import picture_check as PC
    req = json.loads(Path(argv[1]).read_text())
    rec, out = Path(argv[2]), Path(argv[3])
    out.mkdir(parents=True, exist_ok=True)
    model = PC.Model()
    rows = ["| Short | Result | Scenes that fail |", "|---|---|---|"]
    for n, it in enumerate(req["items"]):
        d = rec / it["mp4"]
        script = json.loads((ROOT / it["script"]).read_text()) if it.get("script") else None
        try:
            tl = json.loads((d / "timeline.json").read_text())
            res = PC.check(d / f"{it['id']}.mp4", tl, script, model=model)
        except Exception as e:
            res = {"passed": False, "problems": [f"could not run: {type(e).__name__}: {str(e)[:200]}"]}
        res["label"] = it["label"]
        (out / f"{n:02d}_{it['id']}.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        bad = "; ".join(res["problems"])[:600] or "-"
        rows.append(f"| {it['label']} | {'PASS' if res['passed'] else 'FAIL'} | {bad} |")
        print(f"{it['label']}: {'PASS' if res['passed'] else 'FAIL'}", flush=True)
        for s in res.get("scenes", []):
            print(f"   scene {s['scene']} {s['painter']}: ok={s['ok']} margin={s['margin']} share={s['share']} "
                  f"wrong={s['closest_wrong']!r} shows={s['shows'][:70]!r}", flush=True)
    (out / "report.md").write_text(f"# Picture check audit {req['audit']}\n\n" + "\n".join(rows) + "\n")
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
