"""Goal engine: steer Gus Asks Why toward YouTube Partner Program (YPP) ad revenue, every day, in code.

The goal and the rules that chase it live here, not in a context file:

  GOAL          YPP ad revenue for Shorts: 1,000 subscribers + 10,000,000 public Shorts views in 90 days.
  MILESTONES    the ladder toward it; each run reports the next rung, the pace needed and the pace we have.
  winners()     Shorts that beat the channel (>= WIN_MIN_VIEWS and >= WIN_MULTIPLE x the median), 2+ days old.
  dead_categories()  categories with DEAD_MIN_SHORTS+ mature Shorts that all stayed under DEAD_MAX_VIEWS.
  steer()       the daily plan applies it: proposals in dead categories are dropped, and at least
                WINNER_SLOTS of the day's Shorts come from a winner's category (double down on what works).
  focus_hint()  tells the topic researcher to propose close cousins of the winners.
  snapshot()    goal.json (with daily history) + goal.md, written by `daily.learn fetch` on every run and
                appended to each day's report, so progress is visible without anyone asking.

Numbers only from YouTube's own APIs (analytics/latest.json); nothing here guesses a metric.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics

GOAL = {"name": "YPP ad revenue (Shorts)", "subs": 1000, "views_90d": 10_000_000}
MILESTONES = [  # (name, subscribers, public Shorts views in the last 90 days)
    ("M1 first traction", 50, 25_000),
    ("M2 real audience", 200, 250_000),
    ("M3 YPP fan-funding tier", 500, 3_000_000),
    ("M4 YPP ad revenue", GOAL["subs"], GOAL["views_90d"]),
]
WIN_MIN_VIEWS = 100
WIN_MULTIPLE = 5
MATURE_DAYS = 2
WINNER_SLOTS = 2
DEAD_MIN_SHORTS = 4
DEAD_MAX_VIEWS = 50
HISTORY_DAYS = 120


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _age_days(v: dict, today: dt.date) -> float:
    p = v.get("published")
    if not p:
        return 0.0
    d = dt.datetime.fromisoformat(p.replace("Z", "+00:00")).date()
    return (today - d).days


def category_of(v: dict, done: list[dict]) -> str | None:
    """A video's category from topics_done.json (the upload title opens with the topic question)."""
    t = _norm(v.get("title", ""))
    for d in done:
        q = _norm(d.get("question", ""))
        if d.get("video_id") and d["video_id"] == v.get("video_id"):
            return d.get("category")
        if q and (t == q or t.startswith(q) or q.startswith(t)):
            return d.get("category")
    return None


def public(vids: list[dict]) -> list[dict]:
    return [v for v in vids if v.get("privacy") == "public"]


def winners(vids: list[dict], today: dt.date) -> list[dict]:
    pub = [v for v in public(vids) if _age_days(v, today) >= MATURE_DAYS]
    if not pub:
        return []
    med = statistics.median(v.get("views", 0) for v in pub)
    bar = max(WIN_MIN_VIEWS, WIN_MULTIPLE * med)
    return sorted([v for v in pub if v.get("views", 0) >= bar], key=lambda v: -v["views"])


def winner_categories(vids: list[dict], done: list[dict], today: dt.date) -> list[str]:
    out = []
    for v in winners(vids, today):
        c = category_of(v, done)
        if c and c not in out:
            out.append(c)
    return out


def dead_categories(vids: list[dict], done: list[dict], today: dt.date) -> list[str]:
    by: dict[str, list[int]] = {}
    for v in public(vids):
        if _age_days(v, today) < MATURE_DAYS + 1:
            continue
        c = category_of(v, done)
        if c:
            by.setdefault(c, []).append(v.get("views", 0))
    keep = set(winner_categories(vids, done, today))
    return sorted(c for c, vs in by.items()
                  if c not in keep and len(vs) >= DEAD_MIN_SHORTS and max(vs) < DEAD_MAX_VIEWS)


def steer(topics: list[dict], win_cats: list[str], dead: list[str], slots: int = WINNER_SLOTS,
          prev_category: str | None = None) -> list[dict]:
    """Order the day's checked topics: dead categories out, winner-category topics first, alternating with
    other categories so no two neighbours share a category (the variety rule in topics.order)."""
    live = [t for t in topics if t.get("category") not in set(dead)]
    if not win_cats:
        return live
    win = [t for t in live if t.get("category") in win_cats]
    other = [t for t in live if t.get("category") not in win_cats]
    out, used_w = [], 0
    while win or other:
        prev = out[-1]["category"] if out else prev_category
        pick = None
        if used_w < slots and win:
            pick = next((t for t in win if t["category"] != prev), None)
        if pick is None:
            pick = next((t for t in other if t["category"] != prev), None)
        if pick is None:
            pick = next((t for t in win if t["category"] != prev), None)
        if pick is None:
            break
        if pick in win:
            win.remove(pick)
            used_w += 1
        else:
            other.remove(pick)
        out.append(pick)
    return out


