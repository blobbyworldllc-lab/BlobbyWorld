"""The agent rule files stay in sync and keep the owner's code-first rule.

Context files can drift or get lost between sessions (the owner's rule), so
the parts that matter are checked here in CI.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class TestAgentRules(unittest.TestCase):
    def test_claude_md_and_agents_md_say_the_same(self):
        body = [(ROOT / n).read_text(encoding="utf-8").split("\n", 1)[1] for n in ("CLAUDE.md", "AGENTS.md")]
        self.assertEqual(body[0], body[1], "CLAUDE.md and AGENTS.md drifted apart; keep them identical")

    def test_code_first_rule_is_kept(self):
        for name in ("CLAUDE.md", "AGENTS.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn("## Fix it in code first", text, name)
            self.assertIn("never rely on them alone", text, name)


if __name__ == "__main__":
    unittest.main()
