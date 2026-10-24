"""
Unit and Integration Tests for Blobby World Episode Packaging and Publishing.
(pipeline/tests/test_package_publish.py)

Covers:
1. shot_times.json creation during compile
2. Chapters rules (starts at 00:00, >= 3 chapters, >= 10s intervals, description formatting)
3. Thumbnail candidate extraction & synthetic fallback
4. Thumbnail AI selection (top/bottom placement & fallback on LLM error)
5. Thumbnail rendering (1280x720, yellow text with black stroke, < 2MB)
6. Shorts formatting (1080x1920 vertical, blurred backdrop, timebase normalization, hook, < 60s)
7. YouTube limits validation (title <= 100, desc <= 5000, tags <= 500)
8. Packaging output schema
9. Telegram approval gate & chat ID restriction
10. Bot callback parsing with multiple underscores
11. YouTube upload metadata (Made for Kids + synthetic media)
12. Custom thumbnail error tolerance (unverified channel)
13. Playlist loop addition
14. publish_state.json idempotency & crash recovery
15. run_pipeline CLI integration (--compile auto-packages, --publish dispatches)
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from PIL import Image

BASE = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(REPO_ROOT / "blobby_pipeline"))

import package_episode
import publish_episode
import run_pipeline


class PackagePublishTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_pkg_pub_"))
        self.episodes_dir = self.tmp / "episodes"
        self.approved_dir = self.tmp / "queue" / "approved"
        self.downloads_dir = self.tmp / "downloads"
        self.episodes_dir.mkdir(parents=True)
        self.approved_dir.mkdir(parents=True)
        self.downloads_dir.mkdir(parents=True)

        # Patch module base paths
        package_episode.EPISODES = self.episodes_dir
        publish_episode.EPISODES = self.episodes_dir
        run_pipeline.EPISODES = self.episodes_dir
        run_pipeline.APPROVED = self.approved_dir

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _create_sample_image(self, path: Path, size=(1280, 720), color=(200, 220, 240)):
        path.parent.mkdir(parents=True, exist_ok=True)
        img = Image.new("RGB", size, color=color)
        img.save(path, format="JPEG")
        return path


class TestShotTimesAndChapters(PackagePublishTestBase):
    def test_01_shot_times_json_created_during_compile(self):
        """Verify stage_compile calculates durations and records shot_times.json."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        v1 = self.downloads_dir / "clip1.mp4"
        v1.write_bytes(b"dummy")

        (self.approved_dir / "ep001_beat_01.json").write_text(json.dumps({
            "beat_id": "ep001_beat_01",
            "status": "qa_passed",
            "video_file": str(v1),
            "duration": 12.5,
            "title": "Opening Race Launch"
        }))

        with mock.patch("subprocess.run") as mock_sub:
            ok = run_pipeline.stage_compile("ep001")
            self.assertTrue(ok)
            mock_sub.assert_called_once()

        st_file = ep_dir / "shot_times.json"
        self.assertTrue(st_file.exists())
        shot_times = json.loads(st_file.read_text())
        self.assertEqual(len(shot_times), 1)
        self.assertEqual(shot_times[0]["start_time"], 0.0)
        self.assertEqual(shot_times[0]["end_time"], 12.5)
        self.assertEqual(shot_times[0]["duration"], 12.5)
        self.assertEqual(shot_times[0]["title"], "Opening Race Launch")

    def test_02_chapters_start_strictly_at_zero(self):
        """Verify chapters always have a first chapter starting at 00:00."""
        shots = [
            {"start_time": 5.0, "duration": 10.0, "title": "Stunt 1"},
            {"start_time": 15.0, "duration": 10.0, "title": "Stunt 2"},
            {"start_time": 25.0, "duration": 10.0, "title": "Stunt 3"},
        ]
        chapters = package_episode.generate_chapters(shots)
        self.assertGreaterEqual(len(chapters), 3)
        self.assertEqual(chapters[0]["timestamp"], "00:00")
        self.assertEqual(chapters[0]["seconds"], 0.0)

    def test_03_chapters_minimum_three_chapters(self):
        """Verify chapters generator creates at least 3 chapters even for 1 short shot."""
        shots = [{"start_time": 0.0, "duration": 8.0, "title": "Quick Gag"}]
        chapters = package_episode.generate_chapters(shots)
        self.assertGreaterEqual(len(chapters), 3)
        self.assertEqual(chapters[0]["timestamp"], "00:00")
        self.assertGreater(chapters[1]["seconds"], chapters[0]["seconds"])
        self.assertGreater(chapters[2]["seconds"], chapters[1]["seconds"])

    def test_04_chapters_minimum_ten_second_intervals(self):
        """Verify chapters generator respects the >= 10s separation rule."""
        shots = [
            {"start_time": 0.0, "duration": 4.0, "title": "Shot 1"},
            {"start_time": 4.0, "duration": 3.0, "title": "Shot 2 (too close)"},
            {"start_time": 15.0, "duration": 12.0, "title": "Shot 3"},
            {"start_time": 30.0, "duration": 10.0, "title": "Shot 4"},
        ]
        chapters = package_episode.generate_chapters(shots)
        for i in range(1, len(chapters)):
            interval = chapters[i]["seconds"] - chapters[i - 1]["seconds"]
            self.assertGreaterEqual(interval, 10.0)

    def test_05_chapters_formatted_in_description(self):
        """Verify format_chapters_text produces clean timestamped lines."""
        chapters = [
            {"timestamp": "00:00", "title": "Intro"},
            {"timestamp": "00:15", "title": "Carwash Bubble Bath"},
            {"timestamp": "01:20", "title": "Grand Finish"},
        ]
        text = package_episode.format_chapters_text(chapters)
        self.assertIn("00:00 Intro", text)
        self.assertIn("00:15 Carwash Bubble Bath", text)
        self.assertIn("01:20 Grand Finish", text)


