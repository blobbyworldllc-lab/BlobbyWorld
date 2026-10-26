"""
Benchmarks: what actually ranks on YouTube for the searches our parents type.

For each query (default: the routine-song searches the channel targets) the
YouTube Data API returns the top results; for each video we record title,
length, views, channel and publish date into pipeline/benchmarks/<slug>.json
(committed, so history accumulates). `--report` summarizes the data: length
quartiles, view medians, and how many top titles use the
"<Instruction>, <Name>!" shape — used to pick title shape and length for the
next episodes instead of guessing.

Uses the same YouTube sign-in as analytics.py (blobby_pipeline/token.json);
no model calls, so it costs nothing from the speed budget.

Usage:
  python pipeline/benchmark.py                     # fetch all default queries
  python pipeline/benchmark.py --query "..."       # fetch one extra query
  python pipeline/benchmark.py --report            # summarize what's on disk
"""

import argparse
import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

BENCHMARKS = BASE / "benchmarks"
RESULTS_PER_QUERY = 25

DEFAULT_QUERIES = [
    "brush your teeth song for kids",
    "bedtime song for toddlers",
    "wash your hands song for kids",
    "clean up song for kids",
    "potty song for toddlers",
    "getting dressed song for kids",
]

# "Brush Your Teeth, Flamewelp!" — instruction or problem, then a name.
INSTRUCTION_NAME_TITLE = re.compile(r"^[^,|]{3,40},\s*[A-Z][\w'-]+[!?]")
ISO_DURATION = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")
SECONDS_PER_HOUR = 3600
SECONDS_PER_MINUTE = 60


def parse_duration(iso: str) -> int:
    """ISO-8601 video duration ('PT1H2M3S') -> seconds."""
    m = ISO_DURATION.fullmatch(iso or "")
    if not m:
        return 0
    hours, minutes, seconds = (int(g or 0) for g in m.groups())
    return hours * SECONDS_PER_HOUR + minutes * SECONDS_PER_MINUTE + seconds


def slug(query: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_")


def youtube_client():
    from analytics import clients
    return clients()[0]


def fetch_query(youtube, query: str) -> dict:
    """Top search results for one query, with per-video stats."""
    search = youtube.search().list(
        q=query, part="id", type="video", maxResults=RESULTS_PER_QUERY,
        relevanceLanguage="en", safeSearch="strict").execute()
    ids = [item["id"]["videoId"] for item in search.get("items", [])]
    videos = []
    if ids:
        details = youtube.videos().list(
            id=",".join(ids), part="snippet,contentDetails,statistics").execute()
        by_id = {v["id"]: v for v in details.get("items", [])}
        videos = [_video_row(by_id[vid], rank) for rank, vid in enumerate(ids, 1)
                  if vid in by_id]
    return {
        "query": query,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "videos": videos,
    }


def _video_row(v: dict, rank: int) -> dict:
    snippet, stats = v.get("snippet", {}), v.get("statistics", {})
    return {
        "rank": rank,
        "video_id": v["id"],
        "title": snippet.get("title", ""),
        "seconds": parse_duration(v.get("contentDetails", {}).get("duration", "")),
        "views": int(stats.get("viewCount", 0)),
        "channel": snippet.get("channelTitle", ""),
        "published": (snippet.get("publishedAt") or "")[:10],
    }


def save(result: dict) -> Path:
    BENCHMARKS.mkdir(parents=True, exist_ok=True)
    path = BENCHMARKS / f"{slug(result['query'])}.json"
    history = []
    if path.exists():
        history = json.loads(path.read_text(encoding="utf-8-sig")).get("history", [])
    history = [h for h in history if h["fetched_at"][:10] != result["fetched_at"][:10]]
    history.append(result)
    path.write_text(json.dumps({"query": result["query"], "history": history},
                               indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def summarize(result: dict) -> dict:
    """Length quartiles, view medians and title shapes for one query's results."""
    videos = result["videos"]
    if not videos:
        return {"query": result["query"], "videos": 0}
    lengths = sorted(v["seconds"] for v in videos)
    views = sorted(v["views"] for v in videos)
    named = sum(1 for v in videos if INSTRUCTION_NAME_TITLE.match(v["title"]))
    return {
        "query": result["query"],
        "videos": len(videos),
        "length_q1_s": _quantile(lengths, 0.25),
        "length_median_s": _quantile(lengths, 0.5),
        "length_q3_s": _quantile(lengths, 0.75),
        "views_median": _quantile(views, 0.5),
        "views_top": views[-1],
        "titles_instruction_name": named,
    }


def _quantile(sorted_values: list, q: float) -> int:
    return int(statistics.quantiles(sorted_values, n=100, method="inclusive")[
        max(int(q * 100) - 1, 0)]) if len(sorted_values) > 1 else int(sorted_values[0])


def latest(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return data["history"][-1]


def report() -> list[dict]:
    rows = [summarize(latest(p)) for p in sorted(BENCHMARKS.glob("*.json"))]
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--query", action="append", default=[],
                    help="extra query to fetch (repeatable)")
    ap.add_argument("--report", action="store_true", help="summarize what's on disk")
    args = ap.parse_args()
    if args.report:
        report()
        return 0
    youtube = youtube_client()
    for query in args.query or DEFAULT_QUERIES:
        result = fetch_query(youtube, query)
        path = save(result)
        print(f"{query}: {len(result['videos'])} videos -> {path.name}")
        print(json.dumps(summarize(result), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
