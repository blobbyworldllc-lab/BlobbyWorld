"""analytics.py with fake YouTube Data + Analytics APIs and a fake AI."""

import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import analytics as an  # noqa: E402
import llm  # noqa: E402


class _R:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class FakeYT:
    def __init__(self, videos):
        self.videos_ = videos

    def channels(self):
        class C:
            def list(self, **kw):
                return _R({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        return C()

    def playlistItems(self):
        yt = self

        class P:
            def list(self, **kw):
                return _R({"items": [{"contentDetails": {"videoId": v["id"]}} for v in yt.videos_]})
        return P()

    def videos(self):
        yt = self

        class V:
            def list(self, **kw):
                return _R({"items": [{"id": v["id"], "snippet": {"title": v["title"],
                                                                 "publishedAt": v["published"]},
                                      "contentDetails": {"duration": v["duration"]},
                                      "status": {"privacyStatus": v.get("privacy", "public")}}
                                     for v in yt.videos_]})
        return V()


class FakeYA:
    """Retention: 100% -> slow decline, one steep drop at 50%, a hold at 80%."""

    def __init__(self):
        self.queries = []

    def reports(self):
        ya = self

        class Q:
            def query(self, **kw):
                ya.queries.append(kw)
                if kw.get("dimensions") == "elapsedVideoTimeRatio":
                    rows, w = [], 1.0
                    for i in range(1, 101):
                        at = i / 100
                        w -= 0.15 if i == 50 else 0.004
                        rows.append([at, round(w, 4), 0.9 if i == 80 else 0.5])
                    return _R({"rows": rows})
                return _R({"columnHeaders": [{"name": n} for n in an.METRICS.split(",")],
                           "rows": [[1000, 2000, 95, 62.5, 12, 40]]})
        return Q()


class AnalyticsBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="analytics_"))
        self.hist = self.tmp / "analytics"
        eps = self.tmp / "episodes"
        ep = eps / "ep007"
        ep.mkdir(parents=True)
        (ep / "publish.json").write_text(json.dumps({"video_id": "EP7"}))
        (ep / "cut_review.json").write_text(json.dumps({
            "scene_ids": [1, 2], "spans": [[5.0, 60.0], [60.0, 120.0]]}))
        (ep / "master_script.json").write_text(json.dumps({"scenes": [
            {"id": 1, "action": "Viv presses the button", "purpose": "hook"},
            {"id": 2, "action": "Mom explains the lesson slowly", "purpose": "solution"}]}))
        for p in (mock.patch.object(an, "EPISODES", eps),
                  mock.patch.object(an, "LEARNINGS", self.tmp / "learnings.json")):
            p.start()
            self.addCleanup(p.stop)
        self.videos = [
            {"id": "EP7", "title": "Bubble Trouble | Blobby World", "published": "2026-10-01T10:00:00Z",
             "duration": "PT2M"},
            {"id": "SH1", "title": "Pop! #Shorts", "published": "2026-10-20T10:00:00Z", "duration": "PT21S"},
            {"id": "PRV", "title": "Scheduled", "published": "2026-10-23T10:00:00Z", "duration": "PT20S",
             "privacy": "private"},
        ]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def snap(self, now):
        return an.take_snapshots(FakeYT(self.videos), self.ya, now=now, history_dir=self.hist)