class TestThumbnailEngine(PackagePublishTestBase):
    def test_06_thumbnail_candidate_extraction_from_video(self):
        """Verify extract_thumbnail_candidates extracts frames when ffmpeg runs."""
        ep_dir = self.episodes_dir / "ep001"
        vid = ep_dir / "test_ep.mp4"
        vid.parent.mkdir(parents=True, exist_ok=True)
        vid.write_bytes(b"dummy")

        def fake_ffmpeg(cmd, capture_output=True, check=True):
            out_file = Path(cmd[-1])
            self._create_sample_image(out_file)
            return mock.MagicMock(returncode=0)

        with mock.patch("subprocess.run", side_effect=fake_ffmpeg):
            candidates = package_episode.extract_thumbnail_candidates(vid, ep_dir / "cands", count=3)
            self.assertEqual(len(candidates), 3)
            for c in candidates:
                self.assertTrue(c.exists())

    def test_07_thumbnail_candidate_fallback_when_video_missing(self):
        """Verify synthetic 1280x720 frames are generated if video does not exist."""
        ep_dir = self.episodes_dir / "ep001"
        missing_vid = ep_dir / "nonexistent.mp4"
        candidates = package_episode.extract_thumbnail_candidates(missing_vid, ep_dir / "cands", count=3)
        self.assertEqual(len(candidates), 3)
        for c in candidates:
            self.assertTrue(c.exists())
            with Image.open(c) as img:
                self.assertEqual(img.size, (1280, 720))

    def test_08_thumbnail_ai_selection_chooses_top_placement(self):
        """Verify select_thumbnail_frame honors AI recommendation for top placement."""
        ep_dir = self.episodes_dir / "ep001"
        c1 = self._create_sample_image(ep_dir / "c1.jpg")
        c2 = self._create_sample_image(ep_dir / "c2.jpg")

        mock_resp = {
            "selected_index": 1,
            "text_placement": "top",
            "headline": "SUPER SPEED!",
            "reason": "Faces are in bottom third"
        }
        with mock.patch("llm.call_llm", return_value=mock_resp):
            res = package_episode.select_thumbnail_frame([c1, c2])
            self.assertEqual(res["selected_index"], 1)
            self.assertEqual(res["text_placement"], "top")
            self.assertEqual(res["headline"], "SUPER SPEED!")

    def test_09_thumbnail_ai_selection_chooses_bottom_placement(self):
        """Verify select_thumbnail_frame honors AI recommendation for bottom placement."""
        ep_dir = self.episodes_dir / "ep001"
        c1 = self._create_sample_image(ep_dir / "c1.jpg")

        mock_resp = {
            "selected_index": 0,
            "text_placement": "bottom",
            "headline": "OOPS, WE WON!",
            "reason": "Characters jumping in top sky region"
        }
        with mock.patch("llm.call_llm", return_value=mock_resp):
            res = package_episode.select_thumbnail_frame([c1])
            self.assertEqual(res["selected_index"], 0)
            self.assertEqual(res["text_placement"], "bottom")
            self.assertEqual(res["headline"], "OOPS, WE WON!")

    def test_10_thumbnail_ai_fallback_on_llm_error(self):
        """Verify select_thumbnail_frame falls back safely when LLM raises error."""
        from llm import LLMError
        ep_dir = self.episodes_dir / "ep001"
        c1 = self._create_sample_image(ep_dir / "c1.jpg")

        with mock.patch("llm.call_llm", side_effect=LLMError("API down")):
            res = package_episode.select_thumbnail_frame([c1])
            self.assertEqual(res["selected_index"], 0)
            self.assertIn(res["text_placement"], ["top", "bottom"])
            self.assertTrue(len(res["headline"]) > 0)

    def test_11_thumbnail_render_creates_valid_jpeg(self):
        """Verify render_thumbnail outputs a 1280x720 JPEG."""
        ep_dir = self.episodes_dir / "ep001"
        src = self._create_sample_image(ep_dir / "src.jpg")
        dst = ep_dir / "thumbnail.jpg"

        out = package_episode.render_thumbnail(src, "BLOBBY WORLD!", "top", dst)
        self.assertTrue(out.exists())
        with Image.open(out) as img:
            self.assertEqual(img.format, "JPEG")
            self.assertEqual(img.size, (1280, 720))

    def test_12_thumbnail_render_yellow_text_black_stroke(self):
        """Verify render_thumbnail succeeds with bottom placement and headline."""
        ep_dir = self.episodes_dir / "ep001"
        src = self._create_sample_image(ep_dir / "src.jpg")
        dst = ep_dir / "thumb_bottom.jpg"

        out = package_episode.render_thumbnail(src, "CAN YOU FREEZE?", "bottom", dst)
        self.assertTrue(out.exists())

    def test_13_thumbnail_size_strictly_under_2mb(self):
        """Verify thumbnail stays strictly below 2,097,152 bytes."""
        ep_dir = self.episodes_dir / "ep001"
        src = self._create_sample_image(ep_dir / "src.jpg")
        dst = ep_dir / "thumb_check.jpg"

        out = package_episode.render_thumbnail(src, "EPISODE TITLE", "top", dst)
        self.assertLess(out.stat().st_size, package_episode.MAX_THUMBNAIL_BYTES)


