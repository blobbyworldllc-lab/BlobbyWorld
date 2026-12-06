"""Animal-story picture rules (6 Dec 2026): a repeated action is a loop, and the toad video must fail the check."""
import json
import pathlib

from daily import picture_check

TOAD = pathlib.Path("channel/scripts/s012_toad_beetle.json")


def test_toad_script_with_repeated_blast_is_rejected():
    script = json.loads(TOAD.read_text())
    probs = picture_check.script_problems(script)
    assert any("repeats the action 'blast'" in p for p in probs), probs


def test_distinct_actions_pass():
    s = {"title": "Why", "scenes": [
        {"painter": "g_stage", "lines": ["a"], "beats": [{"do": "blast", "id": "beetle", "x": 600, "y": 830}]},
        {"painter": "g_stage", "lines": ["b"], "beats": [{"do": "swallow", "id": "beetle", "by": "toad"}]},
        {"painter": "g_stage", "lines": ["c"], "beats": [{"do": "spit", "id": "beetle", "x": 290, "y": 900}]}]}
    assert not [p for p in picture_check.script_problems(s) if "repeats" in p]
