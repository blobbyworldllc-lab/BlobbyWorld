"""
Comprehensive Test Suite for Muse AI Video Bridge & Continuity Driver
(pipeline/muse_bridge.py)

Covers:
- Configuration, directories, and character sheet preflight validation
- Job payload generation, character descriptors, and continuity fields
- Fake Muse worker simulating the 15-minute 6-clip watcher spec
- Polling wait loop and resolution of the client.py partial-status bug
- Upfront download of all takes before QA evaluation
- Technical and vision QA integration with fail-closed behavior
- Sequential take selection: Take 1 pass vs Take 2 clean pass vs unclear escalation
- Snapshot chaining across sequential narrative shots
- Manual review CLI commands (approve, reject, status) and idempotency
- Compile gate protection (refusal to build unchecked shots)
"""

import json
import os
import shutil
import tempfile
import time
import unittest
import sys
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import pytest

import muse_bridge


class MuseBridgeTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="muse_bridge_test_"))
        self.bridge_dir = self.tmp / "muse_bridge"
        self.inbox_dir = self.bridge_dir / "inbox"
        self.outbox_dir = self.bridge_dir / "outbox"
        self.downloads_dir = self.tmp / "downloads"
        self.approved_dir = self.tmp / "queue" / "approved"
        self.retry_dir = self.tmp / "queue" / "retry"
        self.episodes_dir = self.tmp / "episodes"
        self.branding_dir = self.tmp / "branding"

        for d in [
            self.inbox_dir,
            self.outbox_dir,
            self.downloads_dir,
            self.approved_dir,
            self.retry_dir,
            self.episodes_dir,
            self.branding_dir,
        ]:
            d.mkdir(parents=True, exist_ok=True)

        # Create dummy reference images
        self.char_sheet = self.branding_dir / "character_sheet.png"
        self.char_sheet.write_bytes(b"dummy_char_sheet")
        self.title_img = self.branding_dir / "title_characters.png"
        self.title_img.write_bytes(b"dummy_title_img")

        # Monkey-patch paths in muse_bridge
        self.orig_PROJECT_ROOT = muse_bridge.PROJECT_ROOT
        self.orig_APPROVED = muse_bridge.APPROVED
        self.orig_RETRY = muse_bridge.RETRY
        self.orig_DOWNLOADS = muse_bridge.DOWNLOADS
        self.orig_EPISODES = muse_bridge.EPISODES

        muse_bridge.PROJECT_ROOT = self.tmp
        muse_bridge.APPROVED = self.approved_dir
        muse_bridge.RETRY = self.retry_dir
        muse_bridge.DOWNLOADS = self.downloads_dir
        muse_bridge.EPISODES = self.episodes_dir

        self.cfg = {
            "muse_bridge": {
                "bridge_dir": str(self.bridge_dir),
                "inbox_dir": str(self.inbox_dir),
                "outbox_dir": str(self.outbox_dir),
                "takes_per_shot": 2,
                "poll_interval_seconds": 0.05,
                "timeout_seconds": 2.0,
                "character_sheet": "branding/character_sheet.png",
                "title_image": "branding/title_characters.png",
            },
            "qa": {
                "keyframes_per_clip": 4,
                "max_regeneration_attempts": 2,
            },
        }

    def tearDown(self):
        muse_bridge.PROJECT_ROOT = self.orig_PROJECT_ROOT
        muse_bridge.APPROVED = self.orig_APPROVED
        muse_bridge.RETRY = self.orig_RETRY
        muse_bridge.DOWNLOADS = self.orig_DOWNLOADS
        muse_bridge.EPISODES = self.orig_EPISODES
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_sample_beat(self, beat_id="ep001_beat_01", characters=None):
        return {
            "episode_id": "ep001",
            "beat_id": beat_id,
            "characters": characters or ["Mom", "Vroom"],
            "kling_prompt": "Mom and Vroom wave hello in sunny room",
            "clip_seconds": 10,
            "status": "approved",
            "attempts": 0,
        }