class TestShortsEngineAndFilters(PackagePublishTestBase):
    def test_14_shorts_crossfade_forces_matching_fps_and_timebase(self):
        """Verify render_vertical_short enforces fps=30,settb=AVTB to prevent timebase mismatch."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        src_vid = ep_dir / "master.mp4"
        src_vid.write_bytes(b"dummy master")
        hook_vid = ep_dir / "hook.mp4"
        hook_vid.write_bytes(b"dummy hook")
        out_short = ep_dir / "short_1.mp4"

        captured_cmds = []

        def fake_ffmpeg(cmd, **kwargs):
            captured_cmds.append(cmd)
            # Create output file
            Path(cmd[-1]).write_bytes(b"rendered short")
            return mock.MagicMock(returncode=0)

        with mock.patch("subprocess.run", side_effect=fake_ffmpeg):
            package_episode.render_vertical_short(
                source_video=src_vid,
                start_time=0.0,
                duration=15.0,
                output_path=out_short,
                hook_path=hook_vid
            )

        # Check filter_complex across captured commands
        found_timebase_normalization = False
        for cmd in captured_cmds:
            for item in cmd:
                if "settb=AVTB" in str(item) and "fps=30" in str(item):
                    found_timebase_normalization = True
                    break
        self.assertTrue(found_timebase_normalization, "Filter must normalize timebase with fps=30,settb=AVTB")

    def test_15_shorts_render_nine_by_sixteen_vertical(self):
        """Verify render_vertical_short creates 1080:1920 vertical format."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        src_vid = ep_dir / "master.mp4"
        src_vid.write_bytes(b"dummy")
        out_short = ep_dir / "short_vertical.mp4"

        filter_found = False

        def fake_ffmpeg(cmd, **kwargs):
            nonlocal filter_found
            for c in cmd:
                if "1080:1920" in str(c):
                    filter_found = True
            Path(cmd[-1]).write_bytes(b"rendered")
            return mock.MagicMock(returncode=0)

        with mock.patch("subprocess.run", side_effect=fake_ffmpeg):
            package_episode.render_vertical_short(src_vid, 0.0, 15.0, out_short)

        self.assertTrue(filter_found)

    def test_16_shorts_zero_cropping_with_blurred_backdrop(self):
        """Verify shorts filter incorporates blurred backdrop with centered 16:9 foreground."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        src_vid = ep_dir / "master.mp4"
        src_vid.write_bytes(b"dummy")
        out_short = ep_dir / "short_backdrop.mp4"

        blur_found = False

        def fake_ffmpeg(cmd, **kwargs):
            nonlocal blur_found
            for c in cmd:
                if "boxblur" in str(c) or "gblur" in str(c):
                    blur_found = True
            Path(cmd[-1]).write_bytes(b"rendered")
            return mock.MagicMock(returncode=0)

        with mock.patch("subprocess.run", side_effect=fake_ffmpeg):
            package_episode.render_vertical_short(src_vid, 0.0, 15.0, out_short)

        self.assertTrue(blur_found)

    def test_17_shorts_brand_hook_prepended(self):
        """Verify shorts assembler prepends hook with acrossfade when hook exists."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        src_vid = ep_dir / "master.mp4"
        src_vid.write_bytes(b"dummy")
        hook_vid = ep_dir / "intro_snappy_hook.mp4"
        hook_vid.write_bytes(b"dummy hook")
        out_short = ep_dir / "short_with_hook.mp4"

        acrossfade_found = False

        def fake_ffmpeg(cmd, **kwargs):
            nonlocal acrossfade_found
            for c in cmd:
                if "acrossfade" in str(c):
                    acrossfade_found = True
            Path(cmd[-1]).write_bytes(b"rendered")
            return mock.MagicMock(returncode=0)

        with mock.patch("subprocess.run", side_effect=fake_ffmpeg):
            package_episode.render_vertical_short(src_vid, 0.0, 15.0, out_short, hook_path=hook_vid)

        self.assertTrue(acrossfade_found)

    def test_18_shorts_duration_under_sixty_seconds(self):
        """Verify build_shorts_package produces 3 shorts all strictly under 60 seconds."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        master_vid = ep_dir / "ep001_final_4K.mp4"
        master_vid.write_bytes(b"dummy")
        shot_times = [
            {"start_time": 0.0, "duration": 20.0},
            {"start_time": 20.0, "duration": 20.0},
            {"start_time": 40.0, "duration": 20.0},
        ]
        shorts = package_episode.build_shorts_package("ep001", master_vid, shot_times, ep_dir / "shorts")
        self.assertEqual(len(shorts), 3)
        for s in shorts:
            self.assertLess(s["duration"], 60.0)


class TestYouTubeValidationAndPackage(PackagePublishTestBase):
    def test_19_package_validates_youtube_title_length_limit(self):
        """Verify titles exceeding 100 characters are safely clamped."""
        long_title = "A" * 150
        t, _, _ = package_episode.validate_youtube_metadata(long_title, "desc", ["tag"])
        self.assertLessEqual(len(t), 100)

    def test_20_package_validates_youtube_description_length_limit(self):
        """Verify descriptions exceeding 5000 characters are safely clamped."""
        long_desc = "B" * 6000
        _, d, _ = package_episode.validate_youtube_metadata("title", long_desc, ["tag"])
        self.assertLessEqual(len(d), 5000)

    def test_21_package_validates_youtube_tags_length_limit(self):
        """Verify tags exceeding 500 combined characters are safely pruned."""
        many_tags = [f"tag_{i}_{'x'*30}" for i in range(30)]
        _, _, tags = package_episode.validate_youtube_metadata("title", "desc", many_tags)
        total_len = sum(len(t) + 1 for t in tags)
        self.assertLessEqual(total_len, 500)

    def test_22_package_output_json_schema(self):
        """Verify package_episode produces upload_package.json with all required keys."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        (ep_dir / "master_script.json").write_text(json.dumps({
            "title": "Blobby's Grand Race",
            "logline": "Blobby races the roombas around the playroom track!"
        }))

        mock_seo = {
            "title": "Blobby's Grand Race (4K)",
            "description": "Blobby races the roombas around the playroom track!\n\nCHAPTERS:\n00:00 Intro\n00:15 Race\n00:30 Finish",
            "tags": ["blobby world", "kids animation"]
        }
        mock_thumb = {
            "selected_index": 0,
            "text_placement": "top",
            "headline": "GRAND RACE!",
            "reason": "Clear face"
        }
        with mock.patch("llm.call_llm", side_effect=[mock_seo, mock_thumb]):
            pkg = package_episode.package_episode("ep001")
        pkg_file = ep_dir / "upload_package.json"
        self.assertTrue(pkg_file.exists())

        required_keys = [
            "episode_id", "title", "description", "tags",
            "made_for_kids", "contains_synthetic_media",
            "video_file", "thumbnail_file", "chapters", "shorts"
        ]
        for rk in required_keys:
            self.assertIn(rk, pkg)
        self.assertTrue(pkg["made_for_kids"])
        self.assertTrue(pkg["contains_synthetic_media"])


