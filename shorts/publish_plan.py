"""Owner-approved publish plan (manual, one-off): give each private Short in channel/publish_plan.json YouTube's own
scheduled publish time (status.publishAt, so YouTube makes it public by itself; no job of ours runs later), and set
the old live version it replaces private now (a timed hide would need a scheduled job, which the owner has stopped).

  python shorts/publish_plan.py channel/publish_plan.json RECORD_DIR  -> RECORD_DIR/publish_plan/<plan>.json
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import schedule_publish as sp  # noqa: E402


def hide(yt, ids: set, video_id: str, title: str) -> str:
    v = yt.videos().list(part="snippet,status", id=video_id).execute().get("items", [])
    if not v or v[0]["snippet"]["channelId"] not in ids:
        return "not found on this channel"
    if v[0]["snippet"]["title"] != title:
        return f"title differs ({v[0]['snippet']['title']!r}); left as is"
    st = v[0]["status"]
    if st.get("privacyStatus") == "private":
        return "already private"
    keep = {k: st[k] for k in ("selfDeclaredMadeForKids", "embeddable", "license", "publicStatsViewable",
                               "containsSyntheticMedia") if k in st}
    keep["privacyStatus"] = "private"
    yt.videos().update(part="status", body={"id": video_id, "status": keep}).execute()
    for _ in range(4):                      # the read-back can lag the update by a few seconds
        time.sleep(5)
        got = yt.videos().list(part="status", id=video_id).execute()["items"][0]["status"]["privacyStatus"]
        if got == "private":
            break
    return got


def main(plan_path: str, rec: str) -> int:
    plan = json.loads(Path(plan_path).read_text())
    yt, ids = sp.connect(plan["channel"])
    out, bad = [], 0
    for it in plan["items"]:
        row = {"id": it["id"], "video_id": it["video_id"], "title": it["title"], "publish_at": it["publish_at"]}
        try:
            row["scheduled"] = sp.schedule(yt, ids, it["video_id"], sp.parse_iso(it["publish_at"]), it["title"])["publish_at"]
        except Exception as e:
            row["scheduled"] = f"FAILED: {e}"[:200]
            bad += 1
        if it.get("replaces") and not str(row["scheduled"]).startswith("FAILED"):
            row["replaces"] = it["replaces"]
            row["old_version"] = hide(yt, ids, it["replaces"], it["title"])
        print(json.dumps(row))
        out.append(row)
    d = Path(rec) / "publish_plan"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{plan['plan']}.json").write_text(json.dumps(out, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
