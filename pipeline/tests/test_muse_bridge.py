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
        self.needs_fix: dict[str, list[str]] = {}  # name -> Muse checker reasons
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
                                 "status": "failed", "error": "generation failed"})
                    continue
                (out / f"{clip['name']}.mp4").write_bytes(b"clip:" + clip["name"].encode())
                entry = {"name": clip["name"], "file": f"{clip['name']}.mp4",
                         "snapshot_id": f"snap-{clip['name']}", "status": "ok", "error": None}
                if clip["name"] in self.needs_fix:
                    entry.update(status="needs_fix", issues=self.needs_fix.pop(clip["name"]))
                done.append(entry)
            finished = len(done) == len(job["clips"])
            status = ("failed" if all(d["error"] for d in done) else
                      "needs_fix" if all(d.get("status") == "needs_fix" for d in done) else
                      "done") if finished else "partial"
            # Muse's README: clips not reached this run are reported "pending".
            pending = [{"name": c["name"], "status": "pending"} for c in job["clips"]
                       if c["name"] not in [d["name"] for d in done]]
            (out / "result.json").write_text(json.dumps({"status": status, "clips": done + pending}))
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
                  mock.patch.object(mb, "CORRECTIONS_LOG", self.tmp / "corrections.jsonl"),
                  mock.patch("muse_capabilities.FILE", self.tmp / "muse_capabilities.json"),
                  mock.patch("prompt_learning.LOG", self.tmp / "muse_prompt_log.jsonl"),
                  # Never touch the real account registry or usage counters: a test run once left
                  # temp-dir accounts in them and a live run then waited 180 min on a bridge nobody serves.
                  mock.patch("muse_accounts.REGISTRY", self.tmp / "muse_accounts.json"),
                  mock.patch("muse_accounts.USAGE", self.tmp / "muse_usage.json"),
                  mock.patch.dict(os.environ, {"VIDEO_BRIDGE_DIR": str(self.bridge)})):
            p.start()
            self.addCleanup(p.stop)
        self.muse = FakeMuse(self.bridge)
        self.log = self.tmp / "corrections.jsonl"
        self.qa_script: dict[str, list[str]] = {}
        self.qa_calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add_beats(self, n=3, reviewed=True):
        if reviewed:  # the story editor passed this episode's script
            import story_review
            ep = self.episodes / "ep950"
            ep.mkdir(parents=True, exist_ok=True)
            script = {"episode_id": "ep950", "scenes": [{"id": i} for i in range(1, n + 1)]}
            (ep / "master_script.json").write_text(json.dumps(script))
            story_review.save_review(ep, script, {"verdict": "pass", "scores": {}}, [])
        for i in range(1, n + 1):
            bid = f"ep950_beat_{i:02d}"
            (self.approved / f"{bid}.json").write_text(json.dumps({
                "episode_id": "ep950", "beat_id": bid, "provider": "muse",
                "characters": ["Mom", "Viv"], "prompt": f"shot {i}", "kling_prompt": f"shot {i}",
                "chain_from": None if i == 1 else f"ep950_beat_{i - 1:02d}",
                "requires_reference": "character_sheet.png",
                "status": "approved", "attempts": 0}))
        if reviewed:  # prompt QA passed these exact prompts
            import prompt_qa
            beats = [json.loads((self.approved / f"ep950_beat_{i:02d}.json").read_text())
                     for i in range(1, n + 1)]
            (self.episodes / "ep950" / "prompt_qa.json").write_text(json.dumps(
                {"verdict": "pass", "prompts_sha": prompt_qa.prompts_sha(beats)}))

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
                        kling_prompt=beat["prompt"] + " (fixed)",
                        qa_issues=["frame 0: Viv: shirt is purple instead of green",
                                   "frame 0: Viv: top mismatch vs canon",
                                   "frame 1: Viv: shirt is purple instead of green",
                                   "frame 1: Mom: hair is loose instead of a low ponytail"])
        elif outcome == "retry_technical":
            outcome = "retry"
            beat["attempts"] += 1
            beat.update(status="retry", qa_issues=["technical: 100% of sampled frames are black"])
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

    def test_job_carries_takes_and_images_but_no_character_essay(self):
        self.add_beats(1)
        self.run_episode()
        job = self.muse.seen_jobs[0]
        self.assertEqual([c["name"] for c in job["clips"]],
                         ["ep950_beat_01_take1", "ep950_beat_01_take2"])
        self.assertEqual(job["clips"][0]["images"],
                         ["images/character_sheet.png"])
        self.assertTrue((self.bridge / "assets/ep950/character_sheet.png").exists())
        self.assertNotIn("character_bible", job, "Muse already knows the characters")
        self.assertNotIn("character_corrections", job)

    def test_describe_mode_sends_character_bible(self):
        self.config["muse"]["describe_characters"] = True
        self.add_beats(1)
        self.run_episode()
        self.assertIn("6-year-old", self.muse.seen_jobs[0]["character_bible"])

    def test_continuity_qa_gets_previous_clip(self):
        self.add_beats(2)
        self.run_episode()
        self.assertEqual(self.qa_calls[0][2], None)
        self.assertEqual(self.qa_calls[1][2], "ep950_beat_01_take1.mp4")

    def test_chained_shot_passes_empty_images(self):
        self.add_beats(2)
        self.run_episode()
        jobs = self.muse.seen_jobs
        self.assertEqual(len(jobs), 2)
        self.assertTrue(len(jobs[0]["clips"][0]["images"]) > 0)
        self.assertEqual(jobs[1]["clips"][0]["images"], [])

    def test_stage_job_reference_images_copies_to_inbox_images(self):
        imgs = mb.stage_job_reference_images("job-test-1", self.bridge)
        self.assertEqual(imgs, ["images/character_sheet.png"])
        self.assertTrue((self.bridge / "inbox" / "job-test-1" / "images" / "character_sheet.png").exists())

    def test_episode_state_marks_generate_done(self):
        self.add_beats(1)
        self.run_episode()
        state = json.loads((self.episodes / "ep950" / "state.json").read_text())
        self.assertEqual(state["stages"]["generate"]["status"], "done")
        self.assertEqual(state["stages"]["clip_qa"]["status"], "done")


