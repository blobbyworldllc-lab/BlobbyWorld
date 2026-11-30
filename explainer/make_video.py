"""Make a video from a script, or run a whole week with no one involved.

  python explainer/make_video.py build --script channel/scripts/ep001.json --out out
  python explainer/make_video.py weekly --out out            (topic -> script -> review -> video -> check -> private upload)

A video is only finished when it passes: the reviewer's script scores, the code fact
checks against live data, and the reviewer's look at the finished frames. Uploads are
always private; nothing goes public without the owner's say-so.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import zlib
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import assets  # noqa: E402
import render  # noqa: E402

NICHE = "space and astronomy"


def contact_sheet(video: Path, out: Path, n: int = 16) -> Path:
    secs = assets.probe_seconds(str(video))
    tiles = out.parent / (out.stem + "_tiles")
    tiles.mkdir(exist_ok=True)
    for i in range(n):
        t = secs * (i + 0.5) / n
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=480:-2", str(tiles / f"{i:02d}.jpg")], check=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tiles / "%02d.jpg"), "-vf", "tile=4x4",
                    "-frames:v", "1", str(out)], check=True)
    return out


def metadata(script: dict, info: dict, credits: list) -> dict:
    lines = [script["description"].strip(), "", "Chapters", render.chapter_text(info["chapters"]), "", "Sources"]
    lines += [f"{s['name']}: {s['url']}" for s in script["sources"]]
    lines += ["", "Pictures"]
    seen = set()
    for c in credits:
        k = c.get("url")
        if k in seen:
            continue
        seen.add(k)
        lines.append(f"{c.get('title') or c['credit']}: {c['credit']} ({c.get('url', '')})")
    lines += ["", "NASA material is used under NASA's media guidelines and does not imply NASA endorsement."]
    return {"title": script["title"], "description": "\n".join(lines)[:4900], "tags": script.get("tags", [])[:15]}


def add_brand(script: dict) -> dict:
    """Video rule 18: every video gets the channel opener right after its cold-open hook and a subscribe beat at the
    very end, after the outtakes, both from channel/brand.json, so the look and sting stay the same everywhere."""
    import motion
    b = motion.brand()
    def is_brand(sc):
        return (sc.get("visual") or {}).get("spec", {}).get("type") == "brand"
    scenes = script["scenes"]
    if not any(is_brand(sc) for sc in scenes):
        opener = {"narration": f"{b['name'].title()}. {b['tagline']}", "lead_in": 1.7, "min_seconds": b.get("opener_seconds", 4.6),
                  "sources": [], "music": "sting", "beat": "Channel opener (rule 18)",
                  "visual": {"kind": "anim", "spec": {"type": "brand", "mode": "opener"}}}
        sub = {"narration": script.get("subscribe_narration") or b["subscribe_line"], "sources": script.get("subscribe_sources", []),
               "music": "lift", "beat": "Subscribe beat and next episode (rule 18)", "min_seconds": 5.0,
               "visual": {"kind": "anim", "spec": {"type": "brand", "mode": "subscribe", "next": script.get("next", "")}}}
        if script.get("subscribe_shots"):    # interest meter r16: show what the tease names, then the subscribe card
            sub["visual"] = {"kind": "shots", "shots": list(script["subscribe_shots"]) + [dict(sub["visual"], w=1.0, start_on="subscribe")]}
            sub["min_seconds"] = 12.0
        scenes.append(sub)                  # interest meter: outtakes keep the energy, subscribe closes over the end
        scenes.insert(1, opener)
        if script.get("beat_map"):          # scene numbers after the opener insert
            script["beat_map"] = {str(int(k) + (int(k) >= 1)): v for k, v in script["beat_map"].items()}
    sh = (script.get("short") or {}).get("scenes")
    if sh and not any(is_brand(sc) for sc in sh):
        sh.insert(1, {"narration": f"{b['name'].title()}.", "lead_in": 0.9, "min_seconds": 4.0,   # rule 18: Shorts too (4-6 s)
                      "sources": [], "music": "sting", "beat": "Channel opener, Short (rule 18)",
                      "visual": {"kind": "anim", "spec": {"type": "brand", "mode": "opener"}}})
        sh.append({"narration": b.get("short_line", "Subscribe for a new world every week."), "sources": [], "music": "lift",
                   "beat": "Short end card (rule 18)", "min_seconds": 2.6,
                   "visual": {"kind": "anim", "spec": {"type": "brand", "mode": "subscribe", "next": script.get("next", "")}}})
    return script


def build(script: dict, out: Path, slug: str, threads: int = 2, final_review: bool = True) -> dict:
    add_brand(script)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    facts = {}
    if script.get("checks"):
        import agents
        facts = assets.exo_facts(work)
        for c in script["checks"]:           # per-planet facts, e.g. "score:51 Peg b" or "pl_eqt:55 Cnc e"
            if ":" in c["fact"]:
                field, name = c["fact"].split(":", 1)
                row = assets.find_planet(work, name)
                num = lambda f: assets._num(row.get(f))
                if field == "score":
                    facts[c["fact"]] = assets.earth_score(row)["total"]
                elif field == "gravity":         # surface gravity in Earth g: mass / radius squared
                    facts[c["fact"]] = num("pl_bmasse") / num("pl_rade") ** 2
                elif field == "star_width":      # how much wider the star looks than our Sun does from Earth
                    facts[c["fact"]] = num("st_rad") / num("pl_orbsmax")
                else:
                    facts[c["fact"]] = num(field)
        bad = agents.check_facts(script, facts)
        if bad:
            raise SystemExit("fact check failed:\n" + "\n".join(bad))
    credits = assets.resolve(script["scenes"], work, 1920, 1080)
    info = render.render(script["scenes"], out / f"{slug}.mp4", work, seed=zlib.crc32(slug.encode()) % 1000, threads=threads)
    result = {"long": info, "facts": facts}
    if script.get("short"):
        sc = script["short"]["scenes"]
        credits += assets.resolve(sc, work, 1080, 1920)
        result["short"] = render.render(sc, out / f"{slug}--short.mp4", work, seed=zlib.crc32(slug.encode()) % 1000 + 7,
                                        vertical=True, threads=threads)
    # render QC: measure the finished files and lay out frame sheets for the render QC agent
    import qc
    plan = script.get("beat_map")
    for key, name in (("long", slug), ("short", f"{slug}--short")):
        if key in result:
            tl = result[key].pop("timeline")
            (out / f"{name}--timeline.json").write_text(json.dumps(tl, indent=1), encoding="utf-8")
            q = qc.run(out / f"{name}.mp4", tl, out / f"{name}--qc", beat_plan=plan if key == "long" else None)
            result[key]["qc_issues"] = q["issues"]
            print(f"render QC {name}: {len(q['issues'])} issues", *q["issues"], sep="\n  ")
    sheet = contact_sheet(out / f"{slug}.mp4", out / f"{slug}--frames.jpg")
    meta = metadata(script, info, credits)
    (out / f"{slug}--youtube.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    scene_kinds = {}
    for s in script["scenes"]:
        scene_kinds[s["visual"].get("kind")] = scene_kinds.get(s["visual"].get("kind"), 0) + 1
    stats = {"minutes": round(info["seconds"] / 60, 1), "scenes": len(script["scenes"]), "kinds": scene_kinds,
             "facts": facts}
    result["stats"] = stats
    if final_review and (os.environ.get("GEMINI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")):
        import agents
        result["video_review"] = agents.review_video(script, sheet, stats)
        result["director_review"] = agents.direct_video(script, sheet, stats)
        qd = out / f"{slug}--qc"
        q = json.loads((qd / "qc.json").read_text())
        result["render_qc"] = agents.render_qc(script, q, [qd / n for n in q["sheets"]])
        tl = json.loads((out / f"{slug}--timeline.json").read_text())
        result["interest_meter"] = agents.interest_meter(script, tl, [qd / n for n in q["sheets"]])
    (out / f"{slug}--report.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"minutes": stats["minutes"], "short_seconds": result.get("short", {}).get("seconds"),
                      "video_review": result.get("video_review"),
                      "director_review": result.get("director_review")}, indent=2))
    return result


def upload_private(video: Path, meta: dict) -> str | None:
    """Private upload to the channel's own YouTube account, only if its sign-in is set up."""
    tok = os.environ.get("EXPLAINER_YT_TOKEN_FILE")
    if not tok or not Path(tok).exists():
        print("no YouTube sign-in for this channel yet: video kept as a file only")
        return None
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build as gbuild
    from googleapiclient.http import MediaFileUpload
    yt = gbuild("youtube", "v3", credentials=Credentials.from_authorized_user_file(tok))
    body = {"snippet": {"title": meta["title"], "description": meta["description"], "tags": meta["tags"],
                        "categoryId": "28"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}
    r = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(video), resumable=True)).execute()
    return r["id"]