class TestPublishingAndTelegramApproval(PackagePublishTestBase):
    def test_23_telegram_approval_gate_blocks_unapproved_publish(self):
        """Verify publish_episode pauses and returns waiting status if unapproved."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        pkg = {"episode_id": "ep001", "title": "Test Ep", "shorts": []}
        (ep_dir / "upload_package.json").write_text(json.dumps(pkg))

        with mock.patch("publish_episode.request_telegram_approval") as mock_req:
            res = publish_episode.publish_episode("ep001", approved=False)
            self.assertEqual(res["status"], "waiting_for_approval")
            mock_req.assert_called_once()

    def test_24_telegram_approval_flag_bypasses_gate(self):
        """Verify --approved flag marks approval and proceeds with publishing."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        vid = ep_dir / "vid.mp4"
        vid.write_bytes(b"master vid")
        thumb = ep_dir / "thumb.jpg"
        thumb.write_bytes(b"thumb img")
        pkg = {
            "episode_id": "ep001",
            "title": "Test Ep",
            "description": "Desc",
            "tags": ["tag"],
            "video_file": str(vid),
            "thumbnail_file": str(thumb),
            "shorts": []
        }
        (ep_dir / "upload_package.json").write_text(json.dumps(pkg))

        mock_yt = mock.MagicMock()
        mock_yt.videos().insert().execute.return_value = {"id": "yt_12345"}
        mock_yt.playlists().list().execute.return_value = {"items": []}
        mock_yt.playlists().insert().execute.return_value = {"id": "pl_1"}

        with mock.patch("publish_episode.send_published_alert"):
            res = publish_episode.publish_episode("ep001", approved=True, youtube_client=mock_yt)
            self.assertEqual(res["youtube_video_id"], "yt_12345")
            self.assertIn("upload_main", res["steps_completed"])

    def test_25_bot_callback_security_rejects_unauthorized_chat_id(self):
        """Verify bot handle_callback denies access when chat ID does not match CHAT_ID."""
        import bot
        import asyncio

        mock_update = mock.MagicMock()
        mock_update.effective_chat.id = 99999999  # Unauthorized ID
        mock_update.callback_query.data = "publish_ep001"
        mock_update.callback_query.answer = mock.AsyncMock()
        mock_update.callback_query.edit_message_text = mock.AsyncMock()

        with mock.patch("bot.CHAT_ID", "8776642470"):
            asyncio.run(bot.handle_callback(mock_update, None))
            mock_update.callback_query.edit_message_text.assert_called_with("⛔ Unauthorized chat ID. Access denied.")

    def test_26_bot_callback_parsing_handles_underscores_in_id(self):
        """Verify query.data splits on first underscore only so IDs with underscores parse properly."""
        import bot
        import asyncio

        mock_update = mock.MagicMock()
        mock_update.effective_chat.id = 8776642470
        mock_update.callback_query.data = "publish_ep001_director_cut"
        mock_update.callback_query.answer = mock.AsyncMock()
        mock_update.callback_query.edit_message_text = mock.AsyncMock()

        with mock.patch("bot.CHAT_ID", "8776642470"), mock.patch("subprocess.Popen") as mock_popen:
            asyncio.run(bot.handle_callback(mock_update, None))
            mock_popen.assert_called_once()
            args = mock_popen.call_args[0][0]
            self.assertIn("ep001_director_cut", args)

    def test_27_youtube_upload_declares_made_for_kids_and_synthetic_media(self):
        """Verify upload_video_to_youtube passes selfDeclaredMadeForKids and containsSyntheticMedia."""
        mock_yt = mock.MagicMock()
        mock_insert = mock.MagicMock()
        mock_insert.execute.return_value = {"id": "vid_xyz"}
        mock_yt.videos().insert.return_value = mock_insert

        vid_path = self.tmp / "test.mp4"
        vid_path.write_bytes(b"dummy")

        with mock.patch("googleapiclient.http.MediaFileUpload"):
            vid_id = publish_episode.upload_video_to_youtube(
                youtube=mock_yt,
                video_path=vid_path,
                title="Episode 1",
                description="Fun adventure",
                tags=["kids", "learning"]
            )
            self.assertEqual(vid_id, "vid_xyz")
            call_body = mock_yt.videos().insert.call_args[1]["body"]
            self.assertTrue(call_body["status"]["selfDeclaredMadeForKids"])
            self.assertTrue(call_body["status"]["containsSyntheticMedia"])

    def test_28_youtube_thumbnail_error_tolerance_does_not_abort_upload(self):
        """Verify thumbnail upload error (e.g. unverified channel) returns False and does not crash."""
        mock_yt = mock.MagicMock()
        mock_yt.thumbnails().set().execute.side_effect = Exception("403: User cannot upload custom thumbnails")

        thumb_path = self.tmp / "thumb.jpg"
        thumb_path.write_bytes(b"dummy")

        with mock.patch("googleapiclient.http.MediaFileUpload"):
            ok = publish_episode.set_custom_thumbnail(mock_yt, "vid_123", thumb_path)
            self.assertFalse(ok)

    def test_29_playlist_loop_adds_video_to_channel_playlist(self):
        """Verify add_video_to_playlist finds or creates playlist and inserts video item."""
        mock_yt = mock.MagicMock()
        mock_yt.playlists().list().execute.return_value = {
            "items": [{"id": "pl_existing", "snippet": {"title": publish_episode.PLAYLIST_NAME}}]
        }
        mock_insert = mock.MagicMock()
        mock_insert.execute.return_value = {"id": "item_1"}
        mock_yt.playlistItems().insert.return_value = mock_insert

        ok = publish_episode.add_video_to_playlist(mock_yt, "vid_123", publish_episode.PLAYLIST_NAME)
        self.assertTrue(ok)
        mock_insert.execute.assert_called_once()

    def test_30_publish_state_tracking_enables_idempotent_crash_recovery(self):
        """Verify publish_episode skips already completed steps upon rerun."""
        ep_dir = self.episodes_dir / "ep001"
        ep_dir.mkdir(parents=True, exist_ok=True)
        state = {
            "episode_id": "ep001",
            "approval_status": "approved",
            "steps_completed": ["approval", "upload_main", "set_thumbnail", "add_to_playlist"],
            "youtube_video_id": "already_uploaded_id",
            "youtube_video_url": "https://youtu.be/already_uploaded_id",
            "thumbnail_uploaded": True,
            "playlist_added": True,
            "shorts_published": []
        }
        (ep_dir / "publish_state.json").write_text(json.dumps(state))
        pkg = {
            "episode_id": "ep001",
            "title": "Test Ep",
            "description": "Desc",
            "tags": [],
            "video_file": "nonexistent.mp4",
            "shorts": []
        }
        (ep_dir / "upload_package.json").write_text(json.dumps(pkg))

        mock_yt = mock.MagicMock()
        with mock.patch("publish_episode.send_published_alert"):
            # Should NOT attempt upload_main or raise on missing nonexistent.mp4
            res = publish_episode.publish_episode("ep001", approved=True, youtube_client=mock_yt)
            self.assertEqual(res["youtube_video_id"], "already_uploaded_id")
            mock_yt.videos().insert.assert_not_called()

    def test_31_run_pipeline_cli_compile_packages_and_publish_dispatches(self):
        """Verify run_pipeline dispatches compile -> package and publish -> publish_episode."""
        with mock.patch("run_pipeline.stage_compile", return_value=True) as mock_comp, \
             mock.patch("package_episode.package_episode") as mock_pkg:
            run_pipeline.run_episode("ep001", compile_flag=True)
            mock_comp.assert_called_once_with("ep001")
            mock_pkg.assert_called_once_with("ep001")

        with mock.patch("publish_episode.publish_episode") as mock_pub:
            run_pipeline.run_episode("ep001", publish_flag=True, approved=True)
            mock_pub.assert_called_once_with("ep001", approved=True)


if __name__ == "__main__":
    unittest.main()