class TestStoryLock(BridgeTestBase):
    def test_unreviewed_script_never_reaches_muse(self):
        self.add_beats(2, reviewed=False)
        with self.assertRaises(mb.BridgeStopped) as e:
            mb.run_episode("ep950", qa=lambda *a: "qa_passed", sleep=self.muse.run_once)
        self.assertIn("no story review", str(e.exception))
        self.assertEqual(self.muse.seen_jobs, [])

    def test_script_edited_after_review_never_reaches_muse(self):
        self.add_beats(2)
        script = self.episodes / "ep950" / "master_script.json"
        script.write_text(json.dumps({"episode_id": "ep950", "scenes": [{"id": 1}, {"id": 2}],
                                      "title": "edited by hand"}))
        with self.assertRaises(mb.BridgeStopped) as e:
            mb.run_episode("ep950", qa=lambda *a: "qa_passed", sleep=self.muse.run_once)
        self.assertIn("changed after the story review", str(e.exception))
        self.assertEqual(self.muse.seen_jobs, [])


class TestTakesAndRetries(BridgeTestBase):
    def test_second_take_used_when_first_fails(self):
        self.add_beats(2)
        self.qa_script["ep950_beat_01"] = ["retry", "qa_passed"]
        self.run_episode()
        self.assertEqual(self.beat(1)["take"], 2)
        self.assertEqual(self.muse.seen_jobs[1]["clips"][0]["resume_from_snapshot_id"],
                         "snap-ep950_beat_01_take2")

    def test_all_takes_fail_sends_short_correction_and_save_request(self):
        self.add_beats(1)
        self.qa_script["ep950_beat_01"] = ["retry", "retry", "qa_passed"]
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 2)
        retake = self.muse.seen_jobs[1]
        prompt = retake["clips"][0]["prompt"]
        self.assertTrue(prompt.startswith("shot 1\nCORRECTION from your last attempt"), prompt)
        self.assertIn("Viv: shirt is purple instead of green", prompt)
        self.assertNotIn("(fixed)", prompt, "QA's long rewrite is not sent; Muse knows the characters")
        self.assertNotIn("mismatch vs canon", prompt)
        self.assertEqual(retake["character_corrections"], [
            {"character": "Viv", "correction": "shirt is purple instead of green"},
            {"character": "Mom", "correction": "hair is loose instead of a low ponytail"}])
        self.assertIn("intermuse_context", retake["muse_instructions"])
        log = [json.loads(l) for l in self.log.read_text().splitlines()]
        self.assertEqual(log[0]["characters"][0], "Viv: shirt is purple instead of green")
        b = self.beat(1)
        self.assertNotIn("corrections_pending", b, "cleared once a take passes")
        self.assertEqual(len(b["corrections_history"]), 1)

    def test_broken_clip_retake_has_no_character_correction(self):
        self.add_beats(1)
        self.qa_script["ep950_beat_01"] = ["retry_technical", "retry_technical", "qa_passed"]
        self.run_episode()
        retake = self.muse.seen_jobs[1]
        self.assertEqual(retake["clips"][0]["prompt"], "shot 1")
        self.assertNotIn("character_corrections", retake)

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

    def test_muse_flagged_takes_are_judged_by_our_qa_and_feed_the_correction_when_ours_rejects(self):
        # Muse's own checker cannot veto a take (ep007 beat 1: it discarded clips that rendered fine).
        # Our QA judges every take; Muse's reasons go into the retake only because ours rejected them too.
        self.add_beats(1)
        self.qa_script["ep950_beat_01"] = ["retry", "retry", "qa_passed"]
        self.muse.needs_fix = {
            "ep950_beat_01_take1": ["Flamewelp: wings missing"],
            "ep950_beat_01_take2": ["Flamewelp: wings missing", "Astrid: breathing fire instead of bubbles"],
        }
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 2)
        self.assertEqual([c[1] for c in self.qa_calls[:2]],
                         ["ep950_beat_01_take1.mp4", "ep950_beat_01_take2.mp4"],
                         "both flagged takes were judged by our QA")
        corrections = self.muse.seen_jobs[1]["character_corrections"]
        self.assertIn({"character": "Flamewelp", "correction": "wings missing"}, corrections)
        self.assertIn({"character": "Astrid", "correction": "breathing fire instead of bubbles"}, corrections)
        self.assertEqual(self.beat(1)["status"], "qa_passed")

    def test_partial_with_one_failed_take_uses_the_other_without_waiting(self):
        self.add_beats(1)
        self.muse.fail_names = {"ep950_beat_01_take1"}
        self.run_episode()
        self.assertEqual(self.muse.runs, 1, "partial with no pending clips is final")
        self.assertEqual(self.beat(1)["take"], 2)
        self.assertEqual(self.qa_calls[0][1], "ep950_beat_01_take2.mp4")

    def test_a_muse_flagged_take_that_passes_our_qa_is_used(self):
        self.add_beats(1)
        self.muse.needs_fix = {"ep950_beat_01_take1": ["Viv: hat added"]}
        self.run_episode()
        self.assertEqual(len(self.muse.seen_jobs), 1, "no retake: our QA accepted the flagged take")
        self.assertEqual(self.beat(1)["take"], 1)
        self.assertEqual(self.qa_calls[0][1], "ep950_beat_01_take1.mp4")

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