def weekly(out: Path, threads: int) -> int:
    import agents
    past = agents.history()
    topic = agents.choose_topic(NICHE, past)
    facts = assets.exo_facts(out / "work")
    log: list = []
    script = agents.write_and_review(topic, NICHE, facts, past, log)
    (out / "review_log.json").write_text(json.dumps({"topic": topic, "rounds": log}, indent=2), encoding="utf-8")
    if script is None:
        print(f"no script passed review in {agents.MAX_ROUNDS} rounds; nothing made this week")
        return 2
    n = len(past) + 1
    slug = f"ep{n:03d}"
    (ROOT / "channel" / "scripts").mkdir(parents=True, exist_ok=True)
    (ROOT / "channel" / "scripts" / f"{slug}.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    res = build(script, out, slug, threads)
    vr = res.get("video_review") or {}
    dr = res.get("director_review") or {}
    qr, im = res.get("render_qc") or {}, res.get("interest_meter") or {}
    if not (vr.get("pass") and vr.get("score", 0) >= 8 and dr.get("pass") and dr.get("score", 0) >= 8
            and qr.get("pass") and im.get("pass")
            and all(w.get("score", 0) >= agents.INTEREST_PASS for w in im.get("windows", [{}]))):
        print("finished video failed the final check; not uploaded")
        return 3
    meta = json.loads((out / f"{slug}--youtube.json").read_text())
    vid = upload_private(out / f"{slug}.mp4", meta)
    past.append({"n": n, "title": script["title"], "format": script.get("format"), "date": date.today().isoformat(),
                 "youtube_id": vid, "scores": log[-1]["scores"]})
    (ROOT / "channel" / "history.json").write_text(json.dumps(past, indent=2), encoding="utf-8")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["build", "weekly"])
    ap.add_argument("--script")
    ap.add_argument("--out", default="out")
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.action == "build":
        script = json.loads(Path(a.script).read_text(encoding="utf-8"))
        build(script, out, Path(a.script).stem, a.threads)
        return 0
    return weekly(out, a.threads)


if __name__ == "__main__":
    sys.exit(main())
