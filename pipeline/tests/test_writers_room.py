"""writers_room.py: ChatGPT pitches, Claude rewrites, flow rules still hold."""

import copy
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import writers_room as wr  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_master_script.json"


def _script():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class TestPunchUp(unittest.TestCase):
    def test_pitches_are_applied_round_by_round(self):
        asked, revised = [], []

        def ask(prompt, session):
            asked.append((session, prompt))
            return f"LOOK-AWAY MOMENTS: scene 4 drags (round {len(asked)})"

        def revise(ep, script, notes):
            revised.append(notes)
            new = copy.deepcopy(script)
            new["title"] = f"{script['title']}!"
            return new
        script, room = wr.punch_up("ep970", _script(), revise, ask=ask, rounds=2)
        self.assertEqual(script["title"], _script()["title"] + "!!")
        self.assertEqual([s for s, _ in asked], ["blobby-ep970"] * 2)
        self.assertIn('"Pop Pop Bubbles"', asked[0][1])          # the script is in the pitch request
        self.assertIn("rewrite with your notes applied", asked[1][1])
        self.assertIn("scene 4 drags (round 1)", revised[0])
        self.assertTrue(all(r["applied"] for r in room))

    def test_rewrite_that_breaks_flow_is_dropped(self):
        def revise(ep, script, notes):
            new = copy.deepcopy(script)
            new["scenes"][1]["start"] = "0:42"  # gap in the timeline
            return new
        script, room = wr.punch_up("ep970", _script(), revise, ask=lambda p, s: "pitch", rounds=1)
        self.assertEqual(script, _script())
        self.assertIn("rewrite_rejected", room[0])

    def test_no_bridge_skips_without_blocking(self):
        def ask(p, s):
            raise wr.BridgeUnavailable("ChatGPT bridge not running at http://127.0.0.1:5000")
        script, room = wr.punch_up("ep970", _script(), revise=None, ask=ask, rounds=2)
        self.assertEqual(script, _script())
        self.assertEqual(len(room), 1)
        self.assertIn("not running", room[0]["skipped"])

    def test_disabled_in_config(self):
        with mock.patch.dict(wr.CONFIG, {"writers_room": {"enabled": False}}):
            _, room = wr.punch_up("ep970", _script(), revise=None, ask=None)
        self.assertIn("disabled", room[0]["skipped"])


class _Bridge(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def _send(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Bridge.seen.append((self.headers["Authorization"], body))
        self._send({"reply": "FUNNIER: Zoom-Bot sneezes bubbles"})


class TestAskChatGPT(unittest.TestCase):
    def test_talks_to_the_chatgpt_integration_bridge(self):
        server = HTTPServer(("127.0.0.1", 0), _Bridge)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        with mock.patch.dict("os.environ", {"BRIDGE_SERVER_URL": url, "BRIDGE_SERVER_TOKEN": "t0k"}):
            reply = wr.ask_chatgpt("hello", "blobby-ep970")
        self.assertEqual(reply, "FUNNIER: Zoom-Bot sneezes bubbles")
        auth, body = _Bridge.seen[-1]
        self.assertEqual(auth, "Bearer t0k")
        self.assertEqual((body["message"], body["session"]), ("hello", "blobby-ep970"))

    def test_bridge_down_is_unavailable(self):
        with mock.patch.dict("os.environ", {"BRIDGE_SERVER_URL": "http://127.0.0.1:9", "BRIDGE_SERVER_TOKEN": "x"}):
            with self.assertRaises(wr.BridgeUnavailable):
                wr.ask_chatgpt("hello", "s")


if __name__ == "__main__":
    unittest.main()
