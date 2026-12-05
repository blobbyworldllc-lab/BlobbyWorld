"""The goal engine (shorts/daily/goal.py): YPP target, winner doubling-down, dead-category stop, daily snapshot."""
import datetime as dt
import json

from daily import goal

TODAY = dt.date(2026, 12, 5)


def vid(title, views, days_old=5, privacy="public", by_day=None):
    pub = (TODAY - dt.timedelta(days=days_old)).isoformat() + "T12:00:00Z"
    v = {"video_id": title[:6], "title": title, "views": views, "privacy": privacy, "published": pub}
    if by_day is not None:
        v["by_day"] = by_day
    return v


DONE = [{"question": "Why is every lighthouse dressed differently?", "category": "places"},
        {"question": "Why do sailors say port?", "category": "words"},
        {"question": "Why are flamingos pink?", "category": "animals"},
        {"question": "Why do cats purr?", "category": "animals"},
        {"question": "Why do dogs pant?", "category": "animals"},
        {"question": "Why do owls hoot?", "category": "animals"}]


def test_goal_is_ypp_ad_revenue_and_ladder_ends_there():
    assert goal.GOAL == {"name": "YPP ad revenue (Shorts)", "subs": 1000, "views_90d": 10_000_000}
    assert goal.MILESTONES[-1][1:] == (1000, 10_000_000)
    assert [m[2] for m in goal.MILESTONES] == sorted(m[2] for m in goal.MILESTONES)
    assert goal.WINNER_SLOTS >= 2


def test_winners_beat_the_channel_and_must_be_mature():
    vids = [vid("Why is every lighthouse dressed differently?", 998), vid("Why do sailors say port?", 35),
            vid("Why are flamingos pink?", 3), vid("Brand new hit", 5000, days_old=1),
            vid("Private one", 9999, privacy="private")]
    w = goal.winners(vids, TODAY)
    assert [v["title"] for v in w] == ["Why is every lighthouse dressed differently?"]
    assert goal.winner_categories(vids, DONE, TODAY) == ["places"]


def test_dead_category_needs_enough_mature_flops_and_never_kills_a_winner_category():
    flops = [vid(q["question"], 4) for q in DONE if q["category"] == "animals"]
    assert goal.dead_categories(flops, DONE, TODAY) == ["animals"]
    assert goal.dead_categories(flops[:3], DONE, TODAY) == []          # too few to judge
    flops[0]["views"] = 5000                                         # one hit revives it
    assert "animals" not in goal.dead_categories(flops, DONE, TODAY)


def test_steer_puts_winner_category_first_drops_dead_and_never_repeats_neighbours():
    ts = [{"category": c, "q": i} for i, c in enumerate(["science", "places", "animals", "places", "food", "places"])]
    out = goal.steer(ts, ["places"], ["animals"], slots=2)
    cats = [t["category"] for t in out]
    assert "animals" not in cats
    assert cats[0] == "places" and cats[:3].count("places") == 2
    assert all(a != b for a, b in zip(cats, cats[1:]))
    assert goal.steer(ts, ["places"], [], prev_category="places")[0]["category"] != "places"
    assert goal.steer(ts, [], []) == ts                              # no data: plan unchanged


def test_focus_hint_names_winners_and_stopped_categories():
    vids = [vid("Why is every lighthouse dressed differently?", 998), vid("Why do sailors say port?", 35),
            vid("Why are flamingos pink?", 3)] + [vid(q["question"], 2) for q in DONE[3:]]
    h = goal.focus_hint(vids, DONE, TODAY)
    assert "DOUBLE DOWN" in h and "lighthouse" in h and "animals" in h


def test_snapshot_pace_history_and_markdown():
    bd = {(TODAY - dt.timedelta(days=i)).isoformat(): 10 for i in range(100)}
    vids = [vid("Why is every lighthouse dressed differently?", 1000, days_old=100, by_day=bd)]
    s1 = goal.snapshot(vids, 12, DONE, TODAY)
    assert s1["today"]["views_90d"] == 900 and s1["today"]["views_7d"] == 70
    assert s1["next"]["name"].startswith("M1") and s1["next"]["pace_now_per_day"] == 10
    assert s1["on_track"] is False
    s2 = goal.snapshot(vids, 13, DONE, TODAY + dt.timedelta(days=1), json.loads(json.dumps(s1)))
    assert [h["date"] for h in s2["history"]] == [TODAY.isoformat(), (TODAY + dt.timedelta(days=1)).isoformat()]
    md = goal.markdown(s2)
    assert "10M Shorts views" in md and "❌ behind" in md and "no winner yet" in md


def test_daily_plan_and_report_use_the_goal_engine():
    from daily import run_daily as rd
    import inspect
    src = inspect.getsource(rd.plan)
    assert "goal.steer(" in src and "goal_hint" in src and "dead" in src
    assert "goal.md" in inspect.getsource(rd.report)