def focus_hint(vids: list[dict], done: list[dict], today: dt.date) -> str:
    w = winners(vids, today)
    dead = dead_categories(vids, done, today)
    lines = []
    if w:
        lines.append(f"DOUBLE DOWN: at least half of your topics must be close cousins of our winning Shorts "
                     f"(same category, same kind of question, a different subject):")
        lines += [f"- \"{v['title']}\" ({v['views']} views)" for v in w[:5]]
    if dead:
        lines.append("Do NOT propose topics in these categories (every recent Short there stayed under "
                     f"{DEAD_MAX_VIEWS} views): " + ", ".join(dead))
    return "\n".join(lines)


def views_90d(vids: list[dict], today: dt.date) -> int:
    """Public Shorts views in the last 90 days: per-day analytics when present, else lifetime views of
    Shorts published in the window."""
    start = today - dt.timedelta(days=90)
    total = 0
    for v in public(vids):
        bd = v.get("by_day")
        if isinstance(bd, dict) and bd and "error" not in bd:
            total += sum(int(n) for d, n in bd.items() if dt.date.fromisoformat(d) > start)
        elif _age_days(v, today) <= 90:
            total += int(v.get("views", 0))
    return total


def views_last(vids: list[dict], today: dt.date, days: int) -> int | None:
    start, seen, total = today - dt.timedelta(days=days), False, 0
    for v in public(vids):
        bd = v.get("by_day")
        if isinstance(bd, dict) and bd and "error" not in bd:
            seen = True
            total += sum(int(n) for d, n in bd.items() if dt.date.fromisoformat(d) > start)
    return total if seen else None


def next_milestone(subs: int, v90: int):
    for m in MILESTONES:
        if subs < m[1] or v90 < m[2]:
            return m
    return None


def snapshot(vids: list[dict], subs: int | None, done: list[dict], today: dt.date, prev: dict | None = None) -> dict:
    v90 = views_90d(vids, today)
    v7 = views_last(vids, today, 7)
    s = int(subs or 0)
    m = next_milestone(s, v90)
    rec = {"date": today.isoformat(), "subs": subs, "views_90d": v90, "views_7d": v7,
           "public_shorts": len(public(vids))}
    hist = [h for h in (prev or {}).get("history", []) if h.get("date") != rec["date"]][-(HISTORY_DAYS - 1):]
    hist.append(rec)
    snap = {"goal": GOAL, "today": rec, "history": hist,
            "winners": [{"title": v["title"], "views": v["views"]} for v in winners(vids, today)],
            "winner_categories": winner_categories(vids, done, today),
            "dead_categories": dead_categories(vids, done, today)}
    if m:
        need_views = max(0, m[2] - v90)
        snap["next"] = {"name": m[0], "subs": m[1], "views_90d": m[2], "views_short": need_views,
                        "subs_short": max(0, m[1] - s),
                        "pace_needed_per_day": round(m[2] / 90),
                        "pace_now_per_day": round(v7 / 7) if v7 is not None else None}
        p = snap["next"]
        snap["on_track"] = p["pace_now_per_day"] is not None and p["pace_now_per_day"] >= p["pace_needed_per_day"]
    else:
        snap["next"], snap["on_track"] = None, True
    return snap


def markdown(snap: dict) -> str:
    t, n = snap["today"], snap.get("next")
    md = ["## Goal: YouTube ad revenue (1,000 subscribers + 10M Shorts views in 90 days)", "",
          "| Measure | Now | Next milestone | Status |", "|---|---|---|---|"]
    if n:
        ok = "✅ on pace" if snap["on_track"] else "❌ behind"
        md.append(f"| Subscribers | {t['subs'] if t['subs'] is not None else '?'} | {n['subs']:,} ({n['name']}) | "
                  f"{'✅' if not n['subs_short'] else '❌ ' + format(n['subs_short'], ',') + ' to go'} |")
        md.append(f"| Shorts views, 90 days | {t['views_90d']:,} | {n['views_90d']:,} | "
                  f"{'✅' if not n['views_short'] else '❌ ' + format(n['views_short'], ',') + ' to go'} |")
        md.append(f"| Views per day (last 7) | {n['pace_now_per_day'] if n['pace_now_per_day'] is not None else '?'} | "
                  f"{n['pace_needed_per_day']:,} needed | {ok} |")
    else:
        md.append("| All milestones | reached | — | ✅ |")
    md += ["", "Doubling down on: " + (", ".join(f"\"{w['title']}\" ({w['views']:,})" for w in snap["winners"][:3])
                                       or "no winner yet"),
           "Categories stopped: " + (", ".join(snap["dead_categories"]) or "none")]
    return "\n".join(md) + "\n"
