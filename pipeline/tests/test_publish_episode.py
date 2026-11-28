"""publish_episode.py with fake YouTube and Telegram."""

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

import publish_episode as pub  # noqa: E402


class _Req:
    def __init__(self, result=None, error=None):
        self.result, self.error = result, error

    def execute(self):
        if self.error:
            raise self.error
        return self.result

    def next_chunk(self):
        return None, self.execute()


class FakeYouTube:
    def __init__(self, fail_on_upload=None, thumb_error=None, playlists=()):
        self.uploads, self.thumbs, self.items, self.created = [], [], [], []
        self.fail_on_upload, self.thumb_error = fail_on_upload, thumb_error
        self.existing = list(playlists)

    def videos(self):
        yt = self

        class V:
            def insert(self, part, body, media_body):
                n = len(yt.uploads) + 1
                if yt.fail_on_upload == n:
                    return _Req(error=ConnectionError("network dropped"))
                yt.uploads.append({"body": body, "file": media_body})
                return _Req({"id": f"vid{n}"})
        return V()

    def thumbnails(self):
        yt = self

        class T:
            def set(self, videoId, media_body):
                yt.thumbs.append(videoId)
                return _Req({}, yt.thumb_error)
        return T()

    def playlists(self):
        yt = self

        class P:
            def list(self, **kw):
                return _Req({"items": [{"id": i, "snippet": {"title": t}} for i, t in yt.existing]})

            def insert(self, part, body):
                yt.created.append(body["snippet"]["title"])
                return _Req({"id": "PLnew"})
        return P()

    def playlistItems(self):
        yt = self

        class I:
            def insert(self, part, body):
                yt.items.append(body["snippet"])
                return _Req({"id": "item1"})
        return I()


class FakeTelegram(pub.Telegram):
    def __init__(self, updates=()):
        self.chat_id, self.calls, self.updates = "111", [], list(updates)

    def call(self, method, files=None, **params):
        self.calls.append((method, params))
        if method == "getUpdates":
            batch, self.updates = self.updates[:1], self.updates[1:]
            return batch[0] if batch else []
        return {"message_id": 7}


def media(path, mimetype=None):
    return str(Path(path).name)


class PublishBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="publish_"))
        ep = self.tmp / "ep990"
        (ep / "package").mkdir(parents=True)
        master = ep / "ep990_final.mp4"
        master.write_bytes(b"x" * 10)
        for f in ("thumbnail.jpg", "short_1.mp4", "short_2.mp4"):
            (ep / "package" / f).write_bytes(b"x")
        self.pkg = {"verdict": "pass", "video": str(master), "title": "Bubble Trouble! | Blobby World",
                    "description": "Hook.\n\n0:00 Start", "tags": ["kids cartoon"],
                    "thumbnail": "thumbnail.jpg",
                    "shorts": [{"file": "short_1.mp4", "title": "Pop! #Shorts", "seconds": 20},
                               {"file": "short_2.mp4", "title": "Zoom! #Shorts", "seconds": 18}]}
        (ep / "package" / "package.json").write_text(json.dumps(self.pkg))
        self.ep = ep
        p = mock.patch.dict(pub.CONFIG, {"publish": {"shorts_stagger_hours": 24}})
        p.start()
        self.addCleanup(p.stop)
        # Publishing registers the episode; keep test uploads out of the real registry.
        import idea_finder
        self.registry = self.tmp / "episode_registry.json"
        self.registry.write_text(json.dumps({"episodes": []}))
        r = mock.patch.object(idea_finder, "REGISTRY", self.registry)
        r.start()
        self.addCleanup(r.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def approve(self):
        pub.record_decision("ep990", True, "test", self.tmp)

    def run_publish(self, yt, tg=None):
        return pub.publish("ep990", yt=yt, tg=tg or FakeTelegram(), media=media,
                           now=datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc), episodes_dir=self.tmp)