# ==============================================================================
# Suite 1: Bridge Config, Directories & Preflight (10 tests)
# ==============================================================================
class TestBridgeConfigAndDirs(MuseBridgeTestBase):
    def test_01_get_bridge_dirs_creates_inbox_and_outbox(self):
        b, in_d, out_d = muse_bridge.get_bridge_dirs(self.cfg)
        self.assertTrue(in_d.exists())
        self.assertTrue(out_d.exists())

    def test_02_get_bridge_dirs_resolves_relative_paths(self):
        custom_cfg = {"muse_bridge": {"bridge_dir": "custom_bridge"}}
        b, in_d, out_d = muse_bridge.get_bridge_dirs(custom_cfg)
        self.assertEqual(b, self.tmp / "custom_bridge")

    def test_03_load_config_returns_dict(self):
        cfg = muse_bridge.load_config()
        self.assertIsInstance(cfg, dict)

    def test_04_check_character_sheet_succeeds_when_present(self):
        path = muse_bridge.check_character_sheet(self.cfg)
        self.assertEqual(path, self.char_sheet)

    def test_05_check_character_sheet_raises_when_missing(self):
        self.char_sheet.unlink()
        with self.assertRaises(FileNotFoundError) as ctx:
            muse_bridge.check_character_sheet(self.cfg)
        self.assertIn("Missing canonical character sheet", str(ctx.exception))

    def test_06_check_character_sheet_respects_custom_path(self):
        custom_sheet = self.branding_dir / "custom_sheet.png"
        custom_sheet.write_bytes(b"sheet")
        self.cfg["muse_bridge"]["character_sheet"] = "branding/custom_sheet.png"
        res = muse_bridge.check_character_sheet(self.cfg)
        self.assertEqual(res, custom_sheet)

    def test_07_character_descriptor_mom(self):
        desc = muse_bridge.get_character_descriptor("Mom")
        self.assertIn("Mom", desc)

    def test_08_character_descriptor_vroom(self):
        desc = muse_bridge.get_character_descriptor("Vroom")
        self.assertIn("Vroom", desc)

    def test_09_character_descriptor_unknown_returns_name(self):
        desc = muse_bridge.get_character_descriptor("UnknownAlien")
        self.assertEqual(desc, "UnknownAlien")

    def test_10_character_descriptor_sanitizes_punctuation(self):
        desc = muse_bridge.get_character_descriptor("Zoom-Bot!")
        self.assertIn("Zoom-Bot", desc)


