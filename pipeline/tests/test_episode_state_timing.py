"""Stage wall-clock: lag shows up as a number, not a feeling."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import episode_state as es  # noqa: E402


class TestTiming(unittest.TestCase):
    def test_a_stage_records_its_seconds_and_a_slow_one_is_flagged(self):
        st = es.EpisodeState("ep973", Path(tempfile.mkdtemp()))
        times = iter(["2026-10-26T01:00:00+00:00", "2026-10-26T01:20:00+00:00"])  # running, then done
        with mock.patch.object(es, "_now", lambda: next(times)):
            with st.stage("assemble"):
                pass
        self.assertEqual(st.data["stages"]["assemble"]["seconds"], 1200)
        self.assertEqual(st.slow_stages(), ["assemble"])
        out = st.summary()
        self.assertIn("assemble [20m00s SLOW]", out)
        self.assertIn("total timed: 20m00s", out)

    def test_a_fast_stage_is_not_flagged_and_muse_stages_have_no_budget(self):
        self.assertNotIn("generate", es.STAGE_BUDGET_SECONDS)
        self.assertNotIn("clip_qa", es.STAGE_BUDGET_SECONDS)
        st = es.EpisodeState("ep974", Path(tempfile.mkdtemp()))
        st.mark("parse_gate", "running")
        st.mark("parse_gate", "done")
        self.assertEqual(st.slow_stages(), [])


if __name__ == "__main__":
    unittest.main()