class TestCorrectionsFromIssues(unittest.TestCase):
    def test_keeps_specific_character_fixes_drops_generic_and_technical(self):
        chars, scene = mb.corrections_from_issues([
            "frame 0: Mom: Shirt is purple instead of green (#4D875F)",
            "frame 0: Mom: top mismatch vs canon",
            "frame 1: Mom: Shirt is purple instead of green (#4D875F)",
            "frame 2: Flamewelp: fire is dark and scary instead of playful",
            "frame 3: duplicate/cloned character in frame",
            "continuity: living room changed to a garden with no transition",
            "action not shown: Viv dances instead of flicking the switch",
            "technical: clip looks frozen",
            "Viv: face never clearly visible to confirm",
            "frame 1: low confidence overall for this frame",
        ])
        self.assertEqual(chars, ["Mom: Shirt is purple instead of green (#4D875F)",
                                 "Flamewelp: fire is dark and scary instead of playful"])
        self.assertEqual(scene, ["Exactly one of each character, no clones",
                                 "living room changed to a garden with no transition",
                                 "action not shown: Viv dances instead of flicking the switch"])


class TestFinalStatus(unittest.TestCase):
    def test_final_and_running_words(self):
        self.assertTrue(mb._is_final({"status": "needs_fix"}, None))
        self.assertTrue(mb._is_final({"status": "done"}, None))
        # Muse: "partial" = some clips failed (final) unless clips are still pending.
        self.assertTrue(mb._is_final({"status": "partial", "clips": [
            {"name": "a", "status": "ok"}, {"name": "b", "status": "failed"}]}, ["a", "b"]))
        self.assertFalse(mb._is_final({"status": "partial", "clips": [
            {"name": "a", "status": "ok"}, {"name": "b", "status": "pending"}]}, ["a", "b"]))
        self.assertFalse(mb._is_final({"status": "partial", "clips": [{"name": "a"}]}, ["a", "b"]))


