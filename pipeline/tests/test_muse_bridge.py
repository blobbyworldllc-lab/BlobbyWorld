"""
muse_bridge.py against a fake Muse worker that follows Muse's watcher spec
(docs/MUSE_BRIDGE.md): drains inbox/ at most 6 clips per run, writes
outbox/<job_id>/<name>.mp4 + result.json, records a snapshot_id per clip,
reports "partial" while a job spans runs.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import muse_bridge as mb  # noqa: E402


class FakeMuse:
    """Runs one watcher pass each time the driver sleeps."""

    def __init__(self, bridge: Path, per_run=6, fail_names=()):
        self.bridge, self.per_run, self.fail_names = bridge, per_run, set(fail_names)
        self.runs = 0
        self.seen_jobs = []
        self.done_clips: dict[str, list] = {}

    def run_once(self, *_):
        self.runs += 1
        budget = self.per_run
        inbox = self.bridge / "inbox"
        for job_file in sorted(inbox.glob("*.json"), key=lambda p: p.stat().st_mtime):
            job = json.loads(job_file.read_text())
            if job["job_id"] not in [j["job_id"] for j in self.seen_jobs]:
                self.seen_jobs.append(job)
            done = self.done_clips.setdefault(job["job_id"], [])
            out = self.bridge / "outbox" / job["job_id"]
            out.mkdir(parents=True, exist_ok=True)
            for clip in job["clips"]:
                if budget == 0:
                    break
                if clip["name"] in [d["name"] for d in done]:
                    continue
                budget -= 1
                if clip["name"] in self.fail_names:
                    done.append({"name": clip["name"], "file": None, "snapshot_id": None,
                                 "error": "generation failed"})
                    continue
                (out / f"{clip['name']}.mp4").write_bytes(b"clip:" + clip["name"].encode())
                done.append({"name": clip["name"], "file": f"{clip['name']}.mp4",
                             "snapshot_id": f"snap-{clip['name']}", "error": None})
            finished = len(done) == len(job["clips"])
            status = ("failed" if all(d["error"] for d in done) else "done") if finished else "partial"
            (out / "result.json").write_text(json.dumps({"status": status, "clips": done}))
            if finished:
                (self.bridge / "done").mkdir(exist_ok=True)
                job_file.rename(self.bridge / "done" / job_file.name)


class BridgeTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="muse_bridge_"))
        self.bridge = self.tmp / "bridge"
        self.approved = self.tmp / "approved"
        self.downloads = self.tmp / "downloads"
        self.episodes = self.tmp / "episodes"
        self.approved.mkdir()
        ref = self.tmp / "character_sheet.png"
        ref.write_bytes(b"png")
        self.config = json.loads(json.dumps(mb.CONFIG))
        self.config["muse"].update(takes_per_beat=2, poll_seconds=0, job_timeout_minutes=1)
        self.config["qa"]["max_regeneration_attempts"] = 3
        for p in (mock.patch.object(mb, "QUEUE_APPROVED", self.approved),
                  mock.patch.object(mb, "DOWNLOADS", self.downloads),
                  mock.patch.object(mb, "EPISODES", self.episodes),
                  mock.patch.object(mb, "ROOT", self.tmp),
                  mock.patch.object(mb, "CONFIG", self.config),
                  mock.patch.object(mb.canon, "reference_images", return_value=[ref]),
                  mock.patch.dict(os.environ, {"VIDEO_BRIDGE_DIR": str(self.bridge)})):
            p.start()
            self.addCleanup(p.stop)
        self.muse = FakeMuse(self.bridge)
        self.qa_script: dict[str, list[str]] = {}
        self.qa_calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_beats(self, n=3):
        for i in range(1, n + 1):
            bid = f"ep950_beat_{i:02d}"
            (self.approved / f"{bid}.json").write_text(json.dumps({
                "episode_id": "ep950", "beat_id": bid, "provider": "muse",
                "characters": ["Mom", "Viv"], "prompt": f"shot {i}", "kling_prompt": f"shot {i}",
                "chain_from": None if i == 1 else f"ep950_beat_{i - 1:02d}",
                "requires_reference": "character_sheet.png",
                "status": "approved", "attempts": 0}))

    def fake_qa(self, beat_id, clip, previous):
        """Stands in for qa_vision.process: pops the next scripted outcome."""
        self.qa_calls.append((beat_id, clip.name, previous.name if previous else None))
        outcome = (self.qa_script.get(beat_id) or ["qa_passed"]).pop(0) \
            if self.qa_script.get(beat_id) else "qa_passed"
        f = self.approved / f"{beat_id}.json"
        beat = json.loads(f.read_text())
        if outcome == "qa_passed":
            beat.update(status="qa_passed", video_file=str(clip))
        elif outcome == "retry":
            beat["attempts"] += 1
            beat.update(status="retry", prompt=beat["prompt"] + " (fixed)",
                        kling_prompt=beat["prompt"] + " (fixed)")
        else:
            beat.update(status=outcome, qa_error="checker unsure")
        f.write_text(json.dumps(beat))
        return outcome

    def run(self, result=None):
        return super().run(result)

    def run_episode(self):
        mb.run_episode("ep950", qa=self.fake_qa, sleep=self.muse.run_once)

    def beat(self, i):
        return json.loads((self.approved / f"ep950_beat_{i:02d}.json").read_text())


class TestChaining(BridgeTestBase):
    def test_each_shot_continues_from_previous_snapshot(self):
        self.add_beats(3)
        self.run_episode()
        jobs = self.muse.seen_jobs
        self.assertEqual(len(jobs), 3, "one job per shot, submitted in order")
        self.assertIsNone(jobs[0]["clips"][0]["resume_from_snapshot_id"])
        self.assertEqual(jobs[1]["clips"][0]["resume_from_snapshot_id"], "snap-ep950_beat_01_take1")
        self.assertEqual(jobs[2]["clips"][0]["resume_from_snapshot_id"], "snap-ep950_beat_02_take1")
        for i in (1, 2, 3):
            b = self.beat(i)
            self.assertEqual(b["status"], "qa_passed")
            self.assertEqual(b["snapshot_id"], f"snap-ep950_beat_{i:02d}_take1")

    def test_job_carries_takes_images_and_character_locks(self):
        self.add_beats(1)
        self.run_episode()
        job = self.muse.seen_jobs[0]
        self.assertEqual([c["name"] for c in job["clips"]],
                         ["ep950_beat_01_take1", "ep950_beat_01_take2"])
        self.assertEqual(job["clips"][0]["images"], ["assets/ep950/character_sheet.png"])
        self.assertTrue((self.bridge / "assets/ep950/character_sheet.png").exists())
        self.assertIn("6-year-old", job["character_bible"])
        self.assertIn("SIZE LOCK", job["character_bible"])

    def test_continuity_qa_gets_previous_clip(self):
        self.add_beats(2)
        self.run_episode()
        self.assertEqual(self.qa_calls[0][2], None)
        self.assertEqual(self.qa_calls[1][2], "ep950_beat_01_take1.mp4")

    def test_episode_state_marks_generate_done(self):
        self.add_beats(1)
        self.run_episode()
        state = json.loads((self.episodes / "ep950" / "state.json").read_text())
        self.assertEqual(state["stages"]["generate"]["status"], "done")
        self.assertEqual(state["stages"]["clip_qa"]["status"], "done")


class TestTakesAndRetries(BridgeTestBase):
    def test_second_take_used_when_first_fails(self):
        self.add_beats(2)
        self.qa_script["ep950_beat_01"] = ["retry", "qa_passed"]
        self.run_episode()
        self.assertEqual(self.beat(1)["take"], 2)
        self.assertEqual(self.muse.seen_jobs[1]["clips"][0]["resume_from_snapshot_id"],
                         "snap-ep950_beat_01_take2")

    def test_all_takes_fail_resubmits_rewritten_prompt(self):
        self.add_beats(1)
        self.qa_script["ep950_beat_01"] = ["retry", "retry", "qa_passed"]
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 2)
        self.assertTrue(self.muse.seen_jobs[1]["clips"][0]["prompt"].endswith("(fixed)"))

    def test_muse_generation_failure_retries_then_succeeds(self):
        self.add_beats(1)
        self.muse.fail_names = {"ep950_beat_01_take1", "ep950_beat_01_take2"}
        calls = {"n": 0}
        real = self.muse.run_once

        def flaky(*a):
            calls["n"] += 1
            if calls["n"] > 1:
                self.muse.fail_names = set()
            real(*a)
        mb.run_episode("ep950", qa=self.fake_qa, sleep=flaky)
        self.assertEqual(self.beat(1)["status"], "qa_passed")
        self.assertEqual(self.beat(1)["attempts"], 1)

    def test_partial_result_keeps_waiting(self):
        self.add_beats(1)
        self.muse.per_run = 1  # 2 takes -> spans two watcher runs
        self.run_episode()
        self.assertEqual(self.muse.runs, 2)
        self.assertEqual(self.beat(1)["status"], "qa_passed")


class TestHumanAndRecovery(BridgeTestBase):
    def test_unsure_qa_stops_for_human_then_approve_continues(self):
        self.add_beats(2)
        self.qa_script["ep950_beat_01"] = ["needs_manual_review", "needs_manual_review"]
        with self.assertRaises(mb.BridgeStopped) as cm:
            self.run_episode()
        self.assertIn("approve ep950_beat_01", str(cm.exception))
        self.assertEqual(len(self.muse.seen_jobs), 1, "next shot must not start")

        with mock.patch("clip_gate.technical_qa", return_value=("pass", [])):
            mb.approve("ep950_beat_01", 2, "checked by eye")
        b = self.beat(1)
        self.assertEqual((b["status"], b["take"], b["approved_by"]), ("qa_passed", 2, "human"))
        self.assertEqual(b["snapshot_id"], "snap-ep950_beat_01_take2")

        self.run_episode()
        self.assertEqual(self.muse.seen_jobs[1]["clips"][0]["resume_from_snapshot_id"],
                         "snap-ep950_beat_01_take2")

    def test_unsure_first_take_but_clean_second_take_continues(self):
        self.add_beats(2)
        self.qa_script["ep950_beat_01"] = ["needs_manual_review", "qa_passed"]
        self.run_episode()
        self.assertEqual(self.beat(1)["take"], 2)
        self.assertEqual(self.beat(2)["status"], "qa_passed")

    def test_checker_down_stops_then_rechecks_same_takes(self):
        self.add_beats(2)
        real_qa = self.fake_qa

        def qa_down(beat_id, clip, previous):
            f = self.approved / f"{beat_id}.json"
            beat = json.loads(f.read_text())
            beat.update(status="needs_manual_review", qa_unavailable=True,
                        qa_error="Claude usage limit reached")
            f.write_text(json.dumps(beat))
            return "needs_manual_review"

        with self.assertRaises(mb.BridgeStopped) as cm:
            mb.run_episode("ep950", qa=qa_down, sleep=self.muse.run_once)
        self.assertIn("could not run", str(cm.exception))
        self.assertIn("run the same command again", str(cm.exception))

        mb.run_episode("ep950", qa=real_qa, sleep=self.muse.run_once)
        self.assertEqual(len(self.muse.seen_jobs), 2, "shot 1 re-checked, not regenerated")
        self.assertEqual(self.beat(1)["status"], "qa_passed")
        self.assertEqual(self.beat(2)["status"], "qa_passed")

    def test_restart_reuses_in_flight_job(self):
        self.add_beats(1)

        def crash(*_):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            mb.run_episode("ep950", qa=self.fake_qa, sleep=crash)
        self.assertEqual(len(list((self.bridge / "inbox").glob("*.json"))), 1)
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 1, "no duplicate submission after restart")
        self.assertEqual(self.beat(1)["status"], "qa_passed")

    def test_reject_regenerates(self):
        self.add_beats(1)
        self.qa_script["ep950_beat_01"] = ["needs_manual_review", "needs_manual_review"]
        with self.assertRaises(mb.BridgeStopped):
            self.run_episode()
        mb.reject("ep950_beat_01", "Viv too tall")
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 2)
        self.assertEqual(self.beat(1)["status"], "qa_passed")

    def test_missing_character_sheet_stops_before_submitting(self):
        self.add_beats(1)
        (self.tmp / "character_sheet.png").unlink()
        with self.assertRaises(mb.BridgeStopped):
            self.run_episode()
        self.assertFalse((self.bridge / "inbox").exists())

    def test_watcher_off_times_out(self):
        self.add_beats(1)
        self.config["muse"]["job_timeout_minutes"] = 0
        with self.assertRaises(mb.BridgeStopped) as cm:
            mb.run_episode("ep950", qa=self.fake_qa, sleep=lambda *_: None)
        self.assertIn("watcher", str(cm.exception))


class TestResultParsing(unittest.TestCase):
    def test_list_and_mapping_forms(self):
        a = mb.clip_entries({"clips": [{"name": "x", "file": "x.mp4", "snapshot_id": "s"}]})
        b = mb.clip_entries({"clips": {"x": {"file": "x.mp4", "snapshot_id": "s"}}})
        self.assertEqual(a, b)
        self.assertEqual(a["x"]["snapshot_id"], "s")

    def test_errors_list_is_kept(self):
        e = mb.clip_entries({"results": [{"name": "x", "errors": ["boom"]}]})
        self.assertEqual(e["x"]["error"], ["boom"])


if __name__ == "__main__":
    unittest.main()
