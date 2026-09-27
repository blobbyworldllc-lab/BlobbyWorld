"""
Regression tests for the QA compile-gate fix in pipeline/assemble_ep003.py.

Round 3 (00_AUDIT/QA_FALSE_PASS_ROOT_CAUSE.md): this script previously read
clips straight from pipeline/downloads/ by filename with no reference to
beat status anywhere - the exact mechanism by which ep003 reached a final
render without qa_vision.py ever having run on it. `_check_qa_gate()` is the
fix: it must block a beat whose status is anything other than exactly
"qa_passed", and it must do so BEFORE any kit file is written, never
producing a partial episode.

Run with:
  python -m pytest pipeline/tests/test_assemble_ep003_gate.py -v
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


class GateTestBase(unittest.TestCase):
    def setUp(self):
        sys.modules.pop("assemble_ep003", None)
        self.tmp = Path(tempfile.mkdtemp(prefix="assemble_gate_test_"))
        (self.tmp / "queue" / "approved").mkdir(parents=True)
        (self.tmp / "downloads").mkdir(parents=True)
        (self.tmp / "episodes" / "ep003" / "clipchamp_kit").mkdir(parents=True)

        import assemble_ep003
        self.mod = assemble_ep003
        self.mod.BASE = self.tmp
        self.mod.APPROVED = self.tmp / "queue" / "approved"
        self.mod.DOWNLOADS = self.tmp / "downloads"
        self.mod.KIT = self.tmp / "episodes" / "ep003" / "clipchamp_kit"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        sys.modules.pop("assemble_ep003", None)

    def _write_beat(self, beat_id, status, extra=None):
        data = {"beat_id": beat_id, "status": status}
        if extra:
            data.update(extra)
        (self.mod.APPROVED / f"{beat_id}.json").write_text(json.dumps(data))

    def _write_video(self, beat_id):
        (self.mod.DOWNLOADS / f"{beat_id}.mp4").write_bytes(b"fake mp4")


# 1. qa_passed beat is accepted.
class TestQaPassedAccepted(GateTestBase):
    def test_qa_passed_beat_does_not_block(self):
        self._write_beat("ep003_beat_02", "qa_passed", {"video_file": "x.mp4"})
        plan = [("02_x", "ep003_beat_02", None, None)]
        self.mod._check_qa_gate(plan)  # must not raise


# 2. approved beat is rejected.
class TestApprovedRejected(GateTestBase):
    def test_approved_status_blocks(self):
        self._write_beat("ep003_beat_02", "approved")
        plan = [("02_x", "ep003_beat_02", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked) as ctx:
            self.mod._check_qa_gate(plan)
        self.assertIn("ep003_beat_02", str(ctx.exception))
        self.assertIn("approved", str(ctx.exception))


# 3. retry beat is rejected.
class TestRetryRejected(GateTestBase):
    def test_retry_status_blocks(self):
        self._write_beat("ep003_beat_06", "retry")
        plan = [("06_x", "ep003_beat_06", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked):
            self.mod._check_qa_gate(plan)


# 4. qa_failed_final beat is rejected.
class TestQaFailedFinalRejected(GateTestBase):
    def test_qa_failed_final_status_blocks(self):
        self._write_beat("ep003_beat_09", "qa_failed_final")
        plan = [("09_x", "ep003_beat_09", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked):
            self.mod._check_qa_gate(plan)


# 5. needs_manual_review beat is rejected.
class TestNeedsManualReviewRejected(GateTestBase):
    def test_needs_manual_review_status_blocks(self):
        self._write_beat("ep003_beat_16", "needs_manual_review")
        plan = [("16_x", "ep003_beat_16", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked):
            self.mod._check_qa_gate(plan)


# 6. missing status is rejected.
class TestMissingStatusRejected(GateTestBase):
    def test_missing_status_field_blocks(self):
        (self.mod.APPROVED / "ep003_beat_10.json").write_text(json.dumps({"beat_id": "ep003_beat_10"}))
        plan = [("10_x", "ep003_beat_10", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked) as ctx:
            self.mod._check_qa_gate(plan)
        self.assertIn("MISSING status field", str(ctx.exception))

    def test_missing_record_entirely_blocks(self):
        plan = [("07_x", "ep003_beat_07", None, None)]  # no .json file written at all
        with self.assertRaises(self.mod.QAGateBlocked) as ctx:
            self.mod._check_qa_gate(plan)
        self.assertIn("MISSING", str(ctx.exception))


# 7. unknown status is rejected.
class TestUnknownStatusRejected(GateTestBase):
    def test_typo_or_unrecognized_status_blocks(self):
        self._write_beat("ep003_beat_13", "qa_pased")  # typo
        plan = [("13_x", "ep003_beat_13", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked):
            self.mod._check_qa_gate(plan)

    def test_completely_novel_status_string_blocks(self):
        self._write_beat("ep003_beat_03", "pending_review_xyz")
        plan = [("03_x", "ep003_beat_03", None, None)]
        with self.assertRaises(self.mod.QAGateBlocked):
            self.mod._check_qa_gate(plan)


# 8. multiple bad beats cause assembly to stop rather than producing a
# partial episode - verified at the build_kit() level, not just the gate
# function, so this proves NO kit files are written.
class TestMultipleBadBeatsStopsAssembly(GateTestBase):
    def test_no_kit_files_written_when_any_beat_blocked(self):
        self._write_beat("ep003_beat_02", "qa_passed", {"video_file": "x.mp4"})
        self._write_video("ep003_beat_02")
        self._write_beat("ep003_beat_03", "approved")
        self._write_beat("ep003_beat_04", "retry")
        # beat_05 has no record at all

        self.mod.PLAN = [
            ("02_ok", "ep003_beat_02", None, None),
            ("03_bad", "ep003_beat_03", None, None),
            ("04_bad", "ep003_beat_04", None, None),
            ("05_bad", "ep003_beat_05", None, None),
        ]
        self.mod.INTRO = self.tmp / "nonexistent_intro.mp4"  # never reached if gate fires first

        with self.assertRaises(self.mod.QAGateBlocked) as ctx:
            self.mod.build_kit(render=False)

        msg = str(ctx.exception)
        self.assertIn("ep003_beat_03", msg)
        self.assertIn("ep003_beat_04", msg)
        self.assertIn("ep003_beat_05", msg)
        self.assertIn("3 of 4", msg)  # 3 blocked out of 4 unique beats

        # The critical assertion: build_kit() must not have written ANY
        # output before raising - not even for the one good beat, and not
        # even the kit directory's contents beyond what setUp created.
        self.assertEqual(list(self.mod.KIT.iterdir()), [],
                          "no kit files should exist - a partial episode must never be produced")


# Multi-beat all-good sanity check (mirrors the real PLAN's beat reuse
# pattern - beat_07/beat_08 each appear 3x in the real PLAN under different
# kit names; the gate must de-dupe by source beat, not by PLAN entry).
class TestDedupesReusedSourceBeats(GateTestBase):
    def test_reused_source_beat_checked_once_not_per_entry(self):
        self._write_beat("ep003_beat_07", "qa_passed", {"video_file": "x.mp4"})
        plan = [
            ("07_chorus_zoom", "ep003_beat_07", None, None),
            ("11_chorus2_zoom", "ep003_beat_07", None, None),
            ("14_chorus3_zoom", "ep003_beat_07", None, None),
        ]
        self.mod._check_qa_gate(plan)  # must not raise; one good record covers all 3 reuses


if __name__ == "__main__":
    unittest.main(verbosity=2)
