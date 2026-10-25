"""prompt_learning.py: Muse outcomes -> better prompts."""

import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import prompt_learning as pl  # noqa: E402

REAL_LOG = BASE / "muse_prompt_log.jsonl"


def shot(action):
    return f"Keep the characters the same.\nACTION (one continuous shot, no cuts): {action}\nEND ON: held pose."


class TestPromptLearning(unittest.TestCase):
    def test_outcomes_become_lessons_for_the_next_prompts(self):
        pl.record("ep950_beat_01", shot("Flamewelp yawns a big green cloud."), "passed")
        pl.record("ep950_beat_02", shot("Viv scrubs his teeth with foam."), "needs_fix",
                  ["toothbrush merges with hand"])
        pl.record("ep950_beat_03", shot("Flamewelp scrubs the back tooth."), "probe_problems",
                  ["brush clips through teeth"], muse_rewrite="Flamewelp holds the brush up and grins")
        text = pl.lessons_block()
        self.assertIn("Flamewelp yawns a big green cloud", text)
        self.assertIn("-> Flamewelp holds the brush up and grins", text)
        self.assertIn("toothbrush merges with hand [1x]", text)

    def test_words_that_keep_failing_are_flagged_only_with_evidence(self):
        for i in range(3):
            pl.record(f"ep950_beat_0{i}", shot(f"Viv scrubs fast {i}."), "qa_retry", ["mangled hands"])
        pl.record("ep950_beat_09", shot("Viv waves fast."), "passed")
        risky = pl.risky_phrases()
        self.assertEqual(risky.get("scrubs"), 3)
        self.assertNotIn("fast", risky, "also seen in a passed prompt")
        pl.record("ep950_beat_08", shot("Viv scrubs once."), "needs_fix")
        self.assertEqual(pl.risky_phrases(min_seen=5), {})

    def test_credits_per_approved_shot(self):
        # shot a: needs_fix, then approved on take 2; shot b: approved first time.
        # (older logs wrote needs_fix + no_clip for one round: that is one failed take)
        pl.record("a", "p", "needs_fix")
        pl.record("a", "p", "no_clip")
        pl.record("a", "p", "human_approved", takes=1)
        pl.record("b", "p", "passed", takes=1)
        s = pl.stats()
        self.assertEqual((s["approved_shots"], s["takes_used"]), (2, 3))
        self.assertEqual(s["takes_per_approved_shot"], 1.5)
        self.assertEqual(s["first_take_pass_rate"], 0.5)

    def test_a_real_no_clip_round_counts_and_probes_do_not(self):
        pl.record("a", "p", "no_clip")                 # Muse returned nothing: a failed take
        pl.record("a", "p", "needs_fix")
        pl.record("a", "p", "no_clip")                 # same round as the needs_fix
        pl.record("a", "p", "probe_problems")          # a test render is not a take
        pl.record("a", "p", "passed")
        self.assertEqual(pl.stats()["takes_used"], 3)

    def test_prompt_qa_warns_on_a_word_that_keeps_failing(self):
        import prompt_qa
        for i in range(3):
            pl.record(f"x{i}", shot("Flamewelp scrubs hard."), "needs_fix")
        beat = {"beat_id": "b", "characters": ["Flamewelp"], "action": "Flamewelp scrubs his tooth.",
                "end_state": "Flamewelp grins, holding still.", "prompt": ""}
        _, warnings = prompt_qa.code_check(beat)
        self.assertTrue(any(w.startswith("failed on Muse before (scrubs 3x)") for w in warnings), warnings)

    def test_unknown_outcome_is_refused(self):
        with self.assertRaises(ValueError):
            pl.record("a", "p", "great")


class TestLearningDataIsReal(unittest.TestCase):
    def test_the_real_log_holds_no_test_shots(self):
        if not REAL_LOG.exists():
            return
        rows = [json.loads(l) for l in REAL_LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
        fake = [r["beat_id"] for r in rows if r["beat_id"].startswith(("ep9", "a", "b", "x"))
                or r["prompt"].startswith("shot ")]
        self.assertEqual(fake, [], "test results leaked into pipeline/muse_prompt_log.jsonl")


if __name__ == "__main__":
    unittest.main()
