"""
Analytics loop: real viewer data -> channel learnings -> next scripts.

For every video on the channel (episodes and Shorts, including ones made
before this pipeline):
  1. Snapshots at 48 h, 7 days and 28 days after publishing (YouTube
     Analytics API): views, watch time, average % viewed, average view
     duration, subscribers gained, likes, and the audience retention curve.
  2. Retention -> scenes: the steepest drop-offs and the strongest holds,
     mapped to the exact scene (action, purpose) for episodes made by this
     pipeline (episodes/<ep>/publish.json + cut_review.json).
  3. Learnings (AI on the Claude subscription): what holds viewers, what
     loses them, title/thumbnail and Shorts lessons, and next episode ideas,
     saved to pipeline/channel_learnings.json. The Creative Director, the
     story editor and the packaging step read it, and
     `run_pipeline.py --idea auto` takes the next idea from it.

History is kept in pipeline/analytics/<video_id>.json (committed, so it
survives new machines).

One-time: re-run `python blobby_pipeline/auth_youtube.py` so the YouTube
sign-in includes read-only Analytics access.

Usage:
  python pipeline/analytics.py            # take due snapshots, update learnings
  python pipeline/analytics.py --report   # print the latest numbers
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import llm  # noqa: E402
from paths import BLOBBY_PIPELINE, EPISODES  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
HISTORY = BASE / "analytics"
LEARNINGS = BASE / "channel_learnings.json"
SNAPSHOTS = {"48h": timedelta(hours=48), "7d": timedelta(days=7), "28d": timedelta(days=28)}
METRICS = ("views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,"
           "subscribersGained,likes")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]

LEARN_SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "array", "items": {"type": "string"}} for k in
                   ("what_holds_viewers", "what_loses_viewers", "title_thumbnail_lessons",
                    "shorts_lessons")} | {
        "next_episode_ideas": {"type": "array", "items": {
            "type": "object",
            "properties": {"idea": {"type": "string"}, "why": {"type": "string"}},
            "required": ["idea", "why"], "additionalProperties": False}}},
    "required": ["what_holds_viewers", "what_loses_viewers", "title_thumbnail_lessons",
                 "shorts_lessons", "next_episode_ideas"],
    "additionalProperties": False,
}


class AnalyticsBlocked(Exception):
    pass


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def clients():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = BLOBBY_PIPELINE / "token.json"
    if not token.exists():
        raise AnalyticsBlocked("YouTube sign-in missing: run python blobby_pipeline/auth_youtube.py")
    token_data = json.loads(token.read_text(encoding="utf-8-sig"))
    granted = token_data.get("scopes") or []
    if granted and SCOPES[2] not in granted:
        raise AnalyticsBlocked("the YouTube sign-in has no Analytics access yet: re-run "
                               "python blobby_pipeline/auth_youtube.py once")
    creds = Credentials.from_authorized_user_info(token_data, SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    return (build("youtube", "v3", credentials=creds),
            build("youtubeAnalytics", "v2", credentials=creds))


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------

def _seconds(iso_duration: str) -> int:
    import re
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_duration or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def channel_videos(yt) -> list[dict]:
    ch = yt.channels().list(part="contentDetails", mine=True).execute()
    uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, page = [], None
    while True:
        res = yt.playlistItems().list(part="contentDetails", playlistId=uploads,
                                      maxResults=50, pageToken=page).execute()
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        page = res.get("nextPageToken")
        if not page:
            break
    videos = []
    for i in range(0, len(ids), 50):
        res = yt.videos().list(part="snippet,contentDetails,status",
                               id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            secs = _seconds(v["contentDetails"]["duration"])
            videos.append({"video_id": v["id"], "title": v["snippet"]["title"],
                           "published_at": v["snippet"]["publishedAt"], "seconds": secs,
                           "is_short": secs <= 60,
                           "privacy": v["status"].get("privacyStatus")})
    return videos


def kpis(ya, video_id: str, start: str, end: str) -> dict:
    try:
        res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                 metrics=METRICS, filters=f"video=={video_id}").execute()
        cols = [h["name"] for h in res.get("columnHeaders", [])]
        row = (res.get("rows") or [[0] * len(cols)])[0]
        return dict(zip(cols, row))
    except Exception:
        return {}


def retention(ya, video_id: str, start: str, end: str) -> list[dict]:
    try:
        res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                 metrics="audienceWatchRatio,relativeRetentionPerformance",
                                 dimensions="elapsedVideoTimeRatio",
                                 filters=f"video=={video_id}").execute()
        return [{"at": r[0], "watch": r[1], "relative": r[2]} for r in res.get("rows") or []]
    except Exception as e:
        # Lower-view videos or fresh uploads often have no relative retention or trigger 500 backendError
        try:
            res = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                                     metrics="audienceWatchRatio",
                                     dimensions="elapsedVideoTimeRatio",
                                     filters=f"video=={video_id}").execute()
            return [{"at": r[0], "watch": r[1], "relative": 0.0} for r in res.get("rows") or []]
        except Exception:
            return []


# --------------------------------------------------------------------------
# Retention -> scenes
# --------------------------------------------------------------------------

def episode_map() -> dict[str, dict]:
    """video_id -> {episode, spans, scenes} for pipeline-made episodes."""
    out = {}
    for pub in EPISODES.glob("*/publish.json"):
        ep_dir = pub.parent
        done = _read(pub, {})
        review = _read(ep_dir / "cut_review.json", {})
        script = _read(ep_dir / "master_script.json", {})
        if done.get("video_id") and review.get("spans"):
            scenes = {int(s["id"]): s for s in script.get("scenes", [])}
            out[done["video_id"]] = {
                "episode": ep_dir.name,
                "shots": [{"start": a, "end": b, "scene_id": sid,
                           "action": scenes.get(sid, {}).get("action", ""),
                           "purpose": scenes.get(sid, {}).get("purpose", "")}
                          for sid, (a, b) in zip(review["scene_ids"], review["spans"])]}
    return out


def moments(curve: list[dict], seconds: int, shots: list[dict] | None, top: int = 3) -> dict:
    """Steepest drop-offs and strongest holds, with the scene at that time.
    Ignores the first 3% (normal intro churn) and last 5% (end screen)."""
    pts = [p for p in curve if 0.03 <= p["at"] <= 0.95]
    steps = [{"at": b["at"], "change": round(b["watch"] - a["watch"], 4),
              "relative": b["relative"]} for a, b in zip(pts, pts[1:])]

    def where(at):
        t = at * seconds
        m = {"time": f"{int(t // 60)}:{int(t % 60):02d}", "seconds": round(t, 1)}
        for sh in shots or []:
            if sh["start"] <= t < sh["end"]:
                m.update(scene_id=sh["scene_id"], action=sh["action"], purpose=sh["purpose"])
        return m
    drops = sorted(steps, key=lambda s: s["change"])[:top]
    holds = sorted(steps, key=lambda s: (-s["relative"], -s["change"]))[:top]
    return {"drops": [{**where(s["at"]), "change": s["change"]} for s in drops if s["change"] < 0],
            "holds": [{**where(s["at"]), "relative": s["relative"]} for s in holds]}


# --------------------------------------------------------------------------
# Snapshots + learnings
# --------------------------------------------------------------------------

def due_snapshots(video: dict, history: dict, now: datetime) -> list[str]:
    published = datetime.fromisoformat(video["published_at"].replace("Z", "+00:00"))
    return [name for name, age in SNAPSHOTS.items()
            if now >= published + age and name not in history.get("snapshots", {})]


def take_snapshots(yt=None, ya=None, now=None, history_dir: Path = HISTORY) -> list[str]:
    if yt is None:
        yt, ya = clients()
    now = now or datetime.now(timezone.utc)
    mapping = episode_map()
    taken = []
    for v in channel_videos(yt):
        if v["privacy"] != "public":
            continue
        path = history_dir / f"{v['video_id']}.json"
        hist = _read(path, {"video": v, "snapshots": {}})
        hist["video"] = v
        due = due_snapshots(v, hist, now)
        if not due:
            continue
        start = v["published_at"][:10]
        published = datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))
        shots = (mapping.get(v["video_id"]) or {}).get("shots")
        for name in due:
            # Each snapshot covers its own period, even when taken late
            # (e.g. the first run on older episodes).
            end = (published + SNAPSHOTS[name]).date().isoformat()
            curve = retention(ya, v["video_id"], start, end)
            hist["snapshots"][name] = {"taken_at": now.isoformat(timespec="seconds"),
                                       "period": [start, end],
                                       "kpis": kpis(ya, v["video_id"], start, end),
                                       **moments(curve, v["seconds"], shots)}
        if v["video_id"] in mapping:
            hist["episode"] = mapping[v["video_id"]]["episode"]
        _write(path, hist)
        taken.append(f"{v['title'][:40]} ({', '.join(due)})")
    return taken


def _latest(hist: dict) -> dict | None:
    for name in reversed(list(SNAPSHOTS)):
        if name in hist.get("snapshots", {}):
            return {"snapshot": name, **hist["snapshots"][name]}
    return None


def learn(history_dir: Path = HISTORY, ask=llm.claude_code_json) -> dict | None:
    rows = []
    for f in sorted(history_dir.glob("*.json")):
        hist = _read(f)
        latest = _latest(hist)
        if latest:
            rows.append({"title": hist["video"]["title"], "short": hist["video"]["is_short"],
                         "published": hist["video"]["published_at"][:10],
                         "episode": hist.get("episode"), **latest})
    if not rows:
        return None
    prompt = (
        "You are the growth analyst for Blobby World, a YouTube channel for kids aged 2-6 "
        "aiming for million-view episodes. Below is real per-video data (latest snapshot: "
        "48h, 7d or 28d) with the steepest audience drop-offs and the strongest holds, mapped "
        "to scene descriptions where known. Find patterns across videos, not one-offs; be "
        "concrete enough that a scriptwriter can act on each point. Few videos means "
        "tentative lessons: say so in the wording. Every point must quote the number(s) "
        "from DATA it rests on (views, average view %, a drop at 0:12...); never state a "
        "metric or industry statistic that is not in DATA. Points without a number are "
        "discarded.\n\n"
        "Return what_holds_viewers, what_loses_viewers, title_thumbnail_lessons, "
        "shorts_lessons (2-6 points each) and 5 next_episode_ideas (one-line ideas a "
        "toddler would love, built on what holds viewers, using the cast Mom, Viv, "
        "Flamewelp, Astrid, Turbo, Bolt, Zoom-Bot, the Blobbies).\n\n"
        f"DATA:\n{json.dumps(rows, indent=1, ensure_ascii=False)}")
    s = CONFIG.get("llm") or {}
    try:
        result = ask(prompt, LEARN_SCHEMA, model=s.get("model"),
                     timeout=int(s.get("timeout_seconds", 900)))
    except llm.LLMUnavailable as e:
        print(f"[!] learnings not updated (AI could not run: {e}); previous ones kept")
        return None
    # Evidence only: a lesson that quotes no number from the data is dropped.
    for key in ("what_holds_viewers", "what_loses_viewers", "title_thumbnail_lessons", "shorts_lessons"):
        result[key] = [x for x in result[key] if re.search(r"\d", x)]
    previous = _read(LEARNINGS, {})
    used = set(previous.get("used_ideas", []))
    result["next_episode_ideas"] = [i for i in result["next_episode_ideas"] if i["idea"] not in used]
    learnings = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 "based_on_videos": len(rows), "used_ideas": sorted(used), **result}
    _write(LEARNINGS, learnings)
    return learnings


def learnings_text(sections=("what_holds_viewers", "what_loses_viewers"), limit: int = 6) -> str:
    """Block for the Creative Director / story editor / packaging prompts."""
    data = _read(LEARNINGS)
    if not data:
        return ""
    lines = [f"CHANNEL LEARNINGS (from real viewer data, {data.get('based_on_videos', 0)} videos):"]
    for sec in sections:
        items = data.get(sec) or []
        if items:
            lines.append(sec.replace("_", " ").capitalize() + ":")
            lines += [f"- {x}" for x in items[:limit]]
    return "\n".join(lines) if len(lines) > 1 else ""


def next_idea(mark_used: bool = True) -> str | None:
    data = _read(LEARNINGS)
    if not data or not data.get("next_episode_ideas"):
        return None
    idea = data["next_episode_ideas"].pop(0)["idea"]
    if mark_used:
        data["used_ideas"] = sorted(set(data.get("used_ideas", [])) | {idea})
        _write(LEARNINGS, data)
    return idea


def report(history_dir: Path = HISTORY) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for f in sorted(history_dir.glob("*.json")):
        hist = _read(f)
        latest = _latest(hist)
        if not latest:
            continue
        k = latest["kpis"]
        kind = "Short" if hist["video"]["is_short"] else "Episode"
        print(f"{hist['video']['title'][:48]:48s} {kind:7s} {latest['snapshot']:>3s}  "
              f"views {k.get('views', 0):>7}  avg viewed {k.get('averageViewPercentage', 0):5.1f}%  "
              f"subs +{k.get('subscribersGained', 0)}")
        for d in latest.get("drops", [])[:1]:
            print(f"    biggest drop {d['time']}" + (f" (scene {d['scene_id']}: {d['action'][:50]})"
                                                     if d.get("scene_id") else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    if args.report:
        report()
        return
    try:
        taken = take_snapshots()
    except AnalyticsBlocked as e:
        print(f"STOPPED: {e}")
        sys.exit(1)
    print(f"Snapshots taken: {len(taken)}" + "".join(f"\n  {t}" for t in taken))
    if taken or not LEARNINGS.exists():
        data = learn()
        if data:
            print(f"Learnings updated from {data['based_on_videos']} videos; "
                  f"{len(data['next_episode_ideas'])} ideas queued.")


if __name__ == "__main__":
    main()