class QuotaMuse(FakeMuse):
    """A Muse account that has run out of credits: every clip fails with the quota message."""

    def run_once(self, *_):
        self.fail_names = {c["name"] for j in (self.bridge / "inbox").glob("*.json")
                           for c in json.loads(j.read_text())["clips"]}
        super().run_once()
        for res in (self.bridge / "outbox").glob("*/result.json"):
            r = json.loads(res.read_text())
            for c in r["clips"]:
                if c.get("error"):
                    c["error"] = "Usage limit reached for your plan. Upgrade your plan or wait for the reset."
            res.write_text(json.dumps(r))


class TestAccountSwitching(BridgeTestBase):
    """Several Muse accounts: switch between shots at 90%, hand the shot over by
    its last frame, and move on when an account is out of credits."""

    def setUp(self):
        super().setUp()
        import muse_accounts as ma
        self.ma = ma
        os.environ.pop("VIDEO_BRIDGE_DIR", None)
        self.bridge_a, self.bridge_b = self.tmp / "bridge_a", self.tmp / "bridge_b"
        self.muse_a, self.muse_b = FakeMuse(self.bridge_a), FakeMuse(self.bridge_b)
        self.write_registry(takes_limit_a=2)
        frame = self.tmp / "last_frame.png"
        frame.write_bytes(b"png")
        p = mock.patch("qa_vision.extract_last_frame_at", return_value=frame)
        p.start()
        self.addCleanup(p.stop)

    def write_registry(self, takes_limit_a=None):
        ma = self.ma
        ma.REGISTRY.write_text(json.dumps({"switch_at_percent": 90, "accounts": [
            {"name": "a", "bridge_dir": str(self.bridge_a), "takes_limit": takes_limit_a},
            {"name": "b", "bridge_dir": str(self.bridge_b)}]}))

    def sleep(self, *_):
        self.muse_a.run_once()
        self.muse_b.run_once()

    def run_two_accounts(self, n=3):
        self.add_beats(n)
        mb.run_episode("ep950", qa=self.fake_qa, sleep=self.sleep)

    def test_switches_at_the_limit_and_finishes_the_episode(self):
        # a's allowance is 2 takes and every shot uses 2: after shot 1 it is at 100%
        self.run_two_accounts(3)
        self.assertEqual([j["beat_id"] for j in self.muse_a.seen_jobs], ["ep950_beat_01"])
        self.assertEqual([j["beat_id"] for j in self.muse_b.seen_jobs], ["ep950_beat_02", "ep950_beat_03"])
        self.assertEqual([self.beat(i)["muse_account"] for i in (1, 2, 3)], ["a", "b", "b"])
        self.assertTrue(all(self.beat(i)["status"] == "qa_passed" for i in (1, 2, 3)))

    def test_the_new_account_continues_from_the_last_frame_not_a_snapshot(self):
        self.run_two_accounts(3)
        first_on_b = self.muse_b.seen_jobs[0]
        clip = first_on_b["clips"][0]
        self.assertIsNone(clip["resume_from_snapshot_id"], "snapshots belong to one account")
        self.assertIn("images/last_frame.png", clip["images"])
        self.assertTrue((self.bridge_b / "inbox" / first_on_b["job_id"] / "images" / "last_frame.png").exists())
        self.assertIn("another Muse account made", first_on_b["muse_instructions"])
        self.assertEqual(first_on_b["handover"], {"from": "a", "to": "b"})
        second_on_b = self.muse_b.seen_jobs[1]
        self.assertEqual(second_on_b["clips"][0]["resume_from_snapshot_id"], "snap-ep950_beat_02_take1",
                         "inside one account the snapshot chain is back")
        self.assertNotIn("handover", second_on_b)

    def test_saved_character_corrections_are_sent_again_to_the_new_account(self):
        mb.CORRECTIONS_LOG.write_text("\n".join(json.dumps(r) for r in [
            {"episode": "ep950", "beat_id": "x", "characters": ["Viv: shirt is purple instead of green"]},
            {"episode": "ep950", "beat_id": "y", "characters": [
                "Viv: Frame image was not accessible for visual inspection.",  # the blind checker's junk
                "Mom: hair is loose instead of a low ponytail"]}]))
        self.run_two_accounts(2)
        job = self.muse_b.seen_jobs[0]
        sent = {(c["character"], c["correction"]) for c in job["character_corrections"]}
        self.assertEqual(sent, {("Viv", "shirt is purple instead of green"),
                                ("Mom", "hair is loose instead of a low ponytail")})
        self.assertIn("this account has not seen them", job["muse_instructions"])

    def test_every_job_asks_for_the_accounts_usage(self):
        self.run_two_accounts(2)
        self.assertTrue(all("usage" in j["usage_request"] for j in self.muse_a.seen_jobs + self.muse_b.seen_jobs))

    def test_muse_reporting_90_percent_moves_the_next_shot(self):
        self.write_registry(takes_limit_a=None)
        orig = FakeMuse.run_once

        def report(m, *_):
            orig(m)
            for res in (m.bridge / "outbox").glob("*/result.json"):
                r = json.loads(res.read_text())
                r["usage"] = {"percent_used": 92, "remaining": "8 credits left"}
                res.write_text(json.dumps(r))
        self.add_beats(2)
        mb.run_episode("ep950", qa=self.fake_qa, sleep=lambda *_: (report(self.muse_a), self.muse_b.run_once()))
        self.assertEqual([self.beat(i)["muse_account"] for i in (1, 2)], ["a", "b"])

    def test_an_account_out_of_credits_hands_its_shot_to_the_next_one(self):
        self.write_registry(takes_limit_a=None)
        self.muse_a = QuotaMuse(self.bridge_a)
        self.run_two_accounts(2)
        self.assertEqual([self.beat(i)["muse_account"] for i in (1, 2)], ["b", "b"])
        self.assertEqual(self.beat(1)["attempts"], 0, "running out of credits is not a failed take")
        self.assertEqual(self.ma.percent_used(self.ma.get("a")), 100.0)
        self.assertEqual(self.muse_b.seen_jobs[0]["beat_id"], "ep950_beat_01")

    def test_every_account_full_stops_with_a_clear_message(self):
        self.write_registry(takes_limit_a=2)
        ma = self.ma
        ma.REGISTRY.write_text(json.dumps({"switch_at_percent": 90, "accounts": [
            {"name": "a", "bridge_dir": str(self.bridge_a), "takes_limit": 2},
            {"name": "b", "bridge_dir": str(self.bridge_b), "takes_limit": 2}]}))
        ma.record_takes("a", 2)
        ma.record_takes("b", 2)
        self.add_beats(1)
        with self.assertRaises(mb.BridgeStopped) as cm:
            mb.run_episode("ep950", qa=self.fake_qa, sleep=self.sleep)
        self.assertIn("every Muse account is at or above 90%", str(cm.exception))

    def test_human_approval_reads_the_result_from_the_account_that_made_it(self):
        self.run_two_accounts(2)
        b = self.beat(2)
        self.assertEqual(b["muse_account"], "b")
        self.assertEqual(self.ma.bridge_for("b"), self.bridge_b)