class TestSnapshots(AnalyticsBase):
    def setUp(self):
        super().setUp()
        self.ya = FakeYA()

    def test_first_run_fills_each_due_snapshot_with_its_own_period(self):
        taken = self.snap(datetime(2026, 10, 24, 12, tzinfo=timezone.utc))
        ep = json.loads((self.hist / "EP7.json").read_text())
        self.assertEqual(set(ep["snapshots"]), {"48h", "7d"}, "28d not due yet")
        self.assertEqual(ep["snapshots"]["48h"]["period"], ["2026-10-01", "2026-10-03"])
        self.assertEqual(ep["snapshots"]["7d"]["period"], ["2026-10-01", "2026-10-08"])
        short = json.loads((self.hist / "SH1.json").read_text())
        self.assertEqual(set(short["snapshots"]), {"48h"})
        self.assertTrue(short["video"]["is_short"])
        self.assertFalse((self.hist / "PRV.json").exists(), "private/scheduled videos skipped")
        self.assertEqual(len(taken), 2)

    def test_second_run_only_takes_new_snapshots(self):
        self.snap(datetime(2026, 10, 24, 12, tzinfo=timezone.utc))
        n = len(self.ya.queries)
        self.assertEqual(self.snap(datetime(2026, 10, 24, 13, tzinfo=timezone.utc)), [])
        self.assertEqual(len(self.ya.queries), n)
        later = self.snap(datetime(2026, 10, 30, 12, tzinfo=timezone.utc))
        self.assertTrue(any("28d" in t for t in later))

    def test_retention_drop_is_mapped_to_its_scene(self):
        self.snap(datetime(2026, 10, 24, 12, tzinfo=timezone.utc))
        ep = json.loads((self.hist / "EP7.json").read_text())
        self.assertEqual(ep["episode"], "ep007")
        drop = ep["snapshots"]["7d"]["drops"][0]
        self.assertEqual(drop["time"], "1:00")
        self.assertEqual(drop["scene_id"], 2)
        self.assertIn("explains the lesson", drop["action"])
        hold = ep["snapshots"]["7d"]["holds"][0]
        self.assertEqual((hold["time"], hold["scene_id"]), ("1:36", 2))


class TestLearnings(AnalyticsBase):
    def setUp(self):
        super().setUp()
        self.ya = FakeYA()
        self.snap(datetime(2026, 10, 24, 12, tzinfo=timezone.utc))

    def _ask(self, prompt, schema, **kw):
        self.prompt = prompt
        return {"what_holds_viewers": ["Big slapstick reveals (held 92% at 0:41)"],
                "what_loses_viewers": ["Mom explaining the lesson in words (-18% at 0:12)", "Talking is boring"],
                "title_thumbnail_lessons": ["Faces + 2 words (CTR 6.1% vs 2.3%)"],
                "shorts_lessons": ["Start on the gag (78% vs 51% viewed)"],
                "next_episode_ideas": [{"idea": "Flamewelp toasts a giant marshmallow", "why": "fire gags hold"},
                                       {"idea": "Astrid's bubble race", "why": "bubbles hold"}]}

    def test_learn_uses_real_data_and_feeds_prompts(self):
        data = an.learn(self.hist, ask=self._ask)
        self.assertEqual(data["based_on_videos"], 2)
        self.assertIn("Mom explains the lesson slowly", self.prompt)
        text = an.learnings_text()
        self.assertIn("Mom explaining the lesson in words", text)
        self.assertNotIn("Talking is boring", text, "a lesson quoting no number from the data is dropped")
        self.assertIn("never state a metric", self.prompt)
        import creative_director
        self.assertIn("Big slapstick reveals", creative_director.build_system_prompt())
        import story_review
        self.assertIn("real-viewer lessons", story_review.build_prompt({"scenes": []}))

    def test_idea_queue_hands_out_each_idea_once(self):
        an.learn(self.hist, ask=self._ask)
        self.assertEqual(an.next_idea(), "Flamewelp toasts a giant marshmallow")
        an.learn(self.hist, ask=self._ask)  # re-learning must not re-queue a used idea
        self.assertEqual(an.next_idea(), "Astrid's bubble race")
        self.assertIsNone(an.next_idea())

    def test_ai_down_keeps_previous_learnings(self):
        an.learn(self.hist, ask=self._ask)

        def down(*a, **k):
            raise llm.LLMUnavailable("usage limit")
        self.assertIsNone(an.learn(self.hist, ask=down))
        self.assertIn("Big slapstick reveals", an.learnings_text())

    def test_no_learnings_file_means_no_prompt_block(self):
        self.assertEqual(an.learnings_text(), "")


class TestHelpers(unittest.TestCase):
    def test_iso_duration(self):
        self.assertEqual(an._seconds("PT1M5S"), 65)
        self.assertEqual(an._seconds("PT2H"), 7200)
        self.assertEqual(an._seconds("PT45S"), 45)


if __name__ == "__main__":
    unittest.main()