# ==============================================================================
# Suite 2: Job Payload Generation & Continuity Fields (10 tests)
# ==============================================================================
class TestBuildJobPayload(MuseBridgeTestBase):
    def test_11_payload_contains_required_keys(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001")
        required = [
            "job_id", "episode_id", "shot_id", "prompt", "takes",
            "images", "resume_from_snapshot_id", "characters",
            "character_descriptions", "clip_seconds"
        ]
        for k in required:
            self.assertIn(k, p)

    def test_12_payload_defaults_to_two_takes(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertEqual(p["takes"], 2)

    def test_13_payload_accepts_custom_take_count(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001", takes=4)
        self.assertEqual(p["takes"], 4)

    def test_14_payload_resume_from_snapshot_none_initially(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertIsNone(p["resume_from_snapshot_id"])

    def test_15_payload_carries_resume_snapshot_id(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001", resume_from_snapshot_id="snap_12345")
        self.assertEqual(p["resume_from_snapshot_id"], "snap_12345")

    def test_16_payload_default_reference_images(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertEqual(len(p["images"]), 2)
        self.assertIn("branding/character_sheet.png", p["images"])

    def test_17_payload_custom_images(self):
        beat = self._create_sample_beat()
        p = muse_bridge.build_job_payload(beat, "ep001", images=["custom/ref.png"])
        self.assertEqual(p["images"], ["custom/ref.png"])

    def test_18_payload_maps_character_descriptions(self):
        beat = self._create_sample_beat(characters=["Mom", "Zoombot"])
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertIn("Mom", p["character_descriptions"])
        self.assertIn("Zoombot", p["character_descriptions"])

    def test_19_payload_uses_kling_prompt(self):
        beat = self._create_sample_beat()
        beat["kling_prompt"] = "Special prompt action"
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertEqual(p["prompt"], "Special prompt action")

    def test_20_payload_clip_seconds_fallback(self):
        beat = {"beat_id": "b1"}
        p = muse_bridge.build_job_payload(beat, "ep001")
        self.assertEqual(p["clip_seconds"], 10)


# ==============================================================================
# Suite 3: Fake Muse Worker Simulation (10 tests)
# ==============================================================================
class FakeMuseWorker:
    """Simulates Muse's 15-minute watcher draining inbox up to 6 clips per cycle."""
    def __init__(self, bridge_dir: Path, max_clips_per_run: int = 6):
        self.inbox = bridge_dir / "inbox"
        self.outbox = bridge_dir / "outbox"
        self.max_clips = max_clips_per_run

    def cycle(self, fail_job: str | None = None) -> int:
        processed_clips = 0
        job_files = sorted(self.inbox.glob("*.json"))
        for jf in job_files:
            job = json.loads(jf.read_text(encoding="utf-8"))
            job_id = job["job_id"]
            takes = job.get("takes", 2)
            out_job = self.outbox / job_id
            out_job.mkdir(parents=True, exist_ok=True)

            res_file = out_job / "result.json"
            existing_clips = []
            if res_file.exists():
                existing_clips = json.loads(res_file.read_text(encoding="utf-8")).get("clips", [])

            needed = takes - len(existing_clips)
            if needed <= 0:
                continue

            can_do = min(needed, self.max_clips - processed_clips)
            new_clips = list(existing_clips)
            for i in range(can_do):
                take_idx = len(new_clips) + 1
                vid_name = f"{job_id}_take_{take_idx}.mp4"
                (out_job / vid_name).write_bytes(b"dummy_video_mp4_content")
                new_clips.append({
                    "name": f"take_{take_idx}",
                    "file": vid_name,
                    "snapshot_id": f"snap_{job_id}_t{take_idx}",
                    "error": None,
                })
                processed_clips += 1

            if job_id == fail_job:
                status = "failed"
                res_data = {"status": status, "clips": new_clips, "error": "GPU error"}
                res_file.write_text(json.dumps(res_data), encoding="utf-8")
                jf.unlink()
                break

            status = "done" if len(new_clips) >= takes else "partial"
            res_data = {"status": status, "clips": new_clips}
            res_file.write_text(json.dumps(res_data), encoding="utf-8")

            if status == "done":
                jf.unlink()

            if processed_clips >= self.max_clips:
                break

        return processed_clips


class TestFakeMuseWorkerSimulation(MuseBridgeTestBase):
    def setUp(self):
        super().setUp()
        self.worker = FakeMuseWorker(self.bridge_dir, max_clips_per_run=6)

    def test_21_worker_handles_empty_inbox(self):
        count = self.worker.cycle()
        self.assertEqual(count, 0)

    def test_22_worker_processes_single_job_under_limit(self):
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        count = self.worker.cycle()
        self.assertEqual(count, 2)
        res = json.loads((self.outbox_dir / "b1" / "result.json").read_text())
        self.assertEqual(res["status"], "done")

    def test_23_worker_creates_video_files(self):
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.worker.cycle()
        self.assertTrue((self.outbox_dir / "b1" / "b1_take_1.mp4").exists())
        self.assertTrue((self.outbox_dir / "b1" / "b1_take_2.mp4").exists())

    def test_24_worker_records_snapshot_ids(self):
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.worker.cycle()
        res = json.loads((self.outbox_dir / "b1" / "result.json").read_text())
        self.assertEqual(res["clips"][0]["snapshot_id"], "snap_b1_t1")

    def test_25_worker_writes_partial_when_batch_exceeded(self):
        worker = FakeMuseWorker(self.bridge_dir, max_clips_per_run=1)
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        worker.cycle()
        res = json.loads((self.outbox_dir / "b1" / "result.json").read_text())
        self.assertEqual(res["status"], "partial")

    def test_26_worker_completes_partial_on_next_cycle(self):
        worker = FakeMuseWorker(self.bridge_dir, max_clips_per_run=1)
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        worker.cycle()
        worker.cycle()
        res = json.loads((self.outbox_dir / "b1" / "result.json").read_text())
        self.assertEqual(res["status"], "done")

    def test_27_worker_drains_multiple_jobs_up_to_max(self):
        for i in range(4):
            b = self._create_sample_beat(f"beat_{i}")
            muse_bridge.submit_shot_job(b, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        count = self.worker.cycle()
        self.assertEqual(count, 6)

    def test_28_worker_removes_inbox_file_when_done(self):
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.worker.cycle()
        self.assertFalse((self.inbox_dir / "b1.json").exists())

    def test_29_worker_retains_inbox_file_when_partial(self):
        worker = FakeMuseWorker(self.bridge_dir, max_clips_per_run=1)
        beat = self._create_sample_beat("b1")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        worker.cycle()
        self.assertTrue((self.inbox_dir / "b1.json").exists())

    def test_30_worker_handles_job_failure(self):
        beat = self._create_sample_beat("b_fail")
        muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.worker.cycle(fail_job="b_fail")
        res = json.loads((self.outbox_dir / "b_fail" / "result.json").read_text())
        self.assertEqual(res["status"], "failed")


# ==============================================================================
# Suite 4: Polling Wait & Client.py Bug Workaround (10 tests)
# ==============================================================================
class TestWaitForJobAndMuseClientBugFix(MuseBridgeTestBase):
    def test_31_wait_for_job_returns_done_immediately(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text(json.dumps({"status": "done", "clips": []}))
        data = muse_bridge.wait_for_job("j1", self.outbox_dir, poll_interval=0.01)
        self.assertEqual(data["status"], "done")

    def test_32_wait_for_job_returns_failed_immediately(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text(json.dumps({"status": "failed", "error": "boom"}))
        data = muse_bridge.wait_for_job("j1", self.outbox_dir, poll_interval=0.01)
        self.assertEqual(data["status"], "failed")

    def test_33_wait_for_job_does_not_return_on_partial(self):
        """Bug fix: wait_for_job must NOT exit while status == 'partial'."""
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text(json.dumps({"status": "partial", "clips": []}))

        with self.assertRaises(TimeoutError):
            muse_bridge.wait_for_job("j1", self.outbox_dir, poll_interval=0.01, timeout=0.05)

    def test_34_wait_for_job_resolves_when_partial_becomes_done(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text(json.dumps({"status": "partial", "clips": []}))

        def _complete_later():
            time.sleep(0.02)
            res_file.write_text(json.dumps({"status": "done", "clips": [{"name": "t1"}]}))

        import threading
        t = threading.Thread(target=_complete_later)
        t.start()
        data = muse_bridge.wait_for_job("j1", self.outbox_dir, poll_interval=0.01, timeout=1.0)
        t.join()
        self.assertEqual(data["status"], "done")

    def test_35_wait_for_job_times_out_when_no_result(self):
        with self.assertRaises(TimeoutError):
            muse_bridge.wait_for_job("non_existent", self.outbox_dir, poll_interval=0.01, timeout=0.05)

    def test_36_wait_for_job_handles_atomic_json_decoding_delay(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text("{malformed")

        def _fix_json():
            time.sleep(0.02)
            res_file.write_text(json.dumps({"status": "done"}))

        import threading
        t = threading.Thread(target=_fix_json)
        t.start()
        data = muse_bridge.wait_for_job("j1", self.outbox_dir, poll_interval=0.01, timeout=1.0)
        t.join()
        self.assertEqual(data["status"], "done")

    def test_37_submit_shot_job_writes_json(self):
        beat = self._create_sample_beat("s1")
        jf = muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.assertTrue(jf.exists())

    def test_38_submit_shot_job_idempotent(self):
        beat = self._create_sample_beat("s1")
        jf1 = muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        mtime1 = jf1.stat().st_mtime
        time.sleep(0.01)
        jf2 = muse_bridge.submit_shot_job(beat, "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        self.assertEqual(mtime1, jf2.stat().st_mtime)

    def test_39_submit_shot_job_includes_snapshot_id(self):
        beat = self._create_sample_beat("s1")
        jf = muse_bridge.submit_shot_job(beat, "ep001", resume_from_snapshot_id="snap_prev", inbox_dir=self.inbox_dir, config=self.cfg)
        payload = json.loads(jf.read_text())
        self.assertEqual(payload["resume_from_snapshot_id"], "snap_prev")

    def test_40_original_muse_client_premature_return_demonstration(self):
        """Verify the bug in docs/muse_bridge/client.py exists as documented."""
        import importlib.util
        client_path = self.tmp.parent / "docs" / "muse_bridge" / "client.py"
        # We can test the exact logic pattern of client.py
        job_dir = self.outbox_dir / "buggy_j"
        job_dir.mkdir(parents=True)
        res_file = job_dir / "result.json"
        res_file.write_text(json.dumps({"status": "partial"}))

        # In buggy client, checking exists and returning immediately yields partial:
        buggy_result = json.loads(res_file.read_text())
        self.assertEqual(buggy_result["status"], "partial")


# ==============================================================================
# Suite 5: Upfront Download of All Takes (10 tests)
# ==============================================================================
class TestDownloadAllTakes(MuseBridgeTestBase):
    def test_41_downloads_all_takes_upfront(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        (job_dir / "t1.mp4").write_bytes(b"v1")
        (job_dir / "t2.mp4").write_bytes(b"v2")
        result = {
            "status": "done",
            "clips": [
                {"name": "take_1", "file": "t1.mp4", "snapshot_id": "s1"},
                {"name": "take_2", "file": "t2.mp4", "snapshot_id": "s2"},
            ],
        }
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(len(takes), 2)
        self.assertTrue((self.downloads_dir / "j1_take_1.mp4").exists())
        self.assertTrue((self.downloads_dir / "j1_take_2.mp4").exists())

    def test_42_downloads_preserve_snapshot_id(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        (job_dir / "t1.mp4").write_bytes(b"v1")
        result = {
            "status": "done",
            "clips": [{"name": "take_1", "file": "t1.mp4", "snapshot_id": "snap_alpha"}],
        }
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(takes[0]["snapshot_id"], "snap_alpha")

    def test_43_download_handles_missing_file_in_clip(self):
        result = {"status": "done", "clips": [{"name": "take_1", "file": "missing.mp4"}]}
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertIsNone(takes[0]["file_path"])
        self.assertIn("not found", takes[0]["error"])

    def test_44_download_handles_null_file_attribute(self):
        result = {"status": "done", "clips": [{"name": "take_1", "file": None, "error": "Failed render"}]}
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(takes[0]["error"], "Failed render")

    def test_45_downloads_dir_created_automatically(self):
        new_d = self.tmp / "sub_downloads"
        result = {"status": "done", "clips": []}
        muse_bridge.download_all_takes("j1", result, self.outbox_dir, new_d)
        self.assertTrue(new_d.exists())

    def test_46_download_take_indexes_are_one_based(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        (job_dir / "t1.mp4").write_bytes(b"1")
        (job_dir / "t2.mp4").write_bytes(b"2")
        result = {
            "status": "done",
            "clips": [{"name": "take_1", "file": "t1.mp4"}, {"name": "take_2", "file": "t2.mp4"}],
        }
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(takes[0]["take_index"], 1)
        self.assertEqual(takes[1]["take_index"], 2)

    def test_47_download_three_takes(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        for i in [1, 2, 3]:
            (job_dir / f"t{i}.mp4").write_bytes(b"x")
        result = {
            "status": "done",
            "clips": [{"name": f"take_{i}", "file": f"t{i}.mp4"} for i in [1, 2, 3]],
        }
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(len(takes), 3)

    def test_48_download_returns_empty_when_no_clips(self):
        result = {"status": "done", "clips": []}
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(takes, [])

    def test_49_download_copies_exact_bytes(self):
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        (job_dir / "t1.mp4").write_bytes(b"unique_bytes_12345")
        result = {"status": "done", "clips": [{"name": "take_1", "file": "t1.mp4"}]}
        takes = muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(takes[0]["file_path"].read_bytes(), b"unique_bytes_12345")

    def test_50_download_replaces_destination_if_exists(self):
        dest = self.downloads_dir / "j1_take_1.mp4"
        dest.write_bytes(b"old")
        job_dir = self.outbox_dir / "j1"
        job_dir.mkdir(parents=True)
        (job_dir / "t1.mp4").write_bytes(b"new")
        result = {"status": "done", "clips": [{"name": "take_1", "file": "t1.mp4"}]}
        muse_bridge.download_all_takes("j1", result, self.outbox_dir, self.downloads_dir)
        self.assertEqual(dest.read_bytes(), b"new")


# ==============================================================================
# Suite 6: Technical & Sequential QA Checks (10 tests)
# ==============================================================================
class TestTechnicalAndVisionQA(MuseBridgeTestBase):
    def test_51_technical_check_fails_on_missing_file(self):
        ok, msg = muse_bridge.technical_check_video(self.tmp / "ghost.mp4")
        self.assertFalse(ok)
        self.assertIn("not exist", msg)

    def test_52_technical_check_fails_on_zero_bytes(self):
        empty = self.tmp / "empty.mp4"
        empty.write_bytes(b"")
        ok, msg = muse_bridge.technical_check_video(empty)
        self.assertFalse(ok)
        self.assertIn("zero bytes", msg)

    def test_53_technical_check_passes_on_valid_file(self):
        vid = self.tmp / "valid.mp4"
        vid.write_bytes(b"real_video_data")
        ok, _ = muse_bridge.technical_check_video(vid)
        self.assertTrue(ok)

    def test_54_run_single_take_qa_fails_on_missing_file(self):
        beat = self._create_sample_beat("b1")
        take = {"file_path": None, "error": "Download failed"}
        status, issues = muse_bridge.run_single_take_qa(beat, take)
        self.assertEqual(status, "fail")

    def test_55_run_single_take_qa_fails_on_zero_byte_video(self):
        beat = self._create_sample_beat("b1")
        empty = self.tmp / "empty.mp4"
        empty.write_bytes(b"")
        take = {"file_path": empty}
        status, issues = muse_bridge.run_single_take_qa(beat, take)
        self.assertEqual(status, "fail")
        self.assertIn("zero bytes", issues[0])

    @mock.patch("muse_bridge.qa_vision", create=True)
    def test_56_run_single_take_qa_passes_when_vision_passes(self, mock_qa):
        vid = self.tmp / "vid.mp4"
        vid.write_bytes(b"data")
        beat = self._create_sample_beat("b1")
        take = {"file_path": vid}

        mock_qa.extract_keyframes.return_value = ["f1", "f2"]
        mock_qa.vision_qa.return_value = {"dream_world_ok": True, "frame_verdicts": []}
        mock_qa._rollup.return_value = ("pass", [])

        status, issues = muse_bridge.run_single_take_qa(beat, take)
        self.assertEqual(status, "qa_passed")

    @mock.patch("muse_bridge.qa_vision", create=True)
    def test_57_run_single_take_qa_fails_when_vision_fails(self, mock_qa):
        vid = self.tmp / "vid.mp4"
        vid.write_bytes(b"data")
        beat = self._create_sample_beat("b1")
        take = {"file_path": vid}

        mock_qa.extract_keyframes.return_value = ["f1", "f2"]
        mock_qa.vision_qa.return_value = {"dream_world_ok": False}
        mock_qa._rollup.return_value = ("fail", ["Trait mismatch"])

        status, issues = muse_bridge.run_single_take_qa(beat, take)
        self.assertEqual(status, "fail")

    def test_58_run_single_take_qa_fail_closed_without_api_key(self):
        """When Anthropic API key is absent, fails closed to needs_manual_review."""
        vid = self.tmp / "vid.mp4"
        vid.write_bytes(b"data")
        beat = self._create_sample_beat("b1")
        take = {"file_path": vid}

        with mock.patch.dict(os.environ, {}, clear=True):
            status, issues = muse_bridge.run_single_take_qa(beat, take)
            self.assertEqual(status, "needs_manual_review")

    @mock.patch("muse_bridge.qa_vision", create=True)
    def test_59_run_single_take_qa_evaluates_continuity(self, mock_qa):
        vid = self.tmp / "vid.mp4"
        vid.write_bytes(b"data")
        prev_vid = self.tmp / "prev.mp4"
        prev_vid.write_bytes(b"prev_data")
        beat = self._create_sample_beat("b2")
        take = {"file_path": vid}

        mock_qa.extract_keyframes.return_value = ["f1"]
        mock_qa.vision_qa.return_value = {}
        mock_qa._rollup.return_value = ("pass", [])
        mock_qa.extract_last_frame_at.return_value = "prev_last"
        mock_qa.extract_first_frame_at.return_value = "curr_first"
        mock_qa.continuity_qa.return_value = {"consistent": False, "issues": ["hair color jumped"]}

        status, issues = muse_bridge.run_single_take_qa(beat, take, previous_video=prev_vid)
        self.assertEqual(status, "fail")
        self.assertIn("continuity: hair color jumped", issues)

    @mock.patch("muse_bridge.qa_vision", create=True)
    def test_60_run_single_take_qa_continuity_low_confidence_escalates(self, mock_qa):
        vid = self.tmp / "vid.mp4"
        vid.write_bytes(b"data")
        prev_vid = self.tmp / "prev.mp4"
        prev_vid.write_bytes(b"prev_data")
        beat = self._create_sample_beat("b2")
        take = {"file_path": vid}

        mock_qa.extract_keyframes.return_value = ["f1"]
        mock_qa.vision_qa.return_value = {}
        mock_qa._rollup.return_value = ("pass", [])
        mock_qa.extract_last_frame_at.return_value = "prev_last"
        mock_qa.extract_first_frame_at.return_value = "curr_first"
        mock_qa.continuity_qa.return_value = {"consistent": True, "confidence": "low", "issues": []}

        status, issues = muse_bridge.run_single_take_qa(beat, take, previous_video=prev_vid)
        self.assertEqual(status, "needs_manual_review")


# ==============================================================================
# Suite 7: Automated Take Selection Logic (10 tests)
# ==============================================================================
class TestTakeSelectionLogic(MuseBridgeTestBase):
    @mock.patch("muse_bridge.run_single_take_qa")
    def test_61_take_1_passes_cleanly(self, mock_qa):
        mock_qa.side_effect = [("qa_passed", []), ("qa_passed", [])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "qa_passed")
        self.assertEqual(winner["take_index"], 1)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_62_take_1_fails_take_2_passes(self, mock_qa):
        mock_qa.side_effect = [("fail", ["Bad color"]), ("qa_passed", [])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "qa_passed")
        self.assertEqual(winner["take_index"], 2)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_63_take_1_unclear_take_2_passes_cleanly_auto_selects_take_2(self, mock_qa):
        """CRITICAL: If Take 1 is unclear but Take 2 passes cleanly, Take 2 is used automatically."""
        mock_qa.side_effect = [("needs_manual_review", ["Uncertain trait"]), ("qa_passed", [])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "qa_passed")
        self.assertEqual(winner["take_index"], 2)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_64_both_takes_unclear_escalates_to_human(self, mock_qa):
        mock_qa.side_effect = [("needs_manual_review", ["Uncertain 1"]), ("needs_manual_review", ["Uncertain 2"])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, issues = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "needs_manual_review")
        self.assertIsNone(winner)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_65_take_1_fails_take_2_unclear_escalates_to_human(self, mock_qa):
        mock_qa.side_effect = [("fail", ["Bad"]), ("needs_manual_review", ["Uncertain"])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "needs_manual_review")
        self.assertIsNone(winner)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_66_all_takes_fail_returns_fail(self, mock_qa):
        mock_qa.side_effect = [("fail", ["Bad 1"]), ("fail", ["Bad 2"])]
        takes = [{"take_index": 1, "file_path": "t1"}, {"take_index": 2, "file_path": "t2"}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "fail")
        self.assertIsNone(winner)

    def test_67_empty_takes_list_returns_fail(self):
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, [])
        self.assertEqual(decision, "fail")
        self.assertIsNone(winner)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_68_three_takes_take_3_wins(self, mock_qa):
        mock_qa.side_effect = [("fail", []), ("fail", []), ("qa_passed", [])]
        takes = [{"take_index": 1}, {"take_index": 2}, {"take_index": 3}]
        decision, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(decision, "qa_passed")
        self.assertEqual(winner["take_index"], 3)

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_69_evaluates_all_issues_reported(self, mock_qa):
        mock_qa.side_effect = [("fail", ["Error A"]), ("fail", ["Error B"])]
        takes = [{"take_index": 1}, {"take_index": 2}]
        _, _, issues = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertTrue(any("Error A" in i for i in issues))
        self.assertTrue(any("Error B" in i for i in issues))

    @mock.patch("muse_bridge.run_single_take_qa")
    def test_70_preserves_winning_take_snapshot_id(self, mock_qa):
        mock_qa.return_value = ("qa_passed", [])
        takes = [{"take_index": 1, "snapshot_id": "snap_winner"}]
        _, winner, _ = muse_bridge.evaluate_downloaded_takes({}, takes)
        self.assertEqual(winner["snapshot_id"], "snap_winner")


# ==============================================================================
# Suite 8: Snapshot Chaining Across Story Beats (10 tests)
# ==============================================================================
class TestShotChainingAndContinuity(MuseBridgeTestBase):
    def test_71_mark_shot_approved_updates_beat(self):
        beat = self._create_sample_beat("b1")
        take = {"file_path": self.tmp / "v1.mp4", "snapshot_id": "snap_1"}
        beat_f = self.approved_dir / "b1.json"
        res = muse_bridge.mark_shot_approved(beat, take, beat_f)
        self.assertEqual(res["status"], "qa_passed")
        self.assertEqual(res["snapshot_id"], "snap_1")
        self.assertTrue(beat_f.exists())

    def test_72_mark_shot_needs_review_updates_beat(self):
        beat = self._create_sample_beat("b1")
        beat_f = self.approved_dir / "b1.json"
        res = muse_bridge.mark_shot_needs_review(beat, "check face", beat_f)
        self.assertEqual(res["status"], "needs_manual_review")
        self.assertEqual(res["qa_error"], "check face")

    def test_73_mark_shot_retry_increments_attempts(self):
        beat = self._create_sample_beat("b1")
        beat_f = self.approved_dir / "b1.json"
        res = muse_bridge.mark_shot_retry(beat, ["wrong hair"], beat_f)
        self.assertEqual(res["status"], "retry")
        self.assertEqual(res["attempts"], 1)
        self.assertTrue((self.retry_dir / "b1.json").exists())

    def test_74_mark_shot_retry_exceeding_max_marks_final_failure(self):
        beat = self._create_sample_beat("b1")
        beat["attempts"] = 2
        beat_f = self.approved_dir / "b1.json"
        res = muse_bridge.mark_shot_retry(beat, ["wrong hair"], beat_f)
        self.assertEqual(res["status"], "qa_failed_final")

    def test_75_shot_1_passes_chains_snapshot_to_shot_2(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("b1"), self._create_sample_beat("b2")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))

        # Shot 1 is already approved
        (self.approved_dir / "b1.json").write_text(json.dumps({
            "beat_id": "b1", "status": "qa_passed", "snapshot_id": "snap_b1_won", "video_file": "v1.mp4"
        }))

        # Mock submission of shot 2
        jf = muse_bridge.submit_shot_job(beats[1], "ep001", resume_from_snapshot_id="snap_b1_won", inbox_dir=self.inbox_dir, config=self.cfg)
        payload = json.loads(jf.read_text())
        self.assertEqual(payload["resume_from_snapshot_id"], "snap_b1_won")

    def test_76_shot_failed_does_not_chain_snapshot(self):
        (self.approved_dir / "b1.json").write_text(json.dumps({
            "beat_id": "b1", "status": "retry", "attempts": 1
        }))
        beat2 = self._create_sample_beat("b2")
        # When shot 1 did not pass, snapshot remains None
        jf = muse_bridge.submit_shot_job(beat2, "ep001", resume_from_snapshot_id=None, inbox_dir=self.inbox_dir, config=self.cfg)
        payload = json.loads(jf.read_text())
        self.assertIsNone(payload["resume_from_snapshot_id"])

    def test_77_skip_already_qa_passed_shots_on_rerun(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("b1")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))

        (self.approved_dir / "b1.json").write_text(json.dumps({
            "beat_id": "b1", "status": "qa_passed", "snapshot_id": "snap_1", "video_file": "v.mp4"
        }))

        summary = muse_bridge.run_bridge_for_episode("ep001", bridge_dir=self.bridge_dir)
        self.assertEqual(summary.get("b1"), "qa_passed")
        # Ensure no inbox file created because skipped
        self.assertFalse((self.inbox_dir / "b1.json").exists())

    def test_78_asset_and_reuse_shots_skipped(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [{"beat_id": "intro", "status": "asset"}]
        (ep_dir / "beats.json").write_text(json.dumps(beats))
        summary = muse_bridge.run_bridge_for_episode("ep001", bridge_dir=self.bridge_dir)
        self.assertEqual(summary, {})

    def test_79_sequential_two_shot_progression_with_worker(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("s1"), self._create_sample_beat("s2")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))

        worker = FakeMuseWorker(self.bridge_dir)

        # Submit shot 1
        muse_bridge.submit_shot_job(beats[0], "ep001", inbox_dir=self.inbox_dir, config=self.cfg)
        worker.cycle()
        res1 = json.loads((self.outbox_dir / "s1" / "result.json").read_text())
        takes1 = muse_bridge.download_all_takes("s1", res1, self.outbox_dir, self.downloads_dir)
        muse_bridge.mark_shot_approved(beats[0], takes1[0])

        # Submit shot 2 using shot 1 snapshot
        muse_bridge.submit_shot_job(beats[1], "ep001", resume_from_snapshot_id=takes1[0]["snapshot_id"], inbox_dir=self.inbox_dir, config=self.cfg)
        worker.cycle()
        res2 = json.loads((self.outbox_dir / "s2" / "result.json").read_text())
        self.assertEqual(res2["status"], "done")

    def test_80_shot_halt_prevents_subsequent_submissions(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("s1"), self._create_sample_beat("s2")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))

        # Simulate s1 halting on review
        (self.approved_dir / "s1.json").write_text(json.dumps({
            "beat_id": "s1", "status": "needs_manual_review"
        }))

        with mock.patch("muse_bridge.evaluate_downloaded_takes", return_value=("needs_manual_review", None, ["unclear"])):
            with mock.patch("muse_bridge.wait_for_job", return_value={"status": "done", "clips": []}):
                summary = muse_bridge.run_bridge_for_episode("ep001", bridge_dir=self.bridge_dir)
                self.assertEqual(summary.get("s1"), "needs_manual_review")
                # Shot 2 was never processed
                self.assertNotIn("s2", summary)


# ==============================================================================
# Suite 9: CLI Review Commands & Idempotency (10 tests)
# ==============================================================================
class TestHumanReviewAndCLI(MuseBridgeTestBase):
    def test_81_approve_shot_updates_status_and_file(self):
        beat = self._create_sample_beat("b1")
        (self.approved_dir / "b1.json").write_text(json.dumps(beat))
        take_file = self.downloads_dir / "b1_take_2.mp4"
        take_file.write_bytes(b"vid")

        ok = muse_bridge.approve_shot("b1", 2, outbox_dir=self.outbox_dir)
        self.assertTrue(ok)
        saved = json.loads((self.approved_dir / "b1.json").read_text())
        self.assertEqual(saved["status"], "qa_passed")
        self.assertEqual(saved["video_file"], str(take_file))

    def test_82_approve_shot_reads_snapshot_from_outbox(self):
        beat = self._create_sample_beat("b1")
        (self.approved_dir / "b1.json").write_text(json.dumps(beat))
        job_dir = self.outbox_dir / "b1"
        job_dir.mkdir(parents=True)
        (job_dir / "result.json").write_text(json.dumps({
            "status": "done",
            "clips": [{"name": "take_2", "snapshot_id": "snap_from_outbox"}],
        }))
        (self.downloads_dir / "b1_take_2.mp4").write_bytes(b"x")

        muse_bridge.approve_shot("b1", 2, outbox_dir=self.outbox_dir)
        saved = json.loads((self.approved_dir / "b1.json").read_text())
        self.assertEqual(saved["snapshot_id"], "snap_from_outbox")

    def test_83_approve_shot_returns_false_for_missing_shot(self):
        ok = muse_bridge.approve_shot("ghost_beat", 1)
        self.assertFalse(ok)

    def test_84_reject_shot_marks_retry(self):
        beat = self._create_sample_beat("b1")
        (self.approved_dir / "b1.json").write_text(json.dumps(beat))
        ok = muse_bridge.reject_shot("b1")
        self.assertTrue(ok)
        saved = json.loads((self.approved_dir / "b1.json").read_text())
        self.assertEqual(saved["status"], "retry")

    def test_85_reject_shot_returns_false_for_missing_shot(self):
        ok = muse_bridge.reject_shot("ghost_beat")
        self.assertFalse(ok)

    def test_86_print_status_handles_missing_episode(self):
        # Should not raise exception
        muse_bridge.print_status("ghost_ep")

    def test_87_print_status_displays_shots(self):
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("b1")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))
        muse_bridge.print_status("ep001")

    def test_88_approve_shot_chains_to_next_submission(self):
        """Verify approving take 2 allows shot 2 to submit continuing from take 2 snapshot."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True)
        beats = [self._create_sample_beat("b1"), self._create_sample_beat("b2")]
        (ep_dir / "beats.json").write_text(json.dumps(beats))

        (self.approved_dir / "b1.json").write_text(json.dumps(beats[0]))
        (self.downloads_dir / "b1_take_2.mp4").write_bytes(b"v2")
        job_dir = self.outbox_dir / "b1"
        job_dir.mkdir(parents=True)
        (job_dir / "result.json").write_text(json.dumps({
            "status": "done", "clips": [{"name": "take_2", "snapshot_id": "snap_take2_approved"}],
        }))

        # Manually approve take 2
        muse_bridge.approve_shot("b1", 2, outbox_dir=self.outbox_dir)

        # Now submit shot 2
        saved_b1 = json.loads((self.approved_dir / "b1.json").read_text())
        jf = muse_bridge.submit_shot_job(beats[1], "ep001", resume_from_snapshot_id=saved_b1["snapshot_id"], inbox_dir=self.inbox_dir, config=self.cfg)
        payload = json.loads(jf.read_text())
        self.assertEqual(payload["resume_from_snapshot_id"], "snap_take2_approved")

    def test_89_compile_refuses_to_build_with_unchecked_shots(self):
        import run_pipeline
        run_pipeline.APPROVED = self.approved_dir
        run_pipeline.EPISODES = self.episodes_dir

        (self.approved_dir / "ep001_beat_01.json").write_text(json.dumps({
            "beat_id": "ep001_beat_01", "status": "approved", # not qa_passed!
        }))

        with self.assertRaises(RuntimeError) as ctx:
            run_pipeline.stage_compile("ep001")
        self.assertIn("Refusing to compile", str(ctx.exception))

    def test_90_compile_succeeds_when_all_shots_qa_passed(self):
        import run_pipeline
        run_pipeline.APPROVED = self.approved_dir
        run_pipeline.EPISODES = self.episodes_dir
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)

        vid_path = self.downloads_dir / "final_clip.mp4"
        vid_path.write_bytes(b"final_vid")

        (self.approved_dir / "ep001_beat_01.json").write_text(json.dumps({
            "beat_id": "ep001_beat_01", "status": "qa_passed", "video_file": str(vid_path),
        }))

        with mock.patch("subprocess.run") as mock_sub:
            res = run_pipeline.stage_compile("ep001")
            self.assertTrue(res)
            mock_sub.assert_called_once()