class TestProbe(BridgeTestBase):
    """Owner-approved test renders before prompt QA passes (Muse decides)."""

    def _episode(self, reviewed=True):
        ep = self.episodes / "ep950"
        ep.mkdir(parents=True, exist_ok=True)
        script = {"episode_id": "ep950", "scenes": [{"id": i} for i in range(1, 4)]}
        (ep / "master_script.json").write_text(json.dumps(script))
        if reviewed:
            import story_review
            story_review.save_review(ep, script, {"verdict": "pass", "scores": {}}, [])
        (ep / "beats.json").write_text(json.dumps([
            {"episode_id": "ep950", "beat_id": f"ep950_beat_{i:02d}", "characters": ["Viv"],
             "prompt": f"shot {i}", "requires_reference": "character_sheet.png"} for i in range(1, 4)]))
        return ep

    def _muse_with_report(self, *_):
        self.muse.run_once()
        for res in (self.bridge / "outbox").glob("probe-*/result.json"):
            r = json.loads(res.read_text())
            r["probe_report"] = {"rendered_cleanly": False, "problems": ["toothbrush merges with hand"],
                                 "easy_parts": ["big yawn"], "rewrite": "hold the brush still"}
            r["capabilities"] = {"easy": ["big yawns"],
                                 "hard": [{"what": "brushing teeth", "avoid_phrases": ["scrubs"],
                                           "instead": "brush held near the smile"}]}
            res.write_text(json.dumps(r))

    def test_probe_renders_chosen_shots_without_prompt_qa_and_learns(self):
        import muse_capabilities
        ep = self._episode()
        report = mb.probe("ep950", [1, 3], sleep=self._muse_with_report)
        self.assertEqual(sorted(report), ["ep950_beat_01", "ep950_beat_03"])
        jobs = self.muse.seen_jobs
        self.assertTrue(all(j["probe"] and j["capability_request"] and j["probe_request"] for j in jobs))
        self.assertEqual(report["ep950_beat_01"]["rendered_cleanly"], False)
        self.assertIn("toothbrush merges with hand", report["ep950_beat_01"]["problems"])
        caps = muse_capabilities.load()
        self.assertTrue(any(h["what"] == "brushing teeth" for h in caps["hard"]))
        self.assertTrue(any(h["what"] == "toothbrush merges with hand" for h in caps["hard"]))
        self.assertTrue((ep / "muse_probe.json").exists())
        self.assertEqual(list(self.approved.glob("*.json")), [], "test clips never enter the episode")

    def test_probe_builds_the_prompts_when_beats_json_is_missing(self):
        # beats.json isn't in git: on a fresh laptop checkout it doesn't exist.
        import story_review
        ep = self.episodes / "ep990"
        ep.mkdir(parents=True)
        fixture = Path(__file__).parent / "fixtures" / "sample_master_script.json"
        script = json.loads(fixture.read_text(encoding="utf-8"))
        script["episode_id"] = "ep990"
        (ep / "master_script.json").write_text(json.dumps(script))
        story_review.save_review(ep, script, {"verdict": "pass", "scores": {}}, [])
        with mock.patch.object(mb.canon, "reference_images", return_value=[]):  # real-repo paths only
            report = mb.probe("ep990", [1], sleep=self._muse_with_report)
        self.assertTrue((ep / "beats.json").exists())
        self.assertIn("ep990_beat_01", report)
        self.assertIn("ACTION", self.muse.seen_jobs[0]["clips"][0]["prompt"])

    def test_probe_needs_the_story_lock(self):
        self._episode(reviewed=False)
        with self.assertRaises(mb.BridgeStopped):
            mb.probe("ep950", [1], sleep=self._muse_with_report)

    def test_unknown_shot_number_is_refused(self):
        self._episode()
        with self.assertRaises(mb.BridgeStopped):
            mb.probe("ep950", [9], sleep=self._muse_with_report)


if __name__ == "__main__":
    unittest.main()