class TestPublish(PublishBase):
    def test_refuses_without_approval(self):
        yt = FakeYouTube()
        with self.assertRaises(pub.PublishBlocked):
            self.run_publish(yt)
        self.assertEqual(yt.uploads, [])
        pub.record_decision("ep990", False, "test", self.tmp)
        with self.assertRaises(pub.PublishBlocked):
            self.run_publish(yt)

    def test_refuses_failed_package(self):
        self.pkg["verdict"] = "fail"
        (self.ep / "package" / "package.json").write_text(json.dumps(self.pkg))
        self.approve()
        with self.assertRaises(pub.PublishBlocked):
            self.run_publish(FakeYouTube())

    def test_full_publish(self):
        self.approve()
        yt, tg = FakeYouTube(), FakeTelegram()
        done = self.run_publish(yt, tg)
        main = yt.uploads[0]["body"]
        self.assertEqual(main["snippet"]["title"], "Bubble Trouble! | Blobby World")
        self.assertTrue(main["status"]["selfDeclaredMadeForKids"])
        self.assertTrue(main["status"]["containsSyntheticMedia"])
        self.assertEqual(main["status"]["privacyStatus"], "private")  # owner approves, then release
        self.assertEqual(yt.thumbs, ["vid1"])
        self.assertEqual(yt.created, ["Blobby World Adventures for Kids"])
        self.assertEqual(yt.items[0]["resourceId"]["videoId"], "vid1")
        short1 = yt.uploads[1]["body"]
        self.assertIn("https://youtu.be/vid1", short1["snippet"]["description"])
        self.assertEqual(short1["status"]["privacyStatus"], "private")
        self.assertTrue(short1["status"]["selfDeclaredMadeForKids"])
        # never scheduled: a private video with publishAt goes public by itself
        for up in yt.uploads:
            self.assertNotIn("publishAt", up["body"]["status"])
            self.assertEqual(up["body"]["status"]["privacyStatus"], "private")
        self.assertTrue(done["notified"])
        self.assertIn("https://youtu.be/vid1", tg.calls[-1][1]["text"])

    def test_existing_playlist_reused(self):
        self.approve()
        yt = FakeYouTube(playlists=[("PL1", "Blobby World Adventures for Kids")])
        self.run_publish(yt)
        self.assertEqual(yt.created, [])
        self.assertEqual(yt.items[0]["playlistId"], "PL1")

    def test_crash_midway_resumes_without_duplicates(self):
        self.approve()
        yt = FakeYouTube(fail_on_upload=2)  # episode uploads, first Short fails
        with self.assertRaises(ConnectionError):
            self.run_publish(yt)
        saved = json.loads((self.ep / "publish.json").read_text())
        self.assertEqual(saved["video_id"], "vid1")
        yt.fail_on_upload = None
        self.run_publish(yt)
        titles = [u["body"]["snippet"]["title"] for u in yt.uploads]
        self.assertEqual(titles.count("Bubble Trouble! | Blobby World"), 1)
        self.assertEqual(len(yt.uploads), 3)
        self.run_publish(yt)  # a third run does nothing
        self.assertEqual(len(yt.uploads), 3)

    def test_thumbnail_rejection_does_not_block_and_is_reported(self):
        self.approve()
        yt, tg = FakeYouTube(thumb_error=PermissionError("channel not verified")), FakeTelegram()
        done = self.run_publish(yt, tg)
        self.assertIn("not verified", done["thumbnail_error"])
        self.assertEqual(len(yt.uploads), 3)
        self.assertIn("Thumbnail not set", tg.calls[-1][1]["text"])

    def test_request_refused_once_published(self):
        self.approve()
        self.run_publish(FakeYouTube())
        with self.assertRaises(pub.PublishBlocked):
            pub.request_approval("ep990", FakeTelegram(), self.tmp)


class TestApproval(PublishBase):
    def _tap(self, data, chat="111", uid=1):
        return [{"update_id": uid, "callback_query": {
            "id": "cb", "data": data, "from": {"username": "vijay"},
            "message": {"chat": {"id": chat}}}}]

    def test_request_sends_preview_and_buttons(self):
        tg = FakeTelegram()
        pub.request_approval("ep990", tg, self.tmp)
        methods = [m for m, _ in tg.calls]
        self.assertEqual(methods[0], "sendPhoto")
        self.assertIn("sendVideo", methods)
        buttons = json.loads(tg.calls[-1][1]["reply_markup"])["inline_keyboard"][0]
        self.assertEqual([b["callback_data"] for b in buttons], ["pub:ep990", "rej:ep990"])
        self.assertEqual(json.loads((self.ep / "approval.json").read_text())["status"], "pending")

    def test_owner_tap_approves(self):
        tg = FakeTelegram([self._tap("pub:ep990")])
        self.assertEqual(pub.wait_for_decision("ep990", tg, sleep=lambda s: None,
                                               episodes_dir=self.tmp), "approved")
        self.assertEqual(json.loads((self.ep / "approval.json").read_text())["by"], "telegram:vijay")

    def test_stranger_and_other_episode_taps_are_ignored(self):
        tg = FakeTelegram([self._tap("pub:ep990", chat="999", uid=1),
                           self._tap("pub:ep991", uid=2),
                           self._tap("rej:ep990", uid=3)])
        self.assertEqual(pub.wait_for_decision("ep990", tg, sleep=lambda s: None,
                                               episodes_dir=self.tmp), "rejected")

    def test_laptop_approval_ends_the_wait(self):
        self.approve()
        tg = FakeTelegram()
        self.assertEqual(pub.wait_for_decision("ep990", tg, sleep=lambda s: None,
                                               episodes_dir=self.tmp), "approved")
        self.assertNotIn("getUpdates", [m for m, _ in tg.calls])


if __name__ == "__main__":
    unittest.main()
