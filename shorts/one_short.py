"""One owner-approved Short, start to finish, with no schedule (channel/one_short.json).

  python shorts/one_short.py qc OUT_DIR ID        -> code QC on the render, writes OUT_DIR/ID/qc.json and a contact
                                                    sheet (sheet.jpg, one frame every 3 s) for a human or agent check
  python shorts/one_short.py publish REQ OUT REC  -> uploads OUT/ID/ID.mp4 private, then makes that exact video public
                                                    (only when the request says "public": true, from the owner's yes)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def qc(out: str, sid: str) -> int:
    from daily.review import code_qc, sync_check
    d = Path(out) / sid
    mp4 = d / f"{sid}.mp4"
    # animal-story format (owner's test, Dec 5 2026) runs 60 to 110 s; YouTube takes Shorts up to 3 minutes
    try:
        req = json.loads(Path("channel/one_short.json").read_text())
        fmt = json.loads(Path(req["script"]).read_text()).get("format") if req.get("id") == sid else None
    except Exception:
        fmt = None
    r = code_qc(mp4, max_s=110.0 if fmt == "animal_story" else 60.0)
    sy = sync_check(d)                     # rule 23: no on-screen text before its word
    if not sy["passed"]:
        r["passed"] = False
        r["problems"] = r.get("problems", []) + ["rule 23: " + p for p in sy["problems"]]
    (d / "qc.json").write_text(json.dumps(r, indent=1))
    print(json.dumps(r, indent=1))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-vf", "fps=1/3,scale=270:480,tile=6x4",
                    "-frames:v", "1", str(d / "sheet.jpg")], check=False)
    return 0 if r["passed"] else 1


def publish(req_path: str, out: str, rec: str) -> int:
    import publish_video
    import upload_short
    req = json.loads(Path(req_path).read_text())
    sid, channel = req["id"], req["channel"]
    if not json.loads((Path(out) / sid / "qc.json").read_text()).get("passed"):
        print(f"{sid}: code QC did not pass, not uploading")
        return 1
    for check in ("picture.json", "facts.json"):          # rule 22 picture check; two-source fact check
        f = Path(out) / sid / check
        if not f.exists() or not json.loads(f.read_text()).get("passed"):
            print(f"{sid}: {check} missing or not passed, not uploading")
            return 1
    with tempfile.TemporaryDirectory() as td:
        up = Path(td) / f"{sid}_one.json"
        up.write_text(json.dumps({"id": sid, "channel": channel}))
        rc = upload_short.main(str(up), out, rec)
        if rc:
            return rc
        record = json.loads((Path(rec) / "uploads" / up.name).read_text())
        if not req.get("public"):
            print("uploaded private; request does not ask for public")
            return 0
        pub = Path(td) / f"{sid}_one_public.json"
        pub.write_text(json.dumps({"video_id": record["video_id"], "channel": channel, "title": record["title"],
                                   "approved": req.get("approved", ""), "privacy": "public"}))
        return publish_video.main(str(pub), rec)


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(qc(a[1], a[2]) if a[0] == "qc" else publish(a[1], a[2], a[3]))
