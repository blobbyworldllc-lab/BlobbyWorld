"""encoding.py: encoder choice and low priority."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import encoding  # noqa: E402


class TestVideoArgs(unittest.TestCase):
    def test_each_encoder_gets_its_own_quality_flags(self):
        self.assertEqual(encoding.video_args(18, encoder="libx264"),
                         ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p"])
        self.assertIn("veryfast", encoding.video_args(16, final=False, encoder="libx264"))
        nv = encoding.video_args(18, encoder="h264_nvenc")
        self.assertEqual(nv[nv.index("-cq") + 1], "18")
        self.assertIn("p2", encoding.video_args(18, final=False, encoder="h264_nvenc"))
        qsv = encoding.video_args(18, encoder="h264_qsv")
        self.assertEqual(qsv[qsv.index("-pix_fmt") + 1], "nv12")  # Quick Sync wants nv12
        self.assertIn("-qp_i", encoding.video_args(18, encoder="h264_amf"))


class TestPick(unittest.TestCase):
    def setUp(self):
        encoding.pick.cache_clear()
        self.addCleanup(encoding.pick.cache_clear)

    def test_first_working_hardware_encoder_wins(self):
        works = {"h264_nvenc": False, "h264_qsv": True, "h264_amf": True}
        with mock.patch.dict(encoding.CONFIG["video"], {"encoder": "auto"}), \
                mock.patch.object(encoding, "_works", side_effect=lambda e: works[e]):
            self.assertEqual(encoding.pick(), "h264_qsv")

    def test_falls_back_to_the_processor(self):
        with mock.patch.dict(encoding.CONFIG["video"], {"encoder": "auto"}), \
                mock.patch.object(encoding, "_works", return_value=False):
            self.assertEqual(encoding.pick(), "libx264")

    def test_config_can_force_one(self):
        with mock.patch.dict(encoding.CONFIG["video"], {"encoder": "libx264"}), \
                mock.patch.object(encoding, "_works") as works:
            self.assertEqual(encoding.pick(), "libx264")
            works.assert_not_called()

    def test_works_is_a_real_encode(self):
        calls = []

        def runner(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 1, "", "No NVENC capable devices found")
        self.assertFalse(encoding._works("h264_nvenc", runner=runner))
        self.assertIn("h264_nvenc", calls[0])
        self.assertIn("null", calls[0])


@unittest.skipIf(os.name == "nt", "POSIX niceness")
class TestLowerPriority(unittest.TestCase):
    def test_children_run_below_normal(self):
        code = ("import sys; sys.path.insert(0, %r); import encoding, os, subprocess; "
                "encoding.lower_priority(); encoding.lower_priority(); "
                "print(subprocess.run([sys.executable, '-c', 'import os; print(os.nice(0))'], "
                "capture_output=True, text=True).stdout.strip())" % str(BASE))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertGreaterEqual(int(out.stdout.strip()), 10, out.stderr)


if __name__ == "__main__":
    unittest.main()
