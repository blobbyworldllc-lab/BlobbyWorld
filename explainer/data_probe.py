"""Writes live archive values and Earth Scores for the planets a screenplay plans to use (for the writer)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import assets  # noqa: E402

work = Path("out/work")
work.mkdir(parents=True, exist_ok=True)
names = [n.strip() for n in Path("channel/data_request.txt").read_text().splitlines() if n.strip() and not n.startswith("#")]
facts = assets.exo_facts(work)
out = {"facts": facts, "rules": assets.SCORE_RULES, "planets": {}}
for n in names:
    try:
        row = assets.find_planet(work, n)
        out["planets"][n] = {"row": row, "score": assets.earth_score(row)}
    except KeyError as e:
        out["planets"][n] = {"error": str(e)}
rows = assets.exo_planets(work)
scored = sorted(((assets.earth_score(r)["total"], r["pl_name"]) for r in rows), reverse=True)
out["top20"] = scored[:20]
hist = {}
for s, _ in scored:
    hist[s // 10 * 10] = hist.get(s // 10 * 10, 0) + 1
out["score_histogram"] = dict(sorted(hist.items()))
Path("out/data.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps({k: out[k] for k in ("facts", "top20", "score_histogram")}, indent=1, default=str))
